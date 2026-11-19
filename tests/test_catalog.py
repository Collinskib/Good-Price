import pytest
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status
from io import StringIO
import csv

from catalog.models import Category, Product, ProductVariant, ProductImage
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
def store_owner_1():
    """Create a store owner user"""
    user = User.objects.create_user(
        email='store1@example.com',
        username='store_owner_1',
        password='store1pass123',
        roles=[User.Role.STORE_OWNER]
    )
    return user


@pytest.fixture
def store_owner_2():
    """Create another store owner user"""
    user = User.objects.create_user(
        email='store2@example.com',
        username='store_owner_2',
        password='store2pass123',
        roles=[User.Role.STORE_OWNER]
    )
    return user


@pytest.fixture
def store_1(store_owner_1):
    """Create a store for store_owner_1"""
    store = Store.objects.create(
        owner=store_owner_1,
        name='Store One',
        slug='store-one',
        description='First test store',
        store_type=Store.StoreType.VENDOR,
        status=Store.Status.APPROVED,
        commission_rate=10,
        contact_email='store1@example.com'
    )
    return store


@pytest.fixture
def store_2(store_owner_2):
    """Create a store for store_owner_2"""
    store = Store.objects.create(
        owner=store_owner_2,
        name='Store Two',
        slug='store-two',
        description='Second test store',
        store_type=Store.StoreType.VENDOR,
        status=Store.Status.APPROVED,
        commission_rate=10,
        contact_email='store2@example.com'
    )
    return store


@pytest.fixture
def platform_store(platform_admin):
    """Create the platform store"""
    store = Store.objects.create(
        owner=platform_admin,
        name='Good Price Platform',
        slug='good-price-platform',
        description='Official platform store',
        store_type=Store.StoreType.PLATFORM,
        status=Store.Status.APPROVED,
        commission_rate=0,
        contact_email='admin@example.com'
    )
    return store


@pytest.fixture
def electronics_category():
    """Create an electronics category"""
    category = Category.objects.create(
        name='Electronics',
        slug='electronics',
        description='Electronic devices and gadgets'
    )
    return category


@pytest.fixture
def clothing_category():
    """Create a clothing category"""
    category = Category.objects.create(
        name='Clothing',
        slug='clothing',
        description='Clothing and apparel'
    )
    return category


@pytest.fixture
def smartphones_category(electronics_category):
    """Create a smartphones subcategory"""
    category = Category.objects.create(
        name='Smartphones',
        slug='smartphones',
        description='Smartphone devices',
        parent=electronics_category
    )
    return category


@pytest.fixture
def product_1(store_1, electronics_category):
    """Create a product in store 1"""
    product = Product.objects.create(
        store=store_1,
        category=electronics_category,
        name='Test Product 1',
        slug='test-product-1',
        description='A test product',
        base_price=100.00,
        stock_quantity=50,
        is_active=True
    )
    return product


@pytest.fixture
def product_2(store_2, clothing_category):
    """Create a product in store 2"""
    product = Product.objects.create(
        store=store_2,
        category=clothing_category,
        name='Test Product 2',
        slug='test-product-2',
        description='Another test product',
        base_price=75.00,
        stock_quantity=0,
        is_active=True
    )
    return product


@pytest.fixture
def product_3(store_1, smartphones_category):
    """Create an inactive product in store 1"""
    product = Product.objects.create(
        store=store_1,
        category=smartphones_category,
        name='Inactive Product',
        slug='inactive-product',
        description='An inactive product',
        base_price=200.00,
        stock_quantity=10,
        is_active=False
    )
    return product


@pytest.fixture
def variant_1(product_1):
    """Create a variant for product 1"""
    variant = ProductVariant.objects.create(
        product=product_1,
        name='Large, Red',
        sku='TEST-P1-L-R',
        size='L',
        color='Red',
        price_override=120.00,
        stock_quantity=10
    )
    return variant


@pytest.fixture
def image_1(product_1):
    """Create an image for product 1"""
    image = ProductImage.objects.create(
        product=product_1,
        image='https://example.com/images/product1.jpg',
        alt_text='Product 1 Image',
        is_primary=True,
        display_order=0
    )
    return image


