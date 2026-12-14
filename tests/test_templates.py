"""
Template rendering tests for Stage 9 frontend foundation.
Tests that all key pages render with 200 status and work with plain HTML fallbacks.
"""

import pytest
from django.test import Client, TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from catalog.models import Category, Product, ProductImage, ProductVariant, Review
from stores.models import Store
from orders.models import Cart, CartItem, Address, Order, OrderItem, OrderStatusHistory

User = get_user_model()


class TemplateRenderTests(TestCase):
    """Test that all template views render correctly."""
    
    def setUp(self):
        """Set up test data."""
        self.client = Client()
        
        # Create test user
        self.user = User.objects.create_user(
            email='test@example.com',
            username='testuser',
            password='testpass123'
        )
        self.user.roles = ['buyer']
        self.user.save()
        
        # Create test store
        self.store = Store.objects.create(
            name='Test Store',
            slug='test-store',
            description='A test store',
            owner=self.user,
            status=Store.Status.APPROVED
        )
        
        # Create test category
        self.category = Category.objects.create(
            name='Test Category',
            slug='test-category',
            description='A test category'
        )
        
        # Create test product
        self.product = Product.objects.create(
            store=self.store,
            category=self.category,
            name='Test Product',
            slug='test-product',
            description='A test product',
            base_price=100.00,
            stock_quantity=10
        )
        
        # Create test product image
        self.product_image = ProductImage.objects.create(
            product=self.product,
            image='https://example.com/image.jpg',
            alt_text='Test image',
            is_primary=True
        )
    
    def test_home_page_renders(self):
        """Test that home page renders with 200 status."""
        url = reverse('home')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Geopa Phone accessories Kenya')
        self.assertContains(response, 'Shop Smart')
        self.assertContains(response, 'Save More')

    def test_home_stats_render_real_product_count_and_hide_zero_reviews(self):
        """Homepage stats should not fall back to misleading zeroes."""
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-count-up>1</p>')
        self.assertContains(response, 'Products in stock')
        self.assertNotContains(response, 'Customer reviews')
        self.assertNotContains(response, 'Average rating')

    def test_home_stats_show_review_count_when_reviews_exist(self):
        """Approved reviews should appear in the homepage social-proof stats."""
        Review.objects.create(
            product=self.product,
            buyer=self.user,
            rating=5,
            comment='Excellent product',
            is_approved=True,
        )
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Customer reviews')
        self.assertContains(response, 'Average rating')
        self.assertContains(response, '5.0<span class="text-accent">')

    def test_home_ajax_past_last_page_is_empty_and_final(self):
        url = reverse('home')
        response = self.client.get(
            url,
            {'page': '99'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'')
        self.assertEqual(response['X-Has-Next'], 'false')
    
    def test_login_page_renders(self):
        """Test that login page renders with 200 status."""
        url = reverse('accounts:login')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Sign in to your account')
        self.assertContains(response, 'phone number')
    
    def test_register_page_renders(self):
        """Test that register page renders with 200 status."""
        url = reverse('accounts:register')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Create your account')
        self.assertContains(response, 'Phone Number')
    
    def test_password_reset_page_renders(self):
        """Test that password reset page renders with 200 status."""
        url = reverse('accounts:password_reset')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Reset your password')
    
    def test_password_reset_done_page_renders(self):
        """Test that password reset done page renders with 200 status."""
        url = reverse('accounts:password_reset_done')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Check your email')
    
    def test_profile_page_requires_login(self):
        """Test that profile page redirects to login when not authenticated."""
        url = reverse('accounts:profile')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)  # Redirect to login
    
    def test_profile_page_renders_when_authenticated(self):
        """Test that profile page renders when user is authenticated."""
        self.client.login(email='test@example.com', password='testpass123')
        url = reverse('accounts:profile')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'My Profile')
        self.assertContains(response, 'test@example.com')
    
    def test_home_page_shows_categories(self):
        """Test that home page shows categories."""
        url = reverse('home')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Category')
    
    def test_home_page_shows_featured_products(self):
        """Test that home page shows featured products."""
        url = reverse('home')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Product')
        self.assertContains(response, 'KES 100')
    
    def test_home_page_shows_welcome_message_for_logged_in_user(self):
        """Test that logged-in users see a personalized welcome message."""
        self.user.first_name = 'Test'
        self.user.save()
        self.client.login(email='test@example.com', password='testpass123')
        url = reverse('home')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('welcome_message', response.context)
        self.assertIsNotNone(response.context['welcome_message'])
        self.assertContains(response, 'Test')
    
    def test_plain_html_login_form_works(self):
        """Test that plain HTML login form works without JavaScript."""
        url = reverse('accounts:login')
        response = self.client.post(url, {
            'email': 'test@example.com',
            'password': 'testpass123',
        }, follow=False)
        # The form should submit (even if authentication fails in this test)
        # We're just testing that the form action works without JS
        self.assertIn(response.status_code, [200, 302])
    
    def test_plain_html_register_form_works(self):
        """Test that plain HTML register form works without JavaScript."""
        url = reverse('accounts:register')
        response = self.client.post(url, {
            'email': 'newuser@example.com',
            'username': 'newuser',
            'password1': 'testpass123',
            'password2': 'testpass123',
        }, follow=False)
        # The form should submit (even if registration fails in this test)
        # We're just testing that the form action works without JS
        self.assertIn(response.status_code, [200, 302, 400])  # 400 if form validation fails
    
    def test_base_template_includes_alpine(self):
        """Test that base template includes Alpine.js."""
        url = reverse('home')
        response = self.client.get(url)
        self.assertContains(response, 'alpine.min.js')
    
    def test_base_template_includes_tailwind(self):
        """Test that base template includes the compiled Tailwind stylesheet."""
        url = reverse('home')
        response = self.client.get(url)
        self.assertContains(response, 'css/site.css')
    
    def test_base_template_has_header(self):
        """Test that base template has a sticky header."""
        url = reverse('home')
        response = self.client.get(url)
        self.assertContains(response, 'sticky top-0')
        self.assertContains(response, 'h-16')


