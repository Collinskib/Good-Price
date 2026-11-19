"""
Pytest tests for Stage 7 - Reviews, Notifications, Search Polish

Tests cover:
- Review model with verified purchase enforcement
- ReviewResponse model (store owner can respond once)
- Notification system with Celery tasks
- Full-text search on product name/description
- Best-selling sort using real order data
"""
import pytest
from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from unittest.mock import patch, MagicMock

from catalog.models import Product, Category, Review, ReviewResponse
from orders.models import Order, OrderItem, Address
from stores.models import Store
from notifications.models import Notification, UserNotificationPreference
from django.contrib.auth import get_user_model

User = get_user_model()


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def buyer_user():
    """Create a buyer user"""
    user = User.objects.create_user(
        email='buyer@example.com',
        username='buyer_user',
        password='buyerpass123',
        roles=[User.Role.BUYER]
    )
    return user


@pytest.fixture
def store_owner_user():
    """Create a store owner user"""
    user = User.objects.create_user(
        email='storeowner@example.com',
        username='store_owner_user',
        password='storepass123',
        roles=[User.Role.STORE_OWNER]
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
def category():
    """Create a test category"""
    return Category.objects.create(
        name='Electronics',
        slug='electronics',
        description='Electronic products'
    )


@pytest.fixture
def store(store_owner_user):
    """Create a test store"""
    return Store.objects.create(
        owner=store_owner_user,
        name='Test Store',
        slug='test-store',
        description='A test store',
        store_type=Store.StoreType.VENDOR,
        status=Store.Status.APPROVED,
        commission_rate=10,
        contact_email='store@example.com',
        contact_phone='+1-555-STORE'
    )


@pytest.fixture
def product(store, category):
    """Create a test product"""
    return Product.objects.create(
        store=store,
        category=category,
        name='Test Product',
        slug='test-product',
        description='A test product description',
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
def delivered_order_item(product, store, buyer_user, shipping_address):
    """Create a delivered order item (verified purchase for reviews)"""
    order = Order.objects.create(
        user=buyer_user,
        shipping_address=shipping_address,
        payment_method=Order.PaymentMethod.MOCK,
        payment_status=Order.PaymentStatus.PAID,
        subtotal=Decimal('100.00'),
        shipping_total=Decimal('0.00'),
        tax_total=Decimal('0.00'),
        discount_total=Decimal('0.00'),
        total=Decimal('100.00'),
        overall_status='delivered'
    )
    
    order_item = OrderItem.objects.create(
        order=order,
        store=store,
        product=product,
        product_name='Test Product',
        product_slug='test-product',
        unit_price=Decimal('100.00'),
        quantity=1,
        total_price=Decimal('100.00'),
        status=OrderItem.Status.DELIVERED
    )
    
    return order_item


# ============================================================================
# Review Model Tests
# ============================================================================

class TestReviewModel:
    """Test Review model functionality"""
    
    @pytest.mark.django_db
    def test_create_review(self, buyer_user, product, delivered_order_item):
        """Test creating a review"""
        review = Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=5,
            title='Great product!',
            comment='This is an excellent product.'
        )
        
        assert review.id is not None
        assert review.rating == 5
        assert review.get_rating_display() == '5 - Excellent'
        assert review.product == product
        assert review.buyer == buyer_user
    
    @pytest.mark.django_db
    def test_review_rating_choices(self, buyer_user, product, delivered_order_item, store, shipping_address, category):
        """Test that rating is limited to 1-5"""
        # Reviews are unique per (product, buyer) — use a different product
        # per rating, each with its own delivered order item.
        products = [product] + [
            Product.objects.create(
                store=store,
                category=category,
                name=f'Test Product {i}',
                slug=f'test-product-{i}',
                base_price=Decimal('100.00'),
                stock_quantity=10,
                is_active=True
            )
            for i in range(1, 5)
        ]
        order_items = [delivered_order_item]
        for i in range(1, 5):
            order = Order.objects.create(
                user=buyer_user,
                shipping_address=shipping_address,
                payment_method=Order.PaymentMethod.MOCK,
                payment_status=Order.PaymentStatus.PAID,
                subtotal=Decimal('100.00'),
                total=Decimal('100.00')
            )
            order_item = OrderItem.objects.create(
                order=order,
                store=store,
                product=products[i],
                product_name=f'Test Product {i}',
                product_slug=f'test-product-{i}',
                unit_price=Decimal('100.00'),
                quantity=1,
                total_price=Decimal('100.00'),
                status=OrderItem.Status.DELIVERED
            )
            order_items.append(order_item)

        # Valid ratings (each with a different order_item)
        for i, rating in enumerate(range(1, 6)):
            review = Review.objects.create(
                product=products[i],
                order_item=order_items[i],
                buyer=buyer_user,
                rating=rating,
                comment=f'Rating {rating}'
            )
            assert review.rating == rating
        
        # Invalid ratings should be caught by model validation
        with pytest.raises(Exception):  # ValidationError or similar
            Review.objects.create(
                product=product,
                order_item=order_items[0],  # Use existing order item
                buyer=buyer_user,
                rating=0,  # Invalid
                comment='Invalid rating'
            )
    
    @pytest.mark.django_db
    def test_can_review_verified_purchase(self, buyer_user, product, delivered_order_item):
        """Test that user with delivered order item can review"""
        assert Review.can_review(buyer_user, product) is True
    
    @pytest.mark.django_db
    def test_cannot_review_without_purchase(self, buyer_user, product):
        """Test that user without purchase cannot review"""
        # Buyer has no order items for this product
        assert Review.can_review(buyer_user, product) is False
    
    @pytest.mark.django_db
    def test_cannot_review_pending_order(self, buyer_user, product, store, shipping_address):
        """Test that user with pending (not delivered) order cannot review"""
        order = Order.objects.create(
            user=buyer_user,
            shipping_address=shipping_address,
            payment_method=Order.PaymentMethod.COD,
            payment_status=Order.PaymentStatus.PENDING,
            subtotal=Decimal('100.00'),
            total=Decimal('100.00')
        )
        
        OrderItem.objects.create(
            order=order,
            store=store,
            product=product,
            product_name='Test Product',
            product_slug='test-product',
            unit_price=Decimal('100.00'),
            quantity=1,
            total_price=Decimal('100.00'),
            status=OrderItem.Status.PENDING  # Not delivered
        )
        
        assert Review.can_review(buyer_user, product) is False
    
    @pytest.mark.django_db
    def test_has_reviewed_check(self, buyer_user, product, delivered_order_item):
        """Test checking if user has already reviewed a product"""
        assert Review.has_reviewed(buyer_user, product) is False
        
        # Create a review
        Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=5,
            comment='Test review'
        )
        
        assert Review.has_reviewed(buyer_user, product) is True
    
    @pytest.mark.django_db
    def test_unique_review_per_order_item(self, buyer_user, product, delivered_order_item):
        """Test that user can only leave one review per order item"""
        # Create first review
        review1 = Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=5,
            comment='First review'
        )
        
        # Try to create duplicate review for same order item
        with pytest.raises(Exception):  # IntegrityError
            Review.objects.create(
                product=product,
                order_item=delivered_order_item,
                buyer=buyer_user,
                rating=4,
                comment='Duplicate review'
            )