# ==================================================================================
# Category Tests
# ==================================================================================

@pytest.mark.django_db
class TestCategoryModel:
    """Tests for Category model"""
    
    def test_category_creation(self):
        """Test creating a category"""
        category = Category.objects.create(
            name='Test Category',
            description='Test description'
        )
        assert category.name == 'Test Category'
        assert category.slug == 'test-category'
        
    def test_nested_categories(self, electronics_category, smartphones_category):
        """Test nested category hierarchy"""
        assert smartphones_category.parent == electronics_category
        assert electronics_category.parent is None
        
    def test_category_full_path(self, electronics_category, smartphones_category):
        """Test getting full category path"""
        assert electronics_category.get_full_path() == 'Electronics'
        assert smartphones_category.get_full_path() == 'Electronics > Smartphones'
        
    def test_category_get_children(self, electronics_category, smartphones_category):
        """Test getting children categories"""
        children = electronics_category.get_children()
        assert len(children) == 1
        assert children[0] == smartphones_category
        
    def test_category_get_descendants(self, electronics_category, smartphones_category):
        """Test getting all descendants"""
        # Create a nested category under smartphones
        android = Category.objects.create(
            name='Android Phones',
            slug='android-phones',
            parent=smartphones_category
        )
        
        descendants = electronics_category.get_all_descendants()
        assert len(descendants) == 2
        assert smartphones_category in descendants
        assert android in descendants


@pytest.mark.django_db
class TestCategoryAPI:
    """Tests for Category API endpoints"""
    
    def test_list_categories(self, api_client):
        """Test listing all categories"""
        Category.objects.create(name='Test Cat 1', slug='test-cat-1')
        Category.objects.create(name='Test Cat 2', slug='test-cat-2')
        
        url = reverse('catalog:category-list-create')
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 2
        
    def test_create_category_requires_admin(self, api_client, regular_user):
        """Test that only admins can create categories"""
        api_client.force_authenticate(user=regular_user)
        
        url = reverse('catalog:category-list-create')
        data = {'name': 'New Category'}
        response = api_client.post(url, data)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
    def test_create_category_as_admin(self, api_client, platform_admin):
        """Test that admins can create categories"""
        api_client.force_authenticate(user=platform_admin)
        
        url = reverse('catalog:category-list-create')
        data = {'name': 'New Category'}
        response = api_client.post(url, data)
        
        assert response.status_code == status.HTTP_201_CREATED
        assert Category.objects.count() == 1
        
    def test_category_tree(self, api_client, electronics_category, smartphones_category):
        """Test category tree endpoint"""
        url = reverse('catalog:category-tree')
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        # Electronics should be in the tree
        assert any(cat['name'] == 'Electronics' for cat in response.data)
        
    def test_retrieve_category(self, api_client, electronics_category):
        """Test retrieving a category"""
        url = reverse('catalog:category-detail', kwargs={'slug': electronics_category.slug})
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['name'] == electronics_category.name


# ==================================================================================
# Product Model Tests
# ==================================================================================

@pytest.mark.django_db
class TestProductModel:
    """Tests for Product model"""
    
    def test_product_creation(self, store_1, electronics_category):
        """Test creating a product"""
        product = Product.objects.create(
            store=store_1,
            category=electronics_category,
            name='Test Product',
            description='Test description',
            base_price=100.00,
            stock_quantity=50,
            is_active=True
        )
        
        assert product.name == 'Test Product'
        assert product.slug == 'test-product'
        assert product.store == store_1
        
    def test_product_slug_unique_per_store(self, store_1):
        """Test that slug is unique per store"""
        product1 = Product.objects.create(
            store=store_1,
            name='Test Product',
            base_price=100.00
        )
        
        product2 = Product.objects.create(
            store=store_1,
            name='Test Product',
            base_price=150.00
        )
        
        assert product1.slug == 'test-product'
        assert product2.slug == 'test-product-1'
        
    def test_product_is_in_stock(self, product_1, product_2):
        """Test stock checking"""
        assert product_1.is_in_stock()  # Has stock
        assert not product_2.is_in_stock()  # No stock
        
    def test_product_get_total_stock(self, product_1, variant_1):
        """Test total stock calculation"""
        # product_1 has stock_quantity=50 + variant_1 has stock_quantity=10
        assert product_1.get_total_stock() == 60
        
    def test_product_get_min_max_price(self, product_1, variant_1):
        """Test min/max price calculation"""
        # product_1 base_price=100, variant_1 price_override=120
        assert product_1.get_min_price() == 100
        assert product_1.get_max_price() == 120


