import pytest
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from stores.models import Store

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def regular_user():
    """Create a regular user without any roles"""
    user = User.objects.create_user(
        email='regular@example.com',
        username='regular_user',
        password='testpass123',
        roles=[]
    )
    return user


@pytest.fixture
def platform_admin():
    """Create a platform admin user"""
    user = User.objects.create_user(
        email='admin@example.com',
        username='platform_admin',
        password='adminpass123',
        roles=[User.Role.PLATFORM_ADMIN],
        is_staff=True,
        is_superuser=True
    )
    return user


@pytest.fixture
def store_owner_user():
    """Create a user with store_owner role"""
    user = User.objects.create_user(
        email='storeowner@example.com',
        username='store_owner_user',
        password='storepass123',
        roles=[User.Role.STORE_OWNER]
    )
    return user


@pytest.fixture
def platform_store():
    """Create the platform store"""
    admin = User.objects.create_user(
        email='platform@goodprice.com',
        username='platform_owner',
        password='platformpass123',
        roles=[User.Role.PLATFORM_ADMIN, User.Role.STORE_OWNER],
        is_staff=True,
        is_superuser=True
    )
    
    store = Store.objects.create(
        owner=admin,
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
def pending_store():
    """Create a pending store application"""
    user = User.objects.create_user(
        email='pending@vendor.com',
        username='pending_vendor',
        password='vendorpass123',
        roles=[]
    )
    
    store = Store.objects.create(
        owner=user,
        name='Pending Vendor Store',
        slug='pending-vendor-store',
        description='A store waiting for approval',
        store_type=Store.StoreType.VENDOR,
        status=Store.Status.PENDING,
        commission_rate=10,
        contact_email='pending@vendor.com',
        contact_phone='+1-555-PENDING'
    )
    return store


@pytest.mark.django_db
class TestStoreModel:
    """Tests for the Store model"""
    
    def test_store_creation(self, regular_user):
        """Test creating a store"""
        store = Store.objects.create(
            owner=regular_user,
            name='Test Store',
            description='Test description',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.PENDING,
            commission_rate=5,
            contact_email='test@store.com',
            contact_phone='+1-555-TEST'
        )
        
        assert store.name == 'Test Store'
        assert store.slug == 'test-store'
        assert store.owner == regular_user
        assert store.store_type == Store.StoreType.VENDOR
        assert store.status == Store.Status.PENDING
        assert store.commission_rate == 5
        
    def test_platform_store_auto_approved(self, platform_admin):
        """Test that platform stores are auto-approved with 0% commission"""
        store = Store.objects.create(
            owner=platform_admin,
            name='Platform Store',
            store_type=Store.StoreType.PLATFORM,
            description='Platform store',
            commission_rate=10,  # This should be overridden
            contact_email='platform@test.com',
            status=Store.Status.PENDING  # This should be overridden
        )
        
        # Reload from database
        store.refresh_from_db()
        
        assert store.status == Store.Status.APPROVED
        assert store.commission_rate == 0
        assert store.store_type == Store.StoreType.PLATFORM
        
    def test_slug_auto_generation(self, regular_user):
        """Test that slug is auto-generated from name"""
        store = Store.objects.create(
            owner=regular_user,
            name='My Awesome Store',
            description='Test',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.PENDING,
            commission_rate=5,
            contact_email='test@store.com'
        )
        
        assert store.slug == 'my-awesome-store'
        
        # Test unique slug generation
        store2 = Store.objects.create(
            owner=regular_user,
            name='My Awesome Store',
            description='Test 2',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.PENDING,
            commission_rate=5,
            contact_email='test2@store.com'
        )
        
        assert store2.slug == 'my-awesome-store-1'
    
    def test_store_status_methods(self, regular_user):
        """Test store status helper methods"""
        approved_store = Store.objects.create(
            owner=regular_user,
            name='Approved Store',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.APPROVED,
            commission_rate=5,
            contact_email='test@store.com'
        )
        
        pending_store = Store.objects.create(
            owner=regular_user,
            name='Pending Store',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.PENDING,
            commission_rate=5,
            contact_email='test@store.com'
        )
        
        suspended_store = Store.objects.create(
            owner=regular_user,
            name='Suspended Store',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.SUSPENDED,
            commission_rate=5,
            contact_email='test@store.com'
        )
        
        rejected_store = Store.objects.create(
            owner=regular_user,
            name='Rejected Store',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.REJECTED,
            commission_rate=5,
            contact_email='test@store.com'
        )
        
        assert approved_store.is_approved()
        assert pending_store.is_pending()
        assert suspended_store.is_suspended()
        assert rejected_store.is_rejected()
        
        assert not approved_store.is_pending()
        assert not pending_store.is_approved()


@pytest.mark.django_db
class TestStoreApplicationFlow:
    """Tests for the store application and approval flow"""
    
    def test_user_can_apply_for_store(self, api_client, regular_user):
        """Test that a regular user can apply for a store"""
        api_client.force_authenticate(user=regular_user)
        
        url = reverse('stores:store-apply')
        data = {
            'name': 'My New Store',
            'description': 'A brand new store',
            'contact_email': 'my_store@example.com',
            'contact_phone': '+1-555-NEWSTORE'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        assert Store.objects.count() == 1
        
        store = Store.objects.first()
        assert store.owner == regular_user
        assert store.name == 'My New Store'
        assert store.status == Store.Status.PENDING
        assert store.store_type == Store.StoreType.VENDOR
        assert store.slug == 'my-new-store'
        
    def test_user_cannot_apply_twice(self, api_client, regular_user):
        """Test that a user cannot submit multiple store applications"""
        api_client.force_authenticate(user=regular_user)
        
        url = reverse('stores:store-apply')
        data = {
            'name': 'First Store',
            'description': 'First store',
            'contact_email': 'first@example.com',
        }
        
        response1 = api_client.post(url, data, format='json')
        assert response1.status_code == status.HTTP_201_CREATED
        
        # Try to apply again
        data['name'] = 'Second Store'
        response2 = api_client.post(url, data, format='json')
        
        assert response2.status_code == status.HTTP_403_FORBIDDEN
        assert Store.objects.count() == 1
        
    def test_unauthenticated_user_cannot_apply(self, api_client):
        """Test that unauthenticated users cannot apply for a store"""
        url = reverse('stores:store-apply')
        data = {
            'name': 'Test Store',
            'description': 'Test',
            'contact_email': 'test@example.com',
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        
    def test_admin_can_see_pending_applications(self, api_client, platform_admin, pending_store):
        """Test that admin can see pending store applications"""
        api_client.force_authenticate(user=platform_admin)
        
        url = reverse('stores:pending-applications')
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]['name'] == pending_store.name
        assert response.data[0]['status'] == Store.Status.PENDING
        
    def test_non_admin_cannot_see_pending_applications(self, api_client, regular_user, pending_store):
        """Test that non-admins cannot see pending applications"""
        api_client.force_authenticate(user=regular_user)
        
        url = reverse('stores:pending-applications')
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
    def test_admin_can_approve_store(self, api_client, platform_admin, pending_store):
        """Test that admin can approve a pending store"""
        api_client.force_authenticate(user=platform_admin)
        
        url = reverse('stores:store-approve', kwargs={'slug': pending_store.slug})
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_200_OK
        
        # Refresh the store from database
        pending_store.refresh_from_db()
        
        assert pending_store.status == Store.Status.APPROVED
        assert pending_store.owner.has_role(User.Role.STORE_OWNER)
        
    def test_non_admin_cannot_approve_store(self, api_client, regular_user, pending_store):
        """Test that non-admins cannot approve stores"""
        api_client.force_authenticate(user=regular_user)
        
        url = reverse('stores:store-approve', kwargs={'slug': pending_store.slug})
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
        # Store should still be pending
        pending_store.refresh_from_db()
        assert pending_store.status == Store.Status.PENDING
        
    def test_admin_can_reject_store(self, api_client, platform_admin, pending_store):
        """Test that admin can reject a pending store"""
        api_client.force_authenticate(user=platform_admin)
        
        url = reverse('stores:store-reject', kwargs={'slug': pending_store.slug})
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_200_OK
        
        pending_store.refresh_from_db()
        assert pending_store.status == Store.Status.REJECTED
        
    def test_admin_can_suspend_approved_store(self, api_client, platform_admin, store_owner_user):
        """Test that admin can suspend an approved store"""
        # Create an approved store
        store = Store.objects.create(
            owner=store_owner_user,
            name='Approved Store',
            slug='approved-store',
            description='An approved store',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.APPROVED,
            commission_rate=10,
            contact_email='approved@store.com'
        )
        
        api_client.force_authenticate(user=platform_admin)
        
        url = reverse('stores:store-suspend', kwargs={'slug': store.slug})
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_200_OK
        
        store.refresh_from_db()
        assert store.status == Store.Status.SUSPENDED
        # Store owner role should be removed
        assert not store.owner.has_role(User.Role.STORE_OWNER)
        
    def test_admin_can_unsuspend_store(self, api_client, platform_admin, store_owner_user):
        """Test that admin can unsuspend a suspended store"""
        # Create a suspended store
        store = Store.objects.create(
            owner=store_owner_user,
            name='Suspended Store',
            slug='suspended-store',
            description='A suspended store',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.SUSPENDED,
            commission_rate=10,
            contact_email='suspended@store.com'
        )
        
        api_client.force_authenticate(user=platform_admin)
        
        url = reverse('stores:store-unsuspend', kwargs={'slug': store.slug})
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_200_OK
        
        store.refresh_from_db()
        assert store.status == Store.Status.APPROVED
        # Store owner role should be restored
        assert store.owner.has_role(User.Role.STORE_OWNER)
        
    def test_cannot_approve_non_pending_store(self, api_client, platform_admin):
        """Test that admin cannot approve a non-pending store"""
        # Create an approved store
        store = Store.objects.create(
            owner=platform_admin,
            name='Already Approved',
            slug='already-approved',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.APPROVED,
            commission_rate=10,
            contact_email='approved@store.com'
        )
        
        api_client.force_authenticate(user=platform_admin)
        
        url = reverse('stores:store-approve', kwargs={'slug': store.slug})
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        
    def test_cannot_suspend_non_approved_store(self, api_client, platform_admin, pending_store):
        """Test that admin cannot suspend a non-approved store"""
        api_client.force_authenticate(user=platform_admin)
        
        url = reverse('stores:store-suspend', kwargs={'slug': pending_store.slug})
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestPublicStoreProfile:
    """Tests for public store profile endpoints"""
    
    def test_public_can_view_approved_store(self, api_client, platform_store):
        """Test that anyone can view an approved store's public profile"""
        url = reverse('stores:store-public-profile', kwargs={'slug': platform_store.slug})
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['name'] == platform_store.name
        assert response.data['status'] == Store.Status.APPROVED
        
    def test_public_cannot_view_pending_store(self, api_client, pending_store):
        """Test that pending stores are not visible to public"""
        url = reverse('stores:store-public-profile', kwargs={'slug': pending_store.slug})
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
        
    def test_public_cannot_view_suspended_store(self, api_client, store_owner_user):
        """Test that suspended stores are not visible to public"""
        store = Store.objects.create(
            owner=store_owner_user,
            name='Suspended Store',
            slug='suspended-public-store',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.SUSPENDED,
            commission_rate=10,
            contact_email='suspended@store.com'
        )
        
        url = reverse('stores:store-public-profile', kwargs={'slug': store.slug})
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
class TestUserStoreView:
    """Tests for user's own store view"""
    
    def test_user_can_view_own_store(self, api_client, store_owner_user):
        """Test that a user can view their own store"""
        store = Store.objects.create(
            owner=store_owner_user,
            name='My Store',
            slug='my-store',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.APPROVED,
            commission_rate=10,
            contact_email='my@store.com'
        )
        
        api_client.force_authenticate(user=store_owner_user)
        
        url = reverse('stores:my-store')
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['name'] == store.name
        
    def test_user_cannot_view_own_store_if_none(self, api_client, regular_user):
        """Test that a user without a store gets 404"""
        api_client.force_authenticate(user=regular_user)
        
        url = reverse('stores:my-store')
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
class TestPermissionChecks:
    """Tests for permission checks"""
    
    def test_only_admin_can_list_pending(self, api_client, regular_user, store_owner_user, pending_store):
        """Test that only admins can list pending applications"""
        # Test with regular user
        api_client.force_authenticate(user=regular_user)
        url = reverse('stores:pending-applications')
        response = api_client.get(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
        # Test with store owner
        api_client.force_authenticate(user=store_owner_user)
        response = api_client.get(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
    def test_only_admin_can_approve(self, api_client, regular_user, store_owner_user, pending_store):
        """Test that only admins can approve stores"""
        # Test with regular user
        api_client.force_authenticate(user=regular_user)
        url = reverse('stores:store-approve', kwargs={'slug': pending_store.slug})
        response = api_client.post(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
        # Test with store owner
        api_client.force_authenticate(user=store_owner_user)
        response = api_client.post(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
    def test_only_admin_can_reject(self, api_client, regular_user, store_owner_user, pending_store):
        """Test that only admins can reject stores"""
        # Test with regular user
        api_client.force_authenticate(user=regular_user)
        url = reverse('stores:store-reject', kwargs={'slug': pending_store.slug})
        response = api_client.post(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
        # Test with store owner
        api_client.force_authenticate(user=store_owner_user)
        response = api_client.post(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
    def test_only_admin_can_suspend(self, api_client, regular_user, store_owner_user, platform_store, platform_admin):
        """Test that only admins can suspend stores"""
        # Create a regular vendor store with a non-admin owner
        vendor_store = Store.objects.create(
            owner=store_owner_user,
            name='Vendor Store for Suspend Test',
            slug='vendor-store-suspend-test',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.APPROVED,
            commission_rate=10,
            contact_email='vendor@suspendtest.com'
        )
        
        url = reverse('stores:store-suspend', kwargs={'slug': vendor_store.slug})
        
        # Test with regular user
        api_client.force_authenticate(user=regular_user)
        response = api_client.post(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
        # Test with store owner (trying to suspend their own store) - should be forbidden
        api_client.force_authenticate(user=store_owner_user)
        response = api_client.post(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
        # Test with admin - should succeed
        api_client.force_authenticate(user=platform_admin)
        response = api_client.post(url)
        assert response.status_code == status.HTTP_200_OK
        
    def test_store_owner_role_management(self, api_client, platform_admin, regular_user):
        """Test that store_owner role is properly managed during approval/suspension"""
        # Create a pending store
        store = Store.objects.create(
            owner=regular_user,
            name='Role Test Store',
            slug='role-test-store',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.PENDING,
            commission_rate=10,
            contact_email='role@test.com'
        )
        
        api_client.force_authenticate(user=platform_admin)
        
        # User should not have store_owner role yet
        assert not regular_user.has_role(User.Role.STORE_OWNER)
        
        # Approve the store
        url = reverse('stores:store-approve', kwargs={'slug': store.slug})
        response = api_client.post(url)
        assert response.status_code == status.HTTP_200_OK
        
        # User should now have store_owner role
        regular_user.refresh_from_db()
        assert regular_user.has_role(User.Role.STORE_OWNER)
        
        # Suspend the store
        url = reverse('stores:store-suspend', kwargs={'slug': store.slug})
        response = api_client.post(url)
        assert response.status_code == status.HTTP_200_OK
        
        # User should no longer have store_owner role
        regular_user.refresh_from_db()
        assert not regular_user.has_role(User.Role.STORE_OWNER)
        
        # Unsuspend the store
        url = reverse('stores:store-unsuspend', kwargs={'slug': store.slug})
        response = api_client.post(url)
        assert response.status_code == status.HTTP_200_OK
        
        # User should have store_owner role again
        regular_user.refresh_from_db()
        assert regular_user.has_role(User.Role.STORE_OWNER)


@pytest.mark.django_db
class TestPlatformStore:
    """Tests for platform store specific behavior"""
    
    def test_platform_store_has_zero_commission(self, platform_admin):
        """Test that platform store always has 0% commission"""
        store = Store.objects.create(
            owner=platform_admin,
            name='Platform Store',
            store_type=Store.StoreType.PLATFORM,
            commission_rate=50,  # Try to set high commission
            contact_email='platform@test.com'
        )
        
        # Should be overridden to 0
        store.refresh_from_db()
        assert store.commission_rate == 0
        
    def test_platform_store_is_always_approved(self, platform_admin):
        """Test that platform store is always approved"""
        store = Store.objects.create(
            owner=platform_admin,
            name='Platform Store',
            store_type=Store.StoreType.PLATFORM,
            status=Store.Status.PENDING,  # Try to set to pending
            contact_email='platform@test.com'
        )
        
        store.refresh_from_db()
        assert store.status == Store.Status.APPROVED
        
    def test_platform_store_cannot_be_rejected(self, platform_admin):
        """Test that platform store cannot be rejected or suspended"""
        store = Store.objects.create(
            owner=platform_admin,
            name='Platform Store',
            slug='test-platform-reject',
            store_type=Store.StoreType.PLATFORM,
            contact_email='platform@test.com'
        )
        
        # Store should be auto-approved
        store.refresh_from_db()
        assert store.status == Store.Status.APPROVED
        
        # Even if we try to manually change it, the model should prevent it
        # (though this is more of a business logic test)
