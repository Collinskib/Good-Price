"""API endpoints fetched by the frontend, mounted at /api/catalog/."""
from django.urls import path

from .views import ProductCSVBulkImportView


urlpatterns = [
    path('admin/products/bulk-upload/', ProductCSVBulkImportView.as_view(), name='product-bulk-import'),
]
