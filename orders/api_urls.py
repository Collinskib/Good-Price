"""API endpoints fetched by the frontend, mounted at /api/orders/."""
from django.urls import path

from .views import (
    AddressListCreateView,
    AddressRetrieveUpdateDestroyView,
    SetDefaultAddressView,
)


urlpatterns = [
    path('addresses/', AddressListCreateView.as_view(), name='address-list-create'),
    path('addresses/<int:pk>/', AddressRetrieveUpdateDestroyView.as_view(), name='address-detail'),
    path('addresses/<int:pk>/set-default/', SetDefaultAddressView.as_view(), name='address-set-default'),
]