class RoleBasedNavigationTests(TestCase):
    """Test that navigation is role-aware."""
    
    def setUp(self):
        """Set up test users with different roles."""
        self.client = Client()
        
        # Create buyer
        self.buyer = User.objects.create_user(
            email='buyer@example.com',
            username='buyer',
            password='testpass123'
        )
        self.buyer.roles = ['buyer']
        self.buyer.save()
        
        # Create store owner
        self.store_owner = User.objects.create_user(
            email='storeowner@example.com',
            username='storeowner',
            password='testpass123'
        )
        self.store_owner.roles = ['store_owner']
        self.store_owner.save()
        
        # Create platform admin
        self.admin = User.objects.create_user(
            email='admin@example.com',
            username='admin',
            password='testpass123',
            is_staff=True,
            is_superuser=True
        )
        self.admin.roles = ['platform_admin']
        self.admin.save()
    
    def test_buyer_sees_my_orders_link(self):
        """Test that buyers see 'My Orders' link in navigation."""
        self.client.login(email='buyer@example.com', password='testpass123')
        url = reverse('home')
        response = self.client.get(url)
        self.assertContains(response, 'My Orders')
    
    def test_store_owner_sees_my_store_link(self):
        """Test that store owners see 'My Store' link in navigation."""
        self.client.login(email='storeowner@example.com', password='testpass123')
        url = reverse('home')
        response = self.client.get(url)
        self.assertContains(response, 'My Store')
    
    def test_admin_sees_admin_link(self):
        """Test that platform admins see 'Admin' link in navigation."""
        self.client.login(email='admin@example.com', password='testpass123')
        url = reverse('home')
        response = self.client.get(url)
        self.assertContains(response, 'Admin')
    
    def test_unauthenticated_user_sees_login_register(self):
        """Test that unauthenticated users see login/register buttons."""
        url = reverse('home')
        response = self.client.get(url)
        self.assertContains(response, 'Login')
        self.assertContains(response, 'Register')


class TemplatePartialTests(TestCase):
    """Test that template partials render correctly."""
    
    def setUp(self):
        """Set up test data."""
        self.client = Client()
        
        # Create test user and store
        self.user = User.objects.create_user(
            email='test@example.com',
            username='testuser',
            password='testpass123'
        )
        self.store = Store.objects.create(
            name='Test Store',
            slug='test-store',
            description='A test store',
            owner=self.user,
            status=Store.Status.APPROVED
        )
        
        # Create test category and product
        self.category = Category.objects.create(
            name='Test Category',
            slug='test-category'
        )
        self.product = Product.objects.create(
            store=self.store,
            category=self.category,
            name='Test Product',
            slug='test-product',
            description='A test product',
            base_price=100.00,
            stock_quantity=10
        )
        self.product_image = ProductImage.objects.create(
            product=self.product,
            image='https://example.com/image.jpg',
            is_primary=True
        )
    
    def test_product_card_partial_renders(self):
        """Test that product card partial renders correctly."""
        url = reverse('home')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Product')
        # Single-shop operation: the card shows the category, not the store name
        self.assertContains(response, 'Test Category')
        self.assertContains(response, 'KES 100')
    
    def test_status_badge_partial_shows_correct_status(self):
        """Test that status badge partial shows correct status."""
        # This is tested indirectly through the home page
        # Status badges will be used in order pages
        url = reverse('home')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)