# ============================================================================
# ReviewResponse Model Tests
# ============================================================================

class TestReviewResponseModel:
    """Test ReviewResponse model functionality"""
    
    @pytest.mark.django_db
    def test_create_review_response(self, buyer_user, store_owner_user, product, delivered_order_item):
        """Test creating a review response"""
        review = Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=4,
            comment='Good product'
        )
        
        response = ReviewResponse.objects.create(
            review=review,
            responder=store_owner_user,
            response='Thank you for your review!'
        )
        
        assert response.id is not None
        assert response.review == review
        assert response.responder == store_owner_user
    
    @pytest.mark.django_db
    def test_can_respond_store_owner(self, buyer_user, store_owner_user, product, delivered_order_item):
        """Test that store owner can respond to review"""
        review = Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=3,
            comment='Average product'
        )
        
        assert ReviewResponse.can_respond(store_owner_user, review) is True
    
    @pytest.mark.django_db
    def test_cannot_respond_non_store_owner(self, buyer_user, product, delivered_order_item):
        """Test that non-store owner cannot respond to review"""
        review = Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=3,
            comment='Average product'
        )
        
        # Another user tries to respond
        other_user = User.objects.create_user(
            email='other@example.com',
            username='other_user',
            password='otherpass123',
            roles=[User.Role.BUYER]
        )
        
        assert ReviewResponse.can_respond(other_user, review) is False
    
    @pytest.mark.django_db
    def test_cannot_respond_twice(self, buyer_user, store_owner_user, product, delivered_order_item):
        """Test that store owner can only respond once per review"""
        review = Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=2,
            comment='Poor product'
        )
        
        # First response
        ReviewResponse.objects.create(
            review=review,
            responder=store_owner_user,
            response='First response'
        )
        
        # Try to respond again
        assert ReviewResponse.can_respond(store_owner_user, review) is False
    
    @pytest.mark.django_db
    def test_one_to_one_review_response(self, buyer_user, store_owner_user, product, delivered_order_item):
        """Test that ReviewResponse has one-to-one relationship with Review"""
        review = Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=5,
            comment='Excellent'
        )
        
        # Create response
        response = ReviewResponse.objects.create(
            review=review,
            responder=store_owner_user,
            response='Thank you'
        )
        
        # Verify one-to-one
        assert review.response == response


