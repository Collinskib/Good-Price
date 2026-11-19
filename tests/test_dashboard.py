"""
Pytest tests for Store Owner Dashboard (Stage 5)

Tests cover:
- Store profile management (GET, PATCH with name change re-approval)
- Enhanced product management (pagination, sorting, low stock filter)
- Order management (list, detail, status update)
- Sales analytics (revenue, top products)
- Payout summary (stubbed calculations)
"""
import pytest
from decimal import Decimal
from datetime import date, timedelta
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status

from stores.models import Store
from catalog.models import Category, Product
from orders.models import Order, OrderItem, Address
from accounts.models import User

User = get_user_model()


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def store_owner():
    return User.objects.create_user(
        email='vendor@dashboard.com',
        username='dashboard_vendor',
        password='vendorpass123',
        roles=[User.Role.STORE_OWNER]
    )


@pytest.fixture
def vendor_store(store_owner):
    return Store.objects.create(
        owner=store_owner,
        name='Dashboard Vendor Store',
        slug='dashboard-vendor-store',
        description='Test store for dashboard',
        store_type=Store.StoreType.VENDOR,
        status=Store.Status.APPROVED,
        commission_rate=10,
        contact_email='vendor@dashboard.com',
        contact_phone='+1-555-DASHBOARD'
    )


@pytest.fixture
def category():
    return Category.objects.create(
        name='Dashboard Category',
        slug='dashboard-category',
        description='Test category'
    )


@pytest.fixture
def products(vendor_store, category):
    """Create multiple products for testing"""
    products = []
    
    # Product 1: In stock
    p1 = Product.objects.create(
        store=vendor_store,
        category=category,
        name='Dashboard Product 1',
        slug='dashboard-product-1',
        description='Product with good stock',
        base_price=Decimal('100.00'),
        stock_quantity=50
    )
    products.append(p1)
    
    # Product 2: Low stock
    p2 = Product.objects.create(
        store=vendor_store,
        category=category,
        name='Dashboard Product 2',
        slug='dashboard-product-2',
        description='Product with low stock',
        base_price=Decimal('150.00'),
        stock_quantity=3
    )
    products.append(p2)
    
    # Product 3: Out of stock
    p3 = Product.objects.create(
        store=vendor_store,
        category=category,
        name='Dashboard Product 3',
        slug='dashboard-product-3',
        description='Product out of stock',
        base_price=Decimal('200.00'),
        stock_quantity=0
    )
    products.append(p3)
    
    return products


@pytest.fixture
def buyer():
    return User.objects.create_user(
        email='dashboard_buyer@test.com',
        username='dashboard_buyer',
        password='buyerpass123',
        roles=[User.Role.BUYER]
    )


@pytest.fixture
def shipping_address(buyer):
    return Address.objects.create(
        user=buyer,
        first_name='Test',
        last_name='Buyer',
        email='dashboard_buyer@test.com',
        phone='+1-555-BUYER',
        address_line_1='123 Test Street',
        city='Test City',
        country='Kenya',
        address_type=Address.AddressType.SHIPPING
    )


@pytest.fixture
def paid_order(vendor_store, buyer, shipping_address, products):
    """Create a paid order with items from vendor store"""
    # Create order
    order = Order.objects.create(
        order_number='DASH-001',
        user=buyer,
        shipping_address=shipping_address,
        payment_method=Order.PaymentMethod.MOCK,
        payment_status=Order.PaymentStatus.PAID,
        payment_amount=Decimal('250.00'),
        subtotal=Decimal('250.00'),
        total=Decimal('250.00'),
        overall_status='delivered'
    )
    
    # Add order items
    OrderItem.objects.create(
        order=order,
        store=vendor_store,
        product=products[0],
        product_name='Dashboard Product 1',
        variant_name='',
        product_slug='dashboard-product-1',
        unit_price=Decimal('100.00'),
        quantity=2,
        total_price=Decimal('200.00'),
        status=OrderItem.Status.DELIVERED
    )
    
    OrderItem.objects.create(
        order=order,
        store=vendor_store,
        product=products[1],
        product_name='Dashboard Product 2',
        variant_name='',
        product_slug='dashboard-product-2',
        unit_price=Decimal('150.00'),
        quantity=1,
        total_price=Decimal('150.00'),
        status=OrderItem.Status.DELIVERED
    )
    
    return order


