"""
API endpoints for the store dashboards, mounted at /api/stores/.

These are the JSON endpoints the dashboard templates fetch. Keeping them in a
separate module avoids path collisions with the HTML dashboard views in
stores/urls.py (e.g. admin/dashboard/stores/ exists as both a page and an API).
"""
from django.urls import path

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


urlpatterns = [
    # ========================================================================
    # Store Owner Dashboard Endpoints
    # ========================================================================
    path('dashboard/profile/', StoreOwnerProfileView.as_view(), name='store-owner-profile'),
    path('dashboard/products/', StoreOwnerProductListView.as_view(), name='store-owner-products'),
    path('dashboard/orders/', StoreOwnerOrderListView.as_view(), name='store-owner-orders'),
    path('dashboard/orders/<int:order_item_id>/', StoreOwnerOrderDetailView.as_view(), name='store-owner-order-detail'),
    path('dashboard/orders/<int:order_item_id>/status/', StoreOwnerOrderItemStatusUpdateView.as_view(), name='store-owner-order-item-status'),
    path('dashboard/analytics/', SalesAnalyticsView.as_view(), name='store-analytics'),
    path('dashboard/payouts/summary/', PayoutSummaryView.as_view(), name='store-payout-summary'),

    # ========================================================================
    # Platform Admin Dashboard Endpoints
    # ========================================================================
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
]
