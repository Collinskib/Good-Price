from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from .models import Address, Cart, CartItem, Order, OrderItem, OrderStatusHistory, Payment


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ('first_name', 'last_name', 'email', 'phone', 'city', 'address_type', 'is_default')
    list_filter = ('address_type', 'is_default', 'country')
    search_fields = ('first_name', 'last_name', 'email', 'phone', 'city', 'postal_code')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'session_key', 'created_at', 'updated_at')
    list_filter = ('user',)
    search_fields = ('user__email', 'session_key')
    readonly_fields = ('id', 'created_at', 'updated_at')


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ('cart', 'product', 'variant', 'store', 'quantity', 'price', 'purchase_type', 'created_at')
    list_filter = ('store', 'purchase_type', 'created_at')
    search_fields = ('product__name', 'variant__name', 'store__name')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_number', 'user', 'guest_email', 'payment_method', 'payment_status', 'purchase_type', 'total', 'overall_status', 'receipt_link', 'created_at')
    list_filter = ('payment_method', 'payment_status', 'purchase_type', 'overall_status', 'created_at')
    search_fields = ('order_number', 'user__email', 'guest_email', 'customer_notes')
    readonly_fields = ('order_number', 'receipt_link', 'created_at', 'updated_at', 'paid_at')
    date_hierarchy = 'created_at'

    def receipt_link(self, obj):
        url = reverse('orders:receipt', args=[obj.order_number])
        return format_html('<a href="{}" target="_blank">View / Print Receipt</a>', url)
    receipt_link.short_description = 'Receipt'


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ('order', 'store', 'product_name', 'variant_name', 'quantity', 'unit_price', 'total_price', 'status')
    list_filter = ('store', 'status', 'created_at')
    search_fields = ('order__order_number', 'product_name', 'variant_name', 'tracking_number', 'carrier')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(OrderStatusHistory)
class OrderStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ('order_item', 'old_status', 'new_status', 'changed_by', 'by_system', 'changed_at')
    list_filter = ('new_status', 'by_system', 'changed_at')
    search_fields = ('order_item__product_name', 'notes')
    readonly_fields = ('changed_at',)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('provider', 'order', 'amount', 'currency', 'status', 'created_at', 'completed_at')
    list_filter = ('provider', 'status', 'created_at')
    search_fields = ('provider_payment_id', 'order__order_number', 'order__user__email', 'order__guest_email', 'order__user__username')
    readonly_fields = ('created_at', 'updated_at', 'completed_at')