@pytest.fixture
def pending_order(vendor_store, buyer, shipping_address, products):
    """Create a pending order with items from vendor store"""
    order = Order.objects.create(
        order_number='DASH-002',
        user=buyer,
        shipping_address=shipping_address,
        payment_method=Order.PaymentMethod.COD,
        payment_status=Order.PaymentStatus.PENDING,
        payment_amount=Decimal('100.00'),
        subtotal=Decimal('100.00'),
        total=Decimal('100.00'),
        overall_status='pending'
    )
    
    OrderItem.objects.create(
        order=order,
        store=vendor_store,
        product=products[0],
        product_name='Dashboard Product 1',
        variant_name='',
        product_slug='dashboard-product-1',
        unit_price=Decimal('100.00'),
        quantity=1,
        total_price=Decimal('100.00'),
        status=OrderItem.Status.PENDING
    )
    
    return order


# ============================================================================
# Store Profile Management Tests
# ============================================================================

@pytest.mark.django_db
class TestStoreProfileManagement:
    """Tests for store profile management"""
    
    def test_get_store_profile(self, store_owner, vendor_store, api_client):
        """Test that store owner can view their store profile"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/profile/')
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['name'] == vendor_store.name
        assert response.data['description'] == vendor_store.description
        assert response.data['contact_email'] == vendor_store.contact_email
    
    def test_update_store_profile(self, store_owner, vendor_store, api_client):
        """Test that store owner can update their store profile"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.patch('/api/stores/dashboard/profile/', {
            'description': 'Updated description',
            'contact_phone': '+1-555-NEW'
        }, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['description'] == 'Updated description'
        assert response.data['contact_phone'] == '+1-555-NEW'
        
        # Verify database
        vendor_store.refresh_from_db()
        assert vendor_store.description == 'Updated description'
        assert vendor_store.contact_phone == '+1-555-NEW'
    
    def test_name_change_requires_reapproval(self, store_owner, vendor_store, api_client):
        """Test that changing store name sets status to PENDING"""
        api_client.force_authenticate(user=store_owner)
        
        # Verify store is initially approved
        assert vendor_store.status == Store.Status.APPROVED
        
        # Change the name
        response = api_client.patch('/api/stores/dashboard/profile/', {
            'name': 'New Store Name'
        }, format='json')
        
        assert response.status_code == status.HTTP_200_OK
        assert '_warning' in response.data
        assert 're-approval' in response.data['_warning']
        
        # Verify store status changed to pending
        vendor_store.refresh_from_db()
        assert vendor_store.status == Store.Status.PENDING
        assert vendor_store.name == 'New Store Name'


# ============================================================================
# Enhanced Product Management Tests
# ============================================================================

