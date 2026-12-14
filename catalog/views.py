from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import PermissionDenied, NotFound, ValidationError
import random
from django.core.paginator import EmptyPage, InvalidPage, PageNotAnInteger, Paginator
from django.db.models import Q, F, FloatField, IntegerField, Sum, Count, Avg, Prefetch, Subquery, OuterRef
from django.db.models.functions import Coalesce
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
import csv
from io import StringIO

from .models import Category, Product, ProductVariant, ProductImage, Review, ReviewResponse, ProductRequest
from .serializers import (
    CategorySerializer,
    CategoryTreeSerializer,
    ProductDetailSerializer,
    ProductListSerializer,
    ProductCreateUpdateSerializer,
    ProductVariantSerializer,
    ProductVariantCreateSerializer,
    ProductImageSerializer,
    ProductImageCreateSerializer,
    ProductCSVImportSerializer,
    ReviewSerializer,
    ReviewCreateSerializer,
    ReviewResponseSerializer,
    ReviewResponseCreateSerializer,
    ProductRequestCreateSerializer,
    ProductRequestSerializer,
    ProductRequestStatusUpdateSerializer,
)
from stores.models import Store
from accounts.models import User
from accounts.permissions import IsBuyer, IsPlatformAdmin


# ============================================================================
# Permission Classes
# ============================================================================

class IsStoreOwnerOrAdmin(permissions.BasePermission):
    """
    Custom permission to only allow store owners or admins to access.
    Store owners can only access their own store's products.
    Admins can access all products.
    """
    
    def has_permission(self, request, view):
        # Allow list for everyone (will be filtered in has_object_permission)
        if request.method in permissions.SAFE_METHODS:
            return True
        return request.user and request.user.is_authenticated
    
    def has_object_permission(self, request, view, obj):
        # Read permissions are allowed to everyone for active products
        if request.method in permissions.SAFE_METHODS:
            return True
        
        # Write permissions require store ownership or admin
        if not request.user.is_authenticated:
            return False
        
        # Platform admins can do anything
        if request.user.is_platform_admin():
            return True
        
        # Store owners can only manage their own store's products
        if request.user.is_store_owner():
            return obj.store.owner == request.user
        
        return False


class IsStoreOwner(permissions.BasePermission):
    """
    Only allows store owners to access their own store's resources.
    """
    
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        
        # Platform admins can do anything
        if request.user.is_platform_admin():
            return True
        
        return request.user.is_store_owner()


class IsStoreOwnerOfProduct(permissions.BasePermission):
    """
    Checks if the user is the owner of the product's store.
    """
    
    def has_object_permission(self, request, view, obj):
        if not request.user.is_authenticated:
            return False
        
        # Platform admins can do anything
        if request.user.is_platform_admin():
            return True
        
        # Store owners can only manage their own products
        return obj.store.owner == request.user


# ============================================================================
# Category Views
# ============================================================================

class CategoryListCreateView(generics.ListCreateAPIView):
    """
    GET /catalog/categories/ - List all categories
    POST /catalog/categories/ - Create a new category (admin only)
    """
    queryset = Category.objects.filter(is_active=True)
    serializer_class = CategorySerializer
    
    def get_permissions(self):
        if self.request.method == 'POST':
            return [permissions.IsAuthenticated(), permissions.IsAdminUser()]
        return [permissions.AllowAny()]


