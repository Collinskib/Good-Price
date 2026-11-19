"""
Pytest tests for the orders app.

Tests cover:
- Cart functionality (add, update, remove items)
- Checkout process (COD, mock payment)
- Multi-store cart splitting
- Stock management
- Permission checks
- Guest checkout
"""
import pytest
from decimal import Decimal
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from stores.models import Store
from catalog.models import Category, Product, ProductVariant
from orders.models import Address, Cart, CartItem, Order, OrderItem, OrderStatusHistory, Payment

User = get_user_model()


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def platform_admin():
    return User.objects.create_user(
        email='admin@goodprice.com',
        username='platform_admin',
        password='adminpass123',
        roles=[User.Role.PLATFORM_ADMIN, User.Role.STORE_OWNER],
        is_staff=True,
        is_superuser=True
    )


@pytest.fixture
def platform_store(platform_admin):
    return Store.objects.create(
        owner=platform_admin,
        name='Good Price Platform',
        slug='good-price-platform',
        description='Official platform store',
        store_type=Store.StoreType.PLATFORM,
        status=Store.Status.APPROVED,
        commission_rate=0,
        contact_email='admin@goodprice.com',
        contact_phone='+1-555-PLATFORM'
    )


@pytest.fixture
def store_owner():
    return User.objects.create_user(
        email='vendor@test.com',
        username='store_vendor',
        password='vendorpass123',
        roles=[User.Role.STORE_OWNER]
    )


@pytest.fixture
def vendor_store(store_owner):
    return Store.objects.create(
        owner=store_owner,
        name='Vendor Store',
        slug='vendor-store',
        description='Test vendor store',
        store_type=Store.StoreType.VENDOR,
        status=Store.Status.APPROVED,
        commission_rate=10,
        contact_email='vendor@test.com',
        contact_phone='+1-555-VENDOR'
    )


@pytest.fixture
def buyer():
    return User.objects.create_user(
        email='buyer@test.com',
        username='test_buyer',
        password='buyerpass123',
        roles=[User.Role.BUYER]
    )


@pytest.fixture
def category(platform_store):
    return Category.objects.create(
        name='Electronics',
        slug='electronics',
        description='Electronic devices'
    )


@pytest.fixture
def product(platform_store, category):
    return Product.objects.create(
        store=platform_store,
        category=category,
        name='Test Product',
        slug='test-product',
        description='A test product',
        base_price=Decimal('100.00'),
        stock_quantity=100
    )


@pytest.fixture
def vendor_product(vendor_store, category):
    return Product.objects.create(
        store=vendor_store,
        category=category,
        name='Vendor Product',
        slug='vendor-product',
        description='Product from vendor',
        base_price=Decimal('150.00'),
        stock_quantity=50
    )


# ============================================================================
# Cart Tests
# ============================================================================