# ============================================================================
# Review API Tests
# ============================================================================

class TestReviewAPI:
    """Test Review API endpoints"""
    
    @pytest.mark.django_db
    def test_list_reviews_for_product(self, api_client, store, product, buyer_user, delivered_order_item):
        """Test listing reviews for a product"""
        # Create a review
        Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=5,
            title='Great!',
            comment='Excellent product'
        )
        
        url = reverse('catalog:product-reviews', kwargs={'store_slug': store.slug, 'product_slug': product.slug})
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) >= 1
    
    @pytest.mark.django_db
    def test_create_review_verified_purchase(self, api_client, store, product, buyer_user, delivered_order_item):
        """Test creating a review with verified purchase"""
        api_client.force_authenticate(user=buyer_user)
        url = reverse('catalog:product-review-create', kwargs={'store_slug': store.slug, 'product_slug': product.slug})
        
        response = api_client.post(url, {
            'product': product.id,
            'order_item': delivered_order_item.id,
            'rating': 5,
            'title': 'Excellent!',
            'comment': 'This is a great product.'
        }, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['rating'] == 5
        
        # Verify the review was created in the database
        assert Review.objects.count() == 1
        review = Review.objects.first()
        assert review.buyer == buyer_user
        assert review.product == product
        assert review.rating == 5
    
    @pytest.mark.django_db
    def test_cannot_create_review_without_purchase(self, api_client, store, product, buyer_user):
        """Test that user cannot create review without verified purchase"""
        api_client.force_authenticate(user=buyer_user)
        url = reverse('catalog:product-review-create', kwargs={'store_slug': store.slug, 'product_slug': product.slug})
        
        response = api_client.post(url, {
            'product': product.id,
            'rating': 5,
            'title': 'Great!',
            'comment': 'Trying to review without purchase'
        }, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'verified purchase' in str(response.data).lower() or 'purchased' in str(response.data).lower()
    
    @pytest.mark.django_db
    def test_cannot_create_duplicate_review(self, api_client, store, product, buyer_user, delivered_order_item):
        """Test that user cannot create duplicate review for same product"""
        # Create first review
        api_client.force_authenticate(user=buyer_user)
        url = reverse('catalog:product-review-create', kwargs={'store_slug': store.slug, 'product_slug': product.slug})
        
        response1 = api_client.post(url, {
            'product': product.id,
            'order_item': delivered_order_item.id,
            'rating': 5,
            'title': 'First review',
            'comment': 'First review comment'
        }, format='json')
        
        assert response1.status_code == status.HTTP_201_CREATED
        
        # Try to create second review
        response2 = api_client.post(url, {
            'product': product.id,
            'order_item': delivered_order_item.id,
            'rating': 4,
            'title': 'Second review',
            'comment': 'Second review comment'
        }, format='json')
        
        # Should fail because user already reviewed this product
        assert response2.status_code == status.HTTP_400_BAD_REQUEST
    
    @pytest.mark.django_db
    def test_review_summary(self, api_client, store, product, buyer_user, delivered_order_item):
        """Test getting review summary for a product"""
        # Create multiple reviews
        Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=5,
            comment='Excellent'
        )
        
        # Need another delivered order item for more reviews
        order2 = Order.objects.create(
            user=buyer_user,
            shipping_address=delivered_order_item.order.shipping_address,
            payment_method=Order.PaymentMethod.MOCK,
            payment_status=Order.PaymentStatus.PAID,
            subtotal=Decimal('100.00'),
            total=Decimal('100.00')
        )
        order_item2 = OrderItem.objects.create(
            order=order2,
            store=store,
            product=product,
            product_name='Test Product',
            product_slug='test-product',
            unit_price=Decimal('100.00'),
            quantity=1,
            total_price=Decimal('100.00'),
            status=OrderItem.Status.DELIVERED
        )
        
        # Create another review (need different user)
        buyer2 = User.objects.create_user(
            email='buyer2@example.com',
            username='buyer2',
            password='buyer2pass',
            roles=[User.Role.BUYER]
        )
        order3 = Order.objects.create(
            user=buyer2,
            shipping_address=delivered_order_item.order.shipping_address,
            payment_method=Order.PaymentMethod.MOCK,
            payment_status=Order.PaymentStatus.PAID,
            subtotal=Decimal('100.00'),
            total=Decimal('100.00')
        )
        order_item3 = OrderItem.objects.create(
            order=order3,
            store=store,
            product=product,
            product_name='Test Product',
            product_slug='test-product',
            unit_price=Decimal('100.00'),
            quantity=1,
            total_price=Decimal('100.00'),
            status=OrderItem.Status.DELIVERED
        )
        
        Review.objects.create(
            product=product,
            order_item=order_item3,
            buyer=buyer2,
            rating=4,
            comment='Very good'
        )
        
        # Get summary
        url = reverse('catalog:product-review-summary', kwargs={'store_slug': store.slug, 'product_slug': product.slug})
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['total_reviews'] == 2
        assert response.data['average_rating'] == 4.5
        assert response.data['rating_distribution'][5] == 1
        assert response.data['rating_distribution'][4] == 1


# ============================================================================
# ReviewResponse API Tests
# ============================================================================

class TestReviewResponseAPI:
    """Test ReviewResponse API endpoints"""
    
    @pytest.mark.django_db
    def test_create_review_response_store_owner(self, api_client, store, store_owner_user, product, buyer_user, delivered_order_item):
        """Test store owner can create review response"""
        review = Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=4,
            comment='Good product'
        )
        
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('catalog:review-response-create', kwargs={'review_id': review.id})
        
        response = api_client.post(url, {
            'review': review.id,
            'response': 'Thank you for your feedback!'
        }, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['response'] == 'Thank you for your feedback!'
    
    @pytest.mark.django_db
    def test_cannot_create_review_response_non_owner(self, api_client, store, buyer_user, product, delivered_order_item):
        """Test non-store owner cannot create review response"""
        review = Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=3,
            comment='Average'
        )
        
        # Another user tries to respond
        other_user = User.objects.create_user(
            email='other@example.com',
            username='other_user',
            password='otherpass',
            roles=[User.Role.BUYER]
        )
        
        api_client.force_authenticate(user=other_user)
        url = reverse('catalog:review-response-create', kwargs={'review_id': review.id})
        
        response = api_client.post(url, {
            'review': review.id,
            'response': 'Trying to respond as non-owner'
        }, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    @pytest.mark.django_db
    def test_cannot_create_duplicate_response(self, api_client, store, store_owner_user, product, buyer_user, delivered_order_item):
        """Test store owner cannot create duplicate response"""
        review = Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=2,
            comment='Poor'
        )
        
        api_client.force_authenticate(user=store_owner_user)
        url = reverse('catalog:review-response-create', kwargs={'review_id': review.id})
        
        # First response
        response1 = api_client.post(url, {
            'review': review.id,
            'response': 'First response'
        }, format='json')
        
        assert response1.status_code == status.HTTP_201_CREATED
        
        # Try to create second response
        response2 = api_client.post(url, {
            'review': review.id,
            'response': 'Second response'
        }, format='json')
        
        assert response2.status_code == status.HTTP_400_BAD_REQUEST


