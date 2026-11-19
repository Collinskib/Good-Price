"""
Platform Admin Dashboard API Views

This module contains all the API endpoints for platform-wide administration,
including:
- Store approval/suspension (extending Stage 2)
- Commission rate management (global default + per-store override)
- Platform-wide analytics
- Dispute/flag system management
- Content moderation (deactivate products/stores)
"""
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import PermissionDenied, NotFound
from django.db.models import Q, F, Sum, Count, DecimalField
from django.db.models.functions import TruncDate, TruncWeek, TruncMonth
from decimal import Decimal

from .models import Store
from .serializers import (
    StoreAdminSerializer,
    CommissionSettingsSerializer,
    PlatformAnalyticsSerializer,
    StoreModerationSerializer,
    ProductModerationSerializer,
)
from orders.models import Order, OrderItem, OrderFlag, Payment
from catalog.models import Product
from payments.models import CommissionSettings
from accounts.models import User


# ============================================================================
# Store Approval/Suspension (Extended from Stage 2)
# ============================================================================

class PlatformAdminStoreListView(generics.ListAPIView):
    """
    Platform admin can list all stores with filtering.
    
    GET /stores/admin/dashboard/stores/
    
    Query Parameters:
    - status: Filter by store status (pending, approved, suspended, rejected)
    - store_type: Filter by store type (platform, vendor)
    - search: Search by name, email, or description
    """
    serializer_class = StoreAdminSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        # Only platform admins can access
        if not self.request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can access this endpoint.")
        
        queryset = Store.objects.select_related('owner').order_by('-created_at')
        
        # Filter by status
        status_filter = self.request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        
        # Filter by store type
        store_type = self.request.query_params.get('store_type')
        if store_type:
            queryset = queryset.filter(store_type=store_type)
        
        # Search
        search = self.request.query_params.get('search')
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) |
                Q(description__icontains=search) |
                Q(contact_email__icontains=search) |
                Q(owner__email__icontains=search)
            )
        
        return queryset


class PlatformAdminStoreDetailView(generics.RetrieveUpdateAPIView):
    """
    Platform admin can view and update any store.
    
    GET /stores/admin/dashboard/stores/{slug}/ - Get store details
    PUT /stores/admin/dashboard/stores/{slug}/ - Update store
    PATCH /stores/admin/dashboard/stores/{slug}/ - Partial update
    """
    serializer_class = StoreAdminSerializer
    permission_classes = [permissions.IsAuthenticated]
    lookup_field = 'slug'
    queryset = Store.objects.select_related('owner')
    
    def get_permissions(self):
        if self.request.method in ['PUT', 'PATCH']:
            return [permissions.IsAuthenticated(), permissions.IsAdminUser()]
        return [permissions.IsAuthenticated()]
    
    def get_object(self):
        # Only platform admins can access
        if not self.request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can access this endpoint.")
        
        slug = self.kwargs.get('slug')
        store = self.queryset.filter(slug=slug).first()
        
        if not store:
            raise NotFound(f"Store with slug '{slug}' not found.")
        
        return store