@pytest.mark.django_db
class TestCart:
    """Cart functionality tests"""
    
    def test_create_cart_for_user(self, buyer, api_client):
        api_client.force_authenticate(user=buyer)
        response = api_client.get('/orders/api/cart/')
        assert response.status_code == status.HTTP_200_OK
        assert 'items' in response.data
    
    def test_add_item_to_cart(self, buyer, product, api_client):
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        
        response = api_client.post('/orders/api/cart/items/', {
            'product_id': product.id,
            'quantity': 2
        }, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['quantity'] == 2
    
    def test_min_order_quantity_floor(self, buyer, product, api_client):
        from django.test import override_settings
        product.wholesale_minimum_quantity = 1
        product.save()
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        with override_settings(MINIMUM_ORDER_QUANTITY=5):
            response = api_client.post('/orders/api/cart/items/', {
                'product_id': product.id,
                'quantity': 2
            }, format='json')
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            response = api_client.post('/orders/api/cart/items/', {
                'product_id': product.id,
                'quantity': 5
            }, format='json')
            assert response.status_code == status.HTTP_201_CREATED

    def test_remove_item_from_cart(self, buyer, product, api_client):
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        api_client.post('/orders/api/cart/items/', {
            'product_id': product.id,
            'quantity': 1
        }, format='json')
        
        cart_item = CartItem.objects.filter(cart__user=buyer, product=product).first()
        response = api_client.delete(f'/orders/api/cart/items/{cart_item.id}/')
        
        assert response.status_code == status.HTTP_204_NO_CONTENT
    
    def test_insufficient_stock_error(self, buyer, product, api_client):
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        
        response = api_client.post('/orders/api/cart/items/', {
            'product_id': product.id,
            'quantity': 200
        }, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST


# ============================================================================
# WhatsApp Cart Purchase Tests
# ============================================================================

@pytest.mark.django_db
class TestCartWhatsApp:
    """WhatsApp purchase link for the cart page"""

    def _cart_with_item(self, buyer, product, platform_store, quantity, price, selected=True):
        cart = Cart.objects.create(user=buyer)
        CartItem.objects.create(
            cart=cart, product=product, store=platform_store,
            quantity=quantity, price=Decimal(price),
            selected_for_checkout=selected,
        )
        return cart

    def _message(self, url):
        from urllib.parse import urlparse, parse_qs
        return parse_qs(urlparse(url).query)['text'][0]

    def test_whatsapp_url_uses_base_prices(self, buyer, product, platform_store):
        from catalog.templatetags.whatsapp_tags import build_cart_whatsapp_url
        cart = self._cart_with_item(buyer, product, platform_store, 2, '100.00')
        url = build_cart_whatsapp_url(cart)
        assert url.startswith('https://wa.me/')
        message = self._message(url)
        assert 'Test Product' in message
        assert 'KES 100.00' in message
        assert 'KES 200.00' in message   # total

    def test_whatsapp_url_none_when_nothing_selected(self, buyer, product, platform_store):
        from catalog.templatetags.whatsapp_tags import build_cart_whatsapp_url
        cart = self._cart_with_item(buyer, product, platform_store, 2, '100.00', selected=False)
        assert build_cart_whatsapp_url(cart) is None

    def test_cart_whatsapp_view_redirects(self, buyer, product, platform_store):
        from django.test import Client
        cart = self._cart_with_item(buyer, product, platform_store, 2, '100.00')
        client = Client()
        client.force_login(buyer)
        response = client.get('/orders/cart/whatsapp/')
        assert response.status_code == 302
        assert response['Location'].startswith('https://wa.me/')

    def test_cart_whatsapp_view_empty_cart_redirects_back(self, buyer):
        from django.test import Client
        client = Client()
        client.force_login(buyer)
        response = client.get('/orders/cart/whatsapp/')
        assert response.status_code == 302
        assert response['Location'] == '/orders/cart/'


# ============================================================================
# Checkout Tests
# ============================================================================

@pytest.mark.django_db
class TestCheckout:
    """Checkout functionality tests"""
    
    def test_empty_cart_fails(self, buyer, api_client):
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        
        response = api_client.post('/orders/api/checkout/', {
            'shipping_address': {
                'first_name': 'Test', 'last_name': 'Buyer',
                'email': 'buyer@test.com', 'phone': '+1-555-BUYER',
                'address_line_1': '123 Test', 'city': 'Test', 'country': 'Kenya'
            },
            'payment_method': 'cod'
        }, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_checkout_with_cod(self, buyer, product, api_client):
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        api_client.post('/orders/api/cart/items/', {
            'product_id': product.id, 'quantity': 2
        }, format='json')
        
        response = api_client.post('/orders/api/checkout/', {
            'shipping_address': {
                'first_name': 'Test', 'last_name': 'Buyer',
                'email': 'buyer@test.com', 'phone': '+1-555-BUYER',
                'address_line_1': '123 Test', 'city': 'Test', 'country': 'Kenya'
            },
            'payment_method': 'cod'
        }, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        assert 'order_number' in response.data
        assert response.data['payment_status'] == 'pending'
        
        product.refresh_from_db()
        assert product.stock_quantity == 98
    
    def test_checkout_with_mock_payment(self, buyer, product, api_client):
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        api_client.post('/orders/api/cart/items/', {
            'product_id': product.id, 'quantity': 1
        }, format='json')
        
        response = api_client.post('/orders/api/checkout/', {
            'shipping_address': {
                'first_name': 'Test', 'last_name': 'Buyer',
                'email': 'buyer@test.com', 'phone': '+1-555-BUYER',
                'address_line_1': '123 Test', 'city': 'Test', 'country': 'Kenya'
            },
            'payment_method': 'mock'
        }, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['payment_status'] == 'paid'
    
    def test_multi_store_splitting(self, buyer, product, vendor_product, api_client):
        """Test that checkout splits items by store"""
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        
        api_client.post('/orders/api/cart/items/', {
            'product_id': product.id, 'quantity': 1
        }, format='json')
        api_client.post('/orders/api/cart/items/', {
            'product_id': vendor_product.id, 'quantity': 2
        }, format='json')
        
        response = api_client.post('/orders/api/checkout/', {
            'shipping_address': {
                'first_name': 'Test', 'last_name': 'Buyer',
                'email': 'buyer@test.com', 'phone': '+1-555-BUYER',
                'address_line_1': '123 Test', 'city': 'Test', 'country': 'Kenya'
            },
            'payment_method': 'cod'
        }, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        order = Order.objects.get(order_number=response.data['order_number'])
        assert order.items.count() == 2
        
        stores = order.items.values_list('store', flat=True).distinct()
        assert len(stores) == 2


# ============================================================================
# Payment Tests
# ============================================================================

@pytest.mark.django_db
class TestPayment:
    """Payment functionality tests"""
    
    def test_mock_payment(self, buyer, product, api_client):
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        api_client.post('/orders/api/cart/items/', {
            'product_id': product.id, 'quantity': 1
        }, format='json')
        
        checkout_resp = api_client.post('/orders/api/checkout/', {
            'shipping_address': {
                'first_name': 'Test', 'last_name': 'Buyer',
                'email': 'buyer@test.com', 'phone': '+1-555-BUYER',
                'address_line_1': '123 Test', 'city': 'Test', 'country': 'Kenya'
            },
            'payment_method': 'cod'
        }, format='json')
        
        order_number = checkout_resp.data['order_number']
        response = api_client.post(f'/orders/api/{order_number}/pay-mock/', format='json')
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['payment_status'] == 'paid'
    
    def test_payment_record_created_via_endpoint(self, buyer, product, api_client):
        """Test that Payment record is created via mock payment endpoint"""
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        api_client.post('/orders/api/cart/items/', {
            'product_id': product.id, 'quantity': 1
        }, format='json')
        
        checkout_resp = api_client.post('/orders/api/checkout/', {
            'shipping_address': {
                'first_name': 'Test', 'last_name': 'Buyer',
                'email': 'buyer@test.com', 'phone': '+1-555-BUYER',
                'address_line_1': '123 Test', 'city': 'Test', 'country': 'Kenya'
            },
            'payment_method': 'cod'
        }, format='json')
        
        order_number = checkout_resp.data['order_number']
        
        # Trigger mock payment
        api_client.post(f'/orders/api/{order_number}/pay-mock/', format='json')
        
        order = Order.objects.get(order_number=order_number)
        assert Payment.objects.filter(order=order).exists()
        payment = Payment.objects.get(order=order)
        assert payment.provider == 'mock'


# ============================================================================
# Permission Tests
# ============================================================================

@pytest.mark.django_db
class TestPermissions:
    """Permission and access control tests"""
    
    def test_user_can_view_own_orders(self, buyer, product, api_client):
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        api_client.post('/orders/api/cart/items/', {
            'product_id': product.id, 'quantity': 1
        }, format='json')
        api_client.post('/orders/api/checkout/', {
            'shipping_address': {
                'first_name': 'Test', 'last_name': 'Buyer',
                'email': 'buyer@test.com', 'phone': '+1-555-BUYER',
                'address_line_1': '123 Test', 'city': 'Test', 'country': 'Kenya'
            },
            'payment_method': 'cod'
        }, format='json')
        
        response = api_client.get('/orders/api/orders/')
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) >= 1
    
    def test_user_cannot_view_other_orders(self, buyer, store_owner, product, api_client):
        """Test that user cannot view other users' orders"""
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        api_client.post('/orders/api/cart/items/', {
            'product_id': product.id, 'quantity': 1
        }, format='json')
        api_client.post('/orders/api/checkout/', {
            'shipping_address': {
                'first_name': 'Test', 'last_name': 'Buyer',
                'email': 'buyer@test.com', 'phone': '+1-555-BUYER',
                'address_line_1': '123 Test', 'city': 'Test', 'country': 'Kenya'
            },
            'payment_method': 'cod'
        }, format='json')
        
        order_number = Order.objects.filter(user=buyer).first().order_number
        
        api_client.force_authenticate(user=store_owner)
        response = api_client.get(f'/orders/api/{order_number}/')
        assert response.status_code in [status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND]
    
    def test_store_owner_endpoints_exist(self, store_owner, api_client):
        """Test that store owner endpoints are accessible"""
        api_client.force_authenticate(user=store_owner)
        # Test that the endpoint exists and returns a response (200 or 404/403 depending on data)
        response = api_client.get('/orders/api/store/items/')
        assert response.status_code in [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND, status.HTTP_403_FORBIDDEN]
    
    def test_store_owner_cannot_modify_other_store_items(self, store_owner, platform_admin, product, buyer, api_client):
        """Test store owner cannot modify other store's order items"""
        api_client.force_authenticate(user=buyer)
        api_client.get('/orders/api/cart/')
        api_client.post('/orders/api/cart/items/', {
            'product_id': product.id, 'quantity': 1
        }, format='json')
        api_client.post('/orders/api/checkout/', {
            'shipping_address': {
                'first_name': 'Test', 'last_name': 'Buyer',
                'email': 'buyer@test.com', 'phone': '+1-555-BUYER',
                'address_line_1': '123 Test', 'city': 'Test', 'country': 'Kenya'
            },
            'payment_method': 'cod'
        }, format='json')
        
        order = Order.objects.filter(user=buyer).first()
        order_item = order.items.first()
        
        api_client.force_authenticate(user=store_owner)
        response = api_client.patch(f'/orders/api/store/items/{order_item.id}/', {
            'store_notes': 'test'
        })
        # Should be denied (403 or 404)
        assert response.status_code in [status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND]


# ============================================================================
# Guest Checkout Tests
# ============================================================================

@pytest.mark.django_db
class TestGuestCheckout:
    """Guest checkout tests"""
    
    def test_guest_cart(self, product, api_client):
        response = api_client.get('/orders/api/guest/cart/')
        assert response.status_code == status.HTTP_200_OK
    
    def test_guest_add_to_cart(self, product, api_client):
        api_client.get('/orders/api/guest/cart/')
        response = api_client.post('/orders/api/guest/cart/', {
            'product_id': product.id, 'quantity': 3
        }, format='json')
        assert response.status_code == status.HTTP_201_CREATED
    
    def test_guest_checkout(self, product, api_client):
        api_client.get('/orders/api/guest/cart/')
        api_client.post('/orders/api/guest/cart/', {
            'product_id': product.id, 'quantity': 1
        }, format='json')
        
        response = api_client.post('/orders/api/guest/checkout/', {
            'guest_email': 'guest@example.com',
            'shipping_address': {
                'first_name': 'Guest', 'last_name': 'User',
                'email': 'guest@example.com', 'phone': '+1-555-GUEST',
                'address_line_1': '123 Guest St', 'city': 'Guest City', 'country': 'Kenya'
            },
            'payment_method': 'cod'
        }, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['guest_email'] == 'guest@example.com'
        assert response.data['user'] is None