# ============================================================================
# Notification Model Tests
# ============================================================================

class TestNotificationModel:
    """Test Notification model functionality"""
    
    @pytest.mark.django_db
    def test_create_notification(self, buyer_user):
        """Test creating a notification"""
        notification = Notification.objects.create(
            recipient=buyer_user,
            notification_type=Notification.Type.ORDER_STATUS_CHANGE,
            channel=Notification.Channel.EMAIL,
            subject='Order Update',
            message='Your order status has changed',
            metadata={'order_id': 123}
        )
        
        assert notification.id is not None
        assert notification.status == Notification.Status.PENDING
        assert notification.notification_type == Notification.Type.ORDER_STATUS_CHANGE
    
    @pytest.mark.django_db
    def test_create_order_status_notification(self, buyer_user, store, product, delivered_order_item):
        """Test creating order status change notification"""
        # Change status
        old_status = delivered_order_item.status
        delivered_order_item.status = OrderItem.Status.SHIPPED
        delivered_order_item.save()
        
        # Create notification
        notifications = Notification.create_order_status_notification(
            delivered_order_item,
            delivered_order_item.status,
            old_status
        )
        
        assert len(notifications) >= 1
        assert any(n.notification_type == Notification.Type.ORDER_STATUS_CHANGE for n in notifications)
    
    @pytest.mark.django_db
    def test_create_new_order_notification(self, store_owner_user, store, product, buyer_user, shipping_address):
        """Test creating new order notification"""
        order = Order.objects.create(
            user=buyer_user,
            shipping_address=shipping_address,
            payment_method=Order.PaymentMethod.COD,
            payment_status=Order.PaymentStatus.PENDING,
            subtotal=Decimal('100.00'),
            total=Decimal('100.00')
        )
        
        order_item = OrderItem.objects.create(
            order=order,
            store=store,
            product=product,
            product_name='Test Product',
            product_slug='test-product',
            unit_price=Decimal('100.00'),
            quantity=1,
            total_price=Decimal('100.00'),
            status=OrderItem.Status.PENDING
        )
        
        notifications = Notification.create_new_order_notification(order_item)
        
        assert len(notifications) >= 1
        assert any(n.notification_type == Notification.Type.NEW_ORDER for n in notifications)
        assert any(n.recipient == store_owner_user for n in notifications)
    
    @pytest.mark.django_db
    def test_create_payment_confirmed_notification(self, buyer_user, store, product, shipping_address):
        """Test creating payment confirmed notification"""
        order = Order.objects.create(
            user=buyer_user,
            shipping_address=shipping_address,
            payment_method=Order.PaymentMethod.MOCK,
            payment_status=Order.PaymentStatus.PAID,
            subtotal=Decimal('100.00'),
            total=Decimal('100.00')
        )
        
        notifications = Notification.create_payment_confirmed_notification(order)
        
        assert len(notifications) == 1
        assert notifications[0].notification_type == Notification.Type.PAYMENT_CONFIRMED
    
    @pytest.mark.django_db
    def test_create_store_approval_notification(self, platform_admin, store_owner_user):
        """Test creating store approval notification"""
        store = Store.objects.create(
            owner=store_owner_user,
            name='New Store',
            slug='new-store',
            description='New store',
            store_type=Store.StoreType.VENDOR,
            status=Store.Status.APPROVED,
            commission_rate=10,
            contact_email='new@store.com'
        )
        
        notifications = Notification.create_store_approval_notification(store)
        
        assert len(notifications) == 1
        assert notifications[0].notification_type == Notification.Type.STORE_APPROVED
    
    @pytest.mark.django_db
    def test_create_review_notification(self, store_owner_user, store, product, buyer_user, delivered_order_item):
        """Test creating review notification"""
        review = Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=5,
            comment='Great product'
        )
        
        notifications = Notification.create_review_notification(review)
        
        assert len(notifications) == 1
        assert notifications[0].notification_type == Notification.Type.REVIEW_RECEIVED
        assert notifications[0].recipient == store_owner_user