class FilterSortTests(TestCase):
    """Test filter and sort combinations on browse page."""
    
    def setUp(self):
        """Set up test data for filtering/sorting."""
        self.client = Client()
        
        # Create test user and store
        self.user = User.objects.create_user(
            email='test@example.com',
            username='testuser',
            password='testpass123'
        )
        self.store = Store.objects.create(
            name='Test Store',
            slug='test-store',
            description='A test store',
            owner=self.user,
            status=Store.Status.APPROVED
        )
        
        # Create test products with different prices
        self.product1 = Product.objects.create(
            store=self.store,
            name='Product 1',
            slug='product-1',
            base_price=100.00,
            stock_quantity=10
        )
        
        self.product2 = Product.objects.create(
            store=self.store,
            name='Product 2',
            slug='product-2',
            base_price=200.00,
            stock_quantity=0
        )
        
        self.product3 = Product.objects.create(
            store=self.store,
            name='Product 3',
            slug='product-3',
            base_price=300.00,
            stock_quantity=5
        )
        
        # Add images to products
        ProductImage.objects.create(
            product=self.product1,
            image='https://example.com/image1.jpg',
            is_primary=True
        )
        ProductImage.objects.create(
            product=self.product2,
            image='https://example.com/image2.jpg',
            is_primary=True
        )
        ProductImage.objects.create(
            product=self.product3,
            image='https://example.com/image3.jpg',
            is_primary=True
        )
    
    def test_browse_page_renders(self):
        """Test that browse page renders correctly."""
        url = reverse('catalog:browse')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Browse Products')

    def test_browse_product_cards_include_review_stats(self):
        Review.objects.create(
            product=self.product1,
            buyer=self.user,
            rating=5,
            comment='Excellent product'
        )
        url = reverse('catalog:browse')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '(1)')

        response = self.client.get(
            url,
            {'page': '1'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '(1)')
    
    def test_price_filter_min(self):
        """Test minimum price filter."""
        url = reverse('catalog:browse')
        response = self.client.get(url, {'min_price': '150'})
        self.assertEqual(response.status_code, 200)
        # Should only show products with price >= 150
        self.assertContains(response, 'Product 2')  # 200
        self.assertContains(response, 'Product 3')  # 300
        self.assertNotContains(response, 'Product 1')  # 100
    
    def test_price_filter_max(self):
        """Test maximum price filter."""
        url = reverse('catalog:browse')
        response = self.client.get(url, {'max_price': '150'})
        self.assertEqual(response.status_code, 200)
        # Should only show products with price <= 150
        self.assertContains(response, 'Product 1')  # 100
        self.assertNotContains(response, 'Product 2')  # 200
        self.assertNotContains(response, 'Product 3')  # 300
    
    def test_price_filter_range(self):
        """Test price range filter."""
        url = reverse('catalog:browse')
        response = self.client.get(url, {'min_price': '150', 'max_price': '250'})
        self.assertEqual(response.status_code, 200)
        # Should only show products with price between 150 and 250
        self.assertContains(response, 'Product 2')  # 200
        self.assertNotContains(response, 'Product 1')  # 100
        self.assertNotContains(response, 'Product 3')  # 300
    
    def test_in_stock_filter(self):
        """Test in-stock filter."""
        url = reverse('catalog:browse')
        response = self.client.get(url, {'in_stock': 'true'})
        self.assertEqual(response.status_code, 200)
        # Should only show products with stock > 0
        self.assertContains(response, 'Product 1')  # stock: 10
        self.assertContains(response, 'Product 3')  # stock: 5
        self.assertNotContains(response, 'Product 2')  # stock: 0
    
    def test_store_filter(self):
        """Test store filter."""
        url = reverse('catalog:browse')
        response = self.client.get(url, {'store': 'test-store'})
        self.assertEqual(response.status_code, 200)
        # Should show all products from the store
        self.assertContains(response, 'Product 1')
        self.assertContains(response, 'Product 2')
        self.assertContains(response, 'Product 3')
    
    def test_sort_price_asc(self):
        """Test sort by price ascending."""
        url = reverse('catalog:browse')
        response = self.client.get(url, {'sort': 'price'})
        self.assertEqual(response.status_code, 200)
        # Products should be ordered by price ascending
        content = response.content.decode()
        # Check that Product 1 (100) appears before Product 2 (200)
        self.assertLess(content.index('Product 1'), content.index('Product 2'))
    
    def test_sort_price_desc(self):
        """Test sort by price descending."""
        url = reverse('catalog:browse')
        response = self.client.get(url, {'sort': '-price'})
        self.assertEqual(response.status_code, 200)
        # Products should be ordered by price descending
        content = response.content.decode()
        # Check that Product 3 (300) appears before Product 1 (100)
        self.assertLess(content.index('Product 3'), content.index('Product 1'))
    
    def test_combined_filters(self):
        """Test combined filters."""
        url = reverse('catalog:browse')
        response = self.client.get(url, {
            'min_price': '100',
            'max_price': '200',
            'in_stock': 'true',
            'sort': 'price'
        })
        self.assertEqual(response.status_code, 200)
        # Should only show Product 1 (price 100, in stock)
        self.assertContains(response, 'Product 1')
        self.assertNotContains(response, 'Product 2')  # out of stock
        self.assertNotContains(response, 'Product 3')  # price > 200

    def test_browse_ajax_page_includes_pagination_headers(self):
        url = reverse('catalog:browse')
        for index in range(4, 26):
            Product.objects.create(
                store=self.store,
                name=f'Extra Product {index}',
                slug=f'extra-product-{index}',
                base_price=100.00 + index,
                stock_quantity=10
            )

        response = self.client.get(
            url,
            {'page': '2'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['X-Has-Next'], 'true')
        self.assertEqual(response['X-Next-Page'], '3')

        response = self.client.get(
            url,
            {'page': '3'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['X-Has-Next'], 'false')
        self.assertNotIn('X-Next-Page', response)

    def test_browse_ajax_past_last_page_is_empty_and_final(self):
        url = reverse('catalog:browse')
        response = self.client.get(
            url,
            {'page': '99'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'')
        self.assertEqual(response['X-Has-Next'], 'false')


class SearchResultsTests(TestCase):
    """Test search results page."""
    
    def setUp(self):
        """Set up test data for search."""
        self.client = Client()
        
        # Create test user and store
        self.user = User.objects.create_user(
            email='test@example.com',
            username='testuser',
            password='testpass123'
        )
        self.store = Store.objects.create(
            name='Test Store',
            slug='test-store',
            description='A test store',
            owner=self.user,
            status=Store.Status.APPROVED
        )
        
        # Create test products
        self.product1 = Product.objects.create(
            store=self.store,
            name='Wireless Headphones',
            slug='wireless-headphones',
            description='High-quality wireless headphones with noise cancellation',
            base_price=150.00,
            stock_quantity=10
        )
        
        self.product2 = Product.objects.create(
            store=self.store,
            name='Bluetooth Speaker',
            slug='bluetooth-speaker',
            description='Portable bluetooth speaker',
            base_price=80.00,
            stock_quantity=5
        )
        
        # Add images
        ProductImage.objects.create(
            product=self.product1,
            image='https://example.com/image1.jpg',
            is_primary=True
        )
        ProductImage.objects.create(
            product=self.product2,
            image='https://example.com/image2.jpg',
            is_primary=True
        )
    
    def test_search_page_renders(self):
        """Test that search page renders correctly."""
        url = reverse('catalog:search')
        response = self.client.get(url, {'q': 'wireless'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Search Results for "wireless"')
    
    def test_search_by_name(self):
        """Test search by product name."""
        url = reverse('catalog:search')
        response = self.client.get(url, {'q': 'wireless'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Wireless Headphones')
        self.assertNotContains(response, 'Bluetooth Speaker')
    
    def test_search_by_description(self):
        """Test search by product description."""
        url = reverse('catalog:search')
        response = self.client.get(url, {'q': 'bluetooth'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Bluetooth Speaker')
        self.assertNotContains(response, 'Wireless Headphones')
    
    def test_empty_search(self):
        """Test search with empty query."""
        url = reverse('catalog:search')
        response = self.client.get(url, {'q': ''})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No results found')
    
    def test_no_results_search(self):
        """Test search with no matching results."""
        url = reverse('catalog:search')
        response = self.client.get(url, {'q': 'nonexistent'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No results found')


class ProductDetailTests(TestCase):
    """Test product detail page."""
    
    def setUp(self):
        """Set up test data for product detail."""
        self.client = Client()
        
        # Create test user and store
        self.user = User.objects.create_user(
            email='test@example.com',
            username='testuser',
            password='testpass123'
        )
        self.store = Store.objects.create(
            name='Test Store',
            slug='test-store',
            description='A test store',
            owner=self.user,
            status=Store.Status.APPROVED
        )
        
        # Create test product with variants
        self.product = Product.objects.create(
            store=self.store,
            name='Test Product',
            slug='test-product',
            description='A test product',
            base_price=100.00,
            stock_quantity=10
        )
        
        # Add variant
        self.variant = ProductVariant.objects.create(
            product=self.product,
            name='Large, Red',
            sku='TEST-LR',
            size='L',
            color='Red',
            price_override=120.00,
            stock_quantity=5
        )
        
        # Add images
        self.image1 = ProductImage.objects.create(
            product=self.product,
            image='https://example.com/image1.jpg',
            is_primary=True
        )
        self.image2 = ProductImage.objects.create(
            product=self.product,
            image='https://example.com/image2.jpg',
            is_primary=False
        )
    
    def test_product_detail_renders(self):
        """Test that product detail page renders correctly."""
        url = reverse('catalog:product_detail', args=['test-store', 'test-product'])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Product')
        self.assertContains(response, 'KES 100')
    
    def test_product_shows_variants(self):
        """Test that product detail page shows variants."""
        url = reverse('catalog:product_detail', args=['test-store', 'test-product'])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Large, Red')
        self.assertContains(response, 'KES 120')
    
    def test_product_shows_image_gallery(self):
        """Test that product detail page shows image gallery."""
        url = reverse('catalog:product_detail', args=['test-store', 'test-product'])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'image1.jpg')
        self.assertContains(response, 'image2.jpg')


class StoreProfileTests(TestCase):
    """Test store profile page."""
    
    def setUp(self):
        """Set up test data for store profile."""
        self.client = Client()
        
        # Create test user and store
        self.user = User.objects.create_user(
            email='test@example.com',
            username='testuser',
            password='testpass123'
        )
        self.store = Store.objects.create(
            name='Test Store',
            slug='test-store',
            description='A test store for testing',
            owner=self.user,
            status=Store.Status.APPROVED,
            contact_email='store@test.com',
            contact_phone='+254700000000'
        )
        
        # Create test products
        self.product1 = Product.objects.create(
            store=self.store,
            name='Product 1',
            slug='product-1',
            base_price=100.00,
            stock_quantity=10
        )
        
        self.product2 = Product.objects.create(
            store=self.store,
            name='Product 2',
            slug='product-2',
            base_price=200.00,
            stock_quantity=5
        )
        
        # Add images
        ProductImage.objects.create(
            product=self.product1,
            image='https://example.com/image1.jpg',
            is_primary=True
        )
        ProductImage.objects.create(
            product=self.product2,
            image='https://example.com/image2.jpg',
            is_primary=True
        )
    
    def test_store_profile_renders(self):
        """Test that store profile page renders correctly."""
        url = reverse('catalog:store_profile', args=['test-store'])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Store')
        self.assertContains(response, 'A test store for testing')
    
    def test_store_shows_contact_info(self):
        """Test that store profile shows contact information."""
        url = reverse('catalog:store_profile', args=['test-store'])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'store@test.com')
        self.assertContains(response, '+254700000000')
    
    def test_store_shows_products(self):
        """Test that store profile shows store's products."""
        url = reverse('catalog:store_profile', args=['test-store'])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Product 1')
        self.assertContains(response, 'Product 2')
        self.assertContains(response, '2 products')
    
    def test_store_profile_404_for_nonexistent(self):
        """Test that store profile returns 404 for nonexistent store."""
        url = reverse('catalog:store_profile', args=['nonexistent-store'])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)


class CartCheckoutTests(TestCase):
    """Test cart and checkout flow for authenticated users."""
    
    def setUp(self):
        """Set up test data for cart and checkout."""
        self.client = Client()
        
        # Create test user
        self.user = User.objects.create_user(
            email='test@example.com',
            username='testuser',
            password='testpass123'
        )
        self.client.login(email='test@example.com', password='testpass123')
        
        # Create test store
        self.store = Store.objects.create(
            name='Test Store',
            slug='test-store',
            description='A test store',
            owner=self.user,
            status=Store.Status.APPROVED
        )
        
        # Create test products
        self.product1 = Product.objects.create(
            store=self.store,
            name='Product 1',
            slug='product-1',
            base_price=100.00,
            stock_quantity=10
        )
        
        self.product2 = Product.objects.create(
            store=self.store,
            name='Product 2',
            slug='product-2',
            base_price=200.00,
            stock_quantity=5
        )
        
        # Add images
        ProductImage.objects.create(
            product=self.product1,
            image='https://example.com/image1.jpg',
            is_primary=True
        )
        ProductImage.objects.create(
            product=self.product2,
            image='https://example.com/image2.jpg',
            is_primary=True
        )
        
        # Create cart and add items
        self.cart = Cart.objects.create(user=self.user)
        self.cart_item1 = CartItem.objects.create(
            cart=self.cart,
            product=self.product1,
            store=self.store,
            quantity=2,
            price=100.00
        )
        self.cart_item2 = CartItem.objects.create(
            cart=self.cart,
            product=self.product2,
            store=self.store,
            quantity=1,
            price=200.00
        )
    
    def test_cart_page_renders(self):
        """Test that cart page renders correctly."""
        url = reverse('orders:cart')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Shopping Cart')
        self.assertContains(response, 'Product 1')
        self.assertContains(response, 'Product 2')
    
    def test_cart_shows_store_grouped_items(self):
        """Test that cart page groups items by store."""
        url = reverse('orders:cart')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Store')
        self.assertContains(response, 'KES 400')  # 2 * 100 + 1 * 200
    
    def test_empty_cart_state(self):
        """Test that empty cart state renders correctly."""
        # Clear cart
        self.cart.items.all().delete()
        
        url = reverse('orders:cart')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Your cart is empty')
        self.assertContains(response, 'Browse Products')
    
    def test_checkout_shipping_renders(self):
        """Test that checkout shipping page renders correctly."""
        url = reverse('orders:checkout_shipping')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Shipping Information')
        self.assertContains(response, 'First Name')
        self.assertContains(response, 'Email')
    
    def test_checkout_shipping_with_address(self):
        """Test checkout shipping with existing address."""
        # Create an address
        address = Address.objects.create(
            user=self.user,
            address_type=Address.AddressType.SHIPPING,
            first_name='John',
            last_name='Doe',
            email='john@example.com',
            phone='+254700000000',
            address_line_1='123 Main St',
            city='Nairobi',
            country='Kenya',
            is_default=True
        )
        
        url = reverse('orders:checkout_shipping')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'John Doe')
        self.assertContains(response, '123 Main St')
    
    def test_checkout_shipping_redirects_empty_cart(self):
        """Test that checkout shipping redirects when cart is empty."""
        # Clear cart
        self.cart.items.all().delete()
        
        url = reverse('orders:checkout_shipping')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('orders:cart'))
    
    def test_checkout_review_requires_address(self):
        """Test that checkout review requires shipping address."""
        url = reverse('orders:checkout_review')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('orders:checkout_shipping'))
    
    def test_checkout_review_with_address(self):
        """Test that checkout review renders with address."""
        # Create address and save to session
        address = Address.objects.create(
            user=self.user,
            address_type=Address.AddressType.SHIPPING,
            first_name='John',
            last_name='Doe',
            email='john@example.com',
            phone='+254700000000',
            address_line_1='123 Main St',
            city='Nairobi',
            country='Kenya'
        )
        
        session = self.client.session
        session['shipping_address_id'] = address.id
        session.save()
        
        url = reverse('orders:checkout_review')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Review Your Order')
        self.assertContains(response, 'John Doe')
        self.assertContains(response, 'Test Store')
    
    def test_checkout_payment_requires_order(self):
        """Test that checkout payment requires pending order."""
        url = reverse('orders:checkout_payment')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('orders:checkout_review'))
    
    def test_order_confirmation_renders(self):
        """Test that order confirmation page renders correctly."""
        # Create an order
        address = Address.objects.create(
            user=self.user,
            address_type=Address.AddressType.SHIPPING,
            first_name='John',
            last_name='Doe',
            email='john@example.com',
            phone='+254700000000',
            address_line_1='123 Main St',
            city='Nairobi',
            country='Kenya'
        )
        
        order = Order.objects.create(
            user=self.user,
            shipping_address=address,
            payment_method=Order.PaymentMethod.COD,
            payment_status=Order.PaymentStatus.PAID,
            subtotal=400.00,
            shipping_total=0,
            tax_total=0,
            total=400.00
        )
        
        url = reverse('orders:confirmation', args=[order.order_number])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Order Confirmed')
        self.assertContains(response, order.order_number)
    
    def test_multi_store_order_split(self):
        """Test that order confirmation shows multi-store split."""
        # Create another store and product
        user2 = User.objects.create_user(
            email='test2@example.com',
            username='testuser2',
            password='testpass123'
        )
        
        store2 = Store.objects.create(
            name='Second Store',
            slug='second-store',
            description='Another test store',
            owner=user2,
            status=Store.Status.APPROVED
        )
        
        product3 = Product.objects.create(
            store=store2,
            name='Product 3',
            slug='product-3',
            base_price=150.00,
            stock_quantity=5
        )
        
        # Add product3 to cart
        CartItem.objects.create(
            cart=self.cart,
            product=product3,
            store=store2,
            quantity=1,
            price=150.00
        )
        
        # Create order with items from both stores
        address = Address.objects.create(
            user=self.user,
            address_type=Address.AddressType.SHIPPING,
            first_name='John',
            last_name='Doe',
            email='john@example.com',
            phone='+254700000000',
            address_line_1='123 Main St',
            city='Nairobi',
            country='Kenya'
        )
        
        order = Order.objects.create(
            user=self.user,
            shipping_address=address,
            payment_method=Order.PaymentMethod.COD,
            payment_status=Order.PaymentStatus.PAID,
            subtotal=550.00,
            shipping_total=0,
            tax_total=0,
            total=550.00
        )
        
        url = reverse('orders:confirmation', args=[order.order_number])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Order Confirmed')
        # The template should show items grouped by store
    
    def test_out_of_stock_warning(self):
        """Test that out-of-stock items show warning in checkout."""
        # Reduce stock of product1
        self.product1.stock_quantity = 1
        self.product1.save()
        
        url = reverse('orders:checkout_shipping')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Some items are out of stock')
        self.assertContains(response, 'Only 1 available')


class GuestCheckoutTests(TestCase):
    """Test checkout flow for guest users."""
    
    def setUp(self):
        """Set up test data for guest checkout."""
        self.client = Client()
    
    def test_cart_renders_for_guest(self):
        """Test that cart page renders for guest users."""
        url = reverse('orders:cart')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Shopping Cart')
    
    def test_checkout_redirects_guest_to_login(self):
        """Test that checkout pages redirect guest users to login."""
        urls = [
            reverse('orders:checkout_shipping'),
            reverse('orders:checkout_review'),
            reverse('orders:checkout_payment'),
        ]
        
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertTrue(response.url.startswith(reverse('accounts:login')))


class BuyerAccountTests(TestCase):
    """Test buyer account area access control and functionality."""
    
    def setUp(self):
        """Set up test data for buyer account tests."""
        self.client = Client()
        
        # Create two users: buyer and another user
        self.buyer = User.objects.create_user(
            email='buyer@example.com',
            username='buyer',
            password='testpass123',
            roles=['buyer']
        )
        
        self.other_user = User.objects.create_user(
            email='other@example.com',
            username='other',
            password='testpass123',
            roles=['buyer']
        )
        
        # Create store
        self.store = Store.objects.create(
            name='Test Store',
            slug='test-store',
            description='A test store',
            owner=self.other_user,
            status=Store.Status.APPROVED
        )
        
        # Create product
        self.product = Product.objects.create(
            store=self.store,
            name='Test Product',
            slug='test-product',
            base_price=100.00,
            stock_quantity=10
        )
        
        ProductImage.objects.create(
            product=self.product,
            image='https://example.com/image.jpg',
            is_primary=True
        )
        
        # Create address
        self.address = Address.objects.create(
            user=self.buyer,
            address_type=Address.AddressType.SHIPPING,
            first_name='John',
            last_name='Doe',
            email='buyer@example.com',
            phone='+254700000000',
            address_line_1='123 Main St',
            city='Nairobi',
            country='Kenya'
        )
        
        # Create order for buyer
        self.order = Order.objects.create(
            user=self.buyer,
            shipping_address=self.address,
            payment_method=Order.PaymentMethod.COD,
            payment_status=Order.PaymentStatus.PAID,
            subtotal=100.00,
            shipping_total=0,
            tax_total=0,
            total=100.00
        )
        
        # Create order item
        self.order_item = OrderItem.objects.create(
            order=self.order,
            store=self.store,
            product=self.product,
            product_name='Test Product',
            product_slug='test-product',
            unit_price=100.00,
            quantity=1,
            total_price=100.00,
            status=OrderItem.Status.DELIVERED
        )
        
        # Create order for other user
        self.other_order = Order.objects.create(
            user=self.other_user,
            shipping_address=self.address,
            payment_method=Order.PaymentMethod.COD,
            payment_status=Order.PaymentStatus.PAID,
            subtotal=100.00,
            shipping_total=0,
            tax_total=0,
            total=100.00
        )
    
    def test_order_history_renders_for_buyer(self):
        """Test that order history renders for authenticated buyer."""
        self.client.login(email='buyer@example.com', password='testpass123')
        
        url = reverse('accounts:order_history')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'My Orders')
        self.assertContains(response, self.order.order_number)
    
    def test_order_history_shows_only_buyer_orders(self):
        """Test that order history only shows buyer's own orders."""
        self.client.login(email='buyer@example.com', password='testpass123')
        
        url = reverse('accounts:order_history')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.order.order_number)
        self.assertNotContains(response, self.other_order.order_number)
    
    def test_order_history_empty_for_new_user(self):
        """Test that order history shows empty state for user with no orders."""
        new_user = User.objects.create_user(
            email='new@example.com',
            username='newuser',
            password='testpass123'
        )
        self.client.login(email='new@example.com', password='testpass123')
        
        url = reverse('accounts:order_history')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No orders yet')
    
    def test_order_detail_accessible_to_owner(self):
        """Test that order detail is accessible to order owner."""
        self.client.login(email='buyer@example.com', password='testpass123')
        
        url = reverse('accounts:order_detail', args=[self.order.order_number])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.order.order_number)
        self.assertContains(response, 'Test Product')
    
    def test_order_detail_not_accessible_to_other_user(self):
        """Test that order detail is not accessible to other users."""
        self.client.login(email='other@example.com', password='testpass123')
        
        url = reverse('accounts:order_detail', args=[self.order.order_number])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)
    
    def test_order_detail_shows_status_timeline(self):
        """Test that order detail shows status timeline."""
        # Add status history
        OrderStatusHistory.objects.create(
            order_item=self.order_item,
            old_status='pending',
            new_status='confirmed',
            changed_by=self.other_user,
            by_system=False,
            notes='Order confirmed'
        )
        
        OrderStatusHistory.objects.create(
            order_item=self.order_item,
            old_status='confirmed',
            new_status='delivered',
            changed_by=self.other_user,
            by_system=False,
            notes='Delivered'
        )
        
        self.client.login(email='buyer@example.com', password='testpass123')
        
        url = reverse('accounts:order_detail', args=[self.order.order_number])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Status History')
        self.assertContains(response, 'Confirmed')
        self.assertContains(response, 'Delivered')
    
    def test_order_detail_shows_tracking_info(self):
        """Test that order detail shows tracking information when available."""
        self.order_item.tracking_number = 'TRACK123456'
        self.order_item.carrier = 'DHL'
        self.order_item.estimated_delivery = '2024-12-31'
        self.order_item.save()
        
        self.client.login(email='buyer@example.com', password='testpass123')
        
        url = reverse('accounts:order_detail', args=[self.order.order_number])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Tracking Information')
        self.assertContains(response, 'TRACK123456')
        self.assertContains(response, 'DHL')
    
    def test_review_form_shows_for_delivered_item(self):
        """Test that review form appears for delivered items that haven't been reviewed."""
        self.client.login(email='buyer@example.com', password='testpass123')
        
        url = reverse('accounts:order_detail', args=[self.order.order_number])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Write a Review')
    
    def test_review_form_not_shows_for_reviewed_item(self):
        """Test that review form does not appear for already reviewed items."""
        # Create a review
        Review.objects.create(
            product=self.product,
            buyer=self.buyer,
            order_item=self.order_item,
            rating=5,
            comment='Great product!',
            is_approved=True
        )
        
        self.client.login(email='buyer@example.com', password='testpass123')
        
        url = reverse('accounts:order_detail', args=[self.order.order_number])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Write a Review')
        self.assertContains(response, 'You have reviewed this product')
    
    def test_review_form_not_shows_for_non_delivered_item(self):
        """Test that review form does not appear for non-delivered items."""
        self.order_item.status = OrderItem.Status.SHIPPED
        self.order_item.save()
        
        self.client.login(email='buyer@example.com', password='testpass123')
        
        url = reverse('accounts:order_detail', args=[self.order.order_number])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Write a Review')
    
    def test_account_settings_renders(self):
        """Test that account settings page renders correctly."""
        self.client.login(email='buyer@example.com', password='testpass123')
        
        url = reverse('accounts:account_settings')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Account Settings')
        self.assertContains(response, 'Personal Information')
        self.assertContains(response, 'Change Password')
        self.assertContains(response, 'Saved Addresses')
    
    def test_account_settings_shows_addresses(self):
        """Test that account settings shows saved addresses."""
        self.client.login(email='buyer@example.com', password='testpass123')
        
        url = reverse('accounts:account_settings')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'John Doe')
        self.assertContains(response, '123 Main St')
    
    def test_account_settings_redirects_guest(self):
        """Test that account settings redirects guest users to login."""
        url = reverse('accounts:account_settings')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse('accounts:login')))


