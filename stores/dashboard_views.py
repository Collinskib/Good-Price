"""
Store Owner Dashboard API Views

This module contains all the API endpoints for the store owner dashboard,
including:
- Store profile management
- Enhanced product management (with pagination, sorting, low stock filter)
- Order management for store's items
- Sales analytics
- Payout summary (stubbed)
"""
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import PermissionDenied, NotFound
from django.db.models import Q, F, Sum, Count, DecimalField
from django.db.models.functions import TruncDate, TruncWeek, TruncMonth
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal

from .models import Store
from .serializers import (
    StoreProfileUpdateSerializer,
    SalesAnalyticsSerializer,
    PayoutSummarySerializer,
    RevenueAnalyticsSerializer,
    TopProductSerializer,
)
from orders.models import Order, OrderItem, Payment
from catalog.models import Product
from accounts.models import User


# ============================================================================
# Store Profile Management
# ============================================================================

class StoreOwnerProfileView(generics.RetrieveUpdateAPIView):
    """
    Store owner can view and update their store profile.
    
    GET /stores/dashboard/profile/ - Get store profile
    PUT /stores/dashboard/profile/ - Update store profile
    PATCH /stores/dashboard/profile/ - Partial update
    
    Business Rule: If store name is changed significantly, the store status
    is set back to PENDING for admin re-approval. This prevents vendors from
    changing their store identity without oversight.
    """
    serializer_class = StoreProfileUpdateSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_object(self):
        """Get the store owned by the current user"""
        store = Store.objects.filter(owner=self.request.user).first()
        if not store:
            raise NotFound("You do not have a store.")
        return store
    
    def update(self, request, *args, **kwargs):
        """Custom update to handle name change warning"""
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        
        # Save the store
        store = serializer.save()
        
        # Check if status was changed to pending due to name change
        if store.status == Store.Status.PENDING and 'name' in request.data:
            # Add warning to response
            response_data = serializer.data
            response_data['_warning'] = (
                "Store name changed. Your store is now pending admin re-approval. "
                "You will be notified once it's approved."
            )
            return Response(response_data, status=status.HTTP_200_OK)
        
        return Response(serializer.data, status=status.HTTP_200_OK)


# ============================================================================
# Enhanced Product Management
# ============================================================================

class StoreOwnerProductListView(generics.ListAPIView):
    """
    Store owner can list their own products with pagination, sorting, and filters.
    
    GET /stores/dashboard/products/
    
    Query Parameters:
    - page: Page number (default: 1)
    - page_size: Items per page (default: 20, max: 100)
    - sort_by: Field to sort by (name, price, stock_quantity, created_at)
    - sort_order: asc or desc (default: desc)
    - in_stock: Filter by stock status (true/false)
    - low_stock: Filter by low stock (true) - stock < 5
    - search: Search in name and description
    - category: Filter by category slug
    """
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = None  # Will be set from catalog
    
    def get_queryset(self):
        # Get store
        store = Store.objects.filter(owner=self.request.user).first()
        if not store:
            raise NotFound("You do not have a store.")
        
        # Get products for this store
        queryset = Product.objects.filter(store=store)
        
        # Filter by stock status
        in_stock = self.request.query_params.get('in_stock')
        if in_stock is not None:
            in_stock_bool = in_stock.lower() == 'true'
            if in_stock_bool:
                queryset = queryset.filter(
                    Q(always_in_stock=True) | Q(stock_quantity__gt=0) | Q(variants__stock_quantity__gt=0)
                )
            else:
                queryset = queryset.filter(
                    always_in_stock=False,
                    stock_quantity=0
                ).exclude(
                    variants__stock_quantity__gt=0
                )
        
        # Filter by low stock (less than 5, but not always in stock)
        low_stock = self.request.query_params.get('low_stock')
        if low_stock is not None and low_stock.lower() == 'true':
            queryset = queryset.filter(always_in_stock=False, stock_quantity__lt=5)
        
        # Filter by category
        category_slug = self.request.query_params.get('category')
        if category_slug:
            queryset = queryset.filter(category__slug=category_slug)
        
        # Search
        search = self.request.query_params.get('search')
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(description__icontains=search)
            )
        
        # Sorting
        sort_by = self.request.query_params.get('sort_by', 'created_at')
        sort_order = self.request.query_params.get('sort_order', 'desc')
        
        if sort_order == 'asc':
            sort_by = sort_by
        else:
            sort_by = f'-{sort_by}'
        
        # Validate sort_by to prevent SQL injection
        valid_sort_fields = ['name', 'base_price', 'stock_quantity', 'created_at', 'updated_at']
        if sort_by.lstrip('-') in valid_sort_fields:
            queryset = queryset.order_by(sort_by)
        
        return queryset
    
    def get_serializer_class(self):
        # Import here to avoid circular imports
        from catalog.serializers import ProductListSerializer
        return ProductListSerializer
    
    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        
        # Pagination
        page = int(request.query_params.get('page', 1))
        page_size = min(int(request.query_params.get('page_size', 20)), 100)
        
        start = (page - 1) * page_size
        end = start + page_size
        
        products = queryset[start:end]
        
        # Get serializer
        serializer_class = self.get_serializer_class()
        serializer = serializer_class(products, many=True, context={'request': request})
        
        return Response({
            'results': serializer.data,
            'pagination': {
                'page': page,
                'page_size': page_size,
                'total': queryset.count(),
                'total_pages': (queryset.count() + page_size - 1) // page_size,
            }
        })


