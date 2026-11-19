"""API endpoints fetched by the frontend, mounted at /api/auth/."""
from django.urls import path

from .views import CustomPasswordChangeView, UserProfileView


urlpatterns = [
    path('profile/', UserProfileView.as_view(), name='user_profile_api'),
    path('password/change/', CustomPasswordChangeView.as_view(), name='rest_password_change'),
]
