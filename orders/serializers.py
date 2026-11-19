from rest_framework import serializers
from .models import (
    Address, Cart, CartItem, Order, OrderItem, 
    OrderStatusHistory, Payment
)
from catalog.models import Product, ProductVariant
from stores.models import Store
from accounts.models import User


class AddressSerializer(serializers.ModelSerializer):
    """Serializer for Address model"""
    
    class Meta:
        model = Address
        fields = [
            'id',
            'first_name',
            'last_name',
            'email',
            'phone',
            'address_line_1',
            'address_line_2',
            'city',
            'state_province',
            'postal_code',
            'country',
            'address_type',
            'is_default',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'user']


class AddressCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating addresses"""
    
    class Meta:
        model = Address
        fields = [
            'id',
            'first_name',
            'last_name',
            'email',
            'phone',
            'address_line_1',
            'address_line_2',
            'city',
            'state_province',
            'postal_code',
            'country',
            'address_type',
            'is_default',
        ]


class SimpleProductSerializer(serializers.ModelSerializer):
    """Simplified product serializer for cart/order items"""
    
    class Meta:
        model = Product
        fields = ['id', 'name', 'slug', 'base_price', 'retail_price', 'wholesale_price', 'wholesale_minimum_quantity']


class SimpleVariantSerializer(serializers.ModelSerializer):
    """Simplified variant serializer"""
    
    class Meta:
        model = ProductVariant
        fields = ['id', 'name', 'sku', 'price_override']


class SimpleStoreSerializer(serializers.ModelSerializer):
    """Simplified store serializer"""
    
    class Meta:
        model = Store
        fields = ['id', 'name', 'slug']


# ============================================================================
# Cart Serializers
# ============================================================================

class CartItemSerializer(serializers.ModelSerializer):
    """Serializer for CartItem"""
    product = SimpleProductSerializer(read_only=True)
    variant = SimpleVariantSerializer(read_only=True, allow_null=True)
    store = SimpleStoreSerializer(read_only=True)
    product_name = serializers.CharField(source='get_product_name', read_only=True)
    image = serializers.SerializerMethodField(read_only=True)
    total_price = serializers.SerializerMethodField(read_only=True)
    
    class Meta:
        model = CartItem
        fields = [
            'id',
            'cart',
            'product',
            'variant',
            'store',
            'quantity',
            'price',
            'purchase_type',
            'selected_for_checkout',
            'product_name',
            'image',
            'total_price',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'product', 'variant', 'store', 'product_name', 'image', 'total_price', 'created_at', 'updated_at']
    
    def get_image(self, obj):
        return obj.get_image()
    
    def get_total_price(self, obj):
        return obj.get_total_price()


class CartItemCreateUpdateSerializer(serializers.ModelSerializer):
    """Serializer for creating/updating cart items"""
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    variant = serializers.PrimaryKeyRelatedField(
        queryset=ProductVariant.objects.all(),
        required=False,
        allow_null=True
    )
    store = serializers.PrimaryKeyRelatedField(queryset=Store.objects.all())
    purchase_type = serializers.ChoiceField(
        choices=[('retail', 'Retail'), ('wholesale', 'Wholesale')],
        default='retail'
    )
    
    class Meta:
        model = CartItem
        fields = [
            'id',
            'cart',
            'product',
            'variant',
            'store',
            'quantity',
            'price',
            'purchase_type',
            'selected_for_checkout',
        ]
    
    def validate(self, data):
        """Validate that product belongs to the specified store"""
        product = data.get('product')
        store = data.get('store')
        purchase_type = data.get('purchase_type', 'retail')
        
        if product and store and product.store != store:
            raise serializers.ValidationError(
                "Product does not belong to the specified store"
            )
        
        # If variant is provided, ensure it belongs to the product
        variant = data.get('variant')
        if variant and product and variant.product != product:
            raise serializers.ValidationError(
                "Variant does not belong to the specified product"
            )
        
        # Set price based on product or variant and the selected purchase type
        if not data.get('price'):
            if variant:
                data['price'] = variant.get_price(purchase_type)
            elif product:
                data['price'] = product.get_price(purchase_type)
        
        return data


class CartSerializer(serializers.ModelSerializer):
    """Serializer for Cart"""
    items = CartItemSerializer(many=True, read_only=True)
    cart_count = serializers.SerializerMethodField(read_only=True)
    total_items = serializers.SerializerMethodField(read_only=True)
    subtotal = serializers.SerializerMethodField(read_only=True)
    total_by_store = serializers.SerializerMethodField(read_only=True)
    stores = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Cart
        fields = [
            'id',
            'user',
            'session_key',
            'items',
            'cart_count',
            'total_items',
            'subtotal',
            'total_by_store',
            'stores',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'cart_count', 'total_items', 'subtotal', 'total_by_store', 'stores', 'created_at', 'updated_at']

    def get_cart_count(self, obj):
        return obj.items.count()

    def get_total_items(self, obj):
        return obj.get_total_items()

    def get_subtotal(self, obj):
        return obj.get_subtotal()

    def get_total_by_store(self, obj):
        totals = obj.get_total_by_store()
        return [{'store': t['store'], 'total': t['total']} for t in totals]
    
    def get_stores(self, obj):
        return list(obj.get_stores())


# ============================================================================
# Order Serializers
# ============================================================================

class OrderItemSerializer(serializers.ModelSerializer):
    """Serializer for OrderItem"""
    product_name = serializers.CharField(source='get_full_product_name', read_only=True)
    store = SimpleStoreSerializer(read_only=True)
    
    class Meta:
        model = OrderItem
        fields = [
            'id',
            'order',
            'store',
            'product',
            'variant',
            'product_name',
            'product_slug',
            'unit_price',
            'quantity',
            'total_price',
            'status',
            'tracking_number',
            'carrier',
            'estimated_delivery',
            'store_notes',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'product_name', 'total_price', 'created_at', 'updated_at']


class OrderStatusHistorySerializer(serializers.ModelSerializer):
    """Serializer for OrderStatusHistory"""
    changed_by_email = serializers.EmailField(source='changed_by.email', read_only=True, allow_null=True)
    changed_by_name = serializers.SerializerMethodField(read_only=True)
    
    class Meta:
        model = OrderStatusHistory
        fields = [
            'id',
            'order_item',
            'old_status',
            'new_status',
            'changed_by',
            'changed_by_email',
            'changed_by_name',
            'by_system',
            'notes',
            'changed_at',
        ]
        read_only_fields = fields
    
    def get_changed_by_name(self, obj):
        if obj.by_system:
            return 'System'
        if obj.changed_by:
            return obj.changed_by.get_full_name() or obj.changed_by.email
        return 'Unknown'


class OrderDetailSerializer(serializers.ModelSerializer):
    """Detailed serializer for Order with nested items"""
    shipping_address = AddressSerializer(read_only=True)
    billing_address = AddressSerializer(read_only=True, allow_null=True)
    items = OrderItemSerializer(many=True, read_only=True)
    
    # Group items by store
    items_by_store = serializers.SerializerMethodField(read_only=True)
    
    class Meta:
        model = Order
        fields = [
            'id',
            'order_number',
            'user',
            'shipping_address',
            'billing_address',
            'payment_method',
            'payment_status',
            'purchase_type',
            'payment_reference',
            'payment_amount',
            'overall_status',
            'subtotal',
            'shipping_total',
            'tax_total',
            'discount_total',
            'total',
            'guest_email',
            'guest_phone',
            'customer_notes',
            'admin_notes',
            'items',
            'items_by_store',
            'created_at',
            'updated_at',
            'paid_at',
        ]
        read_only_fields = [
            'id', 'order_number', 'items', 'items_by_store',
            'created_at', 'updated_at', 'paid_at'
        ]
    
    def get_items_by_store(self, obj):
        """Group items by store for display"""
        stores = obj.get_stores()
        result = []
        for store_id in stores:
            store_items = obj.items.filter(store_id=store_id)
            store_data = {
                'store_id': store_id,
                'items': OrderItemSerializer(store_items, many=True).data
            }
            result.append(store_data)
        return result


class OrderListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for order listings"""
    shipping_address_summary = serializers.SerializerMethodField(read_only=True)
    item_count = serializers.SerializerMethodField(read_only=True)
    store_count = serializers.SerializerMethodField(read_only=True)
    
    class Meta:
        model = Order
        fields = [
            'id',
            'order_number',
            'payment_method',
            'payment_status',
            'purchase_type',
            'overall_status',
            'total',
            'shipping_address_summary',
            'item_count',
            'store_count',
            'created_at',
            'updated_at',
            'paid_at',
        ]
        read_only_fields = fields
    
    def get_shipping_address_summary(self, obj):
        addr = obj.shipping_address
        if addr:
            return f"{addr.city}, {addr.country}"
        return "N/A"
    
    def get_item_count(self, obj):
        return obj.items.count()
    
    def get_store_count(self, obj):
        return len(obj.get_stores())