# ============================================================================
# Order Management for Store Owners
# ============================================================================

class StoreOwnerOrderListView(APIView):
    """
    List orders containing this store's items.
    
    GET /stores/dashboard/orders/
    
    Query Parameters:
    - status: Filter by order item status (pending, confirmed, processing, shipped, delivered, cancelled, refunded)
    - page: Page number
    - page_size: Items per page
    - sort_by: created_at, updated_at, total_price
    - sort_order: asc or desc
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        # Get store
        store = Store.objects.filter(owner=request.user).first()
        if not store:
            raise NotFound("You do not have a store.")
        
        # Get order items for this store
        order_items = OrderItem.objects.filter(store=store).select_related(
            'order', 'product', 'variant'
        )
        
        # Filter by status
        status_filter = request.query_params.get('status')
        if status_filter:
            order_items = order_items.filter(status=status_filter)
        
        # Sorting
        sort_by = request.query_params.get('sort_by', '-created_at')
        sort_order = request.query_params.get('sort_order', 'desc')
        
        if sort_order == 'asc':
            sort_field = sort_by.lstrip('-')
        else:
            sort_field = f'-{sort_by.lstrip("-")}'
        
        valid_sort_fields = ['created_at', 'updated_at', 'total_price']
        if sort_field.lstrip('-') in valid_sort_fields:
            order_items = order_items.order_by(sort_field)
        
        # Pagination
        page = int(request.query_params.get('page', 1))
        page_size = min(int(request.query_params.get('page_size', 20)), 100)
        
        start = (page - 1) * page_size
        end = start + page_size
        
        # Get the items for this page
        page_items = order_items[start:end]
        
        # Build response with order grouping
        orders_data = []
        for item in page_items:
            order_data = {
                'order_id': item.order.id,
                'order_number': item.order.order_number,
                'order_date': item.order.created_at,
                'customer_email': item.order.user.email if item.order.user else item.order.guest_email,
                'order_total': str(item.order.total),
                'item_id': item.id,
                'product_id': item.product.id,
                'product_name': item.product_name,
                'variant_name': item.variant_name,
                'quantity': item.quantity,
                'unit_price': str(item.unit_price),
                'total_price': str(item.total_price),
                'status': item.status,
                'tracking_number': item.tracking_number,
                'carrier': item.carrier,
                'estimated_delivery': item.estimated_delivery,
                'store_notes': item.store_notes,
            }
            orders_data.append(order_data)
        
        return Response({
            'results': orders_data,
            'pagination': {
                'page': page,
                'page_size': page_size,
                'total': order_items.count(),
                'total_pages': (order_items.count() + page_size - 1) // page_size,
            }
        })


class StoreOwnerOrderDetailView(APIView):
    """
    Get details of a specific order item for the store owner.
    
    GET /stores/dashboard/orders/{order_item_id}/
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, order_item_id):
        # Get the order item
        order_item = get_object_or_404(OrderItem, pk=order_item_id)
        
        # Check if this order item belongs to the store owner's store
        store = Store.objects.filter(owner=request.user).first()
        if not store or store.id != order_item.store.id:
            raise PermissionDenied("You can only view order items from your own store.")
        
        # Build response
        data = {
            'id': order_item.id,
            'order': {
                'id': order_item.order.id,
                'order_number': order_item.order.order_number,
                'created_at': order_item.order.created_at,
                'customer_email': order_item.order.user.email if order_item.order.user else order_item.order.guest_email,
                'shipping_address': {
                    'first_name': order_item.order.shipping_address.first_name,
                    'last_name': order_item.order.shipping_address.last_name,
                    'address_line_1': order_item.order.shipping_address.address_line_1,
                    'city': order_item.order.shipping_address.city,
                    'country': order_item.order.shipping_address.country,
                    'phone': order_item.order.shipping_address.phone,
                } if order_item.order.shipping_address else None,
                'total': str(order_item.order.total),
            },
            'product': {
                'id': order_item.product.id,
                'name': order_item.product_name,
                'variant': order_item.variant_name,
            },
            'quantity': order_item.quantity,
            'unit_price': str(order_item.unit_price),
            'total_price': str(order_item.total_price),
            'status': order_item.status,
            'tracking_number': order_item.tracking_number,
            'carrier': order_item.carrier,
            'estimated_delivery': order_item.estimated_delivery,
            'store_notes': order_item.store_notes,
        }
        
        return Response(data)


