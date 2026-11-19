from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import PermissionDenied, NotFound, ValidationError
from django.conf import settings
from django.db import transaction
from django.db.models import Q, F
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.sessions.backends.cache import SessionStore
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import HttpResponse, HttpResponseBadRequest

from .models import (
    Address, Cart, CartItem, Order, OrderItem, OrderStatusHistory, Payment,
    create_order_from_cart
)
from .serializers import (
    AddressSerializer, AddressCreateSerializer,
    CartSerializer, CartItemSerializer, CartItemCreateUpdateSerializer,
    OrderDetailSerializer, OrderListSerializer, OrderCheckoutSerializer,
    OrderItemSerializer, OrderItemUpdateSerializer, OrderItemStatusUpdateSerializer,
    OrderStatusHistorySerializer,
    PaymentSerializer,
)
from catalog.models import Product, ProductVariant
from catalog.templatetags.whatsapp_tags import build_order_whatsapp_url
from stores.models import Store
from accounts.models import User
from payments.models import MpesaTransaction
from payments.services import MpesaGateway, MpesaError


def _to_bool(value):
    """Convert request values to a real boolean (handles JSON bools and form strings)."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ('true', '1', 'yes', 'on')
    return bool(value)


# ============================================================================
# Permission Classes
# ============================================================================

class IsOwnerOrReadOnly(permissions.BasePermission):
    """Only allows owners to modify, everyone can read (if public)"""
    
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.user == request.user


class IsStoreOwnerOfOrderItem(permissions.BasePermission):
    """Only allows store owners to modify their own order items"""
    
    def has_object_permission(self, request, view, obj):
        if not request.user.is_authenticated:
            return False
        
        # Platform admins can do anything
        if request.user.is_platform_admin():
            return True
        
        # Store owners can only modify items from their own store
        return obj.store.owner == request.user


class IsOrderOwner(permissions.BasePermission):
    """Only allows the order owner (user or guest by email) to access"""
    
    def has_object_permission(self, request, view, obj):
        if not request.user.is_authenticated:
            # For guests, check by email
            return obj.guest_email == request.user.email if hasattr(request, 'user') and request.user else False
        
        # User can access their own orders
        if obj.user == request.user:
            return True
        
        # Platform admins can access all orders
        if request.user.is_platform_admin():
            return True
        
        return False


# ============================================================================
# Address Views
# ============================================================================

class AddressListCreateView(generics.ListCreateAPIView):
    """
    GET /orders/addresses/ - List user's addresses
    POST /orders/addresses/ - Create a new address
    """
    serializer_class = AddressSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        return Address.objects.filter(user=self.request.user).order_by('-is_default', '-created_at')
    
    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class AddressRetrieveUpdateDestroyView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET /orders/addresses/{id}/ - Retrieve an address
    PUT /orders/addresses/{id}/ - Update an address
    PATCH /orders/addresses/{id}/ - Partial update
    DELETE /orders/addresses/{id}/ - Delete an address
    """
    serializer_class = AddressSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrReadOnly]
    
    def get_queryset(self):
        return Address.objects.filter(user=self.request.user)


