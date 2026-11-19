from django.urls import path, include
from rest_framework.urlpatterns import format_suffix_patterns
from rest_framework_simplejwt.views import TokenRefreshView, TokenVerifyView
from .views import (
    CustomRegisterView,
    PhoneLoginView,
    OTPRequestView,
    PhonePasswordResetView,
    CustomLoginView,
    CustomLogoutView,
    PasswordResetRequestView,
    PasswordResetConfirmView,
    CustomPasswordChangeView,
    UserProfileView,
    ReferralInfoView,
    login_view,
    logout_view,
    register_view,
    password_reset_done_view,
    profile_view,
    order_history_view,
    order_detail_view,
    account_settings_view,
    referrals_view,
)

app_name = 'accounts'

urlpatterns = [
    # Template Views
    path('login/', login_view, name='login'),
    path('logout/', logout_view, name='logout'),
    path('register/', register_view, name='register'),
    path('password/reset/', PasswordResetRequestView.as_view(), name='password_reset'),
    path('password/reset/done/', password_reset_done_view, name='password_reset_done'),
    path('password/reset/confirm/<uidb64>/<token>/', PasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('profile/', profile_view, name='profile'),
    path('orders/', order_history_view, name='order_history'),
    path('orders/<str:order_number>/', order_detail_view, name='order_detail'),
    path('settings/', account_settings_view, name='account_settings'),
    path('referrals/', referrals_view, name='referrals'),

    
    # API Views
    path('api/register/', CustomRegisterView.as_view(), name='rest_register'),
    path('api/login/', CustomLoginView.as_view(), name='rest_login'),
    path('api/login/phone/', PhoneLoginView.as_view(), name='phone_login'),
    path('api/otp/request/', OTPRequestView.as_view(), name='otp_request'),
    path('api/password/reset/phone/', PhonePasswordResetView.as_view(), name='phone_password_reset'),
    path('api/logout/', CustomLogoutView.as_view(), name='rest_logout'),
    
    # JWT Token Management
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/token/verify/', TokenVerifyView.as_view(), name='token_verify'),
    
    # Password Management API
    path('api/password/reset/', PasswordResetRequestView.as_view(), name='rest_password_reset'),
    path('api/password/reset/confirm/', PasswordResetConfirmView.as_view(), name='rest_password_reset_confirm'),
    path('api/password/change/', CustomPasswordChangeView.as_view(), name='rest_password_change'),
    
    # User Profile API
    path('api/profile/', UserProfileView.as_view(), name='user_profile_api'),
    
    # Referral API
    path('api/referral/', ReferralInfoView.as_view(), name='referral_info_api'),
]

urlpatterns = format_suffix_patterns(urlpatterns)