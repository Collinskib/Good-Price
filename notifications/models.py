"""
Notification models for Geopa Phone accessories Kenya platform.
Handles order status change notifications, new order alerts, and other system notifications.
"""
from django.db import models
from django.conf import settings
from django.utils import timezone

User = settings.AUTH_USER_MODEL


class Notification(models.Model):
    """
    Notification model for tracking system notifications.
    Notifications can be sent via email and/or SMS.
    """
    class Type(models.TextChoices):
        ORDER_STATUS_CHANGE = 'order_status_change', 'Order Status Change'
        NEW_ORDER = 'new_order', 'New Order'
        PAYMENT_CONFIRMED = 'payment_confirmed', 'Payment Confirmed'
        STOCK_LOW = 'stock_low', 'Low Stock Alert'
        STORE_APPROVED = 'store_approved', 'Store Approved'
        STORE_REJECTED = 'store_rejected', 'Store Rejected'
        REVIEW_RECEIVED = 'review_received', 'New Review'
        REVIEW_RESPONSE = 'review_response', 'Review Response'
        GENERIC = 'generic', 'Generic Notification'
    
    class Channel(models.TextChoices):
        EMAIL = 'email', 'Email'
        SMS = 'sms', 'SMS'
        BOTH = 'both', 'Both'
    
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        SENT = 'sent', 'Sent'
        FAILED = 'failed', 'Failed'
        RETRYING = 'retrying', 'Retrying'
    
    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='notifications',
        help_text="User who should receive the notification"
    )
    
    notification_type = models.CharField(
        max_length=50,
        choices=Type.choices,
        default=Type.GENERIC,
        help_text="Type of notification"
    )
    
    channel = models.CharField(
        max_length=20,
        choices=Channel.choices,
        default=Channel.EMAIL,
        help_text="Delivery channel"
    )
    
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        help_text="Current status of the notification"
    )
    
    # Content fields
    subject = models.CharField(
        max_length=255,
        help_text="Notification subject/title"
    )
    
    message = models.TextField(
        help_text="Notification message body"
    )
    
    # Metadata for context
    metadata = models.JSONField(
        default=dict,
        blank=True,
        help_text="Additional context data (e.g., order_id, status, etc.)"
    )
    
    # Tracking fields
    email_address = models.EmailField(
        null=True,
        blank=True,
        help_text="Email address to send to (may differ from user.email)"
    )
    
    phone_number = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Phone number to send SMS to"
    )
    
    # For retries
    retry_count = models.PositiveSmallIntegerField(
        default=0,
        help_text="Number of retry attempts"
    )
    
    last_error = models.TextField(
        null=True,
        blank=True,
        help_text="Last error message if notification failed"
    )
    
    # Timestamps
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="When the notification was created"
    )
    
    sent_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the notification was successfully sent"
    )
    
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="When the notification was last updated"
    )
    
    class Meta:
        db_table = 'notifications'
        verbose_name = 'Notification'
        verbose_name_plural = 'Notifications'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'status']),
            models.Index(fields=['notification_type']),
            models.Index(fields=['created_at']),
        ]
    
    def __str__(self):
        return f"{self.get_notification_type_display()} to {self.recipient} - {self.get_status_display()}"
    
    @classmethod
    def create_order_status_notification(cls, order_item, new_status, old_status):
        """
        Create a notification for order status change.
        Notifies the buyer about their order status change.
        """
        from orders.models import OrderItem
        
        # Get the buyer
        buyer = order_item.order.user
        
        # Create email notification
        email_notification = cls.objects.create(
            recipient=buyer,
            notification_type=cls.Type.ORDER_STATUS_CHANGE,
            channel=cls.Channel.EMAIL,
            subject=f"Your Order #{order_item.order.order_number} Status Updated",
            message=f"Your order item '{order_item.product_name}' has changed from {old_status} to {new_status}.",
            metadata={
                'order_id': order_item.order.id,
                'order_number': order_item.order.order_number,
                'order_item_id': order_item.id,
                'product_name': order_item.product_name,
                'old_status': old_status,
                'new_status': new_status,
                'store_name': order_item.store.name
            },
            email_address=buyer.email if buyer else None
        )
        
        # Create SMS notification if phone is available
        # Check for phone field (may not exist on User model)
        buyer_phone = getattr(buyer, 'phone', None) if buyer else None
        if buyer_phone:
            cls.objects.create(
                recipient=buyer,
                notification_type=cls.Type.ORDER_STATUS_CHANGE,
                channel=cls.Channel.SMS,
                subject=f"Order #{order_item.order.order_number} Update",
                message=f"Your order for '{order_item.product_name}' is now {new_status}. Order #{order_item.order.order_number}.",
                metadata={
                    'order_id': order_item.order.id,
                    'order_number': order_item.order.order_number,
                    'order_item_id': order_item.id,
                    'product_name': order_item.product_name,
                    'new_status': new_status
                },
                phone_number=buyer_phone
            )
        
        return [email_notification, *cls.objects.filter(
            recipient=buyer,
            notification_type=cls.Type.ORDER_STATUS_CHANGE,
            metadata__order_item_id=order_item.id
        ).exclude(id=email_notification.id)]
    
    @classmethod
    def create_new_order_notification(cls, order_item):
        """
        Create a notification for a new order to the store owner.
        """
        store_owner = order_item.store.owner
        
        # Create email notification for store owner
        email_notification = cls.objects.create(
            recipient=store_owner,
            notification_type=cls.Type.NEW_ORDER,
            channel=cls.Channel.EMAIL,
            subject=f"New Order #{order_item.order.order_number} for Your Store",
            message=f"You have a new order for '{order_item.product_name}' (Quantity: {order_item.quantity}). Order #{order_item.order.order_number} from {order_item.order.user.email if order_item.order.user else order_item.order.guest_email}.",
            metadata={
                'order_id': order_item.order.id,
                'order_number': order_item.order.order_number,
                'order_item_id': order_item.id,
                'product_id': order_item.product.id,
                'product_name': order_item.product_name,
                'quantity': order_item.quantity,
                'total_price': str(order_item.total_price),
                'buyer_email': order_item.order.user.email if order_item.order.user else order_item.order.guest_email,
                'store_id': order_item.store.id,
                'store_name': order_item.store.name
            },
            email_address=store_owner.email
        )
        
        # Create SMS notification if phone is available
        store_owner_phone = getattr(store_owner, 'phone', None)
        if store_owner_phone:
            cls.objects.create(
                recipient=store_owner,
                notification_type=cls.Type.NEW_ORDER,
                channel=cls.Channel.SMS,
                subject=f"New Order #{order_item.order.order_number}",
                message=f"New order for '{order_item.product_name}' x{order_item.quantity}. Order #{order_item.order.order_number}.",
                metadata={
                    'order_id': order_item.order.id,
                    'order_number': order_item.order.order_number,
                    'product_name': order_item.product_name,
                    'quantity': order_item.quantity
                },
                phone_number=store_owner_phone
            )
        
        return [email_notification, *cls.objects.filter(
            recipient=store_owner,
            notification_type=cls.Type.NEW_ORDER,
            metadata__order_item_id=order_item.id
        ).exclude(id=email_notification.id)]
    
    @classmethod
    def create_payment_confirmed_notification(cls, order):
        """
        Create a notification for payment confirmation to the buyer.
        """
        buyer = order.user
        
        # Create email notification
        email_notification = cls.objects.create(
            recipient=buyer,
            notification_type=cls.Type.PAYMENT_CONFIRMED,
            channel=cls.Channel.EMAIL,
            subject=f"Payment Confirmed for Order #{order.order_number}",
            message=f"Your payment of KES {order.total} for Order #{order.order_number} has been confirmed. Your order is now being processed.",
            metadata={
                'order_id': order.id,
                'order_number': order.order_number,
                'amount': str(order.total),
                'payment_method': order.payment_method
            },
            email_address=buyer.email if buyer else order.guest_email
        )
        
        return [email_notification]
    
    @classmethod
    def create_store_approval_notification(cls, store):
        """
        Create a notification when a store is approved.
        """
        owner = store.owner
        
        return [cls.objects.create(
            recipient=owner,
            notification_type=cls.Type.STORE_APPROVED,
            channel=cls.Channel.EMAIL,
            subject=f"Your Store '{store.name}' Has Been Approved!",
            message=f"Congratulations! Your store '{store.name}' has been approved and is now live. You can start adding products and receiving orders.",
            metadata={
                'store_id': store.id,
                'store_name': store.name,
                'store_slug': store.slug
            },
            email_address=owner.email
        )]
    
    @classmethod
    def create_store_rejection_notification(cls, store, reason=None):
        """
        Create a notification when a store is rejected.
        """
        owner = store.owner
        
        message = f"Your store application '{store.name}' has been rejected."
        if reason:
            message += f" Reason: {reason}"
        
        return [cls.objects.create(
            recipient=owner,
            notification_type=cls.Type.STORE_REJECTED,
            channel=cls.Channel.EMAIL,
            subject=f"Your Store '{store.name}' Application",
            message=message,
            metadata={
                'store_id': store.id,
                'store_name': store.name,
                'reason': reason or ''
            },
            email_address=owner.email
        )]
    
    @classmethod
    def create_review_notification(cls, review):
        """
        Create a notification when a new review is posted.
        Notifies the store owner.
        """
        store_owner = review.product.store.owner
        
        return [cls.objects.create(
            recipient=store_owner,
            notification_type=cls.Type.REVIEW_RECEIVED,
            channel=cls.Channel.EMAIL,
            subject=f"New Review for {review.product.name}",
            message=f"A new review has been posted for your product '{review.product.name}'. Rating: {review.rating}/5. Review: {review.comment[:100]}{'...' if len(review.comment) > 100 else ''}",
            metadata={
                'review_id': review.id,
                'product_id': review.product.id,
                'product_name': review.product.name,
                'rating': review.rating,
                'buyer_id': review.buyer.id,
                'buyer_name': review.buyer.get_username()
            },
            email_address=store_owner.email
        )]
    
    @classmethod
    def create_review_response_notification(cls, review_response):
        """
        Create a notification when a store owner responds to a review.
        Notifies the buyer who wrote the original review.
        """
        buyer = review_response.review.buyer
        
        return [cls.objects.create(
            recipient=buyer,
            notification_type=cls.Type.REVIEW_RESPONSE,
            channel=cls.Channel.EMAIL,
            subject=f"Store Responded to Your Review for {review_response.review.product.name}",
            message=f"The store owner has responded to your review for '{review_response.review.product.name}'. Response: {review_response.response[:100]}{'...' if len(review_response.response) > 100 else ''}",
            metadata={
                'review_id': review_response.review.id,
                'response_id': review_response.id,
                'product_id': review_response.review.product.id,
                'product_name': review_response.review.product.name,
                'response': review_response.response
            },
            email_address=buyer.email
        )]