# ============================================================================
# Notification Preference Tests
# ============================================================================

class TestNotificationPreference:
    """Test UserNotificationPreference model"""
    
    @pytest.mark.django_db
    def test_create_preferences(self, buyer_user):
        """Test creating notification preferences"""
        preferences = UserNotificationPreference.objects.create(
            user=buyer_user,
            email_order_updates=True,
            sms_order_updates=False
        )
        
        assert preferences.id is not None
        assert preferences.user == buyer_user
        assert preferences.email_order_updates is True
        assert preferences.sms_order_updates is False
    
    @pytest.mark.django_db
    def test_wants_email_for(self, buyer_user):
        """Test wants_email_for method"""
        preferences = UserNotificationPreference.objects.create(
            user=buyer_user,
            email_order_updates=True,
            email_new_orders=False
        )
        
        assert preferences.wants_email_for(Notification.Type.ORDER_STATUS_CHANGE) is True
        assert preferences.wants_email_for(Notification.Type.NEW_ORDER) is False
    
    @pytest.mark.django_db
    def test_wants_sms_for(self, buyer_user):
        """Test wants_sms_for method"""
        preferences = UserNotificationPreference.objects.create(
            user=buyer_user,
            sms_order_updates=True,
            sms_new_orders=False
        )
        
        assert preferences.wants_sms_for(Notification.Type.ORDER_STATUS_CHANGE) is True
        assert preferences.wants_sms_for(Notification.Type.NEW_ORDER) is False
    
    @pytest.mark.django_db
    def test_notifications_disabled(self, buyer_user):
        """Test that disabled notifications are not wanted"""
        preferences = UserNotificationPreference.objects.create(
            user=buyer_user,
            notifications_enabled=False,
            email_order_updates=True
        )
        
        assert preferences.wants_email_for(Notification.Type.ORDER_STATUS_CHANGE) is False
        assert preferences.wants_sms_for(Notification.Type.ORDER_STATUS_CHANGE) is False


