"""
Pytest tests for Platform Admin Dashboard (Stage 6)

Tests cover:
- Permission boundaries (only platform_admin role can access admin endpoints)
- Commission override logic (store-specific rate takes precedence over global default)
- Store approval/suspension workflows
- Dispute/flag system
- Content moderation
- Platform-wide analytics
"""
import pytest
from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status

from stores.models import Store
from orders.models import Order, OrderItem, OrderFlag, Address, Payment
from catalog.models import Product, Category
from payments.models import CommissionSettings
from django.contrib.auth import get_user_model

User = get_user_model()


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def platform_admin():
    """Create a platform admin user"""
    user = User.objects.create_user(
        email='admin@goodprice.com',
        username='platform_admin',
        password='adminpass123',
        roles=[User.Role.PLATFORM_ADMIN],
        is_staff=True,
        is_superuser=True
    )
    return user


@pytest.fixture
def store_owner_user():
    """Create a store owner user"""
    user = User.objects.create_user(
        email='storeowner@vendor.com',
        username='store_owner',
        password='storepass123',
        roles=[User.Role.STORE_OWNER]
    )
    return user


@pytest.fixture
def regular_user():
    """Create a regular user without admin privileges"""
    user = User.objects.create_user(
        email='regular@user.com',
        username='regular_user',
        password='userpass123',
        roles=[User.Role.BUYER]
    )
    return user


@pytest.fixture
def platform_store(platform_admin):
    """Create the platform store with 0% commission"""
    store = Store.objects.create(
        owner=platform_admin,
        name='Good Price Platform',
        slug='good-price-platform',
        description='Official platform store',
        store_type=Store.StoreType.PLATFORM,
        status=Store.Status.APPROVED,
        commission_rate=0,
        contact_email='platform@goodprice.com',
        contact_phone='+1-555-PLATFORM'
    )
    return store


@pytest.fixture
def approved_vendor_store(store_owner_user):
    """Create an approved vendor store"""
    store = Store.objects.create(
        owner=store_owner_user,
        name='Vendor Store',
        slug='vendor-store',
        description='A regular vendor store',
        store_type=Store.StoreType.VENDOR,
        status=Store.Status.APPROVED,
        commission_rate=None,  # Will use global default
        contact_email='vendor@store.com',
        contact_phone='+1-555-VENDOR'
    )
    return store


@pytest.fixture
def pending_vendor_store():
    """Create a pending vendor store application"""
    user = User.objects.create_user(
        email='pending@vendor.com',
        username='pending_vendor',
        password='pendingpass123',
        roles=[]
    )
    store = Store.objects.create(
        owner=user,
        name='Pending Store',
        slug='pending-store',
        description='Waiting for approval',
        store_type=Store.StoreType.VENDOR,
        status=Store.Status.PENDING,
        commission_rate=10,
        contact_email='pending@vendor.com',
        contact_phone='+1-555-PENDING'
    )
    return store


@pytest.fixture
def global_commission_settings():
    """Create global commission settings"""
    settings = CommissionSettings.objects.create(
        global_default_rate=10,
        platform_store_rate=0,
        updated_by=None
    )
    return settings


@pytest.fixture
def category():
    """Create a test category"""
    return Category.objects.create(
        name='Electronics',
        slug='electronics',
        description='Electronic products'
    )


@pytest.fixture
def product(approved_vendor_store, category):
    """Create a test product"""
    return Product.objects.create(
        store=approved_vendor_store,
        category=category,
        name='Test Product',
        slug='test-product',
        description='A test product',
        base_price=Decimal('100.00'),
        stock_quantity=10,
        is_active=True
    )


@pytest.fixture
def shipping_address():
    """Create a shipping address"""
    return Address.objects.create(
        first_name='John',
        last_name='Doe',
        email='john@example.com',
        phone='+1-555-0123',
        address_line_1='123 Main St',
        city='Nairobi',
        country='Kenya',
        postal_code='00100'
    )


