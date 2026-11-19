from django.db import models, transaction
from django.conf import settings
from django.core.validators import MinValueValidator
from django.utils import timezone
from decimal import Decimal
import uuid

User = settings.AUTH_USER_MODEL


class Address(models.Model):
    """
    Address model for shipping and billing addresses.
    Can be associated with users or used for guest checkout.
    """
    class AddressType(models.TextChoices):
        SHIPPING = 'shipping', 'Shipping'
        BILLING = 'billing', 'Billing'
        BOTH = 'both', 'Both'
    
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=50, blank=True)
    
    address_line_1 = models.CharField(max_length=255)
    address_line_2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100)
    state_province = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=100, default='Kenya')
    
    address_type = models.CharField(
        max_length=20,
        choices=AddressType.choices,
        default=AddressType.SHIPPING
    )
    
    is_default = models.BooleanField(default=False)
    
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='addresses'
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'orders_addresses'
        verbose_name = 'Address'
        verbose_name_plural = 'Addresses'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.first_name} {self.last_name} - {self.city}"
    
    def get_full_name(self):
        return f"{self.first_name} {self.last_name}"
    
    def get_full_address(self):
        lines = [
            self.get_full_name(),
            self.address_line_1,
        ]
        if self.address_line_2:
            lines.append(self.address_line_2)
        lines.extend([
            f"{self.city}, {self.state_province}" if self.state_province else self.city,
            self.postal_code,
            self.country
        ])
        return ', '.join(filter(None, lines))