class SetDefaultAddressView(APIView):
    """
    POST /orders/addresses/{id}/set-default/ - Set an address as default
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, pk):
        address = get_object_or_404(Address, pk=pk, user=request.user)
        
        # Unset other default addresses
        Address.objects.filter(
            user=request.user,
            address_type=address.address_type
        ).update(is_default=False)
        
        address.is_default = True
        address.save()
        
        return Response({
            'message': 'Default address updated',
            'address_id': address.id
        }, status=status.HTTP_200_OK)


# ============================================================================
# Cart Views
# ============================================================================

class CartView(APIView):
    """
    GET /orders/cart/ - Get current user's cart (supports guest users)
    DELETE /orders/cart/ - Clear current cart
    """
    permission_classes = [permissions.AllowAny]
    
    def get(self, request):
        cart = self.get_or_create_cart(request)
        serializer = CartSerializer(cart)
        return Response(serializer.data)
    
    def delete(self, request):
        cart = self.get_or_create_cart(request)
        cart.items.all().delete()
        return Response({'message': 'Cart cleared'}, status=status.HTTP_204_NO_CONTENT)
    
    def get_or_create_cart(self, request):
        if request.user.is_authenticated:
            cart = Cart.objects.filter(user=request.user).first()
            if cart:
                return cart
            return Cart.objects.create(user=request.user)
        else:
            # Use session-based cart for guests
            session = request.session
            if not session.session_key:
                session.create()
            cart = Cart.objects.filter(session_key=session.session_key).first()
            if cart:
                return cart
            return Cart.objects.create(session_key=session.session_key)


class CartItemAddView(APIView):
    """
    POST /orders/cart/items/ - Add item to cart (supports guest users)
    """
    permission_classes = [permissions.AllowAny]
    
    def post(self, request):
        # Get or create cart based on authentication
        if request.user.is_authenticated:
            cart, _ = Cart.objects.get_or_create(user=request.user)
        else:
            session = request.session
            if not session.session_key:
                session.create()
            cart, _ = Cart.objects.get_or_create(session_key=session.session_key)
        
        product_id = request.data.get('product_id')
        variant_id = request.data.get('variant_id')
        quantity = int(request.data.get('quantity', 1))
        purchase_type = request.data.get('purchase_type', Order.PurchaseType.WHOLESALE)

        product = get_object_or_404(Product, pk=product_id)
        variant = None
        
        if variant_id:
            variant = get_object_or_404(ProductVariant, pk=variant_id)
        
        minimum_order_quantity = (
            product.wholesale_minimum_quantity
            if purchase_type == Order.PurchaseType.WHOLESALE
            else 1
        )
        if quantity < minimum_order_quantity:
            return Response(
                {'error': f'Minimum order quantity is {minimum_order_quantity}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        available_stock = variant.get_available_stock() if variant else product.get_available_stock()
        if available_stock is not None and available_stock < quantity:
            return Response(
                {'error': f'Insufficient stock. Only {available_stock} available'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        unit_price = variant.get_price(purchase_type) if variant else product.get_price(purchase_type)
        
        cart_item, created = CartItem.objects.get_or_create(
            cart=cart,
            product=product,
            variant=variant,
            purchase_type=purchase_type,
            defaults={
                'store': product.store,
                'quantity': quantity,
                'price': unit_price
            }
        )
        
        if not created:
            new_quantity = cart_item.quantity + quantity
            if new_quantity < minimum_order_quantity:
                return Response(
                    {'error': f'Minimum order quantity is {minimum_order_quantity}'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            if available_stock is not None and new_quantity > available_stock:
                return Response(
                    {'error': f'Cannot add. Only {available_stock - cart_item.quantity} more available'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            cart_item.quantity = new_quantity
            cart_item.save()
        
        serializer = CartItemSerializer(cart_item)
        data = dict(serializer.data)
        data['cart_count'] = cart.items.count()
        data['total_items'] = cart.get_total_items()
        return Response(data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class CartItemUpdateView(APIView):
    """
    PATCH /orders/cart/items/{id}/ - Update cart item quantity (supports guest users)
    DELETE /orders/cart/items/{id}/ - Remove item from cart (supports guest users)
    """
    permission_classes = [permissions.AllowAny]
    
    def get_cart_filter(self, request):
        if request.user.is_authenticated:
            return {'cart__user': request.user}
        else:
            session = request.session
            if not session.session_key:
                session.create()
            return {'cart__session_key': session.session_key}
    
    def patch(self, request, pk):
        cart_item = get_object_or_404(CartItem, pk=pk, **self.get_cart_filter(request))
        
        quantity = request.data.get('quantity')
        if quantity is not None:
            quantity = int(quantity)
            purchase_type = cart_item.purchase_type
            minimum_order_quantity = (
                cart_item.product.wholesale_minimum_quantity
                if purchase_type == Order.PurchaseType.WHOLESALE
                else 1
            )
            if quantity < minimum_order_quantity:
                return Response(
                    {'error': f'Minimum order quantity is {minimum_order_quantity}'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            available_stock = cart_item.variant.get_available_stock() if cart_item.variant else cart_item.product.get_available_stock()
            if available_stock is not None and quantity > available_stock:
                return Response(
                    {'error': f'Only {available_stock} available'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            cart_item.quantity = quantity
            cart_item.save()

        selected = request.data.get('selected_for_checkout')
        if selected is not None:
            cart_item.selected_for_checkout = _to_bool(selected)
            cart_item.save()
        
        serializer = CartItemSerializer(cart_item)
        return Response(serializer.data)
    
    def delete(self, request, pk):
        cart_item = get_object_or_404(CartItem, pk=pk, **self.get_cart_filter(request))
        cart_item.delete()
        return Response({'message': 'Item removed from cart'}, status=status.HTTP_204_NO_CONTENT)


# ============================================================================
# Checkout Views
# ============================================================================

class CheckoutView(APIView):
    """
    POST /orders/checkout/ - Checkout and create order
    """
    permission_classes = [permissions.IsAuthenticated]
    
    @transaction.atomic
    def post(self, request):
        cart = get_object_or_404(Cart, user=request.user)
        
        if not cart.items.filter(selected_for_checkout=True).exists():
            return Response(
                {'error': 'No items selected for checkout'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        serializer = OrderCheckoutSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        validated_data = serializer.validated_data
        
        shipping_address_serializer = AddressCreateSerializer(
            data=validated_data['shipping_address']
        )
        if not shipping_address_serializer.is_valid():
            return Response(
                {'shipping_address': shipping_address_serializer.errors},
                status=status.HTTP_400_BAD_REQUEST
            )
        shipping_address = shipping_address_serializer.save(
            user=request.user,
            address_type=Address.AddressType.SHIPPING
        )
        
        billing_address = None
        if validated_data.get('billing_address'):
            billing_serializer = AddressCreateSerializer(
                data=validated_data['billing_address']
            )
            if not billing_serializer.is_valid():
                return Response(
                    {'billing_address': billing_serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST
                )
            billing_address = billing_serializer.save(
                user=request.user,
                address_type=Address.AddressType.BILLING
            )
        
        purchase_type = validated_data.get('purchase_type', Order.PurchaseType.WHOLESALE)
        
        # Update selected cart items to the chosen purchase type and reprice them.
        for cart_item in cart.items.filter(selected_for_checkout=True):
            cart_item.purchase_type = purchase_type
            cart_item.price = (
                cart_item.variant.get_price(purchase_type)
                if cart_item.variant
                else cart_item.product.get_price(purchase_type)
            )
            cart_item.save(update_fields=['purchase_type', 'price'])
        
        try:
            order = create_order_from_cart(
                cart=cart,
                shipping_address=shipping_address,
                billing_address=billing_address,
                payment_method=validated_data['payment_method'],
                purchase_type=purchase_type,
                customer_notes=validated_data.get('customer_notes', ''),
                user=request.user
            )
        except ValueError as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            return Response(
                {'error': f'Checkout failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        
        serializer = OrderDetailSerializer(order)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class OrderCreateAPIView(APIView):
    """
    POST /api/orders/create/ - Create an order directly from a list of items.

    Body:
        {
            "items": [{"product_id": 1, "variant_id": 2, "quantity": 1}],
            "shipping_address_id": 123,  // optional if user has a default address
            "payment_method": "mpesa",
            "purchase_type": "retail",
            "customer_notes": ""
        }

    Used by the "Order Now" flow on the product detail page. A temporary cart is
    created for stock/price validation and then removed after the order is built.
    """
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        items = request.data.get('items')
        if not items or not isinstance(items, list) or not items:
            return Response(
                {'error': 'A non-empty items list is required.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Resolve shipping address (explicit id or user's default)
        address_id = request.data.get('shipping_address_id')
        if address_id:
            shipping_address = get_object_or_404(
                Address, pk=address_id, user=request.user
            )
        else:
            shipping_address = request.user.addresses.filter(is_default=True).first()

        if not shipping_address:
            return Response(
                {'error': 'Please add a shipping address before placing an order.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Create a temporary cart for the user
        temp_cart = Cart.objects.create(user=request.user)

        purchase_type = request.data.get(
            'purchase_type', Order.PurchaseType.WHOLESALE
        )
        payment_method = request.data.get(
            'payment_method', Order.PaymentMethod.COD
        )

        try:
            for item in items:
                product_id = item.get('product_id')
                variant_id = item.get('variant_id') or None
                quantity = int(item.get('quantity', 1))

                product = get_object_or_404(Product, pk=product_id)
                variant = None
                if variant_id:
                    variant = get_object_or_404(ProductVariant, pk=variant_id)

                minimum_order_quantity = (
                    product.wholesale_minimum_quantity
                    if purchase_type == Order.PurchaseType.WHOLESALE
                    else 1
                )
                if quantity < minimum_order_quantity:
                    raise ValueError(
                        f"Minimum order quantity for {product.name} is {minimum_order_quantity}"
                    )

                available_stock = (
                    variant.get_available_stock()
                    if variant else product.get_available_stock()
                )
                if available_stock is not None and available_stock < quantity:
                    raise ValueError(
                        f"Insufficient stock for {product.name} "
                        f"(requested: {quantity}, available: {available_stock})"
                    )

                price = variant.get_price(purchase_type) if variant else product.get_price(purchase_type)

                CartItem.objects.create(
                    cart=temp_cart,
                    product=product,
                    variant=variant,
                    store=product.store,
                    quantity=quantity,
                    purchase_type=purchase_type,
                    price=price,
                    selected_for_checkout=True
                )

            order = create_order_from_cart(
                cart=temp_cart,
                shipping_address=shipping_address,
                billing_address=None,
                payment_method=payment_method,
                purchase_type=purchase_type,
                customer_notes=request.data.get('customer_notes', ''),
                user=request.user,
                auto_pay_mock=False,
                allow_surcharge=True
            )
        except ValueError as e:
            temp_cart.delete()
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            temp_cart.delete()
            return Response(
                {'error': f'Order creation failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        # Clean up the now-empty temporary cart
        temp_cart.delete()

        # Store order number in session for the payment step
        request.session['pending_order_number'] = order.order_number

        serializer = OrderDetailSerializer(order)
        response_data = {
            **serializer.data,
            'order_number': order.order_number,
            'confirmation_url': reverse(
                'orders:confirmation',
                kwargs={'order_number': order.order_number}
            )
        }

        # Bank-transfer and wholesale orders get a WhatsApp link.
        if payment_method == Order.PaymentMethod.BANK:
            response_data['whatsapp_url'] = build_order_whatsapp_url(
                order, request=request, purpose='bank'
            )
        elif purchase_type == Order.PurchaseType.WHOLESALE:
            response_data['whatsapp_url'] = build_order_whatsapp_url(
                order, request=request, purpose='wholesale'
            )

        return Response(response_data, status=status.HTTP_201_CREATED)


class MockPaymentView(APIView):
    """
    POST /orders/{order_number}/pay-mock/ - Mock payment endpoint
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, order_number):
        order = get_object_or_404(Order, order_number=order_number)
        
        if not (order.user == request.user or request.user.is_platform_admin()):
            raise PermissionDenied("You don't have permission to pay for this order")
        
        if order.payment_status != Order.PaymentStatus.PENDING:
            return Response(
                {'error': f'Order is already {order.get_payment_status_display()}'},
                status=status.HTTP_400_BAD_REQUEST
            )

        order.payment_method = Order.PaymentMethod.MOCK
        order.save(update_fields=['payment_method'])
        order.mark_as_paid()
        
        Payment.objects.create(
            provider='mock',
            provider_payment_id=f'mock-{order.order_number}',
            order=order,
            amount=order.total,
            currency='KES',
            status=Payment.Status.COMPLETED,
            provider_response={'status': 'completed', 'method': 'mock'}
        )
        
        return Response({
            'message': 'Payment successful (mock)',
            'order_id': order.id,
            'payment_status': order.payment_status
        }, status=status.HTTP_200_OK)


