from rest_framework import serializers
from .models import Store
from accounts.models import User
from payments.models import CommissionSettings
from orders.models import OrderItem
from catalog.models import Product


class StorePublicSerializer(serializers.ModelSerializer):
    """Serializer for public store profile (approved stores only)"""
    
    class Meta:
        model = Store
        fields = [
            'id',
            'name',
            'slug',
            'logo',
            'banner_image',
            'description',
            'store_type',
            'status',
            'commission_rate',
            'contact_email',
            'contact_phone',
            'created_at',
        ]
        read_only_fields = fields


class StoreApplicationSerializer(serializers.ModelSerializer):
    """Serializer for store application (create new store)"""
    
    class Meta:
        model = Store
        fields = [
            'name',
            'description',
            'contact_email',
            'contact_phone',
        ]
        extra_kwargs = {
            'name': {'required': True},
            'description': {'required': True},
            'contact_email': {'required': True},
        }

    def create(self, validated_data):
        # Set the owner to the current user
        user = self.context['request'].user
        
        # Create store with pending status
        store = Store.objects.create(
            owner=user,
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.PENDING,
            commission_rate=0,  # Default, can be set by admin later
            **validated_data
        )
        
        return store


class StoreAdminSerializer(serializers.ModelSerializer):
    """Serializer for admin operations on stores"""
    owner_email = serializers.EmailField(source='owner.email', read_only=True)
    owner_username = serializers.CharField(source='owner.username', read_only=True)
    
    class Meta:
        model = Store
        fields = [
            'id',
            'name',
            'slug',
            'logo',
            'banner_image',
            'description',
            'store_type',
            'status',
            'commission_rate',
            'contact_email',
            'contact_phone',
            'owner',
            'owner_email',
            'owner_username',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['slug', 'created_at', 'updated_at', 'owner', 'owner_email', 'owner_username']

    def update(self, instance, validated_data):
        # Handle status changes
        new_status = validated_data.get('status')
        old_status = instance.status
        
        # If status is changing to approved, add store_owner role to user
        if new_status == Store.Status.APPROVED and old_status != Store.Status.APPROVED:
            instance.owner.add_role(User.Role.STORE_OWNER)
        
        # If status is changing from approved, remove store_owner role
        if old_status == Store.Status.APPROVED and new_status != Store.Status.APPROVED:
            instance.owner.remove_role(User.Role.STORE_OWNER)
        
        return super().update(instance, validated_data)


class StoreListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for listing stores"""
    owner_email = serializers.EmailField(source='owner.email')
    
    class Meta:
        model = Store
        fields = [
            'id',
            'name',
            'slug',
            'store_type',
            'status',
            'commission_rate',
            'owner_email',
            'created_at',
        ]
        read_only_fields = fields


class PendingStoreApplicationSerializer(serializers.ModelSerializer):
    """Serializer for pending store applications (admin view)"""
    owner_email = serializers.EmailField(source='owner.email')
    owner_username = serializers.CharField(source='owner.username')
    
    class Meta:
        model = Store
        fields = [
            'id',
            'name',
            'slug',
            'description',
            'contact_email',
            'contact_phone',
            'store_type',
            'status',
            'commission_rate',
            'owner_email',
            'owner_username',
            'created_at',
        ]
        read_only_fields = fields


class StoreProfileUpdateSerializer(serializers.ModelSerializer):
    """Serializer for store owners to update their store profile"""
    name_changed = serializers.BooleanField(write_only=True, required=False, default=False)
    
    class Meta:
        model = Store
        fields = [
            'name',
            'slug',
            'logo',
            'banner_image',
            'description',
            'contact_email',
            'contact_phone',
            'name_changed',
        ]
        read_only_fields = ['slug']
    
    def validate(self, data):
        """Check if name change requires re-approval"""
        validated_data = super().validate(data)
        
        # Check if name is being changed
        if self.instance and 'name' in data and data['name'] != self.instance.name:
            validated_data['name_changed'] = True
        else:
            validated_data['name_changed'] = False
        
        return validated_data
    
    def update(self, instance, validated_data):
        """Update store profile, handle name change requiring re-approval"""
        name_changed = validated_data.pop('name_changed', False)
        
        # Update the store
        store = super().update(instance, validated_data)
        
        # If name changed significantly, set status back to pending for re-approval
        # This is a business rule: significant name changes require admin re-approval
        if name_changed:
            # Only set to pending if it was approved (don't change if already pending/rejected/suspended)
            if store.status == Store.Status.APPROVED:
                store.status = Store.Status.PENDING
                store.save()
        
        return store


# Analytics Serializers
class RevenueAnalyticsSerializer(serializers.Serializer):
    """Serializer for revenue analytics data"""
    period = serializers.CharField()
    total_revenue = serializers.DecimalField(max_digits=10, decimal_places=2)
    order_count = serializers.IntegerField()
    average_order_value = serializers.DecimalField(max_digits=10, decimal_places=2)


class TopProductSerializer(serializers.Serializer):
    """Serializer for top-selling products"""
    product_id = serializers.IntegerField()
    product_name = serializers.CharField()
    quantity_sold = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=10, decimal_places=2)


class SalesAnalyticsSerializer(serializers.Serializer):
    """Serializer for overall sales analytics"""
    total_revenue = serializers.DecimalField(max_digits=10, decimal_places=2)
    total_orders = serializers.IntegerField()
    total_items_sold = serializers.IntegerField()
    average_order_value = serializers.DecimalField(max_digits=10, decimal_places=2)
    top_products = TopProductSerializer(many=True)
    daily_revenue = RevenueAnalyticsSerializer(many=True)
    weekly_revenue = RevenueAnalyticsSerializer(many=True)
    monthly_revenue = RevenueAnalyticsSerializer(many=True)


class PayoutSummarySerializer(serializers.Serializer):
    """Serializer for payout summary (stubbed for now)"""
    pending_balance = serializers.DecimalField(max_digits=10, decimal_places=2)
    paid_out_total = serializers.DecimalField(max_digits=10, decimal_places=2)
    commission_deducted = serializers.DecimalField(max_digits=10, decimal_places=2)
    total_gross = serializers.DecimalField(max_digits=10, decimal_places=2)
    net_balance = serializers.DecimalField(max_digits=10, decimal_places=2)


class OrderItemStatusUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating order item status with tracking info"""
    tracking_number = serializers.CharField(required=False, allow_blank=True)
    carrier = serializers.CharField(required=False, allow_blank=True)
    estimated_delivery = serializers.DateField(required=False, allow_null=True)
    store_notes = serializers.CharField(required=False, allow_blank=True)
    
    class Meta:
        model = OrderItem
        fields = [
            'status',
            'tracking_number',
            'carrier',
            'estimated_delivery',
            'store_notes',
        ]


# ============================================================================
# Platform Admin Dashboard Serializers
# ============================================================================

class CommissionSettingsSerializer(serializers.ModelSerializer):
    """Serializer for global commission settings"""
    
    class Meta:
        model = CommissionSettings
        fields = [
            'id',
            'global_default_rate',
            'platform_store_rate',
            'last_updated',
        ]
        read_only_fields = ['id', 'last_updated']


class PlatformAnalyticsSerializer(serializers.Serializer):
    """Serializer for platform-wide analytics"""
    total_sales = serializers.DecimalField(max_digits=10, decimal_places=2)
    total_orders = serializers.IntegerField()
    active_stores = serializers.IntegerField()
    active_buyers = serializers.IntegerField()


class StoreModerationSerializer(serializers.ModelSerializer):
    """Serializer for store moderation (deactivate/reactivate)"""
    
    class Meta:
        model = Store
        fields = ['id', 'name', 'status', 'is_platform_store']
        read_only_fields = ['id', 'name', 'is_platform_store']


class ProductModerationSerializer(serializers.ModelSerializer):
    """Serializer for product moderation"""
    store_name = serializers.CharField(source='store.name', read_only=True)
    
    class Meta:
        model = Product
        fields = ['id', 'name', 'is_active', 'store', 'store_name']
        read_only_fields = ['id', 'name', 'store', 'store_name']