@pytest.mark.django_db
class TestEnhancedProductManagement:
    """Tests for product management with pagination, sorting, filters"""
    
    def test_list_own_products(self, store_owner, vendor_store, products, api_client):
        """Test that store owner can list their own products"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/products/')
        
        assert response.status_code == status.HTTP_200_OK
        assert 'results' in response.data
        assert len(response.data['results']) == 3  # All products we created
    
    def test_pagination(self, store_owner, vendor_store, products, api_client):
        """Test pagination of products"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/products/?page=1&page_size=2')
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['pagination']['page'] == 1
        assert response.data['pagination']['page_size'] == 2
        assert response.data['pagination']['total'] == 3
        assert len(response.data['results']) == 2
    
    def test_sort_by_name_asc(self, store_owner, vendor_store, products, api_client):
        """Test sorting products by name ascending"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/products/?sort_by=name&sort_order=asc')
        
        assert response.status_code == status.HTTP_200_OK
        names = [p['name'] for p in response.data['results']]
        assert names == sorted(names)
    
    def test_filter_in_stock(self, store_owner, vendor_store, products, api_client):
        """Test filtering by in_stock status"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/products/?in_stock=true')
        
        assert response.status_code == status.HTTP_200_OK
        # Should have 2 products with stock (50 and 3)
        assert len(response.data['results']) == 2
    
    def test_filter_low_stock(self, store_owner, vendor_store, products, api_client):
        """Test filtering by low stock (< 5)"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/products/?low_stock=true')
        
        assert response.status_code == status.HTTP_200_OK
        # Should have products with stock < 5 (product 2 with stock=3, product 3 with stock=0)
        assert len(response.data['results']) >= 1
        # All returned products should have stock < 5
        for product in response.data['results']:
            assert product['stock_quantity'] < 5
    
    def test_filter_out_of_stock(self, store_owner, vendor_store, products, api_client):
        """Test filtering by out of stock"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/products/?in_stock=false')
        
        assert response.status_code == status.HTTP_200_OK
        # Should have 1 product with stock=0
        assert len(response.data['results']) == 1
    
    def test_search_products(self, store_owner, vendor_store, products, api_client):
        """Test searching products"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/products/?search=Dashboard Product 1')
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data['results']) == 1
        assert response.data['results'][0]['name'] == 'Dashboard Product 1'


# ============================================================================
# Order Management Tests
# ============================================================================

@pytest.mark.django_db
class TestOrderManagement:
    """Tests for store owner order management"""
    
    def test_list_store_orders(self, store_owner, vendor_store, paid_order, api_client):
        """Test that store owner can list their store's orders"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/orders/')
        
        assert response.status_code == status.HTTP_200_OK
        assert 'results' in response.data
        # Should have 2 order items from the paid order
        assert len(response.data['results']) == 2
    
    def test_filter_orders_by_status(self, store_owner, vendor_store, paid_order, pending_order, api_client):
        """Test filtering orders by status"""
        api_client.force_authenticate(user=store_owner)
        
        # Filter by delivered status
        response = api_client.get('/api/stores/dashboard/orders/?status=delivered')
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data['results']) == 2  # Both items from paid order are delivered
    
    def test_get_order_item_detail(self, store_owner, vendor_store, paid_order, api_client):
        """Test getting details of a specific order item"""
        api_client.force_authenticate(user=store_owner)
        
        # Get first order item
        order_item = OrderItem.objects.filter(store=vendor_store).first()
        
        response = api_client.get(f'/api/stores/dashboard/orders/{order_item.id}/')
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['id'] == order_item.id
        assert 'order' in response.data
        assert 'product' in response.data
    
    def test_update_order_item_status(self, store_owner, vendor_store, pending_order, api_client):
        """Test updating order item status with tracking info"""
        api_client.force_authenticate(user=store_owner)
        
        # Get first order item from pending order
        order_item = OrderItem.objects.filter(
            store=vendor_store,
            order=pending_order
        ).first()
        
        assert order_item.status == OrderItem.Status.PENDING
        
        response = api_client.patch(
            f'/api/stores/dashboard/orders/{order_item.id}/status/',
            {
                'status': 'processing',
                'tracking_number': 'TRACK123',
                'carrier': 'Test Carrier',
                'store_notes': 'Processing order'
            },
            format='json'
        )
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['status'] == 'processing'
        assert response.data['tracking_number'] == 'TRACK123'
        
        # Verify database
        order_item.refresh_from_db()
        assert order_item.status == OrderItem.Status.PROCESSING
        assert order_item.tracking_number == 'TRACK123'
        assert order_item.carrier == 'Test Carrier'


# ============================================================================
# Sales Analytics Tests
# ============================================================================