class CashOnDeliveryConfirmView(APIView):
    """
    POST /orders/{order_number}/confirm-cod/ - Confirm cash on delivery payment
    """
    permission_classes = [permissions.IsAuthenticated, permissions.IsAdminUser]
    
    def post(self, request, order_number):
        order = get_object_or_404(Order, order_number=order_number)
        
        if order.payment_method != Order.PaymentMethod.COD:
            return Response(
                {'error': 'Only Cash on Delivery orders can be confirmed this way'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if order.payment_status != Order.PaymentStatus.PENDING:
            return Response(
                {'error': f'Order is already {order.get_payment_status_display()}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        order.mark_as_paid()
        
        Payment.objects.create(
            provider='cod',
            provider_payment_id=f'cod-{order.order_number}',
            order=order,
            amount=order.total,
            currency='KES',
            status=Payment.Status.COMPLETED,
            provider_response={'status': 'confirmed', 'method': 'cod', 'confirmed_by': request.user.email}
        )
        
        return Response({
            'message': 'Cash on Delivery payment confirmed',
            'order_id': order.id,
            'payment_status': order.payment_status
        }, status=status.HTTP_200_OK)


# ============================================================================
# Order Views (Buyer)
# ============================================================================

class OrderListView(generics.ListAPIView):
    """
    GET /orders/ - List user's orders
    """
    serializer_class = OrderListSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        return Order.objects.filter(
            Q(user=self.request.user) | Q(guest_email=self.request.user.email)
        ).order_by('-created_at')


class OrderRetrieveView(generics.RetrieveAPIView):
    """
    GET /orders/{order_number}/ - Retrieve an order
    """
    serializer_class = OrderDetailSerializer
    lookup_field = 'order_number'
    permission_classes = [permissions.IsAuthenticated, IsOrderOwner]
    
    def get_queryset(self):
        return Order.objects.all()


class OrderItemListView(generics.ListAPIView):
    """
    GET /orders/{order_number}/items/ - List items in an order
    """
    serializer_class = OrderItemSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrderOwner]
    
    def get_queryset(self):
        order = get_object_or_404(Order, order_number=self.kwargs['order_number'])
        self.check_object_permissions(self.request, order)
        return order.items.all()
    
    def check_object_permissions(self, request, order):
        if not (order.user == request.user or request.user.is_platform_admin()):
            raise PermissionDenied("You don't have permission to access this order")


# ============================================================================
# Order Item Views (Store Owner)
# ============================================================================

class StoreOrderItemListView(generics.ListAPIView):
    """
    GET /orders/store/items/ - List order items for store owner's stores
    """
    serializer_class = OrderItemSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        stores = Store.objects.filter(owner=self.request.user)
        return OrderItem.objects.filter(store__in=stores).select_related(
            'order', 'store', 'product', 'variant'
        ).order_by('-created_at')


class StoreOrderItemDetailView(generics.RetrieveUpdateAPIView):
    """
    GET /orders/store/items/{id}/ - Retrieve a store's order item
    PUT /orders/store/items/{id}/ - Update order item
    PATCH /orders/store/items/{id}/ - Partial update
    """
    serializer_class = OrderItemUpdateSerializer
    permission_classes = [permissions.IsAuthenticated, IsStoreOwnerOfOrderItem]
    
    def get_queryset(self):
        stores = Store.objects.filter(owner=self.request.user)
        return OrderItem.objects.filter(store__in=stores)


class OrderItemStatusUpdateView(APIView):
    """
    POST /orders/store/items/{id}/status/ - Update order item status
    """
    permission_classes = [permissions.IsAuthenticated, IsStoreOwnerOfOrderItem]
    
    def post(self, request, pk):
        order_item = get_object_or_404(OrderItem, pk=pk)
        
        if not (request.user.is_platform_admin() or order_item.store.owner == request.user):
            raise PermissionDenied("You can only update order items from your own store")
        
        serializer = OrderItemStatusUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        old_status = order_item.status
        new_status = serializer.validated_data['status']
        
        if not order_item.can_be_cancelled() and new_status == OrderItem.Status.CANCELLED:
            return Response(
                {'error': 'This item cannot be cancelled at this stage'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        order_item.status = new_status
        order_item.tracking_number = serializer.validated_data.get('tracking_number', order_item.tracking_number)
        order_item.carrier = serializer.validated_data.get('carrier', order_item.carrier)
        
        notes = serializer.validated_data.get('notes', '')
        if notes:
            order_item.store_notes = notes
        
        order_item.save()
        
        OrderStatusHistory.objects.create(
            order_item=order_item,
            old_status=old_status,
            new_status=new_status,
            changed_by=request.user,
            by_system=False,
            notes=notes if notes else f"Status changed to {new_status}"
        )
        
        order_item.order.update_overall_status()
        order_item.order.save()
        
        return Response({
            'message': 'Status updated',
            'item_id': order_item.id,
            'old_status': old_status,
            'new_status': new_status
        }, status=status.HTTP_200_OK)


# ============================================================================
# Template Views (Cart & Checkout)
# ============================================================================

def cart_view(request):
    """
    Template view for shopping cart page.
    Uses authenticated cart for logged-in users, session-based cart for guests.
    """
    if request.user.is_authenticated:
        cart = Cart.objects.filter(user=request.user).first()
    else:
        # Use session-based cart for guests
        session = request.session
        if not session.session_key:
            session.create()
        cart = Cart.objects.filter(session_key=session.session_key).first()
    
    if not cart or cart.items.count() == 0:
        return render(request, 'orders/cart.html', {
            'cart': None,
            'items_by_store': [],
            'subtotal': 0,
            'total_items': 0
        })
    
    # Group items by store (show all items, but subtotals only for selected items)
    items_by_store = {}
    for item in cart.items.select_related('product', 'variant', 'store').prefetch_related('product__images'):
        store_id = item.store.id
        if store_id not in items_by_store:
            items_by_store[store_id] = {
                'store': item.store,
                'items': [],
                'subtotal': 0
            }
        items_by_store[store_id]['items'].append(item)
        if item.selected_for_checkout:
            items_by_store[store_id]['subtotal'] += item.get_total_price()
    
    subtotal = cart.get_subtotal()
    total_items = cart.get_total_items()
    
    context = {
        'cart': cart,
        'items_by_store': list(items_by_store.values()),
        'subtotal': subtotal,
        'total_items': total_items
    }
    
    return render(request, 'orders/cart.html', context)


def cart_whatsapp_view(request):
    """
    Redirect to WhatsApp with a prefilled message listing the cart's
    currently selected items and their total.
    """
    if request.user.is_authenticated:
        cart = Cart.objects.filter(user=request.user).first()
    else:
        cart = Cart.objects.filter(session_key=request.session.session_key).first()

    if not cart:
        return redirect('orders:cart')

    from catalog.templatetags.whatsapp_tags import build_cart_whatsapp_url
    url = build_cart_whatsapp_url(cart, request=request)
    if not url:
        return redirect('orders:cart')
    return redirect(url)


def order_pdf_view(request):
    """
    Generate a branded order-summary PDF on the fly for a WhatsApp order
    request. Items arrive as ?items=<product>:<variant>:<qty>,... so no PDFs
    are stored. Prices reuse the same quote calculation as the WhatsApp
    message, so the PDF total always matches it.
    """
    from catalog.templatetags.whatsapp_tags import (
        parse_order_items_param, quote_rows,
    )
    from .pdf import build_order_pdf

    try:
        spec = parse_order_items_param(request.GET.get('items'))
    except ValueError:
        return HttpResponseBadRequest('Invalid items parameter')
    if not spec:
        return HttpResponseBadRequest('Missing items parameter')

    product_ids = {pid for pid, _v, _q in spec}
    variant_ids = {vid for _p, vid, _q in spec if vid}
    products = {
        p.id: p for p in Product.objects
        .filter(id__in=product_ids, is_active=True)
        .select_related('store')
        .prefetch_related('images')
    }
    variants = (
        {v.id: v for v in ProductVariant.objects.filter(
            id__in=variant_ids, is_active=True
        )}
        if variant_ids else {}
    )

    rows = []
    for pid, vid, qty in spec:
        product = products.get(pid)
        if product is None:
            continue
        variant = None
        if vid:
            variant = variants.get(vid)
            if variant is None or variant.product_id != pid:
                continue
        base_price = (
            variant.get_price('wholesale') if variant
            else product.get_price('wholesale')
        )
        rows.append((product, variant, qty, base_price))

    if not rows:
        return HttpResponseBadRequest('No valid items')

    lines, total, surcharge_applied = quote_rows(rows)
    pdf_bytes = build_order_pdf(lines, total, surcharge_applied=surcharge_applied)

    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="good-price-order.pdf"'
    return response


def order_pdf_by_number_view(request, order_number):
    """
    Generate the branded order PDF for a placed order, on the fly, from the
    order's stored item prices — so it always matches the order total exactly.
    """
    from .pdf import build_order_pdf, order_lines_from_order

    order = get_object_or_404(
        Order.objects.select_related('user', 'shipping_address'),
        order_number=order_number,
    )

    lines = order_lines_from_order(order)
    pdf_bytes = build_order_pdf(lines, order.total, order=order)

    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = (
        f'attachment; filename="good-price-order-{order.order_number}.pdf"'
    )
    return response


def checkout_shipping(request):
    """
    Template view for checkout - shipping/contact info step.
    """
    if not request.user.is_authenticated:
        return redirect('accounts:login')
    
    cart = Cart.objects.filter(user=request.user).first()
    selected_items = cart.items.filter(selected_for_checkout=True) if cart else None
    
    if not cart or not selected_items.exists():
        return redirect('orders:cart')
    
    # Get user's existing addresses
    addresses = Address.objects.filter(user=request.user).order_by('-is_default', '-created_at')
    
    # Check for out-of-stock items among selected items
    out_of_stock_items = []
    for item in selected_items.select_related('product', 'variant'):
        available_stock = item.variant.get_available_stock() if item.variant else item.product.get_available_stock()
        if available_stock is not None and item.quantity > available_stock:
            out_of_stock_items.append({
                'item': item,
                'available': available_stock
            })
    
    # Build retail / wholesale summaries by store
    selected_items = selected_items.select_related('product', 'variant', 'store')
    retail_store_totals = {}
    wholesale_store_totals = {}
    retail_total = 0
    wholesale_total = 0
    for item in selected_items:
        unit_retail = (
            item.variant.get_price('retail')
            if item.variant
            else item.product.get_price('retail')
        )
        unit_wholesale = (
            item.variant.get_price('wholesale')
            if item.variant
            else item.product.get_price('wholesale')
        )
        line_retail = unit_retail * item.quantity
        line_wholesale = unit_wholesale * item.quantity
        retail_total += line_retail
        wholesale_total += line_wholesale
        store = item.store
        retail_store_totals[store] = retail_store_totals.get(store, 0) + line_retail
        wholesale_store_totals[store] = wholesale_store_totals.get(store, 0) + line_wholesale
    
    def _store_totals(store_totals):
        return [{'store': store, 'total': total} for store, total in store_totals.items()]

    items_by_store_retail = _store_totals(retail_store_totals)
    items_by_store_wholesale = _store_totals(wholesale_store_totals)

    # Pre-fill the new-address form from the default address or user profile
    # The address fields are now mapped to county / subcounty / town.
    default_address = addresses.filter(is_default=True).first()
    if default_address:
        prefilled = {
            'first_name': default_address.first_name,
            'last_name': default_address.last_name,
            'email': default_address.email,
            'phone': default_address.phone,
            'address_line_1': default_address.address_line_1,
            'address_line_2': default_address.address_line_2,
            'city': default_address.city,
            'country': default_address.country or 'Kenya',
        }
    else:
        prefilled = {
            'first_name': request.user.first_name or '',
            'last_name': request.user.last_name or '',
            'email': request.user.email or '',
            'phone': request.user.phone_number or '',
            'address_line_1': '',
            'address_line_2': '',
            'city': '',
            'country': 'Kenya',
        }

    context = {
        'cart': cart,
        'addresses': addresses,
        'out_of_stock_items': out_of_stock_items,
        'items_by_store_retail': items_by_store_retail,
        'items_by_store_wholesale': items_by_store_wholesale,
        'retail_total': retail_total,
        'wholesale_total': wholesale_total,
        'subtotal': wholesale_total,  # original prices were wholesale prices
        'total_items': cart.get_total_items(),
        'prefilled': prefilled,
        'default_purchase_type': 'wholesale',
    }
    
    return render(request, 'orders/checkout_shipping.html', context)


def checkout_review(request):
    """
    Template view for checkout - review order and select payment method.
    """
    if not request.user.is_authenticated:
        return redirect('accounts:login')
    
    cart = Cart.objects.filter(user=request.user).first()

    if not cart or not cart.items.filter(selected_for_checkout=True).exists():
        return redirect('orders:cart')

    # Get shipping address from session or form
    shipping_address_id = request.session.get('shipping_address_id')
    shipping_address = None
    
    if shipping_address_id:
        try:
            shipping_address = Address.objects.get(id=shipping_address_id, user=request.user)
        except Address.DoesNotExist:
            pass
    
    if not shipping_address:
        return redirect('orders:checkout_shipping')
    
    # Group selected items by store for multi-store display
    items_by_store = {}
    for item in cart.items.filter(selected_for_checkout=True).select_related('product', 'variant', 'store'):
        store_id = item.store.id
        if store_id not in items_by_store:
            items_by_store[store_id] = {
                'store': item.store,
                'items': [],
                'subtotal': 0
            }
        items_by_store[store_id]['items'].append(item)
        items_by_store[store_id]['subtotal'] += item.get_total_price()
    
    subtotal = cart.get_subtotal()
    shipping_total = 0  # Simplified for now
    tax_total = 0  # Simplified for now
    total = subtotal + shipping_total + tax_total
    
    context = {
        'cart': cart,
        'shipping_address': shipping_address,
        'items_by_store': list(items_by_store.values()),
        'subtotal': subtotal,
        'shipping_total': shipping_total,
        'tax_total': tax_total,
        'total': total,
        'total_items': cart.get_total_items(),
        'customer_notes': request.session.get('customer_notes', ''),
        'payment_methods': Order.PaymentMethod.choices,
        'purchase_types': Order.PurchaseType.choices
    }
    
    return render(request, 'orders/checkout_review.html', context)


def checkout_payment(request):
    """
    Template view for checkout - payment method selection.
    """
    if not request.user.is_authenticated:
        return redirect('accounts:login')
    
    # Get order number from session (created in review step)
    order_number = request.session.get('pending_order_number')

    if not order_number:
        cart = Cart.objects.filter(user=request.user).first()
        if not cart or not cart.items.filter(selected_for_checkout=True).exists():
            return redirect('orders:cart')
        return redirect('orders:checkout_review')

    order = Order.objects.filter(order_number=order_number, user=request.user).first()

    if not order:
        return redirect('orders:checkout_review')

    # If already paid (e.g. mock) redirect to confirmation
    if order.payment_status == Order.PaymentStatus.PAID:
        return redirect('orders:confirmation', order_number=order.order_number)
    
    context = {
        'order': order,
        'payment_methods': Order.PaymentMethod.choices
    }
    
    return render(request, 'orders/checkout_payment.html', context)


def checkout_confirmation(request, order_number):
    """
    Template view for order confirmation page.
    """
    if not request.user.is_authenticated:
        return redirect('accounts:login')
    
    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    
    # Clear pending order from session
    if 'pending_order_number' in request.session:
        del request.session['pending_order_number']
    
    # Clear cart
    cart = Cart.objects.filter(user=request.user).first()
    if cart:
        cart.items.all().delete()
    
    # Group items by store
    items_by_store = {}
    for item in order.items.select_related('store', 'product', 'variant'):
        store_id = item.store.id
        if store_id not in items_by_store:
            items_by_store[store_id] = {
                'store': item.store,
                'items': [],
                'subtotal': 0
            }
        items_by_store[store_id]['items'].append(item)
        items_by_store[store_id]['subtotal'] += item.total_price
    
    context = {
        'order': order,
        'items_by_store': list(items_by_store.values())
    }
    
    return render(request, 'orders/checkout_confirmation.html', context)


# ============================================================================
# Receipt View
# ============================================================================

def _order_qr_svg(data, box_size=4):
    """
    Generate an SVG QR code string for the given data.
    """
    import qrcode
    from qrcode.image.svg import SvgPathImage
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=2,
        image_factory=SvgPathImage,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color='#011c4b', back_color='white')
    return img.to_string(encoding='unicode')


def receipt_view(request, order_number):
    """
    Render a printable HTML receipt for an order with a verification QR code.
    """
    order = get_object_or_404(Order, order_number=order_number)

    user = request.user
    is_owner = user.is_authenticated and order.user == user
    is_guest = user.is_authenticated and order.guest_email and order.guest_email == user.email
    is_admin = user.is_authenticated and getattr(user, 'is_platform_admin', lambda: False)()

    if not (is_owner or is_guest or is_admin):
        raise DjangoPermissionDenied("You do not have permission to view this receipt.")

    receipt_url = request.build_absolute_uri(
        reverse('orders:receipt', args=[order.order_number])
    )
    qr_svg = _order_qr_svg(receipt_url)

    payment = getattr(order, 'payment', None)

    context = {
        'order': order,
        'payment': payment,
        'qr_svg': mark_safe(qr_svg),
    }
    return render(request, 'orders/receipt.html', context)


# ============================================================================
# API Endpoints for Template Views
# ============================================================================

class CartItemUpdateAPIView(APIView):
    """
    PATCH /api/cart/items/<id>/ - Update cart item quantity (for template views)
    DELETE /api/cart/items/<id>/ - Remove item from cart (for template views)
    Supports both authenticated users and guest sessions.
    """
    permission_classes = [permissions.AllowAny]

    def get_cart(self, request):
        if request.user.is_authenticated:
            return Cart.objects.filter(user=request.user).first()
        session = request.session
        if not session.session_key:
            session.create()
        return Cart.objects.filter(session_key=session.session_key).first()

    def patch(self, request, pk):
        cart = self.get_cart(request)
        if not cart:
            return Response({'error': 'Cart not found'}, status=status.HTTP_404_NOT_FOUND)

        cart_item = get_object_or_404(CartItem, pk=pk, cart=cart)

        quantity = request.data.get('quantity')
        if quantity is not None:
            quantity = int(quantity)
            purchase_type = cart_item.purchase_type
            minimum_order_quantity = (
                cart_item.product.wholesale_minimum_quantity
                if purchase_type == Order.PurchaseType.WHOLESALE
                else 1
            )
            if quantity < minimum_order_quantity:
                return Response(
                    {'error': f'Minimum order quantity is {minimum_order_quantity}'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            available_stock = cart_item.variant.get_available_stock() if cart_item.variant else cart_item.product.get_available_stock()
            if available_stock is not None and quantity > available_stock:
                return Response(
                    {'error': f'Only {available_stock} available'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            cart_item.quantity = quantity
            cart_item.save()

        selected = request.data.get('selected_for_checkout')
        if selected is not None:
            cart_item.selected_for_checkout = _to_bool(selected)
            cart_item.save()

        serializer = CartItemSerializer(cart_item)
        return Response(serializer.data)

    def delete(self, request, pk):
        cart = self.get_cart(request)
        if not cart:
            return Response({'error': 'Cart not found'}, status=status.HTTP_404_NOT_FOUND)

        cart_item = get_object_or_404(CartItem, pk=pk, cart=cart)
        cart_item.delete()
        return Response({'message': 'Item removed from cart'}, status=status.HTTP_204_NO_CONTENT)


class CartSelectAPIView(APIView):
    """
    POST /orders/api/cart/select/ - Bulk select/deselect cart items.
    Body: item_ids (list of ints) and selected (bool). If item_ids is omitted,
          all cart items are updated.
    Supports both authenticated users and guest sessions.
    """
    permission_classes = [permissions.AllowAny]

    def get_cart(self, request):
        if request.user.is_authenticated:
            return Cart.objects.filter(user=request.user).first()
        session = request.session
        if not session.session_key:
            session.create()
        return Cart.objects.filter(session_key=session.session_key).first()

    def post(self, request):
        cart = self.get_cart(request)
        if not cart:
            return Response({'error': 'Cart not found'}, status=status.HTTP_404_NOT_FOUND)

        item_ids = request.data.get('item_ids')
        raw_selected = request.data.get('selected')
        if raw_selected is None:
            return Response(
                {'error': 'selected (boolean) is required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        selected = _to_bool(raw_selected)

        queryset = cart.items.all()
        if item_ids is not None:
            try:
                item_ids = [int(i) for i in item_ids]
            except (TypeError, ValueError):
                return Response(
                    {'error': 'item_ids must be a list of integers'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            queryset = queryset.filter(id__in=item_ids)

        updated = queryset.update(selected_for_checkout=selected)

        serializer = CartSerializer(cart)
        return Response({
            'updated': updated,
            'cart': serializer.data
        }, status=status.HTTP_200_OK)


class CheckoutShippingAPIView(APIView):
    """
    POST /api/checkout/shipping/ - Save shipping address and continue to review
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        cart = Cart.objects.filter(user=request.user).first()
        
        if not cart or not cart.items.filter(selected_for_checkout=True).exists():
            return Response(
                {'error': 'No items selected for checkout'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Save or use existing address
        address_id = request.data.get('address_id')
        
        if address_id:
            # Use existing address
            address = get_object_or_404(Address, pk=address_id, user=request.user)
        else:
            # Create new address
            serializer = AddressCreateSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            address = serializer.save(
                user=request.user,
                address_type=Address.AddressType.SHIPPING
            )
        
        # Handle default address flag
        if request.data.get('set_default'):
            Address.objects.filter(
                user=request.user,
                address_type=Address.AddressType.SHIPPING
            ).update(is_default=False)
            address.is_default = True
            address.save()

        # Store address ID and customer notes in session for checkout
        request.session['shipping_address_id'] = address.id
        customer_notes = request.data.get('customer_notes', '')
        if customer_notes:
            request.session['customer_notes'] = customer_notes
        elif 'customer_notes' in request.session:
            del request.session['customer_notes']
        
        return Response({
            'message': 'Address saved',
            'address_id': address.id
        }, status=status.HTTP_200_OK)


class CheckoutCreateAPIView(APIView):
    """
    POST /api/checkout/create/ - Create order from cart
    """
    permission_classes = [permissions.IsAuthenticated]
    
    @transaction.atomic
    def post(self, request):
        cart = get_object_or_404(Cart, user=request.user)
        
        if not cart.items.filter(selected_for_checkout=True).exists():
            return Response(
                {'error': 'No items selected for checkout'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        shipping_address_id = request.data.get('shipping_address_id')
        shipping_address = get_object_or_404(Address, pk=shipping_address_id, user=request.user)
        
        payment_method = request.data.get('payment_method', 'cod')
        purchase_type = request.data.get('purchase_type', Order.PurchaseType.WHOLESALE)
        customer_notes = request.data.get('customer_notes') or request.session.get('customer_notes', '')
        
        # Update selected cart items to the chosen purchase type and reprice them.
        for cart_item in cart.items.filter(selected_for_checkout=True):
            cart_item.purchase_type = purchase_type
            cart_item.price = (
                cart_item.variant.get_price(purchase_type)
                if cart_item.variant
                else cart_item.product.get_price(purchase_type)
            )
            cart_item.save(update_fields=['purchase_type', 'price'])
        
        try:
            order = create_order_from_cart(
                cart=cart,
                shipping_address=shipping_address,
                billing_address=None,
                payment_method=payment_method,
                purchase_type=purchase_type,
                customer_notes=customer_notes,
                user=request.user,
                auto_pay_mock=False
            )
        except ValueError as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            return Response(
                {'error': f'Checkout failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        
        # Store order number in session for payment step
        request.session['pending_order_number'] = order.order_number
        
        response_data = {
            'order_number': order.order_number,
            'order_id': order.id,
            'confirmation_url': reverse(
                'orders:confirmation',
                kwargs={'order_number': order.order_number}
            )
        }
        
        # Bank-transfer orders get a WhatsApp link to request bank details.
        # Wholesale orders get a WhatsApp link for approval.
        if payment_method == Order.PaymentMethod.BANK:
            response_data['whatsapp_url'] = build_order_whatsapp_url(
                order, request=request, purpose='bank'
            )
        elif purchase_type == Order.PurchaseType.WHOLESALE:
            response_data['whatsapp_url'] = build_order_whatsapp_url(
                order, request=request, purpose='wholesale'
            )
        
        return Response(response_data, status=status.HTTP_201_CREATED)


class MockPaymentAPIView(APIView):
    """
    POST /api/orders/<order_number>/pay-mock/ - Mock payment endpoint (for template views)
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, order_number):
        order = get_object_or_404(Order, order_number=order_number)
        
        if not (order.user == request.user or request.user.is_platform_admin()):
            raise PermissionDenied("You don't have permission to pay for this order")
        
        if order.payment_status != Order.PaymentStatus.PENDING:
            return Response(
                {'error': f'Order is already {order.get_payment_status_display()}'},
                status=status.HTTP_400_BAD_REQUEST
            )

        order.payment_method = Order.PaymentMethod.MOCK
        order.save(update_fields=['payment_method'])
        order.mark_as_paid()
        
        Payment.objects.create(
            provider='mock',
            provider_payment_id=f'mock-{order.order_number}',
            order=order,
            amount=order.total,
            currency='KES',
            status=Payment.Status.COMPLETED,
            provider_response={'status': 'completed', 'method': 'mock'}
        )
        
        return Response({
            'message': 'Payment successful (mock)',
            'order_id': order.id,
            'payment_status': order.payment_status
        }, status=status.HTTP_200_OK)


class CashOnDeliveryConfirmAPIView(APIView):
    """
    POST /api/orders/<order_number>/confirm-cod/ - Confirm cash on delivery (for template views)
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, order_number):
        order = get_object_or_404(Order, order_number=order_number)
        
        if order.user != request.user:
            raise PermissionDenied("You don't have permission to confirm this order")
        
        if order.payment_status != Order.PaymentStatus.PENDING:
            return Response(
                {'error': f'Order is already {order.get_payment_status_display()}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        order.payment_method = Order.PaymentMethod.COD
        order.mark_as_paid()
        
        Payment.objects.create(
            provider='cod',
            provider_payment_id=f'cod-{order.order_number}',
            order=order,
            amount=order.total,
            currency='KES',
            status=Payment.Status.COMPLETED,
            provider_response={'status': 'confirmed', 'method': 'cod', 'confirmed_by': request.user.email}
        )
        
        return Response({
            'message': 'Cash on Delivery order confirmed',
            'order_id': order.id,
            'payment_status': order.payment_status
        }, status=status.HTTP_200_OK)


class MpesaPaymentAPIView(APIView):
    """
    POST /api/orders/<order_number>/pay-mpesa/ - Initiate M-Pesa STK push.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, order_number):
        order = get_object_or_404(Order, order_number=order_number)

        if not (order.user == request.user or request.user.is_platform_admin()):
            raise PermissionDenied("You don't have permission to pay for this order")

        if order.payment_status != Order.PaymentStatus.PENDING:
            return Response(
                {'error': f'Order is already {order.get_payment_status_display()}'},
                status=status.HTTP_400_BAD_REQUEST
            )

        phone_number = request.data.get('phone_number')
        if not phone_number:
            return Response(
                {'error': 'phone_number is required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        order.payment_method = Order.PaymentMethod.MPESA
        order.save()

        transaction = MpesaTransaction.objects.create(
            order=order,
            phone_number=phone_number,
            amount=order.total,
            account_reference=order.order_number,
            transaction_desc=f"Payment for order {order.order_number}",
            status=MpesaTransaction.Status.PENDING,
        )

        try:
            callback_url = getattr(settings, 'MPESA_CALLBACK_URL', '') or request.build_absolute_uri(
                reverse('payments:mpesa-callback')
            )
            response = MpesaGateway().initiate_stk_push(
                phone_number=phone_number,
                amount=order.total,
                account_reference=order.order_number,
                transaction_desc=f"Payment for order {order.order_number}",
            )
        except MpesaError as exc:
            transaction.status = MpesaTransaction.Status.FAILED
            transaction.result_desc = str(exc)
            transaction.save(update_fields=['status', 'result_desc'])
            return Response(
                {'error': str(exc)},
                status=status.HTTP_502_BAD_GATEWAY
            )

        transaction.merchant_request_id = response.get('MerchantRequestID', '')
        transaction.checkout_request_id = response.get('CheckoutRequestID', '')
        transaction.raw_request = {
            'phone_number': phone_number,
            'amount': str(order.total),
            'account_reference': order.order_number,
            'transaction_desc': f"Payment for order {order.order_number}",
            'callback_url': callback_url,
        }
        transaction.raw_response = response
        transaction.status = MpesaTransaction.Status.INITIATED
        transaction.save(update_fields=[
            'merchant_request_id', 'checkout_request_id', 'raw_request',
            'raw_response', 'status',
        ])

        return Response({
            'message': 'M-Pesa STK push initiated. Check your phone to complete payment.',
            'checkout_request_id': transaction.checkout_request_id,
            'merchant_request_id': transaction.merchant_request_id,
            'order_id': order.id,
            'payment_status': order.payment_status,
        }, status=status.HTTP_200_OK)


class OrderItemMarkShippedView(APIView):
    """
    POST /orders/store/items/{id}/mark-shipped/ - Mark item as shipped
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, pk):
        order_item = get_object_or_404(OrderItem, pk=pk)
        
        if not (request.user.is_platform_admin() or order_item.store.owner == request.user):
            raise PermissionDenied("You can only ship order items from your own store")
        
        tracking_number = request.data.get('tracking_number', '')
        carrier = request.data.get('carrier', '')
        
        order_item.mark_shipped(
            tracking_number=tracking_number,
            carrier=carrier,
            changed_by=request.user
        )
        
        return Response({
            'message': 'Item marked as shipped',
            'item_id': order_item.id,
            'tracking_number': order_item.tracking_number,
            'carrier': order_item.carrier
        }, status=status.HTTP_200_OK)


class OrderItemMarkDeliveredView(APIView):
    """
    POST /orders/store/items/{id}/mark-delivered/ - Mark item as delivered
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request, pk):
        order_item = get_object_or_404(OrderItem, pk=pk)
        
        if not (request.user.is_platform_admin() or order_item.store.owner == request.user):
            raise PermissionDenied("You can only mark items from your own store as delivered")
        
        order_item.mark_delivered(changed_by=request.user)
        
        return Response({
            'message': 'Item marked as delivered',
            'item_id': order_item.id
        }, status=status.HTTP_200_OK)


# ============================================================================
# Payment Views
# ============================================================================

class PaymentListView(generics.ListAPIView):
    """
    GET /orders/payments/ - List payments (admin only)
    """
    serializer_class = PaymentSerializer
    permission_classes = [permissions.IsAuthenticated, permissions.IsAdminUser]
    
    def get_queryset(self):
        return Payment.objects.all().order_by('-created_at')


class PaymentRetrieveView(generics.RetrieveAPIView):
    """
    GET /orders/payments/{id}/ - Retrieve a payment
    """
    serializer_class = PaymentSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        if self.request.user.is_platform_admin():
            return Payment.objects.all()
        return Payment.objects.filter(order__user=self.request.user)


# ============================================================================
# Guest Cart Views (Session-based)
# ============================================================================

class GuestCartView(APIView):
    """
    Session-based cart for guest users.
    """
    permission_classes = [permissions.AllowAny]
    
    def get_session_cart(self, request):
        session = request.session
        if not session.session_key:
            session.create()
        cart, created = Cart.objects.get_or_create(
            session_key=session.session_key,
            defaults={'user': None}
        )
        return cart
    
    def get(self, request):
        cart = self.get_session_cart(request)
        serializer = CartSerializer(cart)
        return Response(serializer.data)
    
    def post(self, request):
        cart = self.get_session_cart(request)
        
        product_id = request.data.get('product_id')
        variant_id = request.data.get('variant_id')
        quantity = int(request.data.get('quantity', 1))
        purchase_type = request.data.get('purchase_type', Order.PurchaseType.WHOLESALE)

        product = get_object_or_404(Product, pk=product_id)
        variant = None
        
        if variant_id:
            variant = get_object_or_404(ProductVariant, pk=variant_id)
        
        minimum_order_quantity = (
            product.wholesale_minimum_quantity
            if purchase_type == Order.PurchaseType.WHOLESALE
            else 1
        )
        if quantity < minimum_order_quantity:
            return Response(
                {'error': f'Minimum order quantity is {minimum_order_quantity}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        available_stock = variant.get_available_stock() if variant else product.get_available_stock()
        if available_stock is not None and available_stock < quantity:
            return Response(
                {'error': f'Insufficient stock. Only {available_stock} available'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        unit_price = variant.get_price(purchase_type) if variant else product.get_price(purchase_type)
        
        cart_item, created = CartItem.objects.get_or_create(
            cart=cart,
            product=product,
            variant=variant,
            purchase_type=purchase_type,
            defaults={
                'store': product.store,
                'quantity': quantity,
                'price': unit_price
            }
        )
        
        if not created:
            new_quantity = cart_item.quantity + quantity
            if new_quantity < minimum_order_quantity:
                return Response(
                    {'error': f'Minimum order quantity is {minimum_order_quantity}'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            if available_stock is not None and new_quantity > available_stock:
                return Response(
                    {'error': f'Cannot add. Only {available_stock - cart_item.quantity} more available'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            cart_item.quantity = new_quantity
            cart_item.save()
        
        serializer = CartItemSerializer(cart_item)
        data = dict(serializer.data)
        data['cart_count'] = cart.items.count()
        data['total_items'] = cart.get_total_items()
        return Response(data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
    
    def delete(self, request):
        cart = self.get_session_cart(request)
        cart.items.all().delete()
        return Response({'message': 'Guest cart cleared'}, status=status.HTTP_204_NO_CONTENT)


class GuestCartItemView(APIView):
    """
    PATCH /orders/guest/cart/items/{id}/ - Update guest cart item
    DELETE /orders/guest/cart/items/{id}/ - Remove from guest cart
    """
    permission_classes = [permissions.AllowAny]
    
    def get_session_cart(self, request):
        session = request.session
        if not session.session_key:
            session.create()
        return Cart.objects.get_or_create(
            session_key=session.session_key,
            defaults={'user': None}
        )[0]
    
    def patch(self, request, pk):
        cart = self.get_session_cart(request)
        cart_item = get_object_or_404(CartItem, pk=pk, cart=cart)
        
        quantity = request.data.get('quantity')
        if quantity is not None:
            quantity = int(quantity)
            purchase_type = cart_item.purchase_type
            minimum_order_quantity = (
                cart_item.product.wholesale_minimum_quantity
                if purchase_type == Order.PurchaseType.WHOLESALE
                else 1
            )
            if quantity < minimum_order_quantity:
                return Response(
                    {'error': f'Minimum order quantity is {minimum_order_quantity}'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            available_stock = cart_item.variant.get_available_stock() if cart_item.variant else cart_item.product.get_available_stock()
            if available_stock is not None and quantity > available_stock:
                return Response(
                    {'error': f'Only {available_stock} available'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            cart_item.quantity = quantity
            cart_item.save()

        selected = request.data.get('selected_for_checkout')
        if selected is not None:
            cart_item.selected_for_checkout = _to_bool(selected)
            cart_item.save()
        
        serializer = CartItemSerializer(cart_item)
        return Response(serializer.data)
    
    def delete(self, request, pk):
        cart = self.get_session_cart(request)
        cart_item = get_object_or_404(CartItem, pk=pk, cart=cart)
        cart_item.delete()
        return Response({'message': 'Item removed from cart'}, status=status.HTTP_204_NO_CONTENT)


class GuestCheckoutView(APIView):
    """
    POST /orders/guest/checkout/ - Guest checkout (no account required)
    """
    permission_classes = [permissions.AllowAny]
    
    @transaction.atomic
    def post(self, request):
        session = request.session
        if not session.session_key:
            session.create()
        
        cart = get_object_or_404(Cart, session_key=session.session_key)
        
        if not cart.items.filter(selected_for_checkout=True).exists():
            return Response(
                {'error': 'No items selected for checkout'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        serializer = OrderCheckoutSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        validated_data = serializer.validated_data
        
        guest_email = validated_data.get('guest_email') or request.data.get('guest_email')
        if not guest_email:
            return Response(
                {'error': 'Email is required for guest checkout'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        shipping_data = validated_data['shipping_address']
        shipping_data['email'] = guest_email
        shipping_address_serializer = AddressCreateSerializer(data=shipping_data)
        if not shipping_address_serializer.is_valid():
            return Response(
                {'shipping_address': shipping_address_serializer.errors},
                status=status.HTTP_400_BAD_REQUEST
            )
        shipping_address = shipping_address_serializer.save(
            user=None,
            address_type=Address.AddressType.SHIPPING
        )
        
        billing_address = None
        if validated_data.get('billing_address'):
            billing_data = validated_data['billing_address']
            billing_data['email'] = guest_email
            billing_serializer = AddressCreateSerializer(data=billing_data)
            if not billing_serializer.is_valid():
                return Response(
                    {'billing_address': billing_serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST
                )
            billing_address = billing_serializer.save(
                user=None,
                address_type=Address.AddressType.BILLING
            )
        
        try:
            order = create_order_from_cart(
                cart=cart,
                shipping_address=shipping_address,
                billing_address=billing_address,
                payment_method=validated_data['payment_method'],
                purchase_type=validated_data.get('purchase_type', Order.PurchaseType.WHOLESALE),
                customer_notes=validated_data.get('customer_notes', ''),
                user=None,
                guest_email=guest_email
            )
        except ValueError as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            return Response(
                {'error': f'Checkout failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        
        serializer = OrderDetailSerializer(order)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