# ==================================================================================
# Product Permission Tests
# ==================================================================================

@pytest.mark.django_db
class TestProductPermissions:
    """Tests for product permission checks"""
    
    def test_store_owner_can_create_product_for_own_store(self, api_client, store_owner_1, store_1, electronics_category):
        """Test that store owner can create products for their own store"""
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:product-create')
        data = {
            'store': store_1.slug,
            'category': electronics_category.slug,
            'name': 'New Product',
            'description': 'A new product',
            'base_price': 50.00,
            'stock_quantity': 10
        }
        response = api_client.post(url, data)
        
        assert response.status_code == status.HTTP_201_CREATED
        assert Product.objects.count() == 1
        
    def test_store_owner_cannot_create_product_for_other_store(self, api_client, store_owner_1, store_2, electronics_category):
        """Test that store owner cannot create products for another store"""
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:product-create')
        data = {
            'store': store_2.slug,
            'category': electronics_category.slug,
            'name': 'New Product',
            'description': 'A new product',
            'base_price': 50.00,
            'stock_quantity': 10
        }
        response = api_client.post(url, data)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert Product.objects.count() == 0
        
    def test_regular_user_cannot_create_product(self, api_client, regular_user, store_1, electronics_category):
        """Test that regular users cannot create products"""
        api_client.force_authenticate(user=regular_user)
        
        url = reverse('catalog:product-create')
        data = {
            'store': store_1.slug,
            'category': electronics_category.slug,
            'name': 'New Product',
            'base_price': 50.00
        }
        response = api_client.post(url, data)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
    def test_store_owner_can_update_own_product(self, api_client, store_owner_1, product_1):
        """Test that store owner can update their own product"""
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:product-update', kwargs={
            'store_slug': product_1.store.slug,
            'slug': product_1.slug
        })
        data = {
            'name': 'Updated Product Name',
            'base_price': 150.00
        }
        response = api_client.patch(url, data)
        
        assert response.status_code == status.HTTP_200_OK
        product_1.refresh_from_db()
        assert product_1.name == 'Updated Product Name'
        assert product_1.base_price == 150.00
        
    def test_store_owner_cannot_update_other_store_product(self, api_client, store_owner_1, product_2):
        """Test that store owner cannot update another store's product"""
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:product-update', kwargs={
            'store_slug': product_2.store.slug,
            'slug': product_2.slug
        })
        data = {'name': 'Hacked Product'}
        response = api_client.patch(url, data)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        product_2.refresh_from_db()
        assert product_2.name != 'Hacked Product'
        
    def test_store_owner_can_delete_own_product(self, api_client, store_owner_1, product_1):
        """Test that store owner can delete their own product"""
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:product-delete', kwargs={
            'store_slug': product_1.store.slug,
            'slug': product_1.slug
        })
        response = api_client.delete(url)
        
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert Product.objects.count() == 0
        
    def test_store_owner_cannot_delete_other_store_product(self, api_client, store_owner_1, product_2):
        """Test that store owner cannot delete another store's product"""
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:product-delete', kwargs={
            'store_slug': product_2.store.slug,
            'slug': product_2.slug
        })
        response = api_client.delete(url)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert Product.objects.count() == 1
        
    def test_platform_admin_can_manage_any_product(self, api_client, platform_admin, product_1, product_2):
        """Test that platform admin can manage any product"""
        api_client.force_authenticate(user=platform_admin)
        
        # Test delete product from store 1
        url = reverse('catalog:product-delete', kwargs={
            'store_slug': product_1.store.slug,
            'slug': product_1.slug
        })
        response = api_client.delete(url)
        assert response.status_code == status.HTTP_204_NO_CONTENT
        
        # Test delete product from store 2
        url = reverse('catalog:product-delete', kwargs={
            'store_slug': product_2.store.slug,
            'slug': product_2.slug
        })
        response = api_client.delete(url)
        assert response.status_code == status.HTTP_204_NO_CONTENT
        
        assert Product.objects.count() == 0
        
    def test_platform_admin_can_deactivate_product(self, api_client, platform_admin, product_1):
        """Test that platform admin can deactivate a product"""
        api_client.force_authenticate(user=platform_admin)
        
        url = reverse('catalog:admin-product-deactivate', kwargs={
            'store_slug': product_1.store.slug,
            'slug': product_1.slug
        })
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_200_OK
        product_1.refresh_from_db()
        assert not product_1.is_active
        
    def test_store_owner_cannot_deactivate_product(self, api_client, store_owner_1, product_1):
        """Test that store owner cannot deactivate their own product (only admin can)"""
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:admin-product-deactivate', kwargs={
            'store_slug': product_1.store.slug,
            'slug': product_1.slug
        })
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        product_1.refresh_from_db()
        assert product_1.is_active


