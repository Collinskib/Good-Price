from django.urls import path
from .views import (
    StoreApplicationView,
    PendingApplicationsListView,
    StoreAdminDetailView,
    ApproveStoreView,
    RejectStoreView,
    SuspendStoreView,
    UnsuspendStoreView,
    PublicStoreProfileView,
    UserStoreView,
    dashboard_home_view,
    products_view,
    bulk_upload_view,
    orders_view,
    analytics_view,
    payouts_view,
    store_profile_edit_view,
    reports_view,
    admin_dashboard_view,
    admin_stores_view,
    admin_commission_view,
    admin_analytics_view,
    admin_flags_view,
)
from .dashboard_views import (
    StoreOwnerProfileView,
    StoreOwnerProductListView,
    StoreOwnerOrderListView,
    StoreOwnerOrderDetailView,
    StoreOwnerOrderItemStatusUpdateView,
    SalesAnalyticsView,
    PayoutSummaryView,
)
from .admin_dashboard_views import (
    PlatformAdminStoreListView,
    PlatformAdminStoreDetailView,
    BulkStoreStatusUpdateView,
    GlobalCommissionSettingsView,
    StoreCommissionOverrideView,
    EffectiveCommissionView,
    PlatformAnalyticsView,
    FlaggedOrdersListView,
    FlagDetailView,
    ModerateStoreView,
    ModerateProductView,
)

app_name = 'stores'

urlpatterns = [
    # Template Views (Store Owner Dashboard)
    path('dashboard/', dashboard_home_view, name='dashboard'),
    path('dashboard/products-ui/', products_view, name='products'),
    path('dashboard/products/bulk-upload/', bulk_upload_view, name='bulk-upload'),
    path('dashboard/orders-ui/', orders_view, name='orders'),
    path('dashboard/analytics-ui/', analytics_view, name='analytics'),
    path('dashboard/payouts-ui/', payouts_view, name='payouts'),
    path('dashboard/edit-store/', store_profile_edit_view, name='edit-store'),
    path('dashboard/reports/', reports_view, name='reports'),
    
    # Template Views (Platform Admin Dashboard - Stage 14)
    path('admin/dashboard/', admin_dashboard_view, name='admin-dashboard'),
    path('admin/dashboard/stores/', admin_stores_view, name='admin-stores'),
    path('admin/dashboard/commission/', admin_commission_view, name='admin-commission'),
    path('admin/dashboard/analytics/', admin_analytics_view, name='admin-analytics'),
    path('admin/dashboard/flags/', admin_flags_view, name='admin-flags'),
    
    # Store application (seller onboarding) - must come before slug patterns
    path('apply/', StoreApplicationView.as_view(), name='store-apply'),
    
    # ========================================================================
    # Store Owner Dashboard Endpoints
    # ========================================================================
    
    # Store profile management
    path('dashboard/profile/', StoreOwnerProfileView.as_view(), name='store-owner-profile'),
    
    # Enhanced product management with pagination, sorting, filters
    path('dashboard/products/', StoreOwnerProductListView.as_view(), name='store-owner-products'),
    
    # Order management for store owner
    path('dashboard/orders/', StoreOwnerOrderListView.as_view(), name='store-owner-orders'),
    path('dashboard/orders/<int:order_item_id>/', StoreOwnerOrderDetailView.as_view(), name='store-owner-order-detail'),
    path('dashboard/orders/<int:order_item_id>/status/', StoreOwnerOrderItemStatusUpdateView.as_view(), name='store-owner-order-item-status'),
    
    # Sales analytics
    path('dashboard/analytics/', SalesAnalyticsView.as_view(), name='store-analytics'),
    
    # Payout summary (stubbed)
    path('dashboard/payouts/summary/', PayoutSummaryView.as_view(), name='store-payout-summary'),
    
    # ========================================================================
    # Platform Admin Dashboard Endpoints (Stage 6)
    # ========================================================================
    
    # Store approval/suspension endpoints (extended)
    # Note: bulk-update must come before <slug:slug> to avoid being matched as a slug
    path('admin/dashboard/stores/bulk-update/', BulkStoreStatusUpdateView.as_view(), name='admin-dashboard-bulk-store-update'),
    path('admin/dashboard/stores/', PlatformAdminStoreListView.as_view(), name='admin-dashboard-stores'),
    path('admin/dashboard/stores/<slug:slug>/', PlatformAdminStoreDetailView.as_view(), name='admin-dashboard-store-detail'),
    
    # Commission rate management
    path('admin/dashboard/commission/settings/', GlobalCommissionSettingsView.as_view(), name='admin-dashboard-commission-settings'),
    path('admin/dashboard/commission/store/<int:store_id>/', StoreCommissionOverrideView.as_view(), name='admin-dashboard-store-commission'),
    path('admin/dashboard/commission/effective/<int:store_id>/', EffectiveCommissionView.as_view(), name='admin-dashboard-effective-commission'),
    
    # Platform-wide analytics
    path('admin/dashboard/analytics/', PlatformAnalyticsView.as_view(), name='admin-dashboard-analytics'),
    
    # Dispute/flag system management
    path('admin/dashboard/flags/', FlaggedOrdersListView.as_view(), name='admin-dashboard-flags'),
    path('admin/dashboard/flags/<int:flag_id>/', FlagDetailView.as_view(), name='admin-dashboard-flag-detail'),
    path('admin/dashboard/flags/<int:flag_id>/<str:action>/', FlagDetailView.as_view(), name='admin-dashboard-flag-action'),
    
    # Content moderation
    path('admin/dashboard/moderate/store/<int:store_id>/', ModerateStoreView.as_view(), name='admin-dashboard-moderate-store'),
    path('admin/dashboard/moderate/product/<int:product_id>/', ModerateProductView.as_view(), name='admin-dashboard-moderate-product'),
    
    # ========================================================================
    # Admin endpoints
    # ========================================================================
    path('pending/', PendingApplicationsListView.as_view(), name='pending-applications'),
    path('my-store/', UserStoreView.as_view(), name='my-store'),
    path('admin/<slug:slug>/', StoreAdminDetailView.as_view(), name='store-admin-detail'),
    
    # Store status management (admin only) - must come before public profile
    path('<slug:slug>/approve/', ApproveStoreView.as_view(), name='store-approve'),
    path('<slug:slug>/reject/', RejectStoreView.as_view(), name='store-reject'),
    path('<slug:slug>/suspend/', SuspendStoreView.as_view(), name='store-suspend'),
    path('<slug:slug>/unsuspend/', UnsuspendStoreView.as_view(), name='store-unsuspend'),
    
    # Public endpoints - must come last
    path('<slug:slug>/', PublicStoreProfileView.as_view(), name='store-public-profile'),
]