class BulkStoreStatusUpdateView(APIView):
    """
    Platform admin can update status for multiple stores at once.
    
    POST /stores/admin/dashboard/stores/bulk-update/
    
    Body:
    - store_ids: List of store IDs
    - action: approve, reject, suspend, unsuspend
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can perform bulk updates.")
        
        store_ids = request.data.get('store_ids', [])
        action = request.data.get('action')
        
        if not store_ids or not action:
            return Response(
                {'error': 'store_ids and action are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        valid_actions = ['approve', 'reject', 'suspend', 'unsuspend']
        if action not in valid_actions:
            return Response(
                {'error': f'action must be one of: {valid_actions}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        stores = Store.objects.filter(id__in=store_ids)
        updated = 0
        errors = []
        
        for store in stores:
            try:
                if action == 'approve':
                    if store.status != Store.Status.PENDING:
                        errors.append(f"Store {store.name} is not pending")
                        continue
                    store.status = Store.Status.APPROVED
                    store.owner.add_role(User.Role.STORE_OWNER)
                elif action == 'reject':
                    if store.status != Store.Status.PENDING:
                        errors.append(f"Store {store.name} is not pending")
                        continue
                    store.status = Store.Status.REJECTED
                    store.owner.remove_role(User.Role.STORE_OWNER)
                elif action == 'suspend':
                    if store.status != Store.Status.APPROVED:
                        errors.append(f"Store {store.name} is not approved")
                        continue
                    store.status = Store.Status.SUSPENDED
                    store.owner.remove_role(User.Role.STORE_OWNER)
                elif action == 'unsuspend':
                    if store.status != Store.Status.SUSPENDED:
                        errors.append(f"Store {store.name} is not suspended")
                        continue
                    store.status = Store.Status.APPROVED
                    store.owner.add_role(User.Role.STORE_OWNER)
                
                store.save()
                updated += 1
            except Exception as e:
                errors.append(f"Error updating store {store.name}: {str(e)}")
        
        return Response({
            'message': f'Bulk update completed',
            'updated': updated,
            'errors': errors
        }, status=status.HTTP_200_OK)


# ============================================================================
# Commission Rate Management
# ============================================================================

class GlobalCommissionSettingsView(APIView):
    """
    Platform admin can view and update global commission settings.
    
    GET /stores/admin/dashboard/commission/settings/ - Get global commission settings
    PUT /stores/admin/dashboard/commission/settings/ - Update global settings
    PATCH /stores/admin/dashboard/commission/settings/ - Partial update
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can access commission settings.")
        
        settings = CommissionSettings.objects.first()
        
        if not settings:
            # Create default settings if not exists
            settings = CommissionSettings.objects.create(
                global_default_rate=10,
                platform_store_rate=0,
                updated_by=request.user
            )
        
        serializer = CommissionSettingsSerializer(settings)
        return Response(serializer.data)
    
    def put(self, request):
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can update commission settings.")
        
        settings = CommissionSettings.objects.first()
        
        if not settings:
            settings = CommissionSettings.objects.create(
                updated_by=request.user
            )
        
        serializer = CommissionSettingsSerializer(
            settings, 
            data=request.data, 
            partial=False
        )
        
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        settings = serializer.save(updated_by=request.user)
        
        return Response(serializer.data)
    
    def patch(self, request):
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can update commission settings.")
        
        settings = CommissionSettings.objects.first()
        
        if not settings:
            settings = CommissionSettings.objects.create(
                updated_by=request.user
            )
        
        serializer = CommissionSettingsSerializer(
            settings, 
            data=request.data, 
            partial=True
        )
        
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        settings = serializer.save(updated_by=request.user)
        
        return Response(serializer.data)


class StoreCommissionOverrideView(APIView):
    """
    Platform admin can set commission rate for a specific store.
    Store-specific rate takes precedence over global default.
    
    POST /stores/admin/dashboard/commission/store/{store_id}/ - Set store commission
    
    Body:
    - commission_rate: The commission rate for this store (0-100)
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, store_id):
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can set store commission rates.")
        
        store = Store.objects.filter(id=store_id).first()
        
        if not store:
            raise NotFound(f"Store with ID {store_id} not found.")
        
        commission_rate = request.data.get('commission_rate')
        
        if commission_rate is None:
            return Response(
                {'error': 'commission_rate is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Validate range
        commission_rate = Decimal(str(commission_rate))
        if commission_rate < 0 or commission_rate > 100:
            return Response(
                {'error': 'commission_rate must be between 0 and 100'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Platform stores should have 0 commission
        if store.store_type == Store.StoreType.PLATFORM:
            store.commission_rate = 0
        else:
            store.commission_rate = commission_rate
        
        store.save()
        
        return Response({
            'message': 'Commission rate updated',
            'store_id': store.id,
            'store_name': store.name,
            'commission_rate': str(store.commission_rate),
            'effective_rate': str(CommissionSettings.get_store_commission(store))
        }, status=status.HTTP_200_OK)


class EffectiveCommissionView(APIView):
    """
    Get the effective commission rate for a store.
    Store-specific rate takes precedence over global default.
    
    GET /stores/admin/dashboard/commission/effective/{store_id}/ - Get effective rate
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, store_id):
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can access this endpoint.")
        
        store = Store.objects.filter(id=store_id).first()
        
        if not store:
            raise NotFound(f"Store with ID {store_id} not found.")
        
        effective_rate = CommissionSettings.get_store_commission(store)
        global_default = CommissionSettings.get_global_default()
        
        return Response({
            'store_id': store.id,
            'store_name': store.name,
            'store_commission_rate': str(store.commission_rate),
            'global_default_rate': str(global_default),
            'effective_rate': str(effective_rate),
            'uses_store_override': store.commission_rate is not None
        })