class UserNotificationPreference(models.Model):
    """
    User preferences for notification delivery.
    Allows users to control which notifications they receive and via which channels.
    """
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='notification_preferences',
        help_text="User who owns these preferences"
    )
    
    # Email preferences
    email_order_updates = models.BooleanField(
        default=True,
        help_text="Receive email notifications for order status changes"
    )
    
    email_new_orders = models.BooleanField(
        default=True,
        help_text="Receive email notifications for new orders (store owners)"
    )
    
    email_payment_updates = models.BooleanField(
        default=True,
        help_text="Receive email notifications for payment updates"
    )
    
    email_store_updates = models.BooleanField(
        default=True,
        help_text="Receive email notifications for store status updates"
    )
    
    email_reviews = models.BooleanField(
        default=True,
        help_text="Receive email notifications when reviews are posted/responded to"
    )
    
    email_promotional = models.BooleanField(
        default=False,
        help_text="Receive promotional email notifications"
    )
    
    # SMS preferences
    sms_order_updates = models.BooleanField(
        default=False,
        help_text="Receive SMS notifications for order status changes"
    )
    
    sms_new_orders = models.BooleanField(
        default=False,
        help_text="Receive SMS notifications for new orders (store owners)"
    )
    
    sms_payment_updates = models.BooleanField(
        default=False,
        help_text="Receive SMS notifications for payment updates"
    )
    
    # Global toggle
    notifications_enabled = models.BooleanField(
        default=True,
        help_text="Master switch to enable/disable all notifications"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="When preferences were created"
    )
    
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="When preferences were last updated"
    )
    
    class Meta:
        db_table = 'user_notification_preferences'
        verbose_name = 'Notification Preference'
        verbose_name_plural = 'Notification Preferences'
    
    def __str__(self):
        return f"Preferences for {self.user}"
    
    def wants_email_for(self, notification_type):
        """Check if user wants email for a specific notification type."""
        if not self.notifications_enabled:
            return False
        
        type_mapping = {
            Notification.Type.ORDER_STATUS_CHANGE: 'email_order_updates',
            Notification.Type.NEW_ORDER: 'email_new_orders',
            Notification.Type.PAYMENT_CONFIRMED: 'email_payment_updates',
            Notification.Type.STORE_APPROVED: 'email_store_updates',
            Notification.Type.STORE_REJECTED: 'email_store_updates',
            Notification.Type.REVIEW_RECEIVED: 'email_reviews',
            Notification.Type.REVIEW_RESPONSE: 'email_reviews',
        }
        
        preference = type_mapping.get(notification_type)
        if preference:
            return getattr(self, preference, True)
        return True
    
    def wants_sms_for(self, notification_type):
        """Check if user wants SMS for a specific notification type."""
        if not self.notifications_enabled:
            return False
        
        type_mapping = {
            Notification.Type.ORDER_STATUS_CHANGE: 'sms_order_updates',
            Notification.Type.NEW_ORDER: 'sms_new_orders',
            Notification.Type.PAYMENT_CONFIRMED: 'sms_payment_updates',
        }
        
        preference = type_mapping.get(notification_type)
        if preference:
            return getattr(self, preference, False)
        return False