@pytest.mark.django_db
class TestSalesAnalytics:
    """Tests for sales analytics with known values"""
    
    def test_analytics_basic(self, store_owner, vendor_store, paid_order, api_client):
        """Test basic analytics calculations"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/analytics/')
        
        assert response.status_code == status.HTTP_200_OK
        
        # Verify totals
        # paid_order has items totaling 200 + 150 = 350
        assert response.data['total_revenue'] in ['350.00', '350', 350]
        assert response.data['total_orders'] == 1
        assert response.data['total_items_sold'] == 3  # 2 + 1
    
    def test_analytics_top_products(self, store_owner, vendor_store, paid_order, api_client):
        """Test top products analytics"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/analytics/')
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data['top_products']) >= 1
        
        # Product 1 has revenue of 200, Product 2 has 150
        # So Product 1 should be first
        assert response.data['top_products'][0]['product_name'] == 'Dashboard Product 1'
        assert response.data['top_products'][0]['revenue'] in ['200.00', '200', 200]
    
    def test_analytics_daily_revenue(self, store_owner, vendor_store, paid_order, api_client):
        """Test daily revenue breakdown"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/analytics/?period=daily')
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data['daily_revenue']) >= 1
        
        # Should have revenue for today
        total_daily = sum(Decimal(str(r['total_revenue'])) for r in response.data['daily_revenue'])
        assert total_daily == Decimal('350.00')
    
    def test_analytics_average_order_value(self, store_owner, vendor_store, paid_order, api_client):
        """Test average order value calculation"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/analytics/')
        
        assert response.status_code == status.HTTP_200_OK
        # Average = 350 / 1 order = 350
        assert response.data['average_order_value'] in ['350.00', '350', 350]
    
    def test_analytics_with_fixture_data(self, store_owner, vendor_store, category, api_client):
        """Test analytics with explicitly created fixture data"""
        # Create products with known values
        p1 = Product.objects.create(
            store=vendor_store,
            category=category,
            name='Analytics Product A',
            slug='analytics-product-a',
            base_price=Decimal('50.00'),
            stock_quantity=100
        )
        p2 = Product.objects.create(
            store=vendor_store,
            category=category,
            name='Analytics Product B',
            slug='analytics-product-b',
            base_price=Decimal('75.00'),
            stock_quantity=100
        )
        
        # Create shipping address
        from orders.models import Address
        address = Address.objects.create(
            user=store_owner,
            first_name='Analytics',
            last_name='Test',
            email='analytics@test.com',
            phone='+1-555-TEST',
            address_line_1='123 Analytics St',
            city='Analytics City',
            country='Kenya',
            address_type=Address.AddressType.SHIPPING
        )
        
        # Create order 1 with 2 items of Product A (2 * 50 = 100)
        order1 = Order.objects.create(
            order_number='ANALYTICS-001',
            user=store_owner,
            shipping_address=address,
            payment_method=Order.PaymentMethod.MOCK,
            payment_status=Order.PaymentStatus.PAID,
            total=Decimal('100.00'),
            subtotal=Decimal('100.00')
        )
        OrderItem.objects.create(
            order=order1,
            store=vendor_store,
            product=p1,
            product_name='Analytics Product A',
            product_slug='analytics-product-a',
            unit_price=Decimal('50.00'),
            quantity=2,
            total_price=Decimal('100.00'),
            status=OrderItem.Status.DELIVERED
        )
        
        # Create order 2 with 1 item of Product B (1 * 75 = 75)
        order2 = Order.objects.create(
            order_number='ANALYTICS-002',
            user=store_owner,
            shipping_address=address,
            payment_method=Order.PaymentMethod.MOCK,
            payment_status=Order.PaymentStatus.PAID,
            total=Decimal('75.00'),
            subtotal=Decimal('75.00')
        )
        OrderItem.objects.create(
            order=order2,
            store=vendor_store,
            product=p2,
            product_name='Analytics Product B',
            product_slug='analytics-product-b',
            unit_price=Decimal('75.00'),
            quantity=1,
            total_price=Decimal('75.00'),
            status=OrderItem.Status.DELIVERED
        )
        
        api_client.force_authenticate(user=store_owner)
        response = api_client.get('/api/stores/dashboard/analytics/')
        
        assert response.status_code == status.HTTP_200_OK
        
        # Total revenue should be 100 + 75 = 175
        assert response.data['total_revenue'] in ['175.00', '175', 175]
        
        # Total orders should be 2
        assert response.data['total_orders'] == 2
        
        # Average order value should be 175 / 2 = 87.50
        assert response.data['average_order_value'] in ['87.50', '87.5', 87.5]
        
        # Top products: Product A (100) should be first, then Product B (75)
        assert len(response.data['top_products']) == 2
        assert response.data['top_products'][0]['product_name'] == 'Analytics Product A'
        assert response.data['top_products'][0]['revenue'] in ['100.00', '100', 100]
        assert response.data['top_products'][1]['product_name'] == 'Analytics Product B'
        assert response.data['top_products'][1]['revenue'] in ['75.00', '75', 75]


# ============================================================================
# Payout Summary Tests
# ============================================================================

