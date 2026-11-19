from django.urls import include, path
from .views import (
    # Template views
    home,
    category_browse,
    search_results,
    product_detail,
    store_profile,
    # Category views
    CategoryListCreateView,
    CategoryRetrieveUpdateDestroyView,
    CategoryTreeView,
    # Product views
    ProductListView,
    ProductRetrieveView,
    ProductCreateView,
    ProductUpdateView,
    ProductDestroyView,
    # Product variant views
    ProductVariantListCreateView,
    ProductVariantRetrieveUpdateDestroyView,
    # Product image views
    ProductImageListCreateView,
    ProductImageRetrieveUpdateDestroyView,
    # CSV import
    ProductCSVBulkImportView,
    # Admin views
    AdminProductListView,
    AdminProductDeactivateView,
    AdminProductActivateView,
    # Review views
    ReviewListView,
    ReviewCreateView,
    ReviewRetrieveView,
    ReviewResponseCreateView,
    ReviewResponseRetrieveView,
    ProductReviewSummaryView,
    # Product request views
    ProductRequestListCreateView,
    ProductRequestAdminListView,
    ProductRequestDetailUpdateView,
)

app_name = 'catalog'

urlpatterns = [
    # ========================================================================
    # Template Views
    # ========================================================================
    path('', home, name='home'),
    path('browse/', category_browse, name='browse'),
    path('category/<slug:category_slug>/', category_browse, name='category'),
    path('search/', search_results, name='search'),
    path('store/<slug:store_slug>/', store_profile, name='store_profile'),
    path('product/<slug:store_slug>/<slug:product_slug>/', product_detail, name='product_detail'),
    
    # ========================================================================
    # API Categories
    # ========================================================================
    path('api/categories/', CategoryListCreateView.as_view(), name='category-list-create'),
    path('api/categories/tree/', CategoryTreeView.as_view(), name='category-tree'),
    path('api/categories/<slug:slug>/', CategoryRetrieveUpdateDestroyView.as_view(), name='category-detail'),
    
    # ========================================================================
    # Products
    # ========================================================================
    # Public product listing with filters
    path('products/', ProductListView.as_view(), name='product-list'),
    
    # Product creation (POST only, no store_slug in URL - store specified in body)
    path('products/create/', ProductCreateView.as_view(), name='product-create'),
    
    # ========================================================================
    # Product Requests (must come before the generic store-scoped product detail)
    # ========================================================================
    path('products/request/', ProductRequestListCreateView.as_view(), name='product-request-list-create'),
    path('products/request/all/', ProductRequestAdminListView.as_view(), name='product-request-admin-list'),
    path('products/request/<int:pk>/', ProductRequestDetailUpdateView.as_view(), name='product-request-detail-update'),

    # Store-scoped product detail and management
    path('products/<slug:store_slug>/<slug:slug>/', ProductRetrieveView.as_view(), name='product-detail'),
    path('products/<slug:store_slug>/<slug:slug>/update/', ProductUpdateView.as_view(), name='product-update'),
    path('products/<slug:store_slug>/<slug:slug>/delete/', ProductDestroyView.as_view(), name='product-delete'),
    
    # ========================================================================
    # Product Variants
    # ========================================================================
    path('products/<slug:store_slug>/<slug:product_slug>/variants/', ProductVariantListCreateView.as_view(), name='product-variant-list-create'),
    path('products/<slug:store_slug>/<slug:product_slug>/variants/<int:pk>/', ProductVariantRetrieveUpdateDestroyView.as_view(), name='product-variant-detail'),
    
    # ========================================================================
    # Product Images
    # ========================================================================
    path('products/<slug:store_slug>/<slug:product_slug>/images/', ProductImageListCreateView.as_view(), name='product-image-list-create'),
    path('products/<slug:store_slug>/<slug:product_slug>/images/<int:pk>/', ProductImageRetrieveUpdateDestroyView.as_view(), name='product-image-detail'),
    
    # ========================================================================
    # CSV Import — shared with the /api/catalog/ root mount
    # ========================================================================
    path('api/', include('catalog.api_urls')),
    
    # ========================================================================
    # Reviews (Stage 7)
    # ========================================================================
    path('products/<slug:store_slug>/<slug:product_slug>/reviews/', ReviewListView.as_view(), name='product-reviews'),
    path('products/<slug:store_slug>/<slug:product_slug>/reviews/create/', ReviewCreateView.as_view(), name='product-review-create'),
    path('products/<slug:store_slug>/<slug:product_slug>/reviews/summary/', ProductReviewSummaryView.as_view(), name='product-review-summary'),
    path('reviews/<int:pk>/', ReviewRetrieveView.as_view(), name='review-detail'),
    path('reviews/<int:review_id>/response/create/', ReviewResponseCreateView.as_view(), name='review-response-create'),
    path('reviews/<int:review_id>/response/', ReviewResponseRetrieveView.as_view(), name='review-response-detail'),
    
    # ========================================================================
    # Admin Endpoints
    # ========================================================================
    path('admin/products/', AdminProductListView.as_view(), name='admin-product-list'),
    path('admin/products/<slug:store_slug>/<slug:slug>/deactivate/', AdminProductDeactivateView.as_view(), name='admin-product-deactivate'),
    path('admin/products/<slug:store_slug>/<slug:slug>/activate/', AdminProductActivateView.as_view(), name='admin-product-activate'),
]