# ==================================================================================
# Product List and Search Tests
# ==================================================================================

@pytest.mark.django_db
class TestProductSearchAndFilter:
    """Tests for product search and filter functionality"""
    
    def test_list_all_products(self, api_client, product_1, product_2):
        """Test listing all active products"""
        url = reverse('catalog:product-list')
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        # Only active products should be listed (product_3 is inactive)
        assert len(response.data) == 2
        
    def test_filter_by_store(self, api_client, product_1, product_2, store_1):
        """Test filtering products by store"""
        url = reverse('catalog:product-list')
        response = api_client.get(url, {'store': store_1.slug})
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]['name'] == product_1.name
        
    def test_filter_by_category(self, api_client, product_1, product_2, electronics_category, clothing_category):
        """Test filtering products by category"""
        url = reverse('catalog:product-list')
        response = api_client.get(url, {'category': electronics_category.slug})
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]['name'] == product_1.name
        
    def test_filter_by_category_with_subcategories(self, api_client, product_1, product_3, electronics_category, smartphones_category):
        """Test filtering by category includes subcategories"""
        # product_1 is in electronics, product_3 is in smartphones (subcategory of electronics)
        # But product_3 is inactive, so only product_1 should appear
        url = reverse('catalog:product-list')
        response = api_client.get(url, {'category': electronics_category.slug})
        
        assert response.status_code == status.HTTP_200_OK
        # Only product_1 is active
        assert len(response.data) == 1
        assert response.data[0]['name'] == product_1.name
        
    def test_filter_by_price_range(self, api_client, product_1, product_2):
        """Test filtering by price range"""
        # product_1: 100, product_2: 75
        url = reverse('catalog:product-list')
        
        # Filter for products >= 80
        response = api_client.get(url, {'min_price': 80})
        assert len(response.data) == 1
        assert response.data[0]['name'] == product_1.name
        
        # Filter for products <= 80
        response = api_client.get(url, {'max_price': 80})
        assert len(response.data) == 1
        assert response.data[0]['name'] == product_2.name
        
        # Filter for products between 70 and 110
        response = api_client.get(url, {'min_price': 70, 'max_price': 110})
        assert len(response.data) == 2
        
    def test_filter_by_in_stock(self, api_client, store_1, store_2, electronics_category, clothing_category):
        """Test filtering by stock availability"""
        # Create products with known stock status
        product_in_stock = Product.objects.create(
            store=store_1,
            category=electronics_category,
            name='In Stock Product',
            slug='in-stock-product',
            base_price=100.00,
            stock_quantity=50,
            is_active=True
        )
        
        product_out_of_stock = Product.objects.create(
            store=store_2,
            category=clothing_category,
            name='Out of Stock Product',
            slug='out-of-stock-product',
            base_price=75.00,
            stock_quantity=0,
            is_active=True
        )
        
        url = reverse('catalog:product-list')
        
        # Filter for in-stock products
        response = api_client.get(url, {'in_stock': 'true'})
        assert len(response.data) == 1
        assert response.data[0]['name'] == product_in_stock.name
        
        # Filter for out-of-stock products
        response = api_client.get(url, {'in_stock': 'false'})
        assert len(response.data) == 1
        assert response.data[0]['name'] == product_out_of_stock.name
        
    def test_search_products(self, api_client, product_1, product_2):
        """Test searching products by name or description"""
        url = reverse('catalog:product-list')
        
        # Search for "Product 1"
        response = api_client.get(url, {'search': 'Product 1'})
        assert len(response.data) == 1
        assert response.data[0]['name'] == product_1.name
        
        # Search for "test" (should match both)
        response = api_client.get(url, {'search': 'test'})
        assert len(response.data) == 2
        
    def test_sort_products(self, api_client, product_1, product_2):
        """Test sorting products"""
        url = reverse('catalog:product-list')
        
        # Sort by price ascending (75, 100)
        response = api_client.get(url, {'sort': 'price'})
        assert len(response.data) == 2
        assert response.data[0]['name'] == product_2.name  # 75
        assert response.data[1]['name'] == product_1.name  # 100
        
        # Sort by price descending
        response = api_client.get(url, {'sort': '-price'})
        assert len(response.data) == 2
        assert response.data[0]['name'] == product_1.name  # 100
        assert response.data[1]['name'] == product_2.name  # 75
        
        # Sort by newest (both created at same time, so order is not guaranteed)
        response = api_client.get(url, {'sort': 'newest'})
        assert len(response.data) == 2
        
    def test_inactive_products_not_listed(self, api_client, product_1, product_3):
        """Test that inactive products are not listed in public endpoint"""
        url = reverse('catalog:product-list')
        response = api_client.get(url)
        
        assert len(response.data) == 1  # Only product_1 is active
        assert response.data[0]['name'] == product_1.name


