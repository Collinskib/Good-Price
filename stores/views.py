from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import PermissionDenied, NotFound
from django.shortcuts import get_object_or_404, render, redirect
from django.db.models import Q
from django.contrib.auth.decorators import login_required

from .models import Store
from .serializers import (
    StoreApplicationSerializer,
    StoreAdminSerializer,
    StorePublicSerializer,
    PendingStoreApplicationSerializer,
    StoreListSerializer,
)
from accounts.models import User


class StoreApplicationView(APIView):
    """
    Endpoint for users to apply for a store.
    POST /stores/apply/ (JSON or HTML form)
    GET  /stores/apply/ (HTML form)
    """
    permission_classes = [permissions.IsAuthenticated]

    def _is_html_request(self, request):
        return request.content_type is not None and (
            request.content_type.startswith('application/x-www-form-urlencoded') or
            request.content_type.startswith('multipart/form-data')
        )

    def _check_can_apply(self, user):
        if Store.objects.filter(owner=user).exists():
            raise PermissionDenied("You already have a store application.")
        if user.is_store_owner():
            raise PermissionDenied("You are already a store owner.")

    def get(self, request):
        return render(request, 'stores/store_apply.html')

    def post(self, request):
        self._check_can_apply(request.user)

        serializer = StoreApplicationSerializer(
            data=request.data,
            context={'request': request}
        )
        if serializer.is_valid():
            serializer.save()
            if self._is_html_request(request):
                return redirect('stores:dashboard')
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        if self._is_html_request(request):
            return render(
                request,
                'stores/store_apply.html',
                {'errors': serializer.errors, 'data': request.data},
                status=status.HTTP_400_BAD_REQUEST
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PendingApplicationsListView(generics.ListAPIView):
    """
    Endpoint for admins to list all pending store applications.
    GET /stores/pending/
    """
    serializer_class = PendingStoreApplicationSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        # Only admins can access this
        if not self.request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can view pending applications.")
        
        return Store.objects.filter(
            status=Store.Status.PENDING,
            store_type=Store.StoreType.VENDOR
        ).select_related('owner').order_by('-created_at')


class StoreAdminDetailView(generics.RetrieveUpdateAPIView):
    """
    Endpoint for admins to view and update store details.
    GET, PUT, PATCH /stores/admin/{slug}/
    """
    serializer_class = StoreAdminSerializer
    permission_classes = [permissions.IsAuthenticated]
    lookup_field = 'slug'
    queryset = Store.objects.select_related('owner')
    
    def get_permissions(self):
        if self.request.method in ['PUT', 'PATCH']:
            return [permissions.IsAuthenticated(), permissions.IsAdminUser()]
        return [permissions.IsAuthenticated()]
    
    def get_queryset(self):
        # Admins can see all stores
        if self.request.user.is_platform_admin():
            return Store.objects.select_related('owner')
        # Store owners can only see their own store
        return Store.objects.filter(owner=self.request.user).select_related('owner')


class ApproveStoreView(APIView):
    """
    Endpoint for admins to approve a store application.
    POST /stores/{slug}/approve/
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, slug):
        store = get_object_or_404(Store, slug=slug)
        
        # Only admins can approve
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can approve stores.")
        
        # Can only approve pending stores
        if store.status != Store.Status.PENDING:
            return Response(
                {'error': f'Store is not in pending status. Current status: {store.get_status_display()}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Approve the store
        store.status = Store.Status.APPROVED
        store.save()
        
        # Add store_owner role to user
        store.owner.add_role(User.Role.STORE_OWNER)
        
        serializer = StoreAdminSerializer(store)
        return Response(serializer.data, status=status.HTTP_200_OK)


class RejectStoreView(APIView):
    """
    Endpoint for admins to reject a store application.
    POST /stores/{slug}/reject/
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, slug):
        store = get_object_or_404(Store, slug=slug)
        
        # Only admins can reject
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can reject stores.")
        
        # Can only reject pending stores
        if store.status != Store.Status.PENDING:
            return Response(
                {'error': f'Store is not in pending status. Current status: {store.get_status_display()}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Reject the store
        store.status = Store.Status.REJECTED
        store.save()
        
        serializer = StoreAdminSerializer(store)
        return Response(serializer.data, status=status.HTTP_200_OK)


class SuspendStoreView(APIView):
    """
    Endpoint for admins to suspend a store.
    POST /stores/{slug}/suspend/
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, slug):
        store = get_object_or_404(Store, slug=slug)
        
        # Only admins can suspend
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can suspend stores.")
        
        # Can only suspend approved stores
        if store.status != Store.Status.APPROVED:
            return Response(
                {'error': f'Store is not in approved status. Current status: {store.get_status_display()}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Suspend the store
        store.status = Store.Status.SUSPENDED
        store.save()
        
        # Remove store_owner role from user
        store.owner.remove_role(User.Role.STORE_OWNER)
        
        serializer = StoreAdminSerializer(store)
        return Response(serializer.data, status=status.HTTP_200_OK)


class UnsuspendStoreView(APIView):
    """
    Endpoint for admins to unsuspend a store.
    POST /stores/{slug}/unsuspend/
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, slug):
        store = get_object_or_404(Store, slug=slug)
        
        # Only admins can unsuspend
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can unsuspend stores.")
        
        # Can only unsuspend suspended stores
        if store.status != Store.Status.SUSPENDED:
            return Response(
                {'error': f'Store is not in suspended status. Current status: {store.get_status_display()}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Unsuspend the store
        store.status = Store.Status.APPROVED
        store.save()
        
        # Add store_owner role back to user
        store.owner.add_role(User.Role.STORE_OWNER)
        
        serializer = StoreAdminSerializer(store)
        return Response(serializer.data, status=status.HTTP_200_OK)


class PublicStoreProfileView(generics.RetrieveAPIView):
    """
    Public endpoint to view an approved store's profile.
    GET /stores/{slug}/
    """
    serializer_class = StorePublicSerializer
    lookup_field = 'slug'
    permission_classes = [permissions.AllowAny]
    
    def get_queryset(self):
        # Only return approved stores
        return Store.objects.filter(
            status=Store.Status.APPROVED
        )
    
    def get_object(self):
        queryset = self.get_queryset()
        slug = self.kwargs.get('slug')
        
        try:
            obj = queryset.get(slug=slug)
            return obj
        except Store.DoesNotExist:
            raise NotFound(f"Store with slug '{slug}' not found or not approved.")


class UserStoreView(generics.RetrieveAPIView):
    """
    Endpoint for a user to view their own store.
    GET /stores/my-store/
    """
    serializer_class = StoreAdminSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_object(self):
        store = Store.objects.filter(owner=self.request.user).first()
        
        if not store:
            raise NotFound("You do not have a store.")
        
        return store


# ============================================================================
# Template Views (Store Owner Dashboard)
# ============================================================================

@login_required
def dashboard_home_view(request):
    """
    Template view for store owner dashboard home.
    """
    from django.db.models import Sum, Count
    from orders.models import OrderItem, Order
    from catalog.models import Product
    from datetime import timedelta
    from django.utils import timezone
    
    store = Store.objects.filter(owner=request.user).first()
    
    if not store:
        return render(request, 'stores/no_store.html')
    
    # Calculate quick stats
    now = timezone.now()
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)
    
    # Revenue this week
    weekly_revenue = OrderItem.objects.filter(
        store=store,
        order__payment_status=Order.PaymentStatus.PAID,
        order__created_at__gte=week_ago
    ).aggregate(total=Sum('total_price'))['total'] or 0
    
    # Revenue this month
    monthly_revenue = OrderItem.objects.filter(
        store=store,
        order__payment_status=Order.PaymentStatus.PAID,
        order__created_at__gte=month_ago
    ).aggregate(total=Sum('total_price'))['total'] or 0
    
    # Pending orders
    pending_orders = OrderItem.objects.filter(
        store=store,
        status='pending'
    ).count()
    
    # Low stock alerts (stock < 5, excluding always in stock)
    low_stock_products = Product.objects.filter(
        store=store,
        always_in_stock=False,
        stock_quantity__lt=5,
        is_active=True
    ).count()

    # Products currently marked as on offer for the dashboard carousel
    offer_products = Product.objects.filter(
        store=store,
        is_on_offer=True,
        is_active=True
    ).select_related('store', 'category').prefetch_related('images').order_by('-updated_at')[:12]
    
    context = {
        'store': store,
        'weekly_revenue': weekly_revenue,
        'monthly_revenue': monthly_revenue,
        'pending_orders': pending_orders,
        'low_stock_products': low_stock_products,
        'offer_products': offer_products,
    }
    
    return render(request, 'stores/dashboard_home.html', context)


@login_required
def products_view(request):
    """
    Template view for product management.
    """
    store = Store.objects.filter(owner=request.user).first()
    
    if not store:
        return render(request, 'stores/no_store.html')
    
    context = {
        'store': store,
    }
    
    return render(request, 'stores/products.html', context)


@login_required
def bulk_upload_view(request):
    """
    Template view for bulk CSV upload.
    """
    store = Store.objects.filter(owner=request.user).first()
    
    if not store:
        return render(request, 'stores/no_store.html')
    
    context = {
        'store': store,
    }
    
    return render(request, 'stores/bulk_upload.html', context)


@login_required
def orders_view(request):
    """
    Template view for order management.
    """
    from orders.models import OrderItem
    
    store = Store.objects.filter(owner=request.user).first()
    
    if not store:
        return render(request, 'stores/no_store.html')
    
    # Get initial orders
    order_items = OrderItem.objects.filter(
        store=store
    ).select_related('order', 'product').order_by('-created_at')[:20]
    
    context = {
        'store': store,
        'order_items': order_items,
    }
    
    return render(request, 'stores/orders.html', context)


@login_required
def analytics_view(request):
    """
    Template view for sales analytics.
    """
    store = Store.objects.filter(owner=request.user).first()
    
    if not store:
        return render(request, 'stores/no_store.html')
    
    context = {
        'store': store,
    }
    
    return render(request, 'stores/analytics.html', context)


@login_required
def payouts_view(request):
    """
    Template view for payout summary.
    """
    store = Store.objects.filter(owner=request.user).first()
    
    if not store:
        return render(request, 'stores/no_store.html')
    
    context = {
        'store': store,
    }
    
    return render(request, 'stores/payouts.html', context)


@login_required
def store_profile_edit_view(request):
    """
    Template view for store profile editing.
    """
    store = Store.objects.filter(owner=request.user).first()
    
    if not store:
        return render(request, 'stores/no_store.html')
    
    context = {
        'store': store,
    }
    
    return render(request, 'stores/store_profile_edit.html', context)


@login_required
def reports_view(request):
    """
    Template view for a store's performance report.
    
    Store owners see their own store. Platform admins can pass ?store=<slug>
    to view any store's report.
    """
    from django.db.models import Sum, Q, Coalesce, Value, DecimalField
    from decimal import Decimal
    from orders.models import Order, OrderItem
    from catalog.models import Product

    store_slug = request.GET.get('store')
    if store_slug and request.user.is_platform_admin():
        store = get_object_or_404(Store, slug=store_slug)
    else:
        store = Store.objects.filter(owner=request.user).first()
        if not store:
            return render(request, 'stores/no_store.html')

    valid_statuses = [
        OrderItem.Status.CONFIRMED,
        OrderItem.Status.PROCESSING,
        OrderItem.Status.SHIPPED,
        OrderItem.Status.DELIVERED,
    ]

    products = Product.objects.filter(store=store, is_active=True).annotate(
        total_sold=Coalesce(
            Sum('order_items__quantity', filter=Q(order_items__status__in=valid_statuses)),
            0
        ),
        total_revenue=Coalesce(
            Sum('order_items__total_price', filter=Q(order_items__status__in=valid_statuses)),
            Value(Decimal('0'), output_field=DecimalField())
        )
    )

    total_stock = 0
    total_stock_worth = Decimal('0')
    total_units_sold = 0
    total_revenue = Decimal('0')
    total_profit = Decimal('0')
    zero_sales_products = []

    for product in products:
        buying_price = product.initial_buying_price if product.initial_buying_price is not None else product.base_price
        product.buying_price = buying_price
        product.stock_worth = (buying_price or Decimal('0')) * product.stock_quantity
        product.profit = product.total_revenue - ((buying_price or Decimal('0')) * product.total_sold)
        product.margin = (product.profit / product.total_revenue * 100) if product.total_revenue else Decimal('0')

        total_stock += product.stock_quantity
        total_stock_worth += product.stock_worth
        total_units_sold += product.total_sold
        total_revenue += product.total_revenue
        total_profit += product.profit

        if product.total_sold == 0:
            zero_sales_products.append(product)

    sorted_by_revenue = sorted(products, key=lambda p: p.total_revenue, reverse=True)
    top_products = sorted_by_revenue[:10]
    least_products = sorted(products, key=lambda p: p.total_revenue)[:10]

    profit_margin = (total_profit / total_revenue * 100) if total_revenue else Decimal('0')

    context = {
        'store': store,
        'products': products,
        'top_products': top_products,
        'least_products': least_products,
        'zero_sales_products': zero_sales_products[:10],
        'total_products': products.count(),
        'total_stock': total_stock,
        'total_stock_worth': total_stock_worth,
        'total_units_sold': total_units_sold,
        'total_revenue': total_revenue,
        'total_profit': total_profit,
        'profit_margin': profit_margin,
    }

    return render(request, 'stores/reports.html', context)


# ============================================================================
# Platform Admin Dashboard Template Views (Stage 14)
# ============================================================================

@login_required
def admin_dashboard_view(request):
    """
    Template view for platform admin dashboard home.
    Only accessible to platform admins.
    """
    if not request.user.is_platform_admin():
        return render(request, 'errors/403.html', status=403)
    
    context = {}
    return render(request, 'stores/admin_dashboard.html', context)


@login_required
def admin_stores_view(request):
    """
    Template view for platform admin store management.
    Only accessible to platform admins.
    """
    if not request.user.is_platform_admin():
        return render(request, 'errors/403.html', status=403)
    
    context = {}
    return render(request, 'stores/admin_stores.html', context)


@login_required
def admin_commission_view(request):
    """
    Template view for platform admin commission management.
    Only accessible to platform admins.
    """
    if not request.user.is_platform_admin():
        return render(request, 'errors/403.html', status=403)
    
    context = {}
    return render(request, 'stores/admin_commission.html', context)


@login_required
def admin_analytics_view(request):
    """
    Template view for platform admin analytics.
    Only accessible to platform admins.
    """
    if not request.user.is_platform_admin():
        return render(request, 'errors/403.html', status=403)
    
    context = {}
    return render(request, 'stores/admin_analytics.html', context)


@login_required
def admin_flags_view(request):
    """
    Template view for platform admin flagged orders management.
    Only accessible to platform admins.
    """
    if not request.user.is_platform_admin():
        return render(request, 'errors/403.html', status=403)
    
    context = {}
    return render(request, 'stores/admin_flags.html', context)