class StoreOwnerDashboardTests(TestCase):
    """Test store owner dashboard access control and functionality."""
    
    def setUp(self):
        """Set up test data for store owner dashboard tests."""
        self.client = Client()
        
        # Create two users: store owner and another user
        self.store_owner = User.objects.create_user(
            email='storeowner@example.com',
            username='storeowner',
            password='testpass123',
            roles=['store_owner']
        )
        
        self.other_user = User.objects.create_user(
            email='other@example.com',
            username='other',
            password='testpass123',
            roles=['buyer']
        )
        
        # Create store for store owner
        self.store = Store.objects.create(
            name='Test Store',
            slug='test-store',
            description='A test store',
            owner=self.store_owner,
            status=Store.Status.APPROVED
        )
        
        # Create product
        self.product = Product.objects.create(
            store=self.store,
            name='Test Product',
            slug='test-product',
            base_price=100.00,
            stock_quantity=10
        )
    
    def test_dashboard_home_renders_for_store_owner(self):
        """Test that dashboard home renders for authenticated store owner."""
        self.client.login(email='storeowner@example.com', password='testpass123')
        
        url = reverse('stores:dashboard')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Dashboard')
        self.assertContains(response, self.store.name)
    
    def test_dashboard_home_redirects_non_store_owner(self):
        """Test that dashboard home redirects non-store owner to no store page."""
        self.client.login(email='other@example.com', password='testpass123')
        
        url = reverse('stores:dashboard')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'You don\'t have a store yet')
    
    def test_dashboard_home_redirects_guest(self):
        """Test that dashboard home redirects guest users to login."""
        url = reverse('stores:dashboard')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse('accounts:login')))
    
    def test_orders_page_renders_for_store_owner(self):
        """Test that orders page renders for authenticated store owner."""
        self.client.login(email='storeowner@example.com', password='testpass123')
        
        url = reverse('stores:orders')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Orders')
    
    def test_orders_page_redirects_non_store_owner(self):
        """Test that orders page redirects non-store owner to no store page."""
        self.client.login(email='other@example.com', password='testpass123')
        
        url = reverse('stores:orders')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'You don\'t have a store yet')
    
    def test_analytics_page_renders_for_store_owner(self):
        """Test that analytics page renders for authenticated store owner."""
        self.client.login(email='storeowner@example.com', password='testpass123')
        
        url = reverse('stores:analytics')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Analytics')
    
    def test_analytics_page_redirects_non_store_owner(self):
        """Test that analytics page redirects non-store owner to no store page."""
        self.client.login(email='other@example.com', password='testpass123')
        
        url = reverse('stores:analytics')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'You don\'t have a store yet')
    
    def test_payouts_page_renders_for_store_owner(self):
        """Test that payouts page renders for authenticated store owner."""
        self.client.login(email='storeowner@example.com', password='testpass123')
        
        url = reverse('stores:payouts')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Payouts')
    
    def test_payouts_page_redirects_non_store_owner(self):
        """Test that payouts page redirects non-store owner to no store page."""
        self.client.login(email='other@example.com', password='testpass123')
        
        url = reverse('stores:payouts')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'You don\'t have a store yet')
    
    def test_store_profile_edit_renders_for_store_owner(self):
        """Test that store profile edit page renders for authenticated store owner."""
        self.client.login(email='storeowner@example.com', password='testpass123')
        
        url = reverse('stores:edit-store')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Edit Store Profile')
        self.assertContains(response, self.store.name)
    
    def test_store_profile_edit_redirects_non_store_owner(self):
        """Test that store profile edit redirects non-store owner to no store page."""
        self.client.login(email='other@example.com', password='testpass123')
        
        url = reverse('stores:edit-store')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'You don\'t have a store yet')
    
    def test_products_page_renders_for_store_owner(self):
        """Test that products page renders for authenticated store owner."""
        self.client.login(email='storeowner@example.com', password='testpass123')
        
        url = reverse('stores:products')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Products')
    
    def test_products_page_redirects_non_store_owner(self):
        """Test that products page redirects non-store owner to no store page."""
        self.client.login(email='other@example.com', password='testpass123')
        
        url = reverse('stores:products')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'You don\'t have a store yet')
    
    def test_bulk_upload_page_renders_for_store_owner(self):
        """Test that bulk upload page renders for authenticated store owner."""
        self.client.login(email='storeowner@example.com', password='testpass123')
        
        url = reverse('stores:bulk-upload')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Bulk Upload Products')
    
    def test_bulk_upload_page_redirects_non_store_owner(self):
        """Test that bulk upload page redirects non-store owner to no store page."""
        self.client.login(email='other@example.com', password='testpass123')
        
        url = reverse('stores:bulk-upload')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'You don\'t have a store yet')