class Cart(models.Model):
    """
    Cart model for storing user's shopping cart items.
    For guests, we'll use session-based cart (handled in views).
    For registered users, we'll use this DB model.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='carts'
    )
    session_key = models.CharField(max_length=40, null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'orders_carts'
        verbose_name = 'Cart'
        verbose_name_plural = 'Carts'
        ordering = ['-updated_at']
    
    def __str__(self):
        if self.user:
            return f"Cart for {self.user.email}"
        return f"Guest Cart {self.id}"
    
    def get_total_items(self):
        return self.items.filter(selected_for_checkout=True).count()
    
    def get_subtotal(self):
        from django.db.models import F, Sum
        return self.items.filter(selected_for_checkout=True).aggregate(
            subtotal=models.Sum(F('price') * F('quantity'), output_field=models.DecimalField())
        )['subtotal'] or 0
    
    def get_total_by_store(self):
        from django.db.models import F, Sum
        return list(self.items.filter(selected_for_checkout=True).values('store').annotate(
            total=models.Sum(F('price') * F('quantity'), output_field=models.DecimalField())
        ).order_by('store'))
    
    def get_stores(self):
        return self.items.filter(selected_for_checkout=True).values_list('store', flat=True).distinct()


class CartItem(models.Model):
    """
    Individual item in a cart.
    References a specific product or variant.
    """
    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name='items'
    )
    
    product = models.ForeignKey(
        'catalog.Product',
        on_delete=models.CASCADE,
        related_name='cart_items'
    )
    
    variant = models.ForeignKey(
        'catalog.ProductVariant',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='cart_items'
    )
    
    store = models.ForeignKey(
        'stores.Store',
        on_delete=models.CASCADE,
        related_name='cart_items'
    )
    
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)]
    )
    
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)]
    )

    purchase_type = models.CharField(
        max_length=20,
        choices=[('retail', 'Retail'), ('wholesale', 'Wholesale')],
        default='retail',
        help_text="Retail or wholesale purchase type for this cart item"
    )

    selected_for_checkout = models.BooleanField(
        default=True,
        help_text="Whether this item is selected for checkout"
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'orders_cart_items'
        verbose_name = 'Cart Item'
        verbose_name_plural = 'Cart Items'
        ordering = ['-created_at']
        unique_together = [['cart', 'product', 'variant', 'purchase_type']]
    
    def __str__(self):
        variant_str = f" ({self.variant.name})" if self.variant else ""
        return f"{self.quantity}x {self.product.name}{variant_str}"
    
    def get_total_price(self):
        return self.price * self.quantity
    
    def get_product_name(self):
        if self.variant:
            return f"{self.product.name} - {self.variant.name}"
        return self.product.name
    
    def get_image(self):
        primary = self.product.images.filter(is_primary=True).first()
        if primary:
            return primary.image
        first = self.product.images.first()
        return first.image if first else None


class Order(models.Model):
    """
    Parent Order model.
    Contains the overall order information and payment status.
    OrderItems are grouped by store for independent fulfillment.
    """
    class PaymentMethod(models.TextChoices):
        MOCK = 'mock', 'Mock Payment (Test)'
        COD = 'cod', 'Cash on Delivery'
        MPESA = 'mpesa', 'M-Pesa'
        CARD = 'card', 'Credit/Debit Card'
        BANK = 'bank', 'Bank Transfer'
    
    class PaymentStatus(models.TextChoices):
        PENDING = 'pending', 'Pending Payment'
        PAID = 'paid', 'Paid'
        FAILED = 'failed', 'Payment Failed'
        REFUNDED = 'refunded', 'Refunded'
        CANCELLED = 'cancelled', 'Cancelled'
    
    class PurchaseType(models.TextChoices):
        RETAIL = 'retail', 'Retail'
        WHOLESALE = 'wholesale', 'Wholesale'
    
    order_number = models.CharField(max_length=50, unique=True, db_index=True)
    
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='orders'
    )
    
    shipping_address = models.ForeignKey(
        Address,
        on_delete=models.PROTECT,
        related_name='shipping_orders'
    )
    
    billing_address = models.ForeignKey(
        Address,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='billing_orders'
    )
    
    payment_method = models.CharField(
        max_length=20,
        choices=PaymentMethod.choices,
        default=PaymentMethod.COD
    )
    payment_status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING
    )
    purchase_type = models.CharField(
        max_length=20,
        choices=PurchaseType.choices,
        default=PurchaseType.WHOLESALE
    )
    payment_reference = models.CharField(max_length=255, blank=True)
    payment_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    
    overall_status = models.CharField(
        max_length=20,
        default='pending',
        help_text="Overall order status (derived from item statuses)"
    )
    
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    shipping_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    points_earned = models.PositiveIntegerField(
        null=True,
        blank=True,
        default=None,
        help_text="Loyalty points awarded for this order"
    )
    
    guest_email = models.EmailField(blank=True, null=True)
    guest_phone = models.CharField(max_length=50, blank=True, null=True)
    
    customer_notes = models.TextField(blank=True)
    admin_notes = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'orders_orders'
        verbose_name = 'Order'
        verbose_name_plural = 'Orders'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Order #{self.order_number}"
    
    def save(self, *args, **kwargs):
        if not self.order_number:
            from django.utils import timezone
            timestamp = timezone.now().strftime('%Y%m%d%H%M%S')
            random_part = uuid.uuid4().hex[:6].upper()
            self.order_number = f"GP{timestamp}{random_part}"
        
        if self.pk:
            self.update_overall_status()
        
        super().save(*args, **kwargs)
    
    def update_overall_status(self):
        item_statuses = self.items.values_list('status', flat=True)
        
        if not item_statuses.exists():
            self.overall_status = 'pending'
        elif all(s in ['delivered', 'shipped', 'confirmed'] for s in item_statuses):
            if all(s == 'delivered' for s in item_statuses):
                self.overall_status = 'delivered'
            else:
                self.overall_status = 'partial'
        elif any(s == 'cancelled' for s in item_statuses):
            self.overall_status = 'partial_cancelled'
        elif any(s == 'refunded' for s in item_statuses):
            self.overall_status = 'partial_refunded'
        else:
            self.overall_status = 'pending'
    
    def get_stores(self):
        return self.items.values_list('store', flat=True).distinct()
    
    def get_store_items(self, store):
        return self.items.filter(store=store)
    
    def get_total_by_store(self):
        from django.db.models import Sum
        return list(self.items.values('store').annotate(
            total=Sum('total_price')
        ).order_by('store'))
    
    def is_paid(self):
        return self.payment_status == self.PaymentStatus.PAID
    
    def is_pending_payment(self):
        return self.payment_status == self.PaymentStatus.PENDING
    
    def mark_as_paid(self):
        self.payment_status = self.PaymentStatus.PAID
        self.paid_at = timezone.now()
        self.items.update(status=OrderItem.Status.CONFIRMED)
        self.save()
        
        # Award loyalty points for this order
        from payments.services import WalletService
        WalletService.award_points_for_order(self)
    
    @classmethod
    def get_user_orders(cls, user):
        return cls.objects.filter(
            models.Q(user=user) | models.Q(guest_email=user.email)
        ).order_by('-created_at')


class OrderItem(models.Model):
    """
    Individual order item, grouped by store for independent fulfillment.
    Each store's items can have different statuses.
    """
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        CONFIRMED = 'confirmed', 'Confirmed'
        PROCESSING = 'processing', 'Processing'
        SHIPPED = 'shipped', 'Shipped'
        DELIVERED = 'delivered', 'Delivered'
        CANCELLED = 'cancelled', 'Cancelled'
        REFUNDED = 'refunded', 'Refunded'
    
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='items'
    )
    
    store = models.ForeignKey(
        'stores.Store',
        on_delete=models.PROTECT,
        related_name='order_items'
    )
    
    product = models.ForeignKey(
        'catalog.Product',
        on_delete=models.PROTECT,
        related_name='order_items'
    )
    variant = models.ForeignKey(
        'catalog.ProductVariant',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='order_items'
    )
    
    product_name = models.CharField(max_length=255)
    variant_name = models.CharField(max_length=255, blank=True)
    product_slug = models.SlugField(max_length=255)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    
    quantity = models.PositiveIntegerField(default=1)
    
    total_price = models.DecimalField(max_digits=10, decimal_places=2)
    
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True
    )
    
    tracking_number = models.CharField(max_length=255, blank=True)
    carrier = models.CharField(max_length=100, blank=True)
    estimated_delivery = models.DateField(null=True, blank=True)
    
    store_notes = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'orders_order_items'
        verbose_name = 'Order Item'
        verbose_name_plural = 'Order Items'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.quantity}x {self.product_name} (Order #{self.order.order_number})"
    
    def save(self, *args, **kwargs):
        if not self.total_price:
            self.total_price = self.unit_price * self.quantity
        super().save(*args, **kwargs)
    
    def get_image(self):
        primary = self.product.images.filter(is_primary=True).first()
        if primary:
            return primary.image
        first = self.product.images.first()
        return first.image if first else None

    def get_full_product_name(self):
        if self.variant_name:
            return f"{self.product_name} - {self.variant_name}"
        return self.product_name
    
    def can_be_cancelled(self):
        return self.status in [self.Status.PENDING, self.Status.CONFIRMED, self.Status.PROCESSING]
    
    def can_be_refunded(self):
        return self.status in [self.Status.DELIVERED, self.Status.SHIPPED, self.Status.CONFIRMED]
    
    def mark_shipped(self, tracking_number=None, carrier=None, changed_by=None):
        self.status = self.Status.SHIPPED
        self.tracking_number = tracking_number or self.tracking_number
        self.carrier = carrier or self.carrier
        self.save()
        OrderStatusHistory.objects.create(
            order_item=self,
            old_status='processing',
            new_status='shipped',
            changed_by=changed_by,
            by_system=False,
            notes=f"Shipped with {self.carrier} #{self.tracking_number}" if self.carrier else "Shipped"
        )
    
    def mark_delivered(self, changed_by=None):
        self.status = self.Status.DELIVERED
        self.save()
        OrderStatusHistory.objects.create(
            order_item=self,
            old_status='shipped',
            new_status='delivered',
            changed_by=changed_by,
            by_system=False,
            notes="Delivered"
        )


class OrderStatusHistory(models.Model):
    """
    Audit log for OrderItem status changes.
    Tracks who changed the status and when.
    """
    order_item = models.ForeignKey(
        OrderItem,
        on_delete=models.CASCADE,
        related_name='status_history'
    )
    
    old_status = models.CharField(max_length=20)
    new_status = models.CharField(max_length=20)
    
    changed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='order_status_changes'
    )
    by_system = models.BooleanField(default=False)
    
    notes = models.TextField(blank=True)
    
    changed_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'orders_order_status_history'
        verbose_name = 'Order Status History'
        verbose_name_plural = 'Order Status Histories'
        ordering = ['-changed_at']
    
    def __str__(self):
        return f"{self.order_item} - {self.old_status} -> {self.new_status}"


class Payment(models.Model):
    """
    Payment model - abstract interface for different payment providers.
    This allows swapping in real payment gateways (like M-Pesa) later.
    """
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'
        REFUNDED = 'refunded', 'Refunded'
        CANCELLED = 'cancelled', 'Cancelled'
    
    provider = models.CharField(max_length=50)
    provider_payment_id = models.CharField(max_length=255, blank=True)
    
    order = models.OneToOneField(
        Order,
        on_delete=models.CASCADE,
        related_name='payment'
    )
    
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='KES')
    
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )
    
    provider_response = models.JSONField(default=dict, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'orders_payments'
        verbose_name = 'Payment'
        verbose_name_plural = 'Payments'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Payment #{self.id} ({self.provider}) - {self.get_status_display()}"
    
    def mark_completed(self, provider_response=None):
        self.status = self.Status.COMPLETED
        self.completed_at = timezone.now()
        if provider_response:
            self.provider_response = provider_response
        self.save()
        
        self.order.payment_status = Order.PaymentStatus.PAID
        self.order.paid_at = timezone.now()
        self.order.save()
        
        self.order.items.update(status=OrderItem.Status.CONFIRMED)
    
    def mark_failed(self, error_message=None):
        self.status = self.Status.FAILED
        if error_message:
            self.provider_response = {'error': error_message}
        self.save()
        
        self.order.payment_status = Order.PaymentStatus.FAILED
        self.order.save()


# Checkout utility function
def create_order_from_cart(cart, shipping_address, billing_address=None,
                           payment_method=Order.PaymentMethod.COD,
                           customer_notes='', user=None, guest_email=None,
                           auto_pay_mock=True,
                           purchase_type=Order.PurchaseType.WHOLESALE,
                           allow_surcharge=False):
    """
    Create an order from a cart, splitting items by store.
    
    This function:
    1. Creates the parent Order
    2. Creates OrderItems grouped by store
    3. Decrements stock atomically
    4. Handles guest vs registered user
    
    Returns the created Order.
    """
    stores_in_cart = cart.get_stores()
    
    shipping_total = 0
    tax_total = 0
    discount_total = 0
    
    with transaction.atomic():
        cart_items = CartItem.objects.filter(
            cart=cart,
            selected_for_checkout=True
        ).select_for_update()

        if not cart_items.exists():
            raise ValueError("No items selected for checkout")
        
        # Compute base subtotal using the selected purchase_type so wholesale/retail
        # prices are applied consistently across the whole order.
        base_subtotal = 0
        base_unit_prices = {}
        for cart_item in cart_items:
            unit_price = (
                cart_item.variant.get_price(purchase_type)
                if cart_item.variant
                else cart_item.product.get_price(purchase_type)
            )
            base_unit_prices[cart_item.id] = unit_price
            base_subtotal += unit_price * cart_item.quantity
        
        minimum_order_price = getattr(settings, 'MINIMUM_ORDER_PRICE', 5000)
        if base_subtotal < minimum_order_price:
            if allow_surcharge:
                # Apply a 20% surcharge to orders below the minimum threshold
                surcharge_multiplier = Decimal('1.20')
            else:
                raise ValueError(
                    f"Minimum order amount is KES {minimum_order_price}. "
                    f"Your current subtotal is KES {base_subtotal}."
                )
        else:
            surcharge_multiplier = Decimal('1')
        
        subtotal = base_subtotal * surcharge_multiplier
        total = subtotal + shipping_total + tax_total - discount_total
        
        order = Order.objects.create(
            user=user,
            shipping_address=shipping_address,
            billing_address=billing_address or shipping_address,
            payment_method=payment_method,
            payment_status=Order.PaymentStatus.PENDING,
            purchase_type=purchase_type,
            payment_amount=total,
            subtotal=subtotal,
            shipping_total=shipping_total,
            tax_total=tax_total,
            discount_total=discount_total,
            total=total,
            guest_email=guest_email,
            customer_notes=customer_notes,
            overall_status='pending'
        )
        
        items_by_store = {}
        for item in cart_items:
            store_id = item.store_id
            if store_id not in items_by_store:
                items_by_store[store_id] = []
            items_by_store[store_id].append(item)
        
        for store_id, items in items_by_store.items():
            store = items[0].store
            for cart_item in items:
                # Use wholesale minimum for wholesale orders; retail has no minimum beyond 1.
                minimum_order_quantity = (
                    cart_item.product.wholesale_minimum_quantity
                    if purchase_type == Order.PurchaseType.WHOLESALE
                    else 1
                )
                if cart_item.quantity < minimum_order_quantity:
                    raise ValueError(
                        f"Minimum order quantity for {cart_item.get_product_name()} "
                        f"is {minimum_order_quantity}"
                    )

                available_stock = cart_item.variant.get_available_stock() if cart_item.variant else cart_item.product.get_available_stock()
                
                if available_stock is not None and available_stock < cart_item.quantity:
                    raise ValueError(
                        f"Insufficient stock for {cart_item.get_product_name()} "
                        f"(requested: {cart_item.quantity}, available: {available_stock})"
                    )
                
                unit_price = base_unit_prices[cart_item.id] * surcharge_multiplier
                total_price = unit_price * cart_item.quantity
                order_item = OrderItem.objects.create(
                    order=order,
                    store=store,
                    product=cart_item.product,
                    variant=cart_item.variant,
                    product_name=cart_item.product.name,
                    variant_name=cart_item.variant.name if cart_item.variant else '',
                    product_slug=cart_item.product.slug,
                    unit_price=unit_price,
                    quantity=cart_item.quantity,
                    total_price=total_price,
                    status=OrderItem.Status.PENDING
                )
                
                OrderStatusHistory.objects.create(
                    order_item=order_item,
                    old_status='',
                    new_status='pending',
                    changed_by=user if user else None,
                    by_system=True,
                    notes='Order created'
                )
        
        for cart_item in cart_items:
            if cart_item.variant:
                if not cart_item.variant.product.always_in_stock:
                    cart_item.variant.stock_quantity -= cart_item.quantity
                    cart_item.variant.save()
            else:
                if not cart_item.product.always_in_stock:
                    cart_item.product.stock_quantity -= cart_item.quantity
                    cart_item.product.save()
        
        cart.items.filter(id__in=[item.id for item in cart_items]).delete()
        
        order.update_overall_status()
        order.save()
        
        if auto_pay_mock and payment_method == Order.PaymentMethod.MOCK:
            order.payment_status = Order.PaymentStatus.PAID
            order.paid_at = timezone.now()
            order.items.update(status=OrderItem.Status.CONFIRMED)
            order.update_overall_status()
            order.save()
        
        return order


class OrderFlag(models.Model):
    """
    Model for tracking order disputes/flags.
    Buyers or store owners can flag an order for admin review.
    Admins can view flagged orders and add resolution notes.
    """
    class FlagReason(models.TextChoices):
        WRONG_ITEM = 'wrong_item', 'Wrong Item Received'
        NOT_DELIVERED = 'not_delivered', 'Item Not Delivered'
        DAMAGED = 'damaged', 'Item Damaged'
        REFUND_REQUEST = 'refund_request', 'Refund Request'
        FRAUD_SUSPECTED = 'fraud_suspected', 'Fraud Suspected'
        OTHER = 'other', 'Other'
    
    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        IN_REVIEW = 'in_review', 'In Review'
        RESOLVED = 'resolved', 'Resolved'
        DISMISSED = 'dismissed', 'Dismissed'
    
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='flags',
        help_text="The order being flagged"
    )
    
    order_item = models.ForeignKey(
        OrderItem,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='flags',
        help_text="Specific order item being flagged (optional)"
    )
    
    flagged_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='flags_created',
        help_text="User who created the flag"
    )
    
    flagged_by_store = models.ForeignKey(
        'stores.Store',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='flags_created',
        help_text="Store owner who created the flag (if not a user)"
    )
    
    reason = models.CharField(
        max_length=50,
        choices=FlagReason.choices,
        help_text="Reason for flagging"
    )
    
    description = models.TextField(
        help_text="Detailed description of the issue"
    )
    
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
        help_text="Current status of the flag"
    )
    
    admin_notes = models.TextField(
        blank=True,
        help_text="Admin resolution notes"
    )
    
    resolved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='flags_resolved',
        help_text="Admin who resolved the flag"
    )
    
    resolved_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the flag was resolved"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="When the flag was created"
    )
    
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="When the flag was last updated"
    )
    
    class Meta:
        db_table = 'orders_order_flags'
        verbose_name = 'Order Flag'
        verbose_name_plural = 'Order Flags'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Flag #{self.id} - {self.get_reason_display()} - {self.get_status_display()}"
    
    def mark_resolved(self, admin_user, notes):
        """Mark the flag as resolved"""
        self.status = self.Status.RESOLVED
        self.resolved_by = admin_user
        self.resolved_at = timezone.now()
        self.admin_notes = notes
        self.save()
    
    def mark_in_review(self, admin_user):
        """Mark the flag as in review"""
        self.status = self.Status.IN_REVIEW
        self.save()
    
    def mark_dismissed(self, admin_user, notes):
        """Mark the flag as dismissed"""
        self.status = self.Status.DISMISSED
        self.resolved_by = admin_user
        self.resolved_at = timezone.now()
        self.admin_notes = notes
        self.save()
