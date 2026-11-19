"""
Test-only URLconf: mounts allauth's account/socialaccount routes (not wired in
production urls.py) so tests exercising the social-login pipeline can resolve
'socialaccount_signup' and the '/accounts/3rdparty/...' endpoints.
"""
from django.urls import include, path

from good_price.urls import urlpatterns as base_urlpatterns

urlpatterns = [
    path('accounts/', include('allauth.urls')),
    *base_urlpatterns,
]
