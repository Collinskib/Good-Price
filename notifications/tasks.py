"""
Celery tasks for sending notifications asynchronously.
"""
import logging
from celery import shared_task
from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string
from .models import Notification

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_email_notification(self, notification_id):
    """
    Celery task to send an email notification asynchronously.
    
    Args:
        notification_id: The ID of the Notification to send
    """
    try:
        notification = Notification.objects.get(id=notification_id)
        
        # Check if user wants this notification via email
        try:
            preferences = notification.recipient.notification_preferences
            if not preferences.wants_email_for(notification.notification_type):
                logger.info(f"User {notification.recipient} has disabled email notifications for {notification.notification_type}")
                notification.status = Notification.Status.FAILED
                notification.last_error = "User has disabled this notification type"
                notification.save()
                return
        except Exception:
            # If no preferences exist, assume they want it
            pass
        
        # Get email address
        email_address = notification.email_address or notification.recipient.email
        
        if not email_address:
            notification.status = Notification.Status.FAILED
            notification.last_error = "No email address available"
            notification.save()
            return
        
        # Send email
        subject = notification.subject
        message = notification.message
        
        # Try to use template if available
        try:
            html_message = render_to_string(
                'emails/notification.html',
                {
                    'notification': notification,
                    'subject': subject,
                    'message': message
                }
            )
        except Exception:
            html_message = None
        
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL or 'noreply@goodprice.com',
            recipient_list=[email_address],
            html_message=html_message,
            fail_silently=False,
        )
        
        # Mark as sent
        notification.status = Notification.Status.SENT
        notification.sent_at = timezone.now()
        notification.save()
        
        logger.info(f"Email notification {notification_id} sent to {email_address}")
        
    except Notification.DoesNotExist:
        logger.warning(f"Notification {notification_id} not found")
    except Exception as e:
        logger.error(f"Failed to send email notification {notification_id}: {str(e)}")
        
        # Update notification with error
        try:
            notification = Notification.objects.get(id=notification_id)
            notification.status = Notification.Status.FAILED
            notification.last_error = str(e)
            notification.retry_count += 1
            notification.save()
            
            # Retry if not exceeded max retries
            if self.request.retries < self.max_retries:
                self.retry(exc=e)
        except Exception:
            pass


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_sms_notification(self, notification_id):
    """
    Celery task to send an SMS notification asynchronously.
    This is a stub implementation - in production, it would integrate with 
    an SMS provider like Twilio, African SMS gateways, etc.
    
    Args:
        notification_id: The ID of the Notification to send
    """
    try:
        from .sms_backends import send_sms
        
        notification = Notification.objects.get(id=notification_id)
        
        # Check if user wants this notification via SMS
        try:
            preferences = notification.recipient.notification_preferences
            if not preferences.wants_sms_for(notification.notification_type):
                logger.info(f"User {notification.recipient} has disabled SMS notifications for {notification.notification_type}")
                notification.status = Notification.Status.FAILED
                notification.last_error = "User has disabled this notification type"
                notification.save()
                return
        except Exception:
            # If no preferences exist, assume they want it
            pass
        
        # Get phone number
        phone_number = notification.phone_number
        
        if not phone_number:
            notification.status = Notification.Status.FAILED
            notification.last_error = "No phone number available"
            notification.save()
            return
        
        # Send SMS (stub implementation)
        result = send_sms(
            phone_number=phone_number,
            message=notification.message,
            notification_id=notification_id
        )
        
        if result.get('success', False):
            # Mark as sent
            notification.status = Notification.Status.SENT
            notification.sent_at = timezone.now()
            notification.save()
            logger.info(f"SMS notification {notification_id} sent to {phone_number}")
        else:
            raise Exception(result.get('error', 'Unknown error'))
        
    except Notification.DoesNotExist:
        logger.warning(f"Notification {notification_id} not found")
    except Exception as e:
        logger.error(f"Failed to send SMS notification {notification_id}: {str(e)}")
        
        # Update notification with error
        try:
            notification = Notification.objects.get(id=notification_id)
            notification.status = Notification.Status.FAILED
            notification.last_error = str(e)
            notification.retry_count += 1
            notification.save()
            
            # Retry if not exceeded max retries
            if self.request.retries < self.max_retries:
                self.retry(exc=e)
        except Exception:
            pass


@shared_task
def send_order_status_notifications(order_item_id, new_status, old_status):
    """
    Create and queue notifications for order status change.
    
    Args:
        order_item_id: The ID of the OrderItem that changed
        new_status: The new status
        old_status: The previous status
    """
    from orders.models import OrderItem
    
    try:
        order_item = OrderItem.objects.get(id=order_item_id)
        
        # Create notifications
        notifications = Notification.create_order_status_notification(
            order_item, new_status, old_status
        )
        
        # Queue notifications for sending
        for notification in notifications:
            if notification.channel in [Notification.Channel.EMAIL, Notification.Channel.BOTH]:
                send_email_notification.delay(notification.id)
            if notification.channel in [Notification.Channel.SMS, Notification.Channel.BOTH]:
                send_sms_notification.delay(notification.id)
        
        logger.info(f"Queued {len(notifications)} notifications for order item {order_item_id}")
        return len(notifications)
        
    except OrderItem.DoesNotExist:
        logger.error(f"OrderItem {order_item_id} not found")
        return 0