class OrderCheckoutSerializer(serializers.ModelSerializer):
    """Serializer for checkout (creating orders)"""
    shipping_address = AddressCreateSerializer()
    billing_address = AddressCreateSerializer(required=False, allow_null=True)
    payment_method = serializers.ChoiceField(choices=Order.PaymentMethod.choices)
    purchase_type = serializers.ChoiceField(
        choices=Order.PurchaseType.choices,
        default=Order.PurchaseType.WHOLESALE
    )
    customer_notes = serializers.CharField(required=False, allow_blank=True)
    
    class Meta:
        model = Order
        fields = [
            'shipping_address',
            'billing_address',
            'payment_method',
            'purchase_type',
            'customer_notes',
        ]


# ============================================================================
# Payment Serializers
# ============================================================================

class PaymentSerializer(serializers.ModelSerializer):
    """Serializer for Payment model"""
    order = OrderListSerializer(read_only=True)
    
    class Meta:
        model = Payment
        fields = [
            'id',
            'provider',
            'provider_payment_id',
            'order',
            'amount',
            'currency',
            'status',
            'provider_response',
            'created_at',
            'updated_at',
            'completed_at',
        ]
        read_only_fields = ['id', 'order', 'created_at', 'updated_at', 'completed_at']


class PaymentCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating payments"""
    order_id = serializers.IntegerField(source='order.id')
    
    class Meta:
        model = Payment
        fields = [
            'order_id',
            'provider',
            'amount',
            'currency',
        ]


# ============================================================================
# Order Item Update Serializers (for store owners)
# ============================================================================

class OrderItemUpdateSerializer(serializers.ModelSerializer):
    """Serializer for store owners to update their order items"""
    
    class Meta:
        model = OrderItem
        fields = [
            'id',
            'status',
            'tracking_number',
            'carrier',
            'estimated_delivery',
            'store_notes',
        ]
    
    def validate_status(self, value):
        """Validate that status transitions are allowed"""
        instance = self.instance
        if instance:
            current_status = instance.status
            # Define allowed transitions
            allowed_transitions = {
                'pending': ['confirmed', 'cancelled'],
                'confirmed': ['processing', 'cancelled'],
                'processing': ['shipped', 'cancelled'],
                'shipped': ['delivered', 'cancelled'],
                'delivered': ['refunded'],
                'cancelled': [],
                'refunded': [],
            }
            allowed = allowed_transitions.get(current_status, [])
            if value not in allowed:
                raise serializers.ValidationError(
                    f"Cannot transition from {current_status} to {value}"
                )
        return value


class OrderItemStatusUpdateSerializer(serializers.Serializer):
    """Lightweight serializer for status updates only"""
    status = serializers.ChoiceField(choices=OrderItem.Status.choices)
    tracking_number = serializers.CharField(required=False, allow_blank=True)
    carrier = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