class CategoryRetrieveUpdateDestroyView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET /catalog/categories/{slug}/ - Retrieve a category
    PUT /catalog/categories/{slug}/ - Update a category (admin only)
    PATCH /catalog/categories/{slug}/ - Partial update (admin only)
    DELETE /catalog/categories/{slug}/ - Delete a category (admin only)
    """
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    lookup_field = 'slug'
    
    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [permissions.AllowAny()]
        return [permissions.IsAuthenticated(), permissions.IsAdminUser()]


class CategoryTreeView(APIView):
    """
    GET /catalog/categories/tree/ - Get category tree with nested children
    """
    permission_classes = [permissions.AllowAny]
    
    def get(self, request):
        # Get root categories (those with no parent)
        root_categories = Category.objects.filter(
            parent__isnull=True,
            is_active=True
        ).order_by('name')
        
        serializer = CategoryTreeSerializer(root_categories, many=True)
        return Response(serializer.data)


# ============================================================================
# Product Views
# ============================================================================

class ProductListView(generics.ListAPIView):
    """
    GET /catalog/products/ - List products with filtering and searching
    Query params:
    - store: Filter by store slug
    - category: Filter by category slug
    - min_price: Minimum price
    - max_price: Maximum price
    - in_stock: Filter by stock availability (true/false)
    - search: Search by name or description
    - sort: Sort by (price, -price, newest, -newest, best_selling)
    """
    serializer_class = ProductListSerializer
    permission_classes = [permissions.AllowAny]
    
    def get_queryset(self):
        queryset = Product.objects.filter(is_active=True).select_related(
            'store', 'category'
        ).prefetch_related('images', 'variants')
        
        # Filter by store
        store_slug = self.request.query_params.get('store')
        if store_slug:
            queryset = queryset.filter(store__slug=store_slug)
        
        # Filter by category
        category_slug = self.request.query_params.get('category')
        if category_slug:
            category = get_object_or_404(Category, slug=category_slug)
            # Include all descendants
            descendants = category.get_all_descendants()
            descendant_ids = [d.id for d in descendants]
            queryset = queryset.filter(
                Q(category__slug=category_slug) | Q(category__in=descendant_ids)
            )
        
        # Filter by price range
        min_price = self.request.query_params.get('min_price')
        if min_price:
            try:
                min_price = float(min_price)
                queryset = queryset.filter(base_price__gte=min_price)
            except ValueError:
                pass
        
        max_price = self.request.query_params.get('max_price')
        if max_price:
            try:
                max_price = float(max_price)
                queryset = queryset.filter(base_price__lte=max_price)
            except ValueError:
                pass
        
        # Filter by stock status
        in_stock = self.request.query_params.get('in_stock')
        if in_stock:
            if in_stock.lower() == 'true':
                queryset = queryset.filter(
                    Q(always_in_stock=True) | Q(stock_quantity__gt=0) | Q(variants__stock_quantity__gt=0)
                ).distinct()
            elif in_stock.lower() == 'false':
                queryset = queryset.filter(
                    always_in_stock=False,
                    stock_quantity=0
                ).exclude(
                    variants__stock_quantity__gt=0
                ).distinct()
        
        # Search - use Postgres full-text search if available
        search = self.request.query_params.get('search')
        if search:
            from django.db import connection
            vendor = connection.vendor
            
            if vendor == 'postgresql':
                # Use Postgres full-text search with ranking
                from django.contrib.postgres.search import SearchVector, SearchQuery, SearchRank, TrigramSimilarity
                
                # Full-text search on name and description
                search_vector = SearchVector('name', weight='A') + SearchVector('description', weight='B')
                search_query = SearchQuery(search)
                
                # Use rank to sort by relevance
                queryset = queryset.annotate(
                    search_rank=SearchRank(search_vector, search_query),
                    search_similarity=TrigramSimilarity('name', search) + TrigramSimilarity('description', search)
                ).filter(
                    Q(search_vector=search_query) | 
                    Q(name__icontains=search) | 
                    Q(description__icontains=search)
                ).order_by('-search_rank', '-search_similarity')
            else:
                # Fall back to simple icontains for non-Postgres databases
                queryset = queryset.filter(
                    Q(name__icontains=search) | Q(description__icontains=search)
                )
        
        # Sort (offer products always come first)
        sort = self.request.query_params.get('sort')
        if sort:
            if sort == 'price':
                queryset = queryset.order_by('-is_on_offer', 'base_price', 'id')
            elif sort == '-price':
                queryset = queryset.order_by('-is_on_offer', '-base_price', '-id')
            elif sort == 'newest':
                queryset = queryset.order_by('-is_on_offer', '-created_at', '-id')
            elif sort == '-newest':
                queryset = queryset.order_by('-is_on_offer', 'created_at', 'id')
            elif sort == 'best_selling':
                # Implement best-selling using real order data
                # Sort by revenue first, then by quantity as tiebreaker
                from django.db.models import Count, Sum
                from orders.models import OrderItem

                queryset = queryset.annotate(
                    total_sold=Count('order_items', filter=Q(order_items__status=OrderItem.Status.DELIVERED)),
                    total_revenue=Sum('order_items__total_price', filter=Q(order_items__status=OrderItem.Status.DELIVERED))
                ).order_by('-is_on_offer', '-total_revenue', '-total_sold', '-id')
            elif sort == '-best_selling':
                # Reverse best-selling (least sold first)
                from django.db.models import Count, Sum
                from orders.models import OrderItem

                queryset = queryset.annotate(
                    total_sold=Count('order_items', filter=Q(order_items__status=OrderItem.Status.DELIVERED))
                ).order_by('-is_on_offer', 'total_sold', 'id')
        else:
            queryset = queryset.order_by('-is_on_offer', '-created_at', '-id')
        
        return queryset


class ProductRetrieveView(generics.RetrieveAPIView):
    """
    GET /catalog/products/{store_slug}/{slug}/ - Retrieve a product
    """
    serializer_class = ProductDetailSerializer
    lookup_field = 'slug'
    permission_classes = [permissions.AllowAny]
    
    def get_queryset(self):
        store_slug = self.kwargs.get('store_slug')
        return Product.objects.filter(
            store__slug=store_slug,
            is_active=True
        ).select_related('store', 'category').prefetch_related('images', 'variants')


class ProductCreateView(generics.CreateAPIView):
    """
    POST /catalog/products/ - Create a new product (store owner only)
    """
    serializer_class = ProductCreateUpdateSerializer
    permission_classes = [permissions.IsAuthenticated, IsStoreOwner]
    
    def perform_create(self, serializer):
        # Store owner can only create products for their own store
        store_slug = self.request.data.get('store')
        store = get_object_or_404(Store, slug=store_slug)
        
        # Verify user owns this store
        if store.owner != self.request.user and not self.request.user.is_platform_admin():
            raise PermissionDenied("You can only create products for your own store.")
        
        serializer.save()


class ProductUpdateView(generics.UpdateAPIView):
    """
    PUT /catalog/products/{store_slug}/{slug}/ - Update a product
    PATCH /catalog/products/{store_slug}/{slug}/ - Partial update
    """
    serializer_class = ProductCreateUpdateSerializer
    lookup_field = 'slug'
    permission_classes = [permissions.IsAuthenticated, IsStoreOwnerOfProduct]
    
    def get_queryset(self):
        store_slug = self.kwargs.get('store_slug')
        return Product.objects.filter(store__slug=store_slug)


class ProductDestroyView(generics.DestroyAPIView):
    """
    DELETE /catalog/products/{store_slug}/{slug}/ - Delete a product
    """
    serializer_class = ProductDetailSerializer
    lookup_field = 'slug'
    permission_classes = [permissions.IsAuthenticated, IsStoreOwnerOfProduct]
    
    def get_queryset(self):
        store_slug = self.kwargs.get('store_slug')
        return Product.objects.filter(store__slug=store_slug)


# ============================================================================
# Product Variant Views
# ============================================================================

class ProductVariantListCreateView(generics.ListCreateAPIView):
    """
    GET /catalog/products/{store_slug}/{product_slug}/variants/ - List variants
    POST /catalog/products/{store_slug}/{product_slug}/variants/ - Create variant
    """
    serializer_class = ProductVariantSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        store_slug = self.kwargs.get('store_slug')
        product_slug = self.kwargs.get('product_slug')
        product = get_object_or_404(Product, store__slug=store_slug, slug=product_slug)
        return product.variants.all()
    
    def perform_create(self, serializer):
        store_slug = self.kwargs.get('store_slug')
        product_slug = self.kwargs.get('product_slug')
        product = get_object_or_404(Product, store__slug=store_slug, slug=product_slug)
        
        # Check permissions
        if not self.request.user.is_platform_admin() and product.store.owner != self.request.user:
            raise PermissionDenied("You can only add variants to your own products.")
        
        serializer.save(product=product)


class ProductVariantRetrieveUpdateDestroyView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET /catalog/products/{store_slug}/{product_slug}/variants/{id}/ - Retrieve variant
    PUT /catalog/products/{store_slug}/{product_slug}/variants/{id}/ - Update variant
    PATCH /catalog/products/{store_slug}/{product_slug}/variants/{id}/ - Partial update
    DELETE /catalog/products/{store_slug}/{product_slug}/variants/{id}/ - Delete variant
    """
    serializer_class = ProductVariantSerializer
    permission_classes = [permissions.IsAuthenticated]
    lookup_field = 'pk'
    
    def get_queryset(self):
        store_slug = self.kwargs.get('store_slug')
        product_slug = self.kwargs.get('product_slug')
        product = get_object_or_404(Product, store__slug=store_slug, slug=product_slug)
        return product.variants.all()
    
    def perform_update(self, serializer):
        variant = self.get_object()
        if not self.request.user.is_platform_admin() and variant.product.store.owner != self.request.user:
            raise PermissionDenied("You can only update variants of your own products.")
        serializer.save()
    
    def perform_destroy(self, instance):
        if not self.request.user.is_platform_admin() and instance.product.store.owner != self.request.user:
            raise PermissionDenied("You can only delete variants of your own products.")
        instance.delete()