@shared_task
def send_new_order_notifications(order_item_id):
    """
    Create and queue notifications for new order to store owner.
    
    Args:
        order_item_id: The ID of the newly created OrderItem
    """
    from orders.models import OrderItem
    
    try:
        order_item = OrderItem.objects.get(id=order_item_id)
        
        # Create notifications
        notifications = Notification.create_new_order_notification(order_item)
        
        # Queue notifications for sending
        for notification in notifications:
            if notification.channel in [Notification.Channel.EMAIL, Notification.Channel.BOTH]:
                send_email_notification.delay(notification.id)
            if notification.channel in [Notification.Channel.SMS, Notification.Channel.BOTH]:
                send_sms_notification.delay(notification.id)
        
        logger.info(f"Queued {len(notifications)} notifications for new order item {order_item_id}")
        return len(notifications)
        
    except OrderItem.DoesNotExist:
        logger.error(f"OrderItem {order_item_id} not found")
        return 0


@shared_task
def send_payment_confirmed_notification(order_id):
    """
    Create and queue notification for payment confirmation.
    
    Args:
        order_id: The ID of the Order that was paid
    """
    from orders.models import Order
    
    try:
        order = Order.objects.get(id=order_id)
        
        # Create notifications
        notifications = Notification.create_payment_confirmed_notification(order)
        
        # Queue notifications for sending
        for notification in notifications:
            if notification.channel in [Notification.Channel.EMAIL, Notification.Channel.BOTH]:
                send_email_notification.delay(notification.id)
            if notification.channel in [Notification.Channel.SMS, Notification.Channel.BOTH]:
                send_sms_notification.delay(notification.id)
        
        logger.info(f"Queued {len(notifications)} notifications for payment confirmation on order {order_id}")
        return len(notifications)
        
    except Order.DoesNotExist:
        logger.error(f"Order {order_id} not found")
        return 0


@shared_task
def send_store_approval_notification(store_id):
    """
    Create and queue notification for store approval.
    
    Args:
        store_id: The ID of the Store that was approved
    """
    from stores.models import Store
    
    try:
        store = Store.objects.get(id=store_id)
        
        # Create notifications
        notifications = Notification.create_store_approval_notification(store)
        
        # Queue notifications for sending
        for notification in notifications:
            if notification.channel in [Notification.Channel.EMAIL, Notification.Channel.BOTH]:
                send_email_notification.delay(notification.id)
        
        logger.info(f"Queued {len(notifications)} notifications for store approval {store_id}")
        return len(notifications)
        
    except Store.DoesNotExist:
        logger.error(f"Store {store_id} not found")
        return 0


@shared_task
def send_store_rejection_notification(store_id, reason=None):
    """
    Create and queue notification for store rejection.
    
    Args:
        store_id: The ID of the Store that was rejected
        reason: Optional reason for rejection
    """
    from stores.models import Store
    
    try:
        store = Store.objects.get(id=store_id)
        
        # Create notifications
        notifications = Notification.create_store_rejection_notification(store, reason)
        
        # Queue notifications for sending
        for notification in notifications:
            if notification.channel in [Notification.Channel.EMAIL, Notification.Channel.BOTH]:
                send_email_notification.delay(notification.id)
        
        logger.info(f"Queued {len(notifications)} notifications for store rejection {store_id}")
        return len(notifications)
        
    except Store.DoesNotExist:
        logger.error(f"Store {store_id} not found")
        return 0


@shared_task
def send_review_notification(review_id):
    """
    Create and queue notification for new review.
    
    Args:
        review_id: The ID of the Review that was created
    """
    from catalog.models import Review
    
    try:
        review = Review.objects.get(id=review_id)
        
        # Create notifications
        notifications = Notification.create_review_notification(review)
        
        # Queue notifications for sending
        for notification in notifications:
            if notification.channel in [Notification.Channel.EMAIL, Notification.Channel.BOTH]:
                send_email_notification.delay(notification.id)
        
        logger.info(f"Queued {len(notifications)} notifications for review {review_id}")
        return len(notifications)
        
    except Review.DoesNotExist:
        logger.error(f"Review {review_id} not found")
        return 0


@shared_task
def send_review_response_notification(response_id):
    """
    Create and queue notification for review response.
    
    Args:
        response_id: The ID of the ReviewResponse that was created
    """
    from catalog.models import ReviewResponse
    
    try:
        response = ReviewResponse.objects.get(id=response_id)
        
        # Create notifications
        notifications = Notification.create_review_response_notification(response)
        
        # Queue notifications for sending
        for notification in notifications:
            if notification.channel in [Notification.Channel.EMAIL, Notification.Channel.BOTH]:
                send_email_notification.delay(notification.id)
        
        logger.info(f"Queued {len(notifications)} notifications for review response {response_id}")
        return len(notifications)
        
    except ReviewResponse.DoesNotExist:
        logger.error(f"ReviewResponse {response_id} not found")
        return 0


# Import timezone at the top level for use in tasks
from django.utils import timezone