# ============================================================================
# Platform-Wide Analytics
# ============================================================================

class PlatformAnalyticsView(APIView):
    """
    Platform admin can view platform-wide analytics.
    
    GET /stores/admin/dashboard/analytics/
    
    Query Parameters:
    - period: daily, weekly, monthly (default: all)
    - limit: Number of periods to return (default: 30)
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can access analytics.")
        
        period = request.query_params.get('period', 'all')
        limit = int(request.query_params.get('limit', 30))
        
        # Get paid orders (exclude platform store if needed, but include all for now)
        paid_orders = Order.objects.filter(
            payment_status=Order.PaymentStatus.PAID
        )
        
        # Calculate totals
        total_sales = paid_orders.aggregate(
            total=Sum('total', output_field=DecimalField())
        )['total'] or Decimal('0')
        
        total_orders = paid_orders.count()
        
        # Active stores
        active_stores = Store.objects.filter(
            status=Store.Status.APPROVED
        ).count()
        
        # Active buyers (users with at least one order)
        active_buyers = User.objects.filter(
            orders__isnull=False
        ).distinct().count()
        
        # Top stores by revenue
        top_stores = list(OrderItem.objects.filter(
            order__payment_status=Order.PaymentStatus.PAID
        ).values('store').annotate(
            revenue=Sum('total_price', output_field=DecimalField()),
            order_count=Count('order', distinct=True)
        ).order_by('-revenue')[:10])
        
        top_stores_data = [{
            'store_id': s['store'],
            'revenue': str(s['revenue'] or Decimal('0')),
            'order_count': s['order_count']
        } for s in top_stores]
        
        # Top products by revenue
        top_products = list(OrderItem.objects.filter(
            order__payment_status=Order.PaymentStatus.PAID
        ).values('product_id', 'product_name').annotate(
            revenue=Sum('total_price', output_field=DecimalField()),
            quantity_sold=Sum('quantity')
        ).order_by('-revenue')[:10])
        
        top_products_data = [{
            'product_id': p['product_id'],
            'product_name': p['product_name'],
            'revenue': str(p['revenue'] or Decimal('0')),
            'quantity_sold': p['quantity_sold']
        } for p in top_products]
        
        # Revenue by period
        daily_revenue = []
        weekly_revenue = []
        monthly_revenue = []
        
        paid_order_items = OrderItem.objects.filter(
            order__payment_status=Order.PaymentStatus.PAID
        )
        
        if period in ['daily', 'all']:
            daily_data = paid_order_items.annotate(
                date=TruncDate('order__created_at')
            ).values('date').annotate(
                total_revenue=Sum('total_price', output_field=DecimalField()),
                order_count=Count('order', distinct=True)
            ).order_by('-date')[:limit]
            
            daily_revenue = [{
                'period': str(d['date']),
                'total_revenue': str(d['total_revenue'] or Decimal('0')),
                'order_count': d['order_count']
            } for d in daily_data]
        
        if period in ['weekly', 'all']:
            weekly_data = paid_order_items.annotate(
                week=TruncWeek('order__created_at')
            ).values('week').annotate(
                total_revenue=Sum('total_price', output_field=DecimalField()),
                order_count=Count('order', distinct=True)
            ).order_by('-week')[:limit]
            
            weekly_revenue = [{
                'period': f"Week of {w['week']}",
                'total_revenue': str(w['total_revenue'] or Decimal('0')),
                'order_count': w['order_count']
            } for w in weekly_data]
        
        if period in ['monthly', 'all']:
            monthly_data = paid_order_items.annotate(
                month=TruncMonth('order__created_at')
            ).values('month').annotate(
                total_revenue=Sum('total_price', output_field=DecimalField()),
                order_count=Count('order', distinct=True)
            ).order_by('-month')[:limit]
            
            monthly_revenue = [{
                'period': f"{m['month'].strftime('%B %Y')}",
                'total_revenue': str(m['total_revenue'] or Decimal('0')),
                'order_count': m['order_count']
            } for m in monthly_data]
        
        return Response({
            'total_sales': str(total_sales),
            'total_orders': total_orders,
            'active_stores': active_stores,
            'active_buyers': active_buyers,
            'top_stores': top_stores_data,
            'top_products': top_products_data,
            'daily_revenue': daily_revenue,
            'weekly_revenue': weekly_revenue,
            'monthly_revenue': monthly_revenue,
        })


# ============================================================================
# Dispute/Flag System Management
# ============================================================================

class FlaggedOrdersListView(APIView):
    """
    Platform admin can list all flagged orders.
    
    GET /stores/admin/dashboard/flags/
    
    Query Parameters:
    - status: Filter by flag status (open, in_review, resolved, dismissed)
    - reason: Filter by flag reason
    - store_id: Filter by store
    - user_id: Filter by user who flagged
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can view flagged orders.")
        
        flags = OrderFlag.objects.select_related(
            'order', 'order_item', 'flagged_by', 'flagged_by_store', 'resolved_by'
        ).order_by('-created_at')
        
        # Filter by status
        status_filter = request.query_params.get('status')
        if status_filter:
            flags = flags.filter(status=status_filter)
        
        # Filter by reason
        reason_filter = request.query_params.get('reason')
        if reason_filter:
            flags = flags.filter(reason=reason_filter)
        
        # Filter by store
        store_id = request.query_params.get('store_id')
        if store_id:
            flags = flags.filter(Q(order_item__store_id=store_id) | Q(order__items__store_id=store_id))
        
        # Filter by user
        user_id = request.query_params.get('user_id')
        if user_id:
            flags = flags.filter(flagged_by_id=user_id)
        
        # Build response
        flags_data = []
        for flag in flags:
            data = {
                'id': flag.id,
                'order_number': flag.order.order_number,
                'order_id': flag.order.id,
                'order_item_id': flag.order_item.id if flag.order_item else None,
                'reason': flag.reason,
                'reason_display': flag.get_reason_display(),
                'description': flag.description,
                'status': flag.status,
                'status_display': flag.get_status_display(),
                'flagged_by': flag.flagged_by.email if flag.flagged_by else None,
                'flagged_by_store': flag.flagged_by_store.name if flag.flagged_by_store else None,
                'created_at': flag.created_at,
                'admin_notes': flag.admin_notes,
                'resolved_by': flag.resolved_by.email if flag.resolved_by else None,
                'resolved_at': flag.resolved_at,
            }
            flags_data.append(data)
        
        return Response({
            'results': flags_data,
            'total': len(flags_data)
        })


