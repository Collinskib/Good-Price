from django.urls import path
from .views import (
    # Template Views
    cart_view,
    cart_whatsapp_view,
    order_pdf_view,
    order_pdf_by_number_view,
    checkout_shipping,
    checkout_review,
    checkout_payment,
    checkout_confirmation,
    receipt_view,
    # API Endpoints for Template Views
    CartItemUpdateAPIView,
    CartSelectAPIView,
    CheckoutShippingAPIView,
    CheckoutCreateAPIView,
    OrderCreateAPIView,
    MockPaymentAPIView,
    MpesaPaymentAPIView,
    CashOnDeliveryConfirmAPIView,
    # Address Views
    AddressListCreateView,
    AddressRetrieveUpdateDestroyView,
    SetDefaultAddressView,
    
    # Cart Views
    CartView,
    CartItemAddView,
    CartItemUpdateView,
    
    # Checkout Views
    CheckoutView,
    MockPaymentView,
    CashOnDeliveryConfirmView,
    
    # Order Views (Buyer)
    OrderListView,
    OrderRetrieveView,
    OrderItemListView,
    
    # Order Item Views (Store Owner)
    StoreOrderItemListView,
    StoreOrderItemDetailView,
    OrderItemStatusUpdateView,
    OrderItemMarkShippedView,
    OrderItemMarkDeliveredView,
    
    # Payment Views
    PaymentListView,
    PaymentRetrieveView,
    
    # Guest Cart Views
    GuestCartView,
    GuestCartItemView,
    GuestCheckoutView,
)

app_name = 'orders'

urlpatterns = [
    # ========================================================================
    # Template Views (Cart & Checkout)
    # ========================================================================
    path('cart/', cart_view, name='cart'),
    path('cart/whatsapp/', cart_whatsapp_view, name='cart_whatsapp'),
    path('order-pdf/', order_pdf_view, name='order_pdf'),
    path('order-pdf/<str:order_number>/', order_pdf_by_number_view, name='order_pdf_by_number'),
    path('checkout/shipping/', checkout_shipping, name='checkout_shipping'),
    path('checkout/review/', checkout_review, name='checkout_review'),
    path('checkout/payment/', checkout_payment, name='checkout_payment'),
    path('confirmation/<str:order_number>/', checkout_confirmation, name='confirmation'),
    path('receipt/<str:order_number>/', receipt_view, name='receipt'),
    
    # ========================================================================
    # API Endpoints for Template Views
    # ========================================================================
    path('api/cart/items/<int:pk>/update/', CartItemUpdateAPIView.as_view(), name='cart_update_api'),
    path('api/cart/items/<int:pk>/remove/', CartItemUpdateAPIView.as_view(), name='cart_remove_api'),
    path('api/cart/select/', CartSelectAPIView.as_view(), name='cart_select_api'),
    path('api/checkout/shipping/', CheckoutShippingAPIView.as_view(), name='checkout_shipping_api'),
    path('api/checkout/create/', CheckoutCreateAPIView.as_view(), name='checkout_create_api'),
    path('api/orders/create/', OrderCreateAPIView.as_view(), name='order_create_api'),
    path('api/orders/<str:order_number>/pay-mock/', MockPaymentAPIView.as_view(), name='pay_mock_api'),
    path('api/orders/<str:order_number>/pay-mpesa/', MpesaPaymentAPIView.as_view(), name='pay_mpesa_api'),
    path('api/orders/<str:order_number>/confirm-cod/', CashOnDeliveryConfirmAPIView.as_view(), name='confirm_cod_api'),
    
    # ========================================================================
    # API Addresses
    # ========================================================================
    path('api/addresses/', AddressListCreateView.as_view(), name='address-list-create'),
    path('api/addresses/<int:pk>/', AddressRetrieveUpdateDestroyView.as_view(), name='address-detail'),
    path('api/addresses/<int:pk>/set-default/', SetDefaultAddressView.as_view(), name='address-set-default'),
    
    # ========================================================================
    # API Cart (Authenticated Users)
    # ========================================================================
    path('api/cart/', CartView.as_view(), name='cart-api'),
    path('api/cart/items/', CartItemAddView.as_view(), name='cart-item-add'),
    path('api/cart/items/<int:pk>/', CartItemUpdateView.as_view(), name='cart-item-update'),
    
    # ========================================================================
    # API Checkout
    # ========================================================================
    path('api/checkout/', CheckoutView.as_view(), name='checkout'),
    path('api/<str:order_number>/pay-mock/', MockPaymentView.as_view(), name='mock-payment'),
    path('api/<str:order_number>/confirm-cod/', CashOnDeliveryConfirmView.as_view(), name='confirm-cod'),
    
    # ========================================================================
    # API Orders (Buyer)
    # ========================================================================
    path('api/orders/', OrderListView.as_view(), name='order-list'),
    path('api/<str:order_number>/', OrderRetrieveView.as_view(), name='order-detail'),
    path('api/<str:order_number>/items/', OrderItemListView.as_view(), name='order-item-list'),
    
    # ========================================================================
    # API Order Items (Store Owner)
    # ========================================================================
    path('api/store/items/', StoreOrderItemListView.as_view(), name='store-order-item-list'),
    path('api/store/items/<int:pk>/', StoreOrderItemDetailView.as_view(), name='store-order-item-detail'),
    path('api/store/items/<int:pk>/status/', OrderItemStatusUpdateView.as_view(), name='order-item-status-update'),
    path('api/store/items/<int:pk>/mark-shipped/', OrderItemMarkShippedView.as_view(), name='order-item-mark-shipped'),
    path('api/store/items/<int:pk>/mark-delivered/', OrderItemMarkDeliveredView.as_view(), name='order-item-mark-delivered'),
    
    # ========================================================================
    # API Payments
    # ========================================================================
    path('api/payments/', PaymentListView.as_view(), name='payment-list'),
    path('api/payments/<int:pk>/', PaymentRetrieveView.as_view(), name='payment-detail'),
    
    # ========================================================================
    # API Guest Cart (Session-based)
    # ========================================================================
    path('api/guest/cart/', GuestCartView.as_view(), name='guest-cart'),
    path('api/guest/cart/items/<int:pk>/', GuestCartItemView.as_view(), name='guest-cart-item'),
    path('api/guest/checkout/', GuestCheckoutView.as_view(), name='guest-checkout'),
]