# ==================================================================================
# Product Variant Tests
# ==================================================================================

@pytest.mark.django_db
class TestProductVariant:
    """Tests for ProductVariant model and API"""
    
    def test_variant_creation(self, product_1):
        """Test creating a variant"""
        variant = ProductVariant.objects.create(
            product=product_1,
            name='Small, Blue',
            sku='TEST-P1-S-B',
            size='S',
            color='Blue',
            price_override=80.00,
            stock_quantity=20
        )
        
        assert variant.product == product_1
        assert variant.get_price() == 80.00
        assert variant.is_in_stock()
        
    def test_variant_inherits_price(self, product_1):
        """Test that variant inherits base price if no override"""
        variant = ProductVariant.objects.create(
            product=product_1,
            name='Default Price',
            sku='TEST-P1-DEF',
            stock_quantity=5
        )
        
        # Should inherit product's base_price
        assert variant.get_price() == product_1.base_price
        
    def test_store_owner_can_add_variant_to_own_product(self, api_client, store_owner_1, store_1, electronics_category):
        """Test that store owner can add variants to their own product"""
        # Create a fresh product without variants
        product = Product.objects.create(
            store=store_1,
            category=electronics_category,
            name='Product for Variant Test',
            slug='product-for-variant-test',
            base_price=100.00,
            stock_quantity=50
        )
        
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:product-variant-list-create', kwargs={
            'store_slug': product.store.slug,
            'product_slug': product.slug
        })
        data = {
            'name': 'New Variant',
            'sku': 'NEW-VARIANT-1',
            'size': 'XL',
            'color': 'Black',
            'stock_quantity': 5
        }
        response = api_client.post(url, data)
        
        assert response.status_code == status.HTTP_201_CREATED
        assert product.variants.count() == 1
        
    def test_store_owner_cannot_add_variant_to_other_product(self, api_client, store_owner_1, store_2, clothing_category):
        """Test that store owner cannot add variants to another store's product"""
        # Create a product in store_2
        product = Product.objects.create(
            store=store_2,
            category=clothing_category,
            name='Other Store Product',
            slug='other-store-product',
            base_price=100.00,
            stock_quantity=50
        )
        
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:product-variant-list-create', kwargs={
            'store_slug': product.store.slug,
            'product_slug': product.slug
        })
        data = {
            'name': 'Hacked Variant',
            'sku': 'HACKED-1',
            'stock_quantity': 5
        }
        response = api_client.post(url, data)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert product.variants.count() == 0


