from django.contrib import admin
from .models import (
    CommissionSettings,
    MpesaTransaction,
    Wallet,
    WalletTransaction,
    PointsTransaction,
)


@admin.register(CommissionSettings)
class CommissionSettingsAdmin(admin.ModelAdmin):
    list_display = ['global_default_rate', 'platform_store_rate', 'last_updated']
    readonly_fields = ['last_updated']


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):
    list_display = ['user', 'balance', 'points', 'created_at', 'updated_at']
    search_fields = ['user__email', 'user__username']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(WalletTransaction)
class WalletTransactionAdmin(admin.ModelAdmin):
    list_display = ['wallet', 'transaction_type', 'amount', 'order_reference', 'created_at']
    list_filter = ['transaction_type', 'created_at']
    search_fields = ['wallet__user__email', 'wallet__user__username', 'order_reference', 'description']
    readonly_fields = ['created_at']


@admin.register(PointsTransaction)
class PointsTransactionAdmin(admin.ModelAdmin):
    list_display = ['user', 'transaction_type', 'points', 'order_reference', 'created_at']
    list_filter = ['transaction_type', 'created_at']
    search_fields = ['user__email', 'user__username', 'order_reference', 'description']
    readonly_fields = ['created_at']


@admin.register(MpesaTransaction)
class MpesaTransactionAdmin(admin.ModelAdmin):
    list_display = [
        'checkout_request_id',
        'order',
        'phone_number',
        'amount',
        'status',
        'mpesa_receipt_number',
        'created_at',
    ]
    list_filter = ['status', 'created_at']
    search_fields = ['checkout_request_id', 'merchant_request_id', 'mpesa_receipt_number', 'order__order_number', 'order__user__email', 'order__guest_email', 'phone_number']
    readonly_fields = ['created_at', 'updated_at', 'completed_at']