class StoreOwnerOrderItemStatusUpdateView(APIView):
    """
    Update status of an order item with tracking/shipping info.
    
    PATCH /stores/dashboard/orders/{order_item_id}/status/
    
    Body:
    - status: New status
    - tracking_number: Tracking number (optional)
    - carrier: Carrier name (optional)
    - estimated_delivery: Date (optional)
    - store_notes: Notes (optional)
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def patch(self, request, order_item_id):
        from orders.serializers import OrderItemStatusUpdateSerializer
        
        order_item = get_object_or_404(OrderItem, pk=order_item_id)
        
        # Check if this order item belongs to the store owner's store
        store = Store.objects.filter(owner=request.user).first()
        if not store or store.id != order_item.store.id:
            raise PermissionDenied("You can only update order items from your own store.")
        
        serializer = OrderItemStatusUpdateSerializer(
            order_item, 
            data=request.data, 
            partial=True
        )
        
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        # Save the updates
        validated_data = serializer.validated_data
        
        old_status = order_item.status
        new_status = validated_data.get('status', order_item.status)
        
        # Update fields
        if 'tracking_number' in validated_data:
            order_item.tracking_number = validated_data['tracking_number']
        if 'carrier' in validated_data:
            order_item.carrier = validated_data['carrier']
        if 'estimated_delivery' in validated_data:
            order_item.estimated_delivery = validated_data['estimated_delivery']
        if 'store_notes' in validated_data:
            order_item.store_notes = validated_data['store_notes']
        
        # Handle status change
        if new_status != old_status:
            order_item.status = new_status
        
        order_item.save()
        
        # Create status history
        from orders.models import OrderStatusHistory
        OrderStatusHistory.objects.create(
            order_item=order_item,
            old_status=old_status,
            new_status=order_item.status,
            changed_by=request.user,
            by_system=False,
            notes=f"Updated by store owner" if new_status != old_status else "Updated tracking info"
        )
        
        return Response({
            'message': 'Order item updated successfully',
            'item_id': order_item.id,
            'status': order_item.status,
            'tracking_number': order_item.tracking_number,
            'carrier': order_item.carrier,
        })


# ============================================================================
# Sales Analytics
# ============================================================================

class SalesAnalyticsView(APIView):
    """
    Get sales analytics for the store owner.
    
    GET /stores/dashboard/analytics/
    
    Query Parameters:
    - period: daily, weekly, monthly (default: all)
    - limit: Number of periods to return (default: 30)
    
    Based on mock-paid orders from Stage 4.
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        # Get store
        store = Store.objects.filter(owner=request.user).first()
        if not store:
            raise NotFound("You do not have a store.")
        
        # Get the time period
        period = request.query_params.get('period', 'all')
        limit = int(request.query_params.get('limit', 30))
        
        # Get order items for this store that are in paid orders
        # Only count orders that have been paid (payment_status = 'paid')
        order_items = OrderItem.objects.filter(
            store=store,
            order__payment_status=Order.PaymentStatus.PAID
        ).select_related('order', 'product')
        
        # Calculate totals
        total_revenue = order_items.aggregate(
            total=Sum('total_price', output_field=DecimalField())
        )['total'] or Decimal('0')
        
        total_orders = order_items.values('order').distinct().count()
        total_items_sold = order_items.aggregate(total=Sum('quantity'))['total'] or 0
        average_order_value = total_revenue / total_orders if total_orders > 0 else Decimal('0')
        
        # Get top products
        top_products = list(order_items.values(
            'product_id', 'product_name'
        ).annotate(
            quantity_sold=Sum('quantity'),
            revenue=Sum('total_price', output_field=DecimalField())
        ).order_by('-revenue')[:10])
        
        # Format top products
        top_products_data = [{
            'product_id': p['product_id'],
            'product_name': p['product_name'],
            'quantity_sold': p['quantity_sold'],
            'revenue': str(p['revenue']),
        } for p in top_products]
        
        # Calculate revenue by period
        daily_revenue = []
        weekly_revenue = []
        monthly_revenue = []
        
        if period in ['daily', 'all']:
            daily_data = order_items.annotate(
                date=TruncDate('order__created_at')
            ).values('date').annotate(
                total_revenue=Sum('total_price', output_field=DecimalField()),
                order_count=Count('order', distinct=True)
            ).order_by('-date')[:limit]
            
            daily_revenue = [{
                'period': str(d['date']),
                'total_revenue': str(d['total_revenue'] or Decimal('0')),
                'order_count': d['order_count'],
                'average_order_value': str(d['total_revenue'] / d['order_count'] if d['order_count'] > 0 else Decimal('0')),
            } for d in daily_data]
        
        if period in ['weekly', 'all']:
            weekly_data = order_items.annotate(
                week=TruncWeek('order__created_at')
            ).values('week').annotate(
                total_revenue=Sum('total_price', output_field=DecimalField()),
                order_count=Count('order', distinct=True)
            ).order_by('-week')[:limit]
            
            weekly_revenue = [{
                'period': f"Week of {w['week']}",
                'total_revenue': str(w['total_revenue'] or Decimal('0')),
                'order_count': w['order_count'],
                'average_order_value': str(w['total_revenue'] / w['order_count'] if w['order_count'] > 0 else Decimal('0')),
            } for w in weekly_data]
        
        if period in ['monthly', 'all']:
            monthly_data = order_items.annotate(
                month=TruncMonth('order__created_at')
            ).values('month').annotate(
                total_revenue=Sum('total_price', output_field=DecimalField()),
                order_count=Count('order', distinct=True)
            ).order_by('-month')[:limit]
            
            monthly_revenue = [{
                'period': f"{m['month'].strftime('%B %Y')}",
                'total_revenue': str(m['total_revenue'] or Decimal('0')),
                'order_count': m['order_count'],
                'average_order_value': str(m['total_revenue'] / m['order_count'] if m['order_count'] > 0 else Decimal('0')),
            } for m in monthly_data]
        
        return Response({
            'total_revenue': str(total_revenue),
            'total_orders': total_orders,
            'total_items_sold': total_items_sold,
            'average_order_value': str(average_order_value),
            'top_products': top_products_data,
            'daily_revenue': daily_revenue,
            'weekly_revenue': weekly_revenue,
            'monthly_revenue': monthly_revenue,
        })