# ==================================================================================
# Product Image Tests
# ==================================================================================

@pytest.mark.django_db
class TestProductImage:
    """Tests for ProductImage model and API"""
    
    def test_image_creation(self, product_1):
        """Test creating an image"""
        image = ProductImage.objects.create(
            product=product_1,
            image='https://example.com/image.jpg',
            alt_text='Test Image',
            is_primary=True,
            display_order=0
        )
        
        assert image.product == product_1
        assert image.is_primary
        
    def test_only_one_primary_image(self, product_1):
        """Test that only one image can be primary per product"""
        image1 = ProductImage.objects.create(
            product=product_1,
            image='https://example.com/image1.jpg',
            is_primary=True,
            display_order=0
        )
        
        # Create another primary image
        image2 = ProductImage.objects.create(
            product=product_1,
            image='https://example.com/image2.jpg',
            is_primary=True,
            display_order=1
        )
        
        # image1 should no longer be primary
        image1.refresh_from_db()
        assert not image1.is_primary
        assert image2.is_primary
        
    def test_store_owner_can_add_image_to_own_product(self, api_client, store_owner_1, store_1, electronics_category):
        """Test that store owner can add images to their own product"""
        # Create a fresh product without images
        product = Product.objects.create(
            store=store_1,
            category=electronics_category,
            name='Product for Image Test',
            slug='product-for-image-test',
            base_price=100.00,
            stock_quantity=50
        )
        
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:product-image-list-create', kwargs={
            'store_slug': product.store.slug,
            'product_slug': product.slug
        })
        data = {
            'image': 'https://example.com/new-image.jpg',
            'alt_text': 'New Image',
            'is_primary': False,
            'display_order': 1
        }
        response = api_client.post(url, data)
        
        assert response.status_code == status.HTTP_201_CREATED
        assert product.images.count() == 1
        
    def test_store_owner_cannot_add_image_to_other_product(self, api_client, store_owner_1, store_2, clothing_category):
        """Test that store owner cannot add images to another store's product"""
        # Create a product in store_2
        product = Product.objects.create(
            store=store_2,
            category=clothing_category,
            name='Other Store Product 2',
            slug='other-store-product-2',
            base_price=100.00,
            stock_quantity=50
        )
        
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:product-image-list-create', kwargs={
            'store_slug': product.store.slug,
            'product_slug': product.slug
        })
        data = {
            'image': 'https://example.com/hacked-image.jpg',
            'alt_text': 'Hacked Image'
        }
        response = api_client.post(url, data)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert product.images.count() == 0


# ==================================================================================
# CSV Import Tests
# ==================================================================================