class FlagDetailView(APIView):
    """
    Platform admin can view and update flag details.
    
    GET /stores/admin/dashboard/flags/{flag_id}/ - Get flag details
    POST /stores/admin/dashboard/flags/{flag_id}/resolve/ - Mark as resolved
    POST /stores/admin/dashboard/flags/{flag_id}/review/ - Mark as in review
    POST /stores/admin/dashboard/flags/{flag_id}/dismiss/ - Mark as dismissed
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, flag_id):
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can view flag details.")
        
        flag = OrderFlag.objects.select_related(
            'order', 'order_item', 'flagged_by', 'flagged_by_store', 'resolved_by'
        ).filter(id=flag_id).first()
        
        if not flag:
            raise NotFound(f"Flag with ID {flag_id} not found.")
        
        data = {
            'id': flag.id,
            'order': {
                'id': flag.order.id,
                'order_number': flag.order.order_number,
                'created_at': flag.order.created_at,
                'user': flag.order.user.email if flag.order.user else flag.order.guest_email,
                'total': str(flag.order.total),
                'status': flag.order.overall_status,
            },
            'order_item': {
                'id': flag.order_item.id,
                'product_name': flag.order_item.product_name,
                'status': flag.order_item.status,
            } if flag.order_item else None,
            'reason': flag.reason,
            'reason_display': flag.get_reason_display(),
            'description': flag.description,
            'status': flag.status,
            'status_display': flag.get_status_display(),
            'flagged_by': flag.flagged_by.email if flag.flagged_by else None,
            'flagged_by_store': flag.flagged_by_store.name if flag.flagged_by_store else None,
            'created_at': flag.created_at,
            'admin_notes': flag.admin_notes,
            'resolved_by': flag.resolved_by.email if flag.resolved_by else None,
            'resolved_at': flag.resolved_at,
        }
        
        return Response(data)
    
    def post(self, request, flag_id, action):
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can update flag status.")
        
        flag = OrderFlag.objects.filter(id=flag_id).first()
        
        if not flag:
            raise NotFound(f"Flag with ID {flag_id} not found.")
        
        notes = request.data.get('notes', '')
        
        if action == 'resolve':
            flag.mark_resolved(request.user, notes)
            message = 'Flag marked as resolved'
        elif action == 'review':
            flag.mark_in_review(request.user)
            message = 'Flag marked as in review'
        elif action == 'dismiss':
            flag.mark_dismissed(request.user, notes)
            message = 'Flag marked as dismissed'
        else:
            return Response(
                {'error': f'Invalid action: {action}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        return Response({
            'message': message,
            'flag_id': flag.id,
            'status': flag.status
        }, status=status.HTTP_200_OK)


# ============================================================================
# Content Moderation
# ============================================================================

class ModerateStoreView(APIView):
    """
    Platform admin can deactivate/reactivate a store.
    Deactivation doesn't delete data, just makes it inactive.
    
    POST /stores/admin/dashboard/moderate/store/{store_id}/ - Deactivate store
    DELETE /stores/admin/dashboard/moderate/store/{store_id}/ - Reactivate store
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, store_id):
        """Deactivate a store"""
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can moderate stores.")
        
        store = Store.objects.filter(id=store_id).first()
        
        if not store:
            raise NotFound(f"Store with ID {store_id} not found.")
        
        # Deactivate by setting status to suspended
        old_status = store.status
        store.status = Store.Status.SUSPENDED
        store.save()
        
        # Remove store_owner role
        store.owner.remove_role(User.Role.STORE_OWNER)
        
        return Response({
            'message': 'Store deactivated',
            'store_id': store.id,
            'store_name': store.name,
            'old_status': old_status,
            'new_status': store.status
        }, status=status.HTTP_200_OK)
    
    def delete(self, request, store_id):
        """Reactivate a store"""
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can moderate stores.")
        
        store = Store.objects.filter(id=store_id).first()
        
        if not store:
            raise NotFound(f"Store with ID {store_id} not found.")
        
        # Reactivate by setting status to approved
        old_status = store.status
        store.status = Store.Status.APPROVED
        store.save()
        
        # Add store_owner role back
        store.owner.add_role(User.Role.STORE_OWNER)
        
        return Response({
            'message': 'Store reactivated',
            'store_id': store.id,
            'store_name': store.name,
            'old_status': old_status,
            'new_status': store.status
        }, status=status.HTTP_200_OK)