# ============================================================================
# Celery Task Tests (Mocked)
# ============================================================================

class TestCeleryTasks:
    """Test Celery notification tasks (mocked)"""
    
    @pytest.mark.django_db
    def test_send_email_notification_task(self, buyer_user):
        """Test send_email_notification task with mocked send_mail"""
        notification = Notification.objects.create(
            recipient=buyer_user,
            notification_type=Notification.Type.ORDER_STATUS_CHANGE,
            channel=Notification.Channel.EMAIL,
            subject='Test Subject',
            message='Test message',
            email_address=buyer_user.email
        )
        
        with patch('notifications.tasks.send_mail') as mock_send_mail:
            with patch('notifications.tasks.render_to_string') as mock_render:
                mock_render.return_value = '<html>Test</html>'
                from notifications.tasks import send_email_notification
                
                # Call task directly (not via delay)
                send_email_notification(notification.id)
                
                # Verify send_mail was called
                assert mock_send_mail.called
                call_args = mock_send_mail.call_args
                assert call_args[1]['subject'] == 'Test Subject'
                assert buyer_user.email in call_args[1]['recipient_list']
                
                # Verify notification status was updated
                notification.refresh_from_db()
                assert notification.status == Notification.Status.SENT
    
    @pytest.mark.django_db
    def test_send_sms_notification_task(self, buyer_user):
        """Test send_sms_notification task with mocked SMS backend"""
        notification = Notification.objects.create(
            recipient=buyer_user,
            notification_type=Notification.Type.ORDER_STATUS_CHANGE,
            channel=Notification.Channel.SMS,
            subject='Test',
            message='SMS test message',
            phone_number='+1-555-0123'
        )
        
        with patch('notifications.sms_backends.send_sms') as mock_sms:
            mock_sms.return_value = {'success': True, 'error': None}
            from notifications.tasks import send_sms_notification
            
            # Call task directly
            send_sms_notification(notification.id)
            
            # Verify send_sms was called
            assert mock_sms.called
            call_args = mock_sms.call_args
            assert call_args.kwargs['message'] == 'SMS test message'
            
            # Verify notification status was updated
            notification.refresh_from_db()
            assert notification.status == Notification.Status.SENT
    
    @pytest.mark.django_db
    def test_send_order_status_notifications_task(self, buyer_user, store, product, delivered_order_item):
        """Test send_order_status_notifications task"""
        from notifications.tasks import send_order_status_notifications
        
        with patch('notifications.tasks.send_email_notification.delay') as mock_email_delay:
            with patch('notifications.tasks.send_sms_notification.delay') as mock_sms_delay:
                result = send_order_status_notifications(
                    delivered_order_item.id,
                    OrderItem.Status.SHIPPED,
                    OrderItem.Status.PENDING
                )
                
                assert result > 0
                # Should have queued email notification at minimum
                assert mock_email_delay.called or mock_sms_delay.called
    
    @pytest.mark.django_db
    def test_send_new_order_notifications_task(self, store_owner_user, store, product, buyer_user, shipping_address):
        """Test send_new_order_notifications task"""
        order = Order.objects.create(
            user=buyer_user,
            shipping_address=shipping_address,
            payment_method=Order.PaymentMethod.COD,
            payment_status=Order.PaymentStatus.PENDING,
            subtotal=Decimal('100.00'),
            total=Decimal('100.00')
        )
        
        order_item = OrderItem.objects.create(
            order=order,
            store=store,
            product=product,
            product_name='Test Product',
            product_slug='test-product',
            unit_price=Decimal('100.00'),
            quantity=1,
            total_price=Decimal('100.00'),
            status=OrderItem.Status.PENDING
        )
        
        from notifications.tasks import send_new_order_notifications
        
        with patch('notifications.tasks.send_email_notification.delay') as mock_email_delay:
            result = send_new_order_notifications(order_item.id)
            assert result > 0
            assert mock_email_delay.called
    
    @pytest.mark.django_db
    def test_send_review_notification_task(self, store_owner_user, store, product, buyer_user, delivered_order_item):
        """Test send_review_notification task"""
        review = Review.objects.create(
            product=product,
            order_item=delivered_order_item,
            buyer=buyer_user,
            rating=5,
            comment='Great'
        )
        
        from notifications.tasks import send_review_notification
        
        with patch('notifications.tasks.send_email_notification.delay') as mock_email_delay:
            result = send_review_notification(review.id)
            assert result > 0
            assert mock_email_delay.called