@pytest.mark.django_db
class TestCSVImport:
    """Tests for CSV bulk import functionality"""
    
    def test_csv_import_valid_data(self, api_client, store_owner_1, store_1, electronics_category):
        """Test CSV import with valid data"""
        api_client.force_authenticate(user=store_owner_1)
        
        # Create CSV content
        csv_content = """name,description,category_slug,base_price,stock_quantity,is_active,sku,variant_name,variant_size,variant_color,variant_price_override,variant_stock,image_urls
Product A,Description A,electronics,50.00,10,true,P-A-1,Variant 1,L,Red,55.00,5,https://example.com/a1.jpg,https://example.com/a2.jpg
Product B,Description B,electronics,75.00,20,true,P-B-1,,,Green,80.00,10,"""
        
        from django.core.files.uploadedfile import SimpleUploadedFile
        csv_file_content = csv_content.encode('utf-8')
        csv_uploaded = SimpleUploadedFile('products.csv', csv_file_content, content_type='text/csv')
        
        url = reverse('catalog:product-bulk-import')
        # Pass store_slug as form data and csv_file as file
        response = api_client.post(
            url,
            data={'store_slug': store_1.slug, 'csv_file': csv_uploaded},
            format='multipart'
        )
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['total_rows'] == 2
        assert response.data['successful'] == 2
        assert response.data['failed'] == 0
        assert len(response.data['created_products']) == 2
        
        # Check products were created
        assert Product.objects.filter(store=store_1).count() == 2
        
    def test_csv_import_with_errors(self, api_client, store_owner_1, store_1):
        """Test CSV import with some invalid rows"""
        api_client.force_authenticate(user=store_owner_1)
        
        # CSV with some invalid rows
        csv_content = """name,description,base_price,stock_quantity
Product A,Description A,50.00,10
,Description B,60.00,5
Product C,Description C,70.00,
Product D,Description D,invalid_price,10"""
        
        from django.core.files.uploadedfile import SimpleUploadedFile
        csv_file_content = csv_content.encode('utf-8')
        csv_uploaded = SimpleUploadedFile('products.csv', csv_file_content, content_type='text/csv')
        
        url = reverse('catalog:product-bulk-import')
        response = api_client.post(
            url,
            data={'store_slug': store_1.slug, 'csv_file': csv_uploaded},
            format='multipart'
        )
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['total_rows'] == 4
        assert response.data['successful'] == 2  # Only Product A and C
        assert response.data['failed'] == 2  # Rows with missing name and invalid price
        assert len(response.data['errors']) == 2
        
        # Check that valid products were created
        assert Product.objects.filter(store=store_1).count() == 2
        
    def test_csv_import_wrong_store(self, api_client, store_owner_1, store_2):
        """Test that store owner cannot import for another store"""
        api_client.force_authenticate(user=store_owner_1)
        
        csv_content = """name,base_price
Product A,50.00"""
        
        from django.core.files.uploadedfile import SimpleUploadedFile
        csv_file_content = csv_content.encode('utf-8')
        csv_uploaded = SimpleUploadedFile('products.csv', csv_file_content, content_type='text/csv')
        
        url = reverse('catalog:product-bulk-import')
        response = api_client.post(
            url,
            data={'store_slug': store_2.slug, 'csv_file': csv_uploaded},
            format='multipart'
        )
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
    def test_csv_import_requires_authentication(self, api_client, store_1):
        """Test that CSV import requires authentication"""
        csv_content = """name,base_price
Product A,50.00"""
        
        from django.core.files.uploadedfile import SimpleUploadedFile
        csv_file_content = csv_content.encode('utf-8')
        csv_uploaded = SimpleUploadedFile('products.csv', csv_file_content, content_type='text/csv')
        
        url = reverse('catalog:product-bulk-import')
        response = api_client.post(
            url,
            data={'store_slug': store_1.slug, 'csv_file': csv_uploaded},
            format='multipart'
        )
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        
    def test_csv_import_requires_store_owner_role(self, api_client, regular_user, store_1):
        """Test that CSV import requires store_owner role"""
        api_client.force_authenticate(user=regular_user)
        
        csv_content = """name,base_price
Product A,50.00"""
        
        from django.core.files.uploadedfile import SimpleUploadedFile
        csv_file_content = csv_content.encode('utf-8')
        csv_uploaded = SimpleUploadedFile('products.csv', csv_file_content, content_type='text/csv')
        
        url = reverse('catalog:product-bulk-import')
        response = api_client.post(
            url,
            data={'store_slug': store_1.slug, 'csv_file': csv_uploaded},
            format='multipart'
        )
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
    def test_csv_import_with_variants_and_images(self, api_client, store_owner_1, store_1):
        """Test CSV import with variants and images"""
        api_client.force_authenticate(user=store_owner_1)
        
        csv_content = """name,base_price,sku,variant_name,variant_size,variant_color,variant_price_override,variant_stock,image_urls
Product A,100.00,P-A-1,V1,L,Red,110.00,10,https://example.com/a1.jpg,https://example.com/a2.jpg
Product A,100.00,P-A-2,V2,M,Blue,120.00,5,https://example.com/b1.jpg"""
        
        from django.core.files.uploadedfile import SimpleUploadedFile
        csv_file_content = csv_content.encode('utf-8')
        csv_uploaded = SimpleUploadedFile('products.csv', csv_file_content, content_type='text/csv')
        
        url = reverse('catalog:product-bulk-import')
        response = api_client.post(
            url,
            data={'store_slug': store_1.slug, 'csv_file': csv_uploaded},
            format='multipart'
        )
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['successful'] == 1  # One product created (two rows but same product name)
        
        # Check products, variants, and images
        products = Product.objects.filter(store=store_1)
        assert products.count() == 1
        
        product = products.first()
        assert product.variants.count() == 2
        assert product.images.count() == 3  # 2 from first row, 1 from second row