# ============================================================================
# Product Image Views
# ============================================================================

class ProductImageListCreateView(generics.ListCreateAPIView):
    """
    GET /catalog/products/{store_slug}/{product_slug}/images/ - List images
    POST /catalog/products/{store_slug}/{product_slug}/images/ - Upload image
    """
    serializer_class = ProductImageSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        store_slug = self.kwargs.get('store_slug')
        product_slug = self.kwargs.get('product_slug')
        product = get_object_or_404(Product, store__slug=store_slug, slug=product_slug)
        return product.images.all()
    
    def perform_create(self, serializer):
        store_slug = self.kwargs.get('store_slug')
        product_slug = self.kwargs.get('product_slug')
        product = get_object_or_404(Product, store__slug=store_slug, slug=product_slug)
        
        # Check permissions
        if not self.request.user.is_platform_admin() and product.store.owner != self.request.user:
            raise PermissionDenied("You can only add images to your own products.")
        
        serializer.save(product=product)


class ProductImageRetrieveUpdateDestroyView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET /catalog/products/{store_slug}/{product_slug}/images/{id}/ - Retrieve image
    PUT /catalog/products/{store_slug}/{product_slug}/images/{id}/ - Update image
    PATCH /catalog/products/{store_slug}/{product_slug}/images/{id}/ - Partial update
    DELETE /catalog/products/{store_slug}/{product_slug}/images/{id}/ - Delete image
    """
    serializer_class = ProductImageSerializer
    permission_classes = [permissions.IsAuthenticated]
    lookup_field = 'pk'
    
    def get_queryset(self):
        store_slug = self.kwargs.get('store_slug')
        product_slug = self.kwargs.get('product_slug')
        product = get_object_or_404(Product, store__slug=store_slug, slug=product_slug)
        return product.images.all()
    
    def perform_update(self, serializer):
        image = self.get_object()
        if not self.request.user.is_platform_admin() and image.product.store.owner != self.request.user:
            raise PermissionDenied("You can only update images of your own products.")
        serializer.save()
    
    def perform_destroy(self, instance):
        if not self.request.user.is_platform_admin() and instance.product.store.owner != self.request.user:
            raise PermissionDenied("You can only delete images of your own products.")
        instance.delete()


# ============================================================================
# CSV Import Views
# ============================================================================

class ProductCSVBulkImportView(APIView):
    """
    POST /catalog/products/bulk-import/ - Bulk CSV import for store owners
    
    CSV Format:
    name,description,category_slug,base_price,initial_buying_price,stock_quantity,minimum_order_quantity,is_active,sku,variant_name,variant_size,variant_color,variant_price_override,variant_stock,image_urls
    
    Returns a report of successes and failures.
    """
    permission_classes = [permissions.IsAuthenticated, IsStoreOwner]
    
    @transaction.atomic
    def post(self, request):
        store_slug = request.data.get('store_slug')
        if not store_slug:
            return Response(
                {'error': 'store_slug is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Get the store
        store = get_object_or_404(Store, slug=store_slug)
        
        # Verify user owns this store
        if not request.user.is_platform_admin() and store.owner != request.user:
            raise PermissionDenied("You can only import products for your own store.")
        
        # Check if CSV file is provided
        csv_file = request.FILES.get('csv_file')
        if not csv_file:
            return Response(
                {'error': 'csv_file is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Read and decode CSV
        try:
            csv_content = csv_file.read().decode('utf-8')
        except UnicodeDecodeError:
            try:
                csv_content = csv_file.read().decode('latin-1')
            except Exception as e:
                return Response(
                    {'error': f'Could not decode CSV file: {str(e)}'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        
        # Parse CSV
        csv_reader = csv.DictReader(StringIO(csv_content))
        rows = list(csv_reader)
        
        total_rows = len(rows)
        successful = 0
        failed = 0
        errors = []
        created_products = []
        created_variants = []
        created_images = []
        
        # Preload categories for validation
        categories = Category.objects.all()
        category_slugs = {c.slug: c for c in categories}
        product_by_name = {}
        
        for row_num, row in enumerate(rows, start=2):  # start=2 because row 1 is header
            try:
                # Extra columns land under DictReader's None restkey — e.g.
                # unquoted commas inside image_urls. Fold them back into the
                # last column instead of crashing the row.
                extras = row.pop(None, None)
                cleaned_row = {k.strip().lower(): v.strip() if v else '' for k, v in row.items()}
                if extras:
                    tail = ','.join(filter(None, extras))
                    if cleaned_row.get('image_urls'):
                        cleaned_row['image_urls'] += ',' + tail
                    else:
                        cleaned_row['image_urls'] = tail
                
                # Validate required fields
                if 'name' not in cleaned_row or not cleaned_row['name']:
                    errors.append({
                        'row': row_num,
                        'errors': ['name is required']
                    })
                    failed += 1
                    continue
                
                if 'base_price' not in cleaned_row or not cleaned_row['base_price']:
                    errors.append({
                        'row': row_num,
                        'errors': ['base_price is required']
                    })
                    failed += 1
                    continue
                
                # Create product data
                base_price = float(cleaned_row['base_price'])
                product_data = {
                    'name': cleaned_row.get('name', ''),
                    'description': cleaned_row.get('description', ''),
                    'base_price': base_price,
                    'initial_buying_price': float(cleaned_row['initial_buying_price']) if cleaned_row.get('initial_buying_price') else None,
                    'retail_price': base_price,
                    'wholesale_price': float(cleaned_row['wholesale_price']) if cleaned_row.get('wholesale_price') else base_price,
                    'stock_quantity': int(cleaned_row.get('stock_quantity', 0)) if cleaned_row.get('stock_quantity') else 0,
                    'minimum_order_quantity': int(cleaned_row.get('minimum_order_quantity', 1)) if cleaned_row.get('minimum_order_quantity') else 1,
                    'wholesale_minimum_quantity': int(cleaned_row.get('wholesale_minimum_quantity', 1)) if cleaned_row.get('wholesale_minimum_quantity') else 1,
                    'always_in_stock': cleaned_row.get('always_in_stock', 'false').lower() == 'true',
                    'is_active': cleaned_row.get('is_active', 'true').lower() == 'true',
                    'store': store,
                }

                # Handle category
                category_slug = cleaned_row.get('category_slug')
                if category_slug and category_slug in category_slugs:
                    product_data['category'] = category_slugs[category_slug]
                
                # Create the product — or reuse one created earlier in this
                # import when rows share the same name (variant-per-row CSV).
                name_key = cleaned_row['name'].lower()
                try:
                    product = product_by_name.get(name_key)
                    if product is None:
                        product = Product.objects.create(**product_data)
                        product_by_name[name_key] = product
                        created_products.append({
                            'id': product.id,
                            'name': product.name,
                            'slug': product.slug
                        })
                        successful += 1

                    # Handle variants
                    variant_name = cleaned_row.get('variant_name')
                    if variant_name:
                        variant_data = {
                            'product': product,
                            'name': variant_name,
                            'size': cleaned_row.get('variant_size'),
                            'color': cleaned_row.get('variant_color'),
                            'price_override': float(cleaned_row.get('variant_price_override', 0)) if cleaned_row.get('variant_price_override') else None,
                            'stock_quantity': int(cleaned_row.get('variant_stock', 0)) if cleaned_row.get('variant_stock') else 0,
                        }

                        # Generate SKU if not provided
                        sku = cleaned_row.get('sku')
                        if sku:
                            variant_data['sku'] = sku
                        else:
                            # Generate a default SKU
                            variant_data['sku'] = f"{product.slug}-{variant_name}".replace(' ', '-').lower()

                        try:
                            variant = ProductVariant.objects.create(**variant_data)
                            created_variants.append({
                                'id': variant.id,
                                'product': product.name,
                                'name': variant.name,
                                'sku': variant.sku
                            })
                        except Exception as e:
                            errors.append({
                                'row': row_num,
                                'errors': [f'Failed to create variant: {str(e)}']
                            })
                            failed += 1

                    # Handle images
                    image_urls = cleaned_row.get('image_urls')
                    if image_urls:
                        urls = [url.strip() for url in image_urls.split(',') if url.strip()]
                        for i, url in enumerate(urls):
                            try:
                                image = ProductImage.objects.create(
                                    product=product,
                                    image=url,
                                    alt_text=f"Image {i+1} for {product.name}",
                                    is_primary=(i == 0 and not product.images.exists()),  # First image is primary
                                    display_order=i
                                )
                                created_images.append({
                                    'id': image.id,
                                    'product': product.name,
                                    'url': url
                                })
                            except Exception as e:
                                errors.append({
                                    'row': row_num,
                                    'errors': [f'Failed to create image: {str(e)}']
                                })
                                failed += 1
                except Exception as e:
                    errors.append({
                        'row': row_num,
                        'errors': [str(e)]
                    })
                    failed += 1
            except Exception as e:
                errors.append({
                    'row': row_num,
                    'errors': [f'Row parsing error: {str(e)}']
                })
                failed += 1
        
        return Response({
            'total_rows': total_rows,
            'successful': successful,
            'failed': failed,
            'errors': errors,
            'created_products': created_products,
            'created_variants': created_variants,
            'created_images': created_images
        }, status=status.HTTP_200_OK)


# ============================================================================
# Admin Product Management Views
# ============================================================================

class AdminProductListView(generics.ListAPIView):
    """
    GET /catalog/admin/products/ - List all products (admin only, including inactive)
    """
    serializer_class = ProductListSerializer
    permission_classes = [permissions.IsAuthenticated, permissions.IsAdminUser]
    
    def get_queryset(self):
        return Product.objects.all().select_related('store', 'category').prefetch_related('images', 'variants')


class AdminProductDeactivateView(APIView):
    """
    POST /catalog/admin/products/{store_slug}/{slug}/deactivate/ - Deactivate a product (admin only)
    """
    permission_classes = [permissions.IsAuthenticated, permissions.IsAdminUser]
    
    def post(self, request, store_slug, slug):
        product = get_object_or_404(Product, store__slug=store_slug, slug=slug)
        product.is_active = False
        product.save()
        return Response({
            'message': f'Product {product.name} has been deactivated',
            'product_id': product.id,
            'is_active': product.is_active
        }, status=status.HTTP_200_OK)


class AdminProductActivateView(APIView):
    """
    POST /catalog/admin/products/{store_slug}/{slug}/activate/ - Activate a product (admin only)
    """
    permission_classes = [permissions.IsAuthenticated, permissions.IsAdminUser]
    
    def post(self, request, store_slug, slug):
        product = get_object_or_404(Product, store__slug=store_slug, slug=slug)
        product.is_active = True
        product.save()
        return Response({
            'message': f'Product {product.name} has been activated',
            'product_id': product.id,
            'is_active': product.is_active
        }, status=status.HTTP_200_OK)


# ============================================================================
# Review Views (Stage 7)
# ============================================================================

class ReviewListView(generics.ListAPIView):
    """
    GET /catalog/products/{store_slug}/{product_slug}/reviews/ - List reviews for a product
    """
    serializer_class = ReviewSerializer
    permission_classes = [permissions.AllowAny]
    
    def get_queryset(self):
        store_slug = self.kwargs.get('store_slug')
        product_slug = self.kwargs.get('product_slug')
        
        product = get_object_or_404(Product, store__slug=store_slug, slug=product_slug)
        
        # Only return approved reviews
        return product.reviews.filter(is_approved=True).select_related(
            'buyer', 'product', 'product__store', 'order_item'
        ).prefetch_related('response')


class ReviewCreateView(generics.CreateAPIView):
    """
    POST /catalog/products/{store_slug}/{product_slug}/reviews/ - Create a review
    Only users with verified purchase (DELIVERED OrderItem) can review.
    """
    serializer_class = ReviewCreateSerializer
    permission_classes = [permissions.IsAuthenticated]


class ReviewRetrieveView(generics.RetrieveAPIView):
    """
    GET /catalog/reviews/{id}/ - Get a specific review
    """
    serializer_class = ReviewSerializer
    permission_classes = [permissions.AllowAny]
    queryset = Review.objects.filter(is_approved=True).select_related(
        'buyer', 'product', 'product__store', 'order_item'
    )
    lookup_field = 'id'


class ReviewResponseCreateView(generics.CreateAPIView):
    """
    POST /catalog/reviews/{review_id}/response/ - Create a response to a review
    Only the store owner can respond, and only once per review.
    """
    serializer_class = ReviewResponseCreateSerializer
    permission_classes = [permissions.IsAuthenticated]


class ReviewResponseRetrieveView(generics.RetrieveAPIView):
    """
    GET /catalog/reviews/{review_id}/response/ - Get the response to a review
    """
    serializer_class = ReviewResponseSerializer
    permission_classes = [permissions.AllowAny]
    queryset = ReviewResponse.objects.all().select_related('review', 'review__product', 'responder')
    lookup_field = 'review_id'
    lookup_url_kwarg = 'review_id'


class ProductReviewSummaryView(APIView):
    """
    GET /catalog/products/{store_slug}/{product_slug}/reviews/summary/ - Get review summary for a product
    Returns average rating, total reviews, and rating distribution.
    """
    permission_classes = [permissions.AllowAny]
    
    def get(self, request, store_slug, product_slug):
        product = get_object_or_404(Product, store__slug=store_slug, slug=product_slug)
        
        # Get all approved reviews
        reviews = product.reviews.filter(is_approved=True)
        
        # Calculate statistics
        total_reviews = reviews.count()
        
        if total_reviews > 0:
            # Calculate average rating
            from django.db.models import Avg
            avg_rating = reviews.aggregate(Avg('rating'))['rating__avg']
            
            # Rating distribution
            from django.db.models import Count
            rating_distribution = list(reviews.values('rating').annotate(
                count=Count('rating')
            ).order_by('rating'))
            
            # Convert to dict
            distribution = {item['rating']: item['count'] for item in rating_distribution}
            
            # Ensure all ratings 1-5 are present
            for rating in range(1, 6):
                if rating not in distribution:
                    distribution[rating] = 0
        else:
            avg_rating = 0
            distribution = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        
        # Get recent reviews
        recent_reviews = ReviewSerializer(
            reviews.order_by('-created_at')[:5],
            many=True,
            context={'request': request}
        ).data
        
        return Response({
            'product_id': product.id,
            'product_name': product.name,
            'total_reviews': total_reviews,
            'average_rating': float(avg_rating) if avg_rating else 0,
            'rating_distribution': distribution,
            'recent_reviews': recent_reviews
        }, status=status.HTTP_200_OK)


# ============================================================================
# Template Views
# ============================================================================

def _welcome_message(user):
    name = user.get_full_name().strip() or user.first_name or user.username or user.email
    hour = timezone.localtime(timezone.now()).hour
    if 5 <= hour < 12:
        messages = [
            f"Good morning, {name}! ☀️",
            f"Rise and shine, {name}! 🌅",
            f"Morning, {name}! ☕",
        ]
    elif 12 <= hour < 17:
        messages = [
            f"Good afternoon, {name}! 🌞",
            f"Hope your day is going great, {name}! 😎",
            f"Afternoon, {name}! 🌤️",
        ]
    elif 17 <= hour < 21:
        messages = [
            f"Good evening, {name}! 🌆",
            f"Time to unwind, {name}! 🌇",
            f"Evening, {name}! 🍵",
        ]
    else:
        messages = [
            f"Good night, {name}! 🌙",
            f"Still shopping, {name}? 🦉",
            f"Night owl, {name}! 🌌",
        ]
    return random.choice(messages)


def _card_review_annotations():
    review_stats = Review.objects.filter(
        product=OuterRef('pk'),
        is_approved=True,
    ).values('product').annotate(
        count=Count('id'),
        average=Avg('rating'),
    )
    return {
        'review_count': Coalesce(
            Subquery(review_stats.values('count')[:1], output_field=IntegerField()),
            0,
        ),
        'average_rating': Subquery(review_stats.values('average')[:1], output_field=FloatField()),
    }


def _product_popularity_annotations():
    from orders.models import OrderItem
    order_stats = OrderItem.objects.filter(
        product=OuterRef('pk'),
    ).values('product').annotate(count=Count('id'))
    annotations = _card_review_annotations()
    annotations['order_count'] = Coalesce(
        Subquery(order_stats.values('count')[:1], output_field=IntegerField()),
        0,
    )
    return annotations


def _card_reviews_prefetch():
    """Load only the fields needed for product-card rating badges."""
    return Prefetch(
        'reviews',
        queryset=Review.objects.filter(is_approved=True).only('product_id', 'rating'),
        to_attr='card_reviews',
    )


def _attach_card_review_stats(products):
    """Attach rating fields without joining reviews into the listing query.

    Joining reviews into the main products query forces both COUNT and the
    paginated SELECT to group over every review row. A small prefetch for only
    the current page keeps the work bounded to 12 products.
    """
    items = list(products)
    for product in items:
        if 'review_count' in product.__dict__ and 'average_rating' in product.__dict__:
            continue
        reviews = getattr(product, 'card_reviews', None)
        if reviews is None:
            reviews = list(product.reviews.filter(is_approved=True).only('rating'))
        product.review_count = len(reviews)
        product.average_rating = (
            sum(review.rating for review in reviews) / product.review_count
            if product.review_count else None
        )
    return items


def _product_cards_page_response(request, paginator, extra_context=None):
    """Render one product-card page and expose pagination state in headers.

    The infinite-scroll JavaScript must know whether another page exists.
    Relying on an empty HTML response is fragile and previously allowed the
    browser to request the same page forever.
    """
    try:
        products_page = paginator.page(request.GET.get('page'))
    except (EmptyPage, PageNotAnInteger, InvalidPage):
        response = HttpResponse('')
    else:
        products_page.object_list = _attach_card_review_stats(products_page.object_list)
        context = {'products': products_page}
        if extra_context:
            context.update(extra_context)
        response = render(request, 'catalog/_product_items.html', context)
        has_next = products_page.has_next()
        response['X-Has-Next'] = 'true' if has_next else 'false'
        if has_next:
            response['X-Next-Page'] = str(products_page.next_page_number())
        return response

    response['X-Has-Next'] = 'false'
    return response


def home(request):
    """
    Template view for home page / landing page.
    """
    from .models import Category, Product, PromoBanner
    from stores.models import Store
    from types import SimpleNamespace
    from django.urls import reverse
    
    # Build hero slides from active top-level categories that have images
    # Fetch recent active top-level categories with images; avoid slow order_by('?').
    hero_categories = list(Category.objects.filter(
        is_active=True,
        image__isnull=False,
        parent__isnull=True
    ).exclude(image='').order_by('-created_at')[:6])
    
    bg_colors = ['#FBE6D1', '#E8F4FD', '#F2E8FF', '#FFF2D9']
    if hero_categories:
        promo_banners = []
        for i, cat in enumerate(hero_categories):
            promo_banners.append(SimpleNamespace(
                title=cat.name,
                title_accent='',
                subtitle=(cat.description or '')[:300],
                cta_text='Shop Now',
                cta_link=reverse('catalog:category', args=[cat.slug]),
                bg_color=bg_colors[i % len(bg_colors)],
                image=SimpleNamespace(url=cat.image)
            ))
    else:
        # Fallback to manually-curated promo banners
        promo_banners = list(PromoBanner.objects.filter(is_active=True).order_by('order'))
    
    # Get active categories (for category track) with product counts
    categories = Category.objects.filter(
        is_active=True, parent__isnull=True
    ).annotate(
        product_count=Count('products', filter=Q(products__is_active=True))
    )[:6]
    
    # All active products by popularity (reviews + orders), newest as tie-breaker.
    # Paginated so the home page lazy-loads them with a "Load more" button.
    all_products = Product.objects.filter(
        is_active=True
    ).select_related('store', 'category').prefetch_related('images', 'variants').annotate(
        **_product_popularity_annotations(),
        popularity=F('review_count') + F('order_count')
    ).order_by('-is_on_offer', '-popularity', '-created_at', '-id')

    featured_products = all_products[:10]  # used for "handpicked" fallback below

    paginator = Paginator(all_products, 12)
    page_obj = paginator.get_page(request.GET.get('page') or 1)

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' and request.GET.get('page'):
        # "Load more" request: return only the product cards for that page
        return _product_cards_page_response(request, paginator)
    
    # Get featured stores (approved stores with products)
    featured_stores = Store.objects.filter(
        status=Store.Status.APPROVED,
        products__isnull=False
    ).distinct().select_related('owner')[:4]
    
    # Stats for landing page copy
    total_products = paginator.count
    total_stores = Store.objects.filter(status=Store.Status.APPROVED).count()
    
    welcome_message = None
    if request.user.is_authenticated:
        welcome_message = _welcome_message(request.user)
    
    # Build "Handpicked for you" from categories the user/cart has shown interest in
    from orders.models import Cart, OrderItem
    interested_category_ids = set()
    interacted_product_ids = set()
    
    if request.user.is_authenticated:
        cart = Cart.objects.filter(user=request.user).prefetch_related('items__product').first()
        if cart:
            for item in cart.items.all():
                if item.product.category_id:
                    interested_category_ids.add(item.product.category_id)
                interacted_product_ids.add(item.product_id)
        for item in OrderItem.objects.filter(order__user=request.user).select_related('product')[:50]:
            if item.product.category_id:
                interested_category_ids.add(item.product.category_id)
            interacted_product_ids.add(item.product_id)
    else:
        session_key = request.session.session_key
        if session_key:
            cart = Cart.objects.filter(session_key=session_key).prefetch_related('items__product').first()
            if cart:
                for item in cart.items.all():
                    if item.product.category_id:
                        interested_category_ids.add(item.product.category_id)
                    interacted_product_ids.add(item.product_id)
    
    top_picks = []
    if interested_category_ids:
        top_picks = list(Product.objects.filter(
            is_active=True,
            category_id__in=interested_category_ids
        ).exclude(
            id__in=interacted_product_ids
        ).select_related('store', 'category').prefetch_related('images', 'variants').annotate(
            **_product_popularity_annotations(),
            popularity=F('review_count') + F('order_count')
        ).order_by('-is_on_offer', '-popularity', '-created_at', '-id')[:10])
    
    if not top_picks:
        top_picks = featured_products[:10]
    
    # Offers strip — products currently on offer
    offer_products = list(all_products.filter(is_on_offer=True)[:8])

    # Social proof — recent approved reviews + aggregate stats
    from .models import Review
    latest_reviews = list(
        Review.objects.filter(is_approved=True)
        .select_related('buyer', 'product')
        .order_by('-created_at')[:3]
    )
    review_stats = Review.objects.filter(is_approved=True).aggregate(
        total=Count('id'),
        avg_rating=Avg('rating'),
    )

    context = {
        'categories': categories,
        'promo_banners': promo_banners,
        'products': page_obj,
        'featured_products': featured_products,
        'top_picks': top_picks,
        'featured_stores': featured_stores,
        'total_products': total_products,
        'total_stores': total_stores,
        'welcome_message': welcome_message,
        'offer_products': offer_products,
        'latest_reviews': latest_reviews,
        'total_reviews': review_stats['total'] or 0,
        'avg_site_rating': review_stats['avg_rating'],
    }
    
    return render(request, 'catalog/home.html', context)


def category_browse(request, category_slug=None):
    """
    Template view for category/browse page with filtering and sorting.
    """
    from .models import Category, Product
    from stores.models import Store
    
    # Get category if specified
    category = None
    if category_slug:
        category = get_object_or_404(Category, slug=category_slug, is_active=True)
    
    # Start with base queryset
    products = Product.objects.filter(is_active=True)
    
    # Filter by category
    if category:
        # Include all descendants
        descendants = category.get_all_descendants()
        descendant_ids = [d.id for d in descendants]
        products = products.filter(
            Q(category=category) | Q(category__in=descendant_ids)
        )
    
    # Apply sorting and optional store filter
    store_slug = request.GET.get('store')
    sort = request.GET.get('sort', 'newest')
    q = request.GET.get('q', '').strip()
    
    if store_slug:
        products = products.filter(store__slug=store_slug)
    
    if q:
        products = products.filter(
            Q(name__icontains=q) | Q(description__icontains=q)
        )
    
    # Price range filters
    min_price = request.GET.get('min_price')
    if min_price:
        try:
            products = products.filter(base_price__gte=float(min_price))
        except ValueError:
            pass
    max_price = request.GET.get('max_price')
    if max_price:
        try:
            products = products.filter(base_price__lte=float(max_price))
        except ValueError:
            pass
    
    # Stock availability filter
    in_stock = request.GET.get('in_stock')
    if in_stock:
        if in_stock.lower() == 'true':
            products = products.filter(
                Q(always_in_stock=True) | Q(stock_quantity__gt=0) | Q(variants__stock_quantity__gt=0)
            ).distinct()
        elif in_stock.lower() == 'false':
            products = products.filter(
                always_in_stock=False,
                stock_quantity=0
            ).exclude(
                variants__stock_quantity__gt=0
            ).distinct()
    
    # On-offer filter
    if request.GET.get('on_offer'):
        products = products.filter(is_on_offer=True)

    # Apply sorting (offer products always come first)
    if sort == 'price':
        products = products.order_by('-is_on_offer', 'base_price', 'id')
    elif sort == '-price':
        products = products.order_by('-is_on_offer', '-base_price', '-id')
    elif sort == 'newest':
        products = products.order_by('-is_on_offer', '-created_at', '-id')
    elif sort == '-newest':
        products = products.order_by('-is_on_offer', 'created_at', 'id')
    elif sort == 'best_selling':
        from orders.models import OrderItem
        products = products.annotate(
            total_sold=Count('order_items', filter=Q(order_items__status=OrderItem.Status.DELIVERED)),
            total_revenue=Sum('order_items__total_price', filter=Q(order_items__status=OrderItem.Status.DELIVERED))
        ).order_by('-is_on_offer', '-total_revenue', '-total_sold', '-id')
    else:
        products = products.order_by('-is_on_offer', '-created_at', '-id')
    
    products = products.select_related('store', 'category').prefetch_related(
        'images',
        'variants',
        _card_reviews_prefetch(),
    )
    
    # Paginate products
    paginator = Paginator(products, 12)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' and request.GET.get('page'):
        return _product_cards_page_response(
            request,
            paginator,
            {'show_card_actions': True},
        )

    page_obj.object_list = _attach_card_review_stats(page_obj.object_list)
    context = {
        'category': category,
        'products': page_obj,
        'page_obj': page_obj,
        'paginator': paginator,
        'filters': {
            'store': store_slug,
            'sort': sort,
            'q': q,
        },
        'show_card_actions': True,
    }

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return render(request, 'catalog/_product_results.html', context)

    # Get all stores for filter dropdown
    stores = Store.objects.filter(status=Store.Status.APPROVED).values('slug', 'name')
    # Get all categories for sidebar
    categories = Category.objects.filter(is_active=True, parent__isnull=True)
    context['stores'] = list(stores)
    context['categories'] = categories

    return render(request, 'catalog/category_browse.html', context)


def search_results(request):
    """
    Template view for search results page.
    """
    from .models import Product
    from stores.models import Store
    
    query = request.GET.get('q', '')
    
    if not query:
        return render(request, 'catalog/search_results.html', {
            'query': query,
            'products': [],
            'total_results': 0
        })
    
    # Search products using the same logic as the API
    products = Product.objects.filter(is_active=True)
    
    # Search query
    from django.db import connection
    vendor = connection.vendor
    
    if vendor == 'postgresql':
        # Use Postgres full-text search
        from django.contrib.postgres.search import SearchVector, SearchQuery, SearchRank, TrigramSimilarity
        
        search_vector = SearchVector('name', weight='A') + SearchVector('description', weight='B')
        search_query = SearchQuery(query)
        
        products = products.annotate(
            search_rank=SearchRank(search_vector, search_query),
            search_similarity=TrigramSimilarity('name', query) + TrigramSimilarity('description', query)
        ).filter(
            Q(search_vector=search_query) | 
            Q(name__icontains=query) | 
            Q(description__icontains=query)
        ).order_by('-is_on_offer', '-search_rank', '-search_similarity', '-id')
    else:
        # Fall back to simple icontains
        products = products.filter(
            Q(name__icontains=query) | Q(description__icontains=query)
        ).order_by('-is_on_offer', '-created_at', '-id')
    
    products = products.select_related('store', 'category').prefetch_related(
        'images',
        'variants',
        _card_reviews_prefetch(),
    )
    
    # Paginate products
    paginator = Paginator(products, 12)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    page_obj.object_list = _attach_card_review_stats(page_obj.object_list)
    
    context = {
        'query': query,
        'products': page_obj,
        'page_obj': page_obj,
        'paginator': paginator,
        'total_results': paginator.count,
        'show_card_actions': True,
    }
    
    return render(request, 'catalog/search_results.html', context)


def product_detail(request, store_slug, product_slug):
    """
    Template view for product detail page.
    """
    from django.db.models import Prefetch
    from .models import Product, Review

    product = get_object_or_404(
        Product.objects.select_related('store', 'category').prefetch_related(
            'images',
            'variants',
            Prefetch(
                'reviews',
                queryset=Review.objects.filter(is_approved=True)
                                       .select_related('buyer')
                                       .order_by('-created_at'),
                to_attr='approved_reviews',
            ),
        ),
        store__slug=store_slug,
        slug=product_slug,
        is_active=True,
    )

    # Use the prefetched approved reviews; compute stats in memory.
    reviews = product.approved_reviews
    review_count = len(reviews)
    avg_rating = (sum(r.rating for r in reviews) / review_count) if review_count else 0

    # Check if user can review
    can_review = False
    has_reviewed = False
    if request.user.is_authenticated:
        can_review = Review.can_review(request.user, product)
        has_reviewed = Review.has_reviewed(request.user, product)

    # Default shipping address for authenticated "Order Now" flow
    default_shipping_address = None
    if request.user.is_authenticated:
        from orders.models import Address
        default_shipping_address = request.user.addresses.filter(
            is_default=True
        ).first()

    context = {
        'product': product,
        'reviews': reviews,
        'avg_rating': avg_rating,
        'review_count': review_count,
        'can_review': can_review,
        'has_reviewed': has_reviewed,
        'default_shipping_address': default_shipping_address,
    }

    return render(request, 'catalog/product_detail.html', context)


def store_profile(request, store_slug):
    """
    Template view for public store profile page.
    """
    from django.db.models import Avg, Count
    from stores.models import Store
    from .models import Product, Review

    store = get_object_or_404(Store, slug=store_slug, status=Store.Status.APPROVED)

    # Get store's products with review stats (select store as well to avoid N+1).
    products = Product.objects.filter(
        store=store,
        is_active=True
    ).select_related('store', 'category').prefetch_related(
        'images',
        'variants',
        _card_reviews_prefetch(),
    ).order_by('-is_on_offer', '-created_at', '-id')

    # Paginate products
    paginator = Paginator(products, 12)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    page_obj.object_list = _attach_card_review_stats(page_obj.object_list)

    # Calculate store rating in a single aggregate join instead of a large IN list.
    store_stats = Review.objects.filter(
        product__store=store,
        is_approved=True
    ).aggregate(avg=Avg('rating'), count=Count('id'))
    avg_rating = store_stats['avg'] or 0
    review_count = store_stats['count'] or 0

    context = {
        'store': store,
        'products': page_obj,
        'page_obj': page_obj,
        'paginator': paginator,
        'avg_rating': avg_rating,
        'review_count': review_count,
        'product_count': paginator.count,
        'show_card_actions': True,
    }

    return render(request, 'catalog/store_profile.html', context)


# ============================================================================
# Product Request Views
# ============================================================================

class IsProductRequestOwnerOrAdmin(permissions.BasePermission):
    """
    Allows a user to view their own product request, and platform admins to view any.
    """
    def has_object_permission(self, request, view, obj):
        if request.user.is_platform_admin():
            return True
        return obj.user == request.user


class ProductRequestListCreateView(generics.ListCreateAPIView):
    """
    GET /catalog/products/request/ - List the current user's product requests.
    POST /catalog/products/request/ - Submit a new product request (buyers).
    """
    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsBuyer()]
        return [permissions.IsAuthenticated()]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return ProductRequestCreateSerializer
        return ProductRequestSerializer

    def get_queryset(self):
        return ProductRequest.objects.filter(user=self.request.user).select_related('user', 'category')


class ProductRequestAdminListView(generics.ListAPIView):
    """
    GET /catalog/products/request/all/ - List all product requests (platform admins).
    """
    serializer_class = ProductRequestSerializer
    permission_classes = [IsPlatformAdmin]
    queryset = ProductRequest.objects.all().select_related('user', 'category')


class ProductRequestDetailUpdateView(generics.RetrieveUpdateAPIView):
    """
    GET /catalog/products/request/<id>/ - Retrieve a single product request.
    PATCH /catalog/products/request/<id>/ - Update status and admin notes (platform admins).
    """
    lookup_field = 'pk'
    queryset = ProductRequest.objects.all().select_related('user', 'category')

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [permissions.IsAuthenticated(), IsProductRequestOwnerOrAdmin()]
        return [IsPlatformAdmin()]

    def get_serializer_class(self):
        if self.request.method in permissions.SAFE_METHODS:
            return ProductRequestSerializer
        return ProductRequestStatusUpdateSerializer