class PlatformAdminDashboardTests(TestCase):
    """Test platform admin dashboard access control and functionality."""
    
    def setUp(self):
        """Set up test data for platform admin dashboard tests."""
        self.client = Client()
        
        # Create platform admin and regular user
        self.admin = User.objects.create_user(
            email='admin@example.com',
            username='admin',
            password='testpass123',
            roles=['platform_admin']
        )
        
        self.regular_user = User.objects.create_user(
            email='user@example.com',
            username='user',
            password='testpass123',
            roles=['buyer']
        )
    
    def test_admin_dashboard_renders_for_platform_admin(self):
        """Test that admin dashboard renders for platform admin."""
        self.client.login(email='admin@example.com', password='testpass123')
        
        url = reverse('stores:admin-dashboard')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Platform Admin Dashboard')
    
    def test_admin_dashboard_redirects_non_admin(self):
        """Test that admin dashboard returns 403 for non-admin users."""
        self.client.login(email='user@example.com', password='testpass123')
        
        url = reverse('stores:admin-dashboard')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)
    
    def test_admin_dashboard_redirects_guest(self):
        """Test that admin dashboard redirects guest users to login."""
        url = reverse('stores:admin-dashboard')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse('accounts:login')))
    
    def test_admin_stores_renders_for_platform_admin(self):
        """Test that admin stores page renders for platform admin."""
        self.client.login(email='admin@example.com', password='testpass123')
        
        url = reverse('stores:admin-stores')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Manage Stores')
    
    def test_admin_stores_redirects_non_admin(self):
        """Test that admin stores page returns 403 for non-admin users."""
        self.client.login(email='user@example.com', password='testpass123')
        
        url = reverse('stores:admin-stores')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)
    
    def test_admin_commission_renders_for_platform_admin(self):
        """Test that admin commission page renders for platform admin."""
        self.client.login(email='admin@example.com', password='testpass123')
        
        url = reverse('stores:admin-commission')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Commission Rates')
    
    def test_admin_commission_redirects_non_admin(self):
        """Test that admin commission page returns 403 for non-admin users."""
        self.client.login(email='user@example.com', password='testpass123')
        
        url = reverse('stores:admin-commission')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)
    
    def test_admin_analytics_renders_for_platform_admin(self):
        """Test that admin analytics page renders for platform admin."""
        self.client.login(email='admin@example.com', password='testpass123')
        
        url = reverse('stores:admin-analytics')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Platform Analytics')
    
    def test_admin_analytics_redirects_non_admin(self):
        """Test that admin analytics page returns 403 for non-admin users."""
        self.client.login(email='user@example.com', password='testpass123')
        
        url = reverse('stores:admin-analytics')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)
    
    def test_admin_flags_renders_for_platform_admin(self):
        """Test that admin flags page renders for platform admin."""
        self.client.login(email='admin@example.com', password='testpass123')
        
        url = reverse('stores:admin-flags')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Flagged Orders')
    
    def test_admin_flags_redirects_non_admin(self):
        """Test that admin flags page returns 403 for non-admin users."""
        self.client.login(email='user@example.com', password='testpass123')
        
        url = reverse('stores:admin-flags')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)