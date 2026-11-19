"""
Django signals for notification triggering.
Connects to model save signals to automatically queue notifications.
"""
import logging
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from orders.models import Order, OrderItem
from stores.models import Store
from catalog.models import Review, ReviewResponse

logger = logging.getLogger(__name__)


@receiver(post_save, sender='orders.OrderItem')
def on_order_item_status_change(sender, instance, created, **kwargs):
    """
    Trigger notification when OrderItem status changes.
    Also triggers for new OrderItems (new orders).
    """
    from orders.models import OrderItem
    from .tasks import send_new_order_notifications, send_order_status_notifications
    from .models import Notification
    
    # Skip if notification creation is disabled (for testing)
    if getattr(settings, 'DISABLE_NOTIFICATIONS', False):
        return
    
    if created:
        # New order item - notify store owner
        logger.info(f"New OrderItem {instance.id} created - queuing notifications")
        send_new_order_notifications.delay(instance.id)
        
        # Also notify buyer if payment was confirmed (for mock payments)
        if instance.order.payment_status == Order.PaymentStatus.PAID:
            from .tasks import send_payment_confirmed_notification
            send_payment_confirmed_notification.delay(instance.order.id)
    else:
        # Check if status changed
        try:
            # Get previous instance from database
            old_instance = sender.objects.get(pk=instance.pk)
            
            if old_instance.status != instance.status:
                logger.info(f"OrderItem {instance.id} status changed from {old_instance.status} to {instance.status}")
                send_order_status_notifications.delay(
                    instance.id,
                    instance.status,
                    old_instance.status
                )
        except sender.DoesNotExist:
            pass


@receiver(post_save, sender='orders.Order')
def on_order_payment_confirmed(sender, instance, created, **kwargs):
    """
    Trigger notification when Order payment is confirmed.
    """
    from .tasks import send_payment_confirmed_notification
    from django.conf import settings
    
    # Skip if notification creation is disabled (for testing)
    if getattr(settings, 'DISABLE_NOTIFICATIONS', False):
        return
    
    if not created and instance.payment_status == instance.PaymentStatus.PAID:
        logger.info(f"Order {instance.id} payment confirmed - queuing notifications")
        send_payment_confirmed_notification.delay(instance.id)


@receiver(post_save, sender='stores.Store')
def on_store_status_change(sender, instance, created, **kwargs):
    """
    Trigger notification when Store status changes (approved/rejected).
    """
    from .tasks import send_store_approval_notification, send_store_rejection_notification
    from stores.models import Store
    from django.conf import settings
    
    # Skip if notification creation is disabled (for testing)
    if getattr(settings, 'DISABLE_NOTIFICATIONS', False):
        return
    
    if not created:
        try:
            old_instance = sender.objects.get(pk=instance.pk)
            
            if old_instance.status != instance.status:
                if instance.status == Store.Status.APPROVED:
                    logger.info(f"Store {instance.id} approved - queuing notifications")
                    send_store_approval_notification.delay(instance.id)
                elif instance.status == Store.Status.REJECTED:
                    logger.info(f"Store {instance.id} rejected - queuing notifications")
                    send_store_rejection_notification.delay(instance.id)
        except sender.DoesNotExist:
            pass


@receiver(post_save, sender='catalog.Review')
def on_review_created(sender, instance, created, **kwargs):
    """
    Trigger notification when a Review is created.
    """
    from .tasks import send_review_notification
    from django.conf import settings
    
    # Skip if notification creation is disabled (for testing)
    if getattr(settings, 'DISABLE_NOTIFICATIONS', False):
        return
    
    if created:
        logger.info(f"Review {instance.id} created - queuing notifications")
        send_review_notification.delay(instance.id)


@receiver(post_save, sender='catalog.ReviewResponse')
def on_review_response_created(sender, instance, created, **kwargs):
    """
    Trigger notification when a ReviewResponse is created.
    """
    from .tasks import send_review_response_notification
    from django.conf import settings
    
    # Skip if notification creation is disabled (for testing)
    if getattr(settings, 'DISABLE_NOTIFICATIONS', False):
        return
    
    if created:
        logger.info(f"ReviewResponse {instance.id} created - queuing notifications")
        send_review_response_notification.delay(instance.id)


# Import settings at module level
from django.conf import settings