@pytest.mark.django_db
class TestPayoutSummary:
    """Tests for payout summary (stubbed calculations)"""
    
    def test_payout_summary_basic(self, store_owner, vendor_store, paid_order, api_client):
        """Test basic payout summary calculations"""
        api_client.force_authenticate(user=store_owner)
        
        response = api_client.get('/api/stores/dashboard/payouts/summary/')
        
        assert response.status_code == status.HTTP_200_OK
        
        # Verify calculations
        # Total gross = 350.00
        assert response.data['total_gross'] in ['350.00', '350', 350]
        
        # Commission = 350 * 10% = 35.00
        assert response.data['commission_deducted'] in ['35.00', '35', 35]
        
        # Net balance = 350 - 35 = 315.00
        assert response.data['net_balance'] in ['315.00', '315', 315]
        
        # Pending balance = net balance (stubbed)
        assert response.data['pending_balance'] in ['315.00', '315', 315]
        
        # Paid out total = 0 (stubbed)
        assert response.data['paid_out_total'] in ['0', '0.00', 0]
        
        # Commission rate
        assert response.data['commission_rate'] in ['10', '10.00', 10]
        
        # Note should be present
        assert 'note' in response.data
        assert 'stubbed' in response.data['note']
    
    def test_payout_zero_commission(self, store_owner, vendor_store, api_client):
        """Test payout with 0% commission"""
        # Update the vendor store to have 0% commission
        vendor_store.commission_rate = 0
        vendor_store.save()
        
        # Create a paid order
        from orders.models import Address
        address = Address.objects.create(
            user=store_owner,
            first_name='Zero',
            last_name='Commission',
            email='zero@dashboard.com',
            phone='+1-555-ZERO',
            address_line_1='123 Zero St',
            city='Zero City',
            country='Kenya',
            address_type=Address.AddressType.SHIPPING
        )
        
        order = Order.objects.create(
            order_number='ZERO-001',
            user=store_owner,
            shipping_address=address,
            payment_method=Order.PaymentMethod.MOCK,
            payment_status=Order.PaymentStatus.PAID,
            total=Decimal('500.00'),
            subtotal=Decimal('500.00')
        )
        
        product = Product.objects.create(
            store=vendor_store,
            name='Zero Commission Product',
            slug='zero-commission-product',
            base_price=Decimal('500.00'),
            stock_quantity=100
        )
        
        OrderItem.objects.create(
            order=order,
            store=vendor_store,
            product=product,
            product_name='Zero Commission Product',
            product_slug='zero-commission-product',
            unit_price=Decimal('500.00'),
            quantity=1,
            total_price=Decimal('500.00'),
            status=OrderItem.Status.DELIVERED
        )
        
        api_client.force_authenticate(user=store_owner)
        response = api_client.get('/api/stores/dashboard/payouts/summary/')
        
        assert response.status_code == status.HTTP_200_OK
        
        # Total gross = 500.00
        assert response.data['total_gross'] in ['500.00', '500', 500]
        
        # Commission = 500 * 0% = 0
        assert response.data['commission_deducted'] in ['0', '0.00', 0]
        
        # Net balance = 500 - 0 = 500
        assert response.data['net_balance'] in ['500.00', '500', 500]
        
        # Commission rate
        assert response.data['commission_rate'] in ['0', '0.00', 0]


# ============================================================================
# Permission Tests
# ============================================================================

@pytest.mark.django_db
class TestDashboardPermissions:
    """Tests for dashboard permission checks"""
    
    def test_only_store_owner_can_access_profile(self, store_owner, vendor_store, api_client):
        """Test that only store owner can access their profile"""
        # Create a non-store-owner user
        other_user = User.objects.create_user(
            email='other@test.com',
            username='other_user',
            password='otherpass123',
            roles=[User.Role.BUYER]
        )
        
        api_client.force_authenticate(user=other_user)
        response = api_client.get('/api/stores/dashboard/profile/')
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
    
    def test_store_owner_can_access_dashboard(self, store_owner, vendor_store, api_client):
        """Test that store owner can access dashboard endpoints"""
        api_client.force_authenticate(user=store_owner)
        
        # Test all dashboard endpoints
        endpoints = [
            '/api/stores/dashboard/profile/',
            '/api/stores/dashboard/products/',
            '/api/stores/dashboard/orders/',
            '/api/stores/dashboard/analytics/',
            '/api/stores/dashboard/payouts/summary/',
        ]
        
        for endpoint in endpoints:
            response = api_client.get(endpoint)
            # Should be 200 or 404 (if no data)
            assert response.status_code in [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND], \
                f"Failed for {endpoint}: {response.status_code}"
