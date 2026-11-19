from django.urls import path, include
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
    
    # Dashboard API endpoints — also mounted at /api/stores/ in the root urlconf
    path('api/', include('stores.api_urls')),

    # Public endpoints - must come last
    path('<slug:slug>/', PublicStoreProfileView.as_view(), name='store-public-profile'),
]