# ============================================================================
# Search Tests
# ============================================================================

class TestSearch:
    """Test full-text search functionality"""
    
    @pytest.mark.django_db
    def test_search_by_name(self, api_client, store, category):
        """Test searching products by name"""
        # Create products with different names
        p1 = Product.objects.create(
            store=store,
            category=category,
            name='Wireless Headphones',
            slug='wireless-headphones',
            description='Noise cancelling wireless headphones',
            base_price=Decimal('200.00'),
            is_active=True
        )
        p2 = Product.objects.create(
            store=store,
            category=category,
            name='Smartphone',
            slug='smartphone',
            description='Latest smartphone model',
            base_price=Decimal('500.00'),
            is_active=True
        )
        
        url = reverse('catalog:product-list')
        response = api_client.get(url, {'search': 'Wireless'})
        
        assert response.status_code == status.HTTP_200_OK
        product_ids = [p['id'] for p in response.data]
        assert p1.id in product_ids
        assert p2.id not in product_ids
    
    @pytest.mark.django_db
    def test_search_by_description(self, api_client, store, category):
        """Test searching products by description"""
        p1 = Product.objects.create(
            store=store,
            category=category,
            name='Headphones',
            slug='headphones',
            description='Noise cancelling feature',
            base_price=Decimal('200.00'),
            is_active=True
        )
        p2 = Product.objects.create(
            store=store,
            category=category,
            name='Speaker',
            slug='speaker',
            description='Bluetooth speaker',
            base_price=Decimal('150.00'),
            is_active=True
        )
        
        url = reverse('catalog:product-list')
        response = api_client.get(url, {'search': 'cancelling'})
        
        assert response.status_code == status.HTTP_200_OK
        product_ids = [p['id'] for p in response.data]
        assert p1.id in product_ids
        assert p2.id not in product_ids
    
    @pytest.mark.django_db
    def test_search_case_insensitive(self, api_client, store, category):
        """Test that search is case-insensitive"""
        Product.objects.create(
            store=store,
            category=category,
            name='wireless headphones',
            slug='wireless-headphones',
            description='Great audio quality',
            base_price=Decimal('200.00'),
            is_active=True
        )
        
        url = reverse('catalog:product-list')
        
        # Search with uppercase
        response = api_client.get(url, {'search': 'WIRELESS'})
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) >= 1
        
        # Search with mixed case
        response = api_client.get(url, {'search': 'WireLess'})
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) >= 1


# ============================================================================
# Best-Selling Sort Tests
# ============================================================================

