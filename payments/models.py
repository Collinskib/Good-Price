from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator


class CommissionSettings(models.Model):
    """
    Global commission rate settings.
    Store-specific rates can override the global default.
    """
    global_default_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=10,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Global default commission rate (percentage)"
    )
    
    platform_store_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Commission rate for platform stores (should be 0)"
    )
    
    last_updated = models.DateTimeField(
        auto_now=True,
        help_text="When settings were last updated"
    )
    
    updated_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text="Admin who last updated the settings"
    )
    
    class Meta:
        db_table = 'payments_commission_settings'
        verbose_name = 'Commission Settings'
        verbose_name_plural = 'Commission Settings'
    
    def __str__(self):
        return f"Commission Settings: {self.global_default_rate}% default"
    
    @classmethod
    def get_global_default(cls):
        """Get the global default commission rate"""
        settings = cls.objects.first()
        if settings:
            return settings.global_default_rate
        return 10  # Default if not set
    
    @classmethod
    def get_store_commission(cls, store):
        """
        Get the commission rate for a specific store.
        Store-specific rate takes precedence over global default.
        """
        if store.commission_rate is not None:
            return store.commission_rate
        return cls.get_global_default()


class Wallet(models.Model):
    """
    Customer wallet holding both a monetary balance and a loyalty points balance.
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='wallet',
        help_text="Wallet owner"
    )
    balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        help_text="Available wallet balance"
    )
    points = models.PositiveIntegerField(
        default=0,
        help_text="Available loyalty points balance"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'payments_wallets'
        verbose_name = 'Wallet'
        verbose_name_plural = 'Wallets'
    
    def __str__(self):
        return f"Wallet for {self.user.email}: KES {self.balance} / {self.points} pts"


class WalletTransaction(models.Model):
    """
    History of wallet balance changes.
    Positive amount = credit, negative amount = debit.
    """
    class TransactionType(models.TextChoices):
        DEPOSIT = 'deposit', 'Deposit'
        PAYMENT = 'payment', 'Payment'
        REFUND = 'refund', 'Refund'
        REDEMPTION = 'redemption', 'Points Redemption'
        ADJUSTMENT = 'adjustment', 'Adjustment'
    
    wallet = models.ForeignKey(
        Wallet,
        on_delete=models.CASCADE,
        related_name='transactions',
        help_text="Wallet affected"
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Transaction amount (positive for credit, negative for debit)"
    )
    transaction_type = models.CharField(
        max_length=20,
        choices=TransactionType.choices,
        help_text="Type of wallet transaction"
    )
    description = models.CharField(max_length=255, blank=True)
    order_reference = models.CharField(
        max_length=50,
        blank=True,
        help_text="Order number or related reference"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'payments_wallet_transactions'
        ordering = ['-created_at']
        verbose_name = 'Wallet Transaction'
        verbose_name_plural = 'Wallet Transactions'
    
    def __str__(self):
        return f"{self.transaction_type} {self.amount} on {self.wallet.user.email}"


class PointsTransaction(models.Model):
    """
    History of loyalty points changes.
    Positive points = earned, negative points = redeemed.
    """
    class TransactionType(models.TextChoices):
        EARN = 'earn', 'Earn'
        REDEEM = 'redeem', 'Redeem'
        ADJUSTMENT = 'adjustment', 'Adjustment'
    
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='points_transactions',
        help_text="User whose points changed"
    )
    points = models.IntegerField(
        help_text="Points earned (positive) or redeemed (negative)"
    )
    transaction_type = models.CharField(
        max_length=20,
        choices=TransactionType.choices,
        help_text="Type of points transaction"
    )
    description = models.CharField(max_length=255, blank=True)
    order_reference = models.CharField(
        max_length=50,
        blank=True,
        help_text="Order number or related reference"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'payments_points_transactions'
        ordering = ['-created_at']
        verbose_name = 'Points Transaction'
        verbose_name_plural = 'Points Transactions'
    
    def __str__(self):
        return f"{self.transaction_type} {self.points} pts for {self.user.email}"


class MpesaTransaction(models.Model):
    """
    Records an M-Pesa STK push transaction from initiation through callback.
    """
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        INITIATED = 'initiated', 'Initiated'
        SUCCESS = 'success', 'Success'
        FAILED = 'failed', 'Failed'
        CANCELLED = 'cancelled', 'Cancelled'

    order = models.ForeignKey(
        'orders.Order',
        on_delete=models.CASCADE,
        related_name='mpesa_transactions',
        null=True,
        blank=True,
        help_text="Order being paid for"
    )
    payment = models.ForeignKey(
        'orders.Payment',
        on_delete=models.CASCADE,
        related_name='mpesa_transactions',
        null=True,
        blank=True,
        help_text="Final payment record once completed"
    )
    phone_number = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    merchant_request_id = models.CharField(max_length=255, blank=True)
    checkout_request_id = models.CharField(
        max_length=255,
        blank=True,
        db_index=True,
        help_text="Daraja CheckoutRequestID used to match callbacks"
    )
    mpesa_receipt_number = models.CharField(max_length=255, blank=True)
    account_reference = models.CharField(max_length=50, blank=True)
    transaction_desc = models.CharField(max_length=255, blank=True)
    result_code = models.CharField(max_length=20, blank=True)
    result_desc = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    raw_request = models.JSONField(default=dict, blank=True)
    raw_response = models.JSONField(default=dict, blank=True)
    raw_callback = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'payments_mpesa_transactions'
        ordering = ['-created_at']
        verbose_name = 'M-Pesa Transaction'
        verbose_name_plural = 'M-Pesa Transactions'

    def __str__(self):
        return f"M-Pesa {self.checkout_request_id or self.id} - {self.get_status_display()}"