# ============================================================================
# Payout Summary (Stubbed)
# ============================================================================

class PayoutSummaryView(APIView):
    """
    Get payout summary for the store owner.
    
    GET /stores/dashboard/payouts/summary/
    
    Note: Payout model itself is built in the final payments stage.
    For now, we stub the numbers using order totals and commission_rate.
    
    Calculations:
    - total_gross: Sum of all paid order item totals for this store
    - commission_deducted: total_gross * (commission_rate / 100)
    - net_balance: total_gross - commission_deducted
    - pending_balance: Same as net_balance (stub - in reality, this would be unpaid payouts)
    - paid_out_total: 0 (stub - in reality, this would be sum of completed payouts)
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        # Get store
        store = Store.objects.filter(owner=request.user).first()
        if not store:
            raise NotFound("You do not have a store.")
        
        # Get all paid order items for this store
        order_items = OrderItem.objects.filter(
            store=store,
            order__payment_status=Order.PaymentStatus.PAID
        )
        
        # Calculate gross revenue
        total_gross = order_items.aggregate(
            total=Sum('total_price', output_field=DecimalField())
        )['total'] or Decimal('0')
        
        # Calculate commission
        commission_rate = store.commission_rate
        commission_deducted = (total_gross * commission_rate) / Decimal('100')
        
        # Calculate net
        net_balance = total_gross - commission_deducted
        
        # For stubbing: pending_balance = net_balance, paid_out_total = 0
        # In the real implementation with Payout model, these would be calculated differently
        pending_balance = net_balance
        paid_out_total = Decimal('0')
        
        return Response({
            'pending_balance': str(pending_balance),
            'paid_out_total': str(paid_out_total),
            'commission_deducted': str(commission_deducted),
            'total_gross': str(total_gross),
            'net_balance': str(net_balance),
            'commission_rate': str(commission_rate),
            'note': (
                'Payout model not yet implemented. Values are stubbed based on '
                'order totals and commission rate. In the final stage, actual '
                'payout tracking will be implemented.'
            )
        })


# Helper function
from django.shortcuts import get_object_or_404