class TestBestSellingSort:
    """Test best-selling sort functionality"""
    
    @pytest.mark.django_db
    def test_best_selling_sort(self, api_client, store, category, buyer_user, shipping_address):
        """Test sorting products by best-selling"""
        # Create products
        p1 = Product.objects.create(
            store=store,
            category=category,
            name='Product A',
            slug='product-a',
            description='Product A description',
            base_price=Decimal('100.00'),
            is_active=True
        )
        p2 = Product.objects.create(
            store=store,
            category=category,
            name='Product B',
            slug='product-b',
            description='Product B description',
            base_price=Decimal('100.00'),
            is_active=True
        )
        p3 = Product.objects.create(
            store=store,
            category=category,
            name='Product C',
            slug='product-c',
            description='Product C description',
            base_price=Decimal('100.00'),
            is_active=True
        )
        
        # Create orders with different quantities
        # Product A: 5 sold
        for i in range(5):
            order = Order.objects.create(
                user=buyer_user,
                shipping_address=shipping_address,
                payment_method=Order.PaymentMethod.MOCK,
                payment_status=Order.PaymentStatus.PAID,
                subtotal=Decimal('100.00'),
                total=Decimal('100.00')
            )
            OrderItem.objects.create(
                order=order,
                store=store,
                product=p1,
                product_name='Product A',
                product_slug='product-a',
                unit_price=Decimal('100.00'),
                quantity=1,
                total_price=Decimal('100.00'),
                status=OrderItem.Status.DELIVERED
            )
        
        # Product B: 3 sold
        for i in range(3):
            order = Order.objects.create(
                user=buyer_user,
                shipping_address=shipping_address,
                payment_method=Order.PaymentMethod.MOCK,
                payment_status=Order.PaymentStatus.PAID,
                subtotal=Decimal('100.00'),
                total=Decimal('100.00')
            )
            OrderItem.objects.create(
                order=order,
                store=store,
                product=p2,
                product_name='Product B',
                product_slug='product-b',
                unit_price=Decimal('100.00'),
                quantity=1,
                total_price=Decimal('100.00'),
                status=OrderItem.Status.DELIVERED
            )
        
        # Product C: 1 sold
        order = Order.objects.create(
            user=buyer_user,
            shipping_address=shipping_address,
            payment_method=Order.PaymentMethod.MOCK,
            payment_status=Order.PaymentStatus.PAID,
            subtotal=Decimal('100.00'),
            total=Decimal('100.00')
        )
        OrderItem.objects.create(
            order=order,
            store=store,
            product=p3,
            product_name='Product C',
            product_slug='product-c',
            unit_price=Decimal('100.00'),
            quantity=1,
            total_price=Decimal('100.00'),
            status=OrderItem.Status.DELIVERED
        )
        
        # Sort by best-selling
        url = reverse('catalog:product-list')
        response = api_client.get(url, {'sort': 'best_selling'})
        
        assert response.status_code == status.HTTP_200_OK
        product_ids = [p['id'] for p in response.data]
        
        # Product A should be first (5 sold), then B (3 sold), then C (1 sold)
        assert product_ids[0] == p1.id
        assert product_ids[1] == p2.id
        assert product_ids[2] == p3.id
    
    @pytest.mark.django_db
    def test_best_selling_with_revenue(self, api_client, store, category, buyer_user, shipping_address):
        """Test that best-selling sort considers revenue"""
        # Create products with different prices
        p1 = Product.objects.create(
            store=store,
            category=category,
            name='Product A',
            slug='product-a',
            description='Product A',
            base_price=Decimal('100.00'),
            is_active=True
        )
        p2 = Product.objects.create(
            store=store,
            category=category,
            name='Product B',
            slug='product-b',
            description='Product B',
            base_price=Decimal('500.00'),
            is_active=True
        )
        
        # Product A: 3 sold x KES 100 = KES 300
        for i in range(3):
            order = Order.objects.create(
                user=buyer_user,
                shipping_address=shipping_address,
                payment_method=Order.PaymentMethod.MOCK,
                payment_status=Order.PaymentStatus.PAID,
                subtotal=Decimal('100.00'),
                total=Decimal('100.00')
            )
            OrderItem.objects.create(
                order=order,
                store=store,
                product=p1,
                product_name='Product A',
                product_slug='product-a',
                unit_price=Decimal('100.00'),
                quantity=1,
                total_price=Decimal('100.00'),
                status=OrderItem.Status.DELIVERED
            )
        
        # Product B: 1 sold x KES 500 = KES 500
        order = Order.objects.create(
            user=buyer_user,
            shipping_address=shipping_address,
            payment_method=Order.PaymentMethod.MOCK,
            payment_status=Order.PaymentStatus.PAID,
            subtotal=Decimal('500.00'),
            total=Decimal('500.00')
        )
        OrderItem.objects.create(
            order=order,
            store=store,
            product=p2,
            product_name='Product B',
            product_slug='product-b',
            unit_price=Decimal('500.00'),
            quantity=1,
            total_price=Decimal('500.00'),
            status=OrderItem.Status.DELIVERED
        )
        
        # Sort by best-selling (should consider both quantity and revenue)
        url = reverse('catalog:product-list')
        response = api_client.get(url, {'sort': 'best_selling'})
        
        assert response.status_code == status.HTTP_200_OK
        product_ids = [p['id'] for p in response.data]
        
        # Product B should be first (higher revenue: KES 500 vs KES 300)
        assert product_ids[0] == p2.id
        assert product_ids[1] == p1.id