@pytest.fixture
def order(approved_vendor_store, product, shipping_address, regular_user):
    """Create a test order with paid status"""
    order = Order.objects.create(
        user=regular_user,
        shipping_address=shipping_address,
        payment_method=Order.PaymentMethod.MOCK,
        payment_status=Order.PaymentStatus.PAID,
        subtotal=Decimal('100.00'),
        shipping_total=Decimal('0.00'),
        tax_total=Decimal('0.00'),
        discount_total=Decimal('0.00'),
        total=Decimal('100.00'),
        overall_status='confirmed'
    )
    
    OrderItem.objects.create(
        order=order,
        store=approved_vendor_store,
        product=product,
        product_name='Test Product',
        product_slug='test-product',
        unit_price=Decimal('100.00'),
        quantity=1,
        total_price=Decimal('100.00'),
        status=OrderItem.Status.CONFIRMED
    )
    
    return order


# ============================================================================
# Permission Tests
# ============================================================================

class TestAdminDashboardPermissionBoundaries:
    """Test that only platform_admin role can access admin dashboard endpoints"""
    
    @pytest.mark.django_db
    def test_platform_admin_can_access_store_list(self, api_client, platform_admin, platform_store):
        """Platform admin should be able to access the store list endpoint"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-stores')
        response = api_client.get(url)
        assert response.status_code == status.HTTP_200_OK
    
    @pytest.mark.django_db
    def test_store_owner_cannot_access_admin_store_list(self, api_client, store_owner_user):
        """Store owner should NOT be able to access admin store list"""
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('stores:admin-dashboard-stores')
        response = api_client.get(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    @pytest.mark.django_db
    def test_regular_user_cannot_access_admin_store_list(self, api_client, regular_user):
        """Regular user should NOT be able to access admin store list"""
        api_client.force_authenticate(user=regular_user)
        url = reverse('stores:admin-dashboard-stores')
        response = api_client.get(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    @pytest.mark.django_db
    def test_platform_admin_can_access_commission_settings(self, api_client, platform_admin, global_commission_settings):
        """Platform admin should be able to access commission settings"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-commission-settings')
        response = api_client.get(url)
        assert response.status_code == status.HTTP_200_OK
        assert 'global_default_rate' in response.data
    
    @pytest.mark.django_db
    def test_store_owner_cannot_access_commission_settings(self, api_client, store_owner_user):
        """Store owner should NOT be able to access commission settings"""
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('stores:admin-dashboard-commission-settings')
        response = api_client.get(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    @pytest.mark.django_db
    def test_platform_admin_can_access_analytics(self, api_client, platform_admin):
        """Platform admin should be able to access analytics"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-analytics')
        response = api_client.get(url)
        assert response.status_code == status.HTTP_200_OK
        assert 'total_sales' in response.data
    
    @pytest.mark.django_db
    def test_store_owner_cannot_access_analytics(self, api_client, store_owner_user):
        """Store owner should NOT be able to access platform analytics"""
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('stores:admin-dashboard-analytics')
        response = api_client.get(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    @pytest.mark.django_db
    def test_platform_admin_can_access_flags(self, api_client, platform_admin):
        """Platform admin should be able to access flagged orders"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-flags')
        response = api_client.get(url)
        assert response.status_code == status.HTTP_200_OK
    
    @pytest.mark.django_db
    def test_store_owner_cannot_access_flags(self, api_client, store_owner_user):
        """Store owner should NOT be able to access flagged orders list"""
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('stores:admin-dashboard-flags')
        response = api_client.get(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    @pytest.mark.django_db
    def test_platform_admin_can_moderate_store(self, api_client, platform_admin, approved_vendor_store):
        """Platform admin should be able to moderate stores"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-moderate-store', kwargs={'store_id': approved_vendor_store.id})
        response = api_client.post(url)
        assert response.status_code == status.HTTP_200_OK
    
    @pytest.mark.django_db
    def test_store_owner_cannot_moderate_stores(self, api_client, store_owner_user, approved_vendor_store):
        """Store owner should NOT be able to moderate stores"""
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('stores:admin-dashboard-moderate-store', kwargs={'store_id': approved_vendor_store.id})
        response = api_client.post(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    @pytest.mark.django_db
    def test_platform_admin_can_moderate_product(self, api_client, platform_admin, product):
        """Platform admin should be able to moderate products"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-moderate-product', kwargs={'product_id': product.id})
        response = api_client.post(url)
        assert response.status_code == status.HTTP_200_OK
    
    @pytest.mark.django_db
    def test_store_owner_cannot_moderate_products(self, api_client, store_owner_user, product):
        """Store owner should NOT be able to moderate products (unless they own it, but that's different endpoint)"""
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('stores:admin-dashboard-moderate-product', kwargs={'product_id': product.id})
        response = api_client.post(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN


# ============================================================================
# Commission Override Logic Tests
# ============================================================================

class TestCommissionOverrideLogic:
    """Test commission rate override logic - store-specific rate takes precedence over global default"""
    
    @pytest.mark.django_db
    def test_store_specific_rate_overrides_global(self, platform_admin, approved_vendor_store, global_commission_settings):
        """Store-specific commission rate should override global default"""
        # Set a store-specific rate
        approved_vendor_store.commission_rate = Decimal('15.00')
        approved_vendor_store.save()
        
        # Global default is 10%
        assert global_commission_settings.global_default_rate == Decimal('10.00')
        
        # Effective rate should be store-specific rate
        effective_rate = CommissionSettings.get_store_commission(approved_vendor_store)
        assert effective_rate == Decimal('15.00')
    
    @pytest.mark.django_db
    def test_null_store_rate_uses_global_default(self, platform_admin, approved_vendor_store, global_commission_settings):
        """When store commission_rate is None, should use global default"""
        # Ensure store rate is None
        approved_vendor_store.commission_rate = None
        approved_vendor_store.save()
        
        # Global default is 10%
        assert global_commission_settings.global_default_rate == Decimal('10.00')
        
        # Effective rate should be global default
        effective_rate = CommissionSettings.get_store_commission(approved_vendor_store)
        assert effective_rate == Decimal('10.00')
    
    @pytest.mark.django_db
    def test_platform_store_always_zero_commission(self, platform_admin, platform_store):
        """Platform store should always have 0% commission regardless of global default"""
        # Platform store has commission_rate = 0
        assert platform_store.commission_rate == 0
        assert platform_store.store_type == Store.StoreType.PLATFORM
        
        # Effective rate should be 0
        effective_rate = CommissionSettings.get_store_commission(platform_store)
        assert effective_rate == 0
    
    @pytest.mark.django_db
    def test_platform_store_override_endpoint_forces_zero(self, api_client, platform_admin, platform_store):
        """When setting commission for platform store via API, it should force to 0"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-store-commission', kwargs={'store_id': platform_store.id})
        
        # Try to set commission to 10%
        response = api_client.post(url, {'commission_rate': '10'}, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        # Should have forced to 0 because it's a platform store
        assert response.data['commission_rate'] == '0'
        
        # Verify in DB
        platform_store.refresh_from_db()
        assert platform_store.commission_rate == 0
    
    @pytest.mark.django_db
    def test_store_commission_override_endpoint(self, api_client, platform_admin, approved_vendor_store):
        """Test setting commission rate for a specific store"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-store-commission', kwargs={'store_id': approved_vendor_store.id})
        
        response = api_client.post(url, {'commission_rate': '20'}, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['commission_rate'] == '20'
        
        # Verify effective rate
        assert response.data['effective_rate'] == '20'
        
        # Verify in DB
        approved_vendor_store.refresh_from_db()
        assert approved_vendor_store.commission_rate == Decimal('20')
    
    @pytest.mark.django_db
    def test_effective_commission_endpoint(self, api_client, platform_admin, approved_vendor_store, global_commission_settings):
        """Test getting effective commission rate for a store"""
        api_client.force_authenticate(user=platform_admin)
        
        # Store has no override, should use global default
        approved_vendor_store.commission_rate = None
        approved_vendor_store.save()
        
        url = reverse('stores:admin-dashboard-effective-commission', kwargs={'store_id': approved_vendor_store.id})
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['store_commission_rate'] is None or response.data['store_commission_rate'] == 'None'
        # Check that effective rate matches global default
        assert Decimal(response.data['effective_rate']) == global_commission_settings.global_default_rate
        assert response.data['uses_store_override'] is False
        
        # Now set a store-specific rate
        approved_vendor_store.commission_rate = Decimal('25')
        approved_vendor_store.save()
        
        response = api_client.get(url)
        assert Decimal(response.data['store_commission_rate']) == Decimal('25')
        assert Decimal(response.data['effective_rate']) == Decimal('25')
        assert response.data['uses_store_override'] is True
    
    @pytest.mark.django_db
    def test_invalid_commission_rate_range(self, api_client, platform_admin, approved_vendor_store):
        """Test that commission rate must be between 0 and 100"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-store-commission', kwargs={'store_id': approved_vendor_store.id})
        
        # Test negative rate
        response = api_client.post(url, {'commission_rate': '-5'}, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        
        # Test rate > 100
        response = api_client.post(url, {'commission_rate': '105'}, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        
        # Test valid rate
        response = api_client.post(url, {'commission_rate': '50'}, format='json')
        assert response.status_code == status.HTTP_200_OK


# ============================================================================
# Store Approval/Suspension Tests
# ============================================================================

class TestStoreApprovalSuspension:
    """Test store approval and suspension workflows"""
    
    @pytest.mark.django_db
    def test_bulk_approve_pending_stores(self, api_client, platform_admin, pending_vendor_store):
        """Test bulk approval of pending stores"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-bulk-store-update')
        
        response = api_client.post(url, {
            'store_ids': [pending_vendor_store.id],
            'action': 'approve'
        }, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['updated'] == 1
        
        # Verify store was approved
        pending_vendor_store.refresh_from_db()
        assert pending_vendor_store.status == Store.Status.APPROVED
        assert pending_vendor_store.owner.has_role(User.Role.STORE_OWNER)
    
    @pytest.mark.django_db
    def test_bulk_reject_pending_stores(self, api_client, platform_admin, pending_vendor_store):
        """Test bulk rejection of pending stores"""
        # First approve it, then reject
        pending_vendor_store.status = Store.Status.PENDING
        pending_vendor_store.save()
        
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-bulk-store-update')
        
        response = api_client.post(url, {
            'store_ids': [pending_vendor_store.id],
            'action': 'reject'
        }, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        
        # Verify store was rejected
        pending_vendor_store.refresh_from_db()
        assert pending_vendor_store.status == Store.Status.REJECTED
    
    @pytest.mark.django_db
    def test_bulk_suspend_approved_stores(self, api_client, platform_admin, approved_vendor_store):
        """Test bulk suspension of approved stores"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-bulk-store-update')
        
        response = api_client.post(url, {
            'store_ids': [approved_vendor_store.id],
            'action': 'suspend'
        }, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        
        # Verify store was suspended
        approved_vendor_store.refresh_from_db()
        assert approved_vendor_store.status == Store.Status.SUSPENDED
        # Owner should lose store_owner role
        assert not approved_vendor_store.owner.has_role(User.Role.STORE_OWNER)
    
    @pytest.mark.django_db
    def test_bulk_unsuspend_suspended_stores(self, api_client, platform_admin, approved_vendor_store):
        """Test bulk unsuspension of suspended stores"""
        # First suspend it
        approved_vendor_store.status = Store.Status.SUSPENDED
        approved_vendor_store.owner.remove_role(User.Role.STORE_OWNER)
        approved_vendor_store.save()
        
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-bulk-store-update')
        
        response = api_client.post(url, {
            'store_ids': [approved_vendor_store.id],
            'action': 'unsuspend'
        }, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        
        # Verify store was unsuspended
        approved_vendor_store.refresh_from_db()
        assert approved_vendor_store.status == Store.Status.APPROVED
        assert approved_vendor_store.owner.has_role(User.Role.STORE_OWNER)
    
    @pytest.mark.django_db
    def test_cannot_approve_non_pending_store(self, api_client, platform_admin, approved_vendor_store):
        """Test that only pending stores can be approved"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-bulk-store-update')
        
        response = api_client.post(url, {
            'store_ids': [approved_vendor_store.id],
            'action': 'approve'
        }, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        # Should have an error in the response
        assert len(response.data['errors']) > 0
        assert 'not pending' in response.data['errors'][0]
    
    @pytest.mark.django_db
    def test_store_owner_cannot_bulk_update(self, api_client, store_owner_user, pending_vendor_store):
        """Test that store owners cannot perform bulk updates"""
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('stores:admin-dashboard-bulk-store-update')
        
        response = api_client.post(url, {
            'store_ids': [pending_vendor_store.id],
            'action': 'approve'
        }, format='json')
        
        assert response.status_code == status.HTTP_403_FORBIDDEN


# ============================================================================
# Dispute/Flag System Tests
# ============================================================================

class TestDisputeFlagSystem:
    """Test the dispute/flag system for admin dashboard"""
    
    @pytest.mark.django_db
    def test_create_order_flag(self, order, regular_user):
        """Test creating an order flag"""
        flag = OrderFlag.objects.create(
            order=order,
            flagged_by=regular_user,
            reason=OrderFlag.FlagReason.NOT_DELIVERED,
            description='Item was not delivered on time'
        )
        
        assert flag.id is not None
        assert flag.status == OrderFlag.Status.OPEN
        assert flag.reason == OrderFlag.FlagReason.NOT_DELIVERED
    
    @pytest.mark.django_db
    def test_admin_view_flags(self, api_client, platform_admin, order, regular_user):
        """Test admin can view flagged orders"""
        # Create a flag
        flag = OrderFlag.objects.create(
            order=order,
            flagged_by=regular_user,
            reason=OrderFlag.FlagReason.WRONG_ITEM,
            description='Received wrong item'
        )
        
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-flags')
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['total'] >= 1
        assert any(f['id'] == flag.id for f in response.data['results'])
    
    @pytest.mark.django_db
    def test_admin_resolve_flag(self, api_client, platform_admin, order, regular_user):
        """Test admin can resolve a flag"""
        flag = OrderFlag.objects.create(
            order=order,
            flagged_by=regular_user,
            reason=OrderFlag.FlagReason.DAMAGED,
            description='Item arrived damaged'
        )
        
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-flag-action', kwargs={'flag_id': flag.id, 'action': 'resolve'})
        response = api_client.post(url, {'notes': 'Refund issued'}, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['status'] == OrderFlag.Status.RESOLVED
        
        # Verify in DB
        flag.refresh_from_db()
        assert flag.status == OrderFlag.Status.RESOLVED
        assert flag.resolved_by == platform_admin
        assert flag.admin_notes == 'Refund issued'
    
    @pytest.mark.django_db
    def test_admin_mark_flag_in_review(self, api_client, platform_admin, order, regular_user):
        """Test admin can mark flag as in review"""
        flag = OrderFlag.objects.create(
            order=order,
            flagged_by=regular_user,
            reason=OrderFlag.FlagReason.REFUND_REQUEST,
            description='Requesting refund'
        )
        
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-flag-action', kwargs={'flag_id': flag.id, 'action': 'review'})
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['status'] == OrderFlag.Status.IN_REVIEW
    
    @pytest.mark.django_db
    def test_admin_dismiss_flag(self, api_client, platform_admin, order, regular_user):
        """Test admin can dismiss a flag"""
        flag = OrderFlag.objects.create(
            order=order,
            flagged_by=regular_user,
            reason=OrderFlag.FlagReason.FRAUD_SUSPECTED,
            description='Suspected fraud'
        )
        
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-flag-action', kwargs={'flag_id': flag.id, 'action': 'dismiss'})
        response = api_client.post(url, {'notes': 'False alarm'}, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['status'] == OrderFlag.Status.DISMISSED
        
        # Verify in DB
        flag.refresh_from_db()
        assert flag.status == OrderFlag.Status.DISMISSED
    
    @pytest.mark.django_db
    def test_store_owner_cannot_resolve_flags(self, api_client, store_owner_user, order, regular_user):
        """Test store owner cannot resolve flags"""
        flag = OrderFlag.objects.create(
            order=order,
            flagged_by=regular_user,
            reason=OrderFlag.FlagReason.WRONG_ITEM,
            description='Wrong item received'
        )
        
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('stores:admin-dashboard-flag-action', kwargs={'flag_id': flag.id, 'action': 'resolve'})
        response = api_client.post(url, {'notes': 'Resolved'}, format='json')
        
        assert response.status_code == status.HTTP_403_FORBIDDEN


# ============================================================================
# Content Moderation Tests
# ============================================================================

class TestContentModeration:
    """Test content moderation functionality"""
    
    @pytest.mark.django_db
    def test_admin_deactivate_store(self, api_client, platform_admin, approved_vendor_store):
        """Test admin can deactivate a store"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-moderate-store', kwargs={'store_id': approved_vendor_store.id})
        
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['new_status'] == Store.Status.SUSPENDED
        
        # Verify in DB
        approved_vendor_store.refresh_from_db()
        assert approved_vendor_store.status == Store.Status.SUSPENDED
    
    @pytest.mark.django_db
    def test_admin_reactivate_store(self, api_client, platform_admin, approved_vendor_store):
        """Test admin can reactivate a suspended store"""
        # First deactivate
        approved_vendor_store.status = Store.Status.SUSPENDED
        approved_vendor_store.save()
        
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-moderate-store', kwargs={'store_id': approved_vendor_store.id})
        
        response = api_client.delete(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['new_status'] == Store.Status.APPROVED
        
        # Verify in DB
        approved_vendor_store.refresh_from_db()
        assert approved_vendor_store.status == Store.Status.APPROVED
    
    @pytest.mark.django_db
    def test_admin_deactivate_product(self, api_client, platform_admin, product):
        """Test admin can deactivate a product"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-moderate-product', kwargs={'product_id': product.id})
        
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['new_active'] is False
        
        # Verify in DB
        product.refresh_from_db()
        assert product.is_active is False
    
    @pytest.mark.django_db
    def test_admin_reactivate_product(self, api_client, platform_admin, product):
        """Test admin can reactivate a deactivated product"""
        # First deactivate
        product.is_active = False
        product.save()
        
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-moderate-product', kwargs={'product_id': product.id})
        
        response = api_client.delete(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['new_active'] is True
        
        # Verify in DB
        product.refresh_from_db()
        assert product.is_active is True
    
    @pytest.mark.django_db
    def test_store_owner_cannot_moderate_other_stores(self, api_client, store_owner_user, approved_vendor_store):
        """Test that store owners cannot moderate other stores"""
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('stores:admin-dashboard-moderate-store', kwargs={'store_id': approved_vendor_store.id})
        
        response = api_client.post(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN


# ============================================================================
# Platform Analytics Tests
# ============================================================================

class TestPlatformAnalytics:
    """Test platform-wide analytics endpoints"""
    
    @pytest.mark.django_db
    def test_analytics_returns_correct_totals(self, api_client, platform_admin, order):
        """Test that analytics returns correct aggregate values"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-analytics')
        
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert 'total_sales' in response.data
        assert 'total_orders' in response.data
        assert 'active_stores' in response.data
        assert 'active_buyers' in response.data
        assert 'top_stores' in response.data
        assert 'top_products' in response.data
    
    @pytest.mark.django_db
    def test_analytics_with_no_data(self, api_client, platform_admin):
        """Test analytics endpoint with no orders"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-analytics')
        
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['total_sales'] == '0'
        assert response.data['total_orders'] == 0
    
    @pytest.mark.django_db
    def test_analytics_time_periods(self, api_client, platform_admin, order):
        """Test analytics with different time periods"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-analytics')
        
        # Test daily
        response = api_client.get(url, {'period': 'daily'})
        assert response.status_code == status.HTTP_200_OK
        assert 'daily_revenue' in response.data
        
        # Test weekly
        response = api_client.get(url, {'period': 'weekly'})
        assert response.status_code == status.HTTP_200_OK
        assert 'weekly_revenue' in response.data
        
        # Test monthly
        response = api_client.get(url, {'period': 'monthly'})
        assert response.status_code == status.HTTP_200_OK
        assert 'monthly_revenue' in response.data
        
        # Test all (default)
        response = api_client.get(url, {'period': 'all'})
        assert response.status_code == status.HTTP_200_OK
        assert 'daily_revenue' in response.data
        assert 'weekly_revenue' in response.data
        assert 'monthly_revenue' in response.data
    
    @pytest.mark.django_db
    def test_store_owner_cannot_access_platform_analytics(self, api_client, store_owner_user):
        """Store owners should not be able to access platform-wide analytics"""
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('stores:admin-dashboard-analytics')
        
        response = api_client.get(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN


# ============================================================================
# Global Commission Settings Tests
# ============================================================================

class TestGlobalCommissionSettings:
    """Test global commission settings management"""
    
    @pytest.mark.django_db
    def test_get_commission_settings(self, api_client, platform_admin, global_commission_settings):
        """Test getting global commission settings"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-commission-settings')
        
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert Decimal(response.data['global_default_rate']) == global_commission_settings.global_default_rate
        assert Decimal(response.data['platform_store_rate']) == global_commission_settings.platform_store_rate
    
    @pytest.mark.django_db
    def test_update_commission_settings_put(self, api_client, platform_admin, global_commission_settings):
        """Test updating commission settings with PUT"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-commission-settings')
        
        response = api_client.put(url, {
            'global_default_rate': '15.00',
            'platform_store_rate': '0.00'
        }, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['global_default_rate'] == '15.00'
        
        # Verify in DB
        global_commission_settings.refresh_from_db()
        assert global_commission_settings.global_default_rate == Decimal('15.00')
    
    @pytest.mark.django_db
    def test_update_commission_settings_patch(self, api_client, platform_admin, global_commission_settings):
        """Test updating commission settings with PATCH"""
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-commission-settings')
        
        response = api_client.patch(url, {
            'global_default_rate': '12.50'
        }, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['global_default_rate'] == '12.50'
        
        # Verify in DB
        global_commission_settings.refresh_from_db()
        assert global_commission_settings.global_default_rate == Decimal('12.50')
    
    @pytest.mark.django_db
    def test_store_owner_cannot_update_commission_settings(self, api_client, store_owner_user):
        """Test that store owners cannot update commission settings"""
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('stores:admin-dashboard-commission-settings')
        
        response = api_client.put(url, {
            'global_default_rate': '5.00'
        }, format='json')
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    @pytest.mark.django_db
    def test_create_default_settings_on_first_access(self, api_client, platform_admin):
        """Test that default settings are created on first access if they don't exist"""
        # Delete any existing settings
        CommissionSettings.objects.all().delete()
        
        api_client.force_authenticate(user=platform_admin)
        url = reverse('stores:admin-dashboard-commission-settings')
        
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['global_default_rate'] == '10.00'  # Default value
        assert response.data['platform_store_rate'] == '0.00'  # Default value
        
        # Verify settings were created
        assert CommissionSettings.objects.count() == 1