class ModerateProductView(APIView):
    """
    Platform admin can deactivate/reactivate a product.
    Deactivation doesn't delete data, just makes it inactive.
    
    POST /stores/admin/dashboard/moderate/product/{product_id}/ - Deactivate product
    DELETE /stores/admin/dashboard/moderate/product/{product_id}/ - Reactivate product
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, product_id):
        """Deactivate a product"""
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can moderate products.")
        
        product = Product.objects.filter(id=product_id).first()
        
        if not product:
            raise NotFound(f"Product with ID {product_id} not found.")
        
        old_active = product.is_active
        product.is_active = False
        product.save()
        
        return Response({
            'message': 'Product deactivated',
            'product_id': product.id,
            'product_name': product.name,
            'old_active': old_active,
            'new_active': product.is_active
        }, status=status.HTTP_200_OK)
    
    def delete(self, request, product_id):
        """Reactivate a product"""
        if not request.user.is_platform_admin():
            raise PermissionDenied("Only platform admins can moderate products.")
        
        product = Product.objects.filter(id=product_id).first()
        
        if not product:
            raise NotFound(f"Product with ID {product_id} not found.")
        
        old_active = product.is_active
        product.is_active = True
        product.save()
        
        return Response({
            'message': 'Product reactivated',
            'product_id': product.id,
            'product_name': product.name,
            'old_active': old_active,
            'new_active': product.is_active
        }, status=status.HTTP_200_OK)


# Helper imports
from django.shortcuts import get_object_or_404