# ==================================================================================
# Admin Product Management Tests
# ==================================================================================

@pytest.mark.django_db
class TestAdminProductManagement:
    """Tests for admin product management"""
    
    def test_admin_can_list_all_products(self, api_client, platform_admin, product_1, product_2, product_3):
        """Test that admin can list all products including inactive"""
        api_client.force_authenticate(user=platform_admin)
        
        url = reverse('catalog:admin-product-list')
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        # All 3 products should be listed (including inactive)
        assert len(response.data) == 3
        
    def test_admin_can_deactivate_product(self, api_client, platform_admin, product_1):
        """Test that admin can deactivate a product"""
        api_client.force_authenticate(user=platform_admin)
        
        url = reverse('catalog:admin-product-deactivate', kwargs={
            'store_slug': product_1.store.slug,
            'slug': product_1.slug
        })
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['is_active'] is False
        
        product_1.refresh_from_db()
        assert not product_1.is_active
        
    def test_admin_can_activate_product(self, api_client, platform_admin, product_3):
        """Test that admin can activate an inactive product"""
        api_client.force_authenticate(user=platform_admin)
        
        url = reverse('catalog:admin-product-activate', kwargs={
            'store_slug': product_3.store.slug,
            'slug': product_3.slug
        })
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['is_active'] is True
        
        product_3.refresh_from_db()
        assert product_3.is_active
        
    def test_non_admin_cannot_deactivate_product(self, api_client, store_owner_1, product_1):
        """Test that non-admin cannot deactivate product"""
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:admin-product-deactivate', kwargs={
            'store_slug': product_1.store.slug,
            'slug': product_1.slug
        })
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        
    def test_non_admin_cannot_activate_product(self, api_client, store_owner_1, product_3):
        """Test that non-admin cannot activate product"""
        api_client.force_authenticate(user=store_owner_1)
        
        url = reverse('catalog:admin-product-activate', kwargs={
            'store_slug': product_3.store.slug,
            'slug': product_3.slug
        })
        response = api_client.post(url)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN


# ==================================================================================
# Product Detail Tests
# ==================================================================================

@pytest.mark.django_db
class TestProductDetail:
    """Tests for product detail endpoint"""
    
    def test_retrieve_product(self, api_client, product_1):
        """Test retrieving a product by slug"""
        url = reverse('catalog:product-detail', kwargs={
            'store_slug': product_1.store.slug,
            'slug': product_1.slug
        })
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data['name'] == product_1.name
        assert response.data['store_name'] == product_1.store.name
        
    def test_retrieve_inactive_product_returns_404(self, api_client, product_3):
        """Test that inactive products return 404"""
        url = reverse('catalog:product-detail', kwargs={
            'store_slug': product_3.store.slug,
            'slug': product_3.slug
        })
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
        
    def test_product_detail_includes_variants_and_images(self, api_client, product_1, variant_1, image_1):
        """Test that product detail includes variants and images"""
        url = reverse('catalog:product-detail', kwargs={
            'store_slug': product_1.store.slug,
            'slug': product_1.slug
        })
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data['variants']) == 1
        assert response.data['variants'][0]['name'] == variant_1.name
        assert len(response.data['images']) == 1
        assert response.data['images'][0]['image'] == image_1.image
        assert response.data['primary_image'] is not None
        assert response.data['primary_image']['image'] == image_1.image
