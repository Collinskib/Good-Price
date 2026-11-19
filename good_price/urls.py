"""
URL configuration for good_price project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from catalog.views import home
from good_price.views import (
    about,
    privacy_policy,
    terms_and_conditions,
    robots_txt,
    google_search_console_verification,
)
from accounts.views import DjRestAuthLoginView
from catalog.sitemaps import (
    ProductSitemap,
    CategorySitemap,
    StoreSitemap,
    StaticViewSitemap,
)


sitemaps = {
    'static': StaticViewSitemap,
    'products': ProductSitemap,
    'categories': CategorySitemap,
    'stores': StoreSitemap,
}

urlpatterns = [
    path('', home, name='home'),
    path('about/', about, name='about'),
    path('admin/', admin.site.urls),
    path('auth/', include('accounts.urls')),
    path('auth/dj-rest-auth/login/', DjRestAuthLoginView.as_view(), name='dj_rest_login'),
    path('auth/dj-rest-auth/', include('dj_rest_auth.urls')),
    path('auth/dj-rest-auth/registration/', include('dj_rest_auth.registration.urls')),
    path('stores/', include('stores.urls')),
    path('catalog/', include('catalog.urls')),
    path('orders/', include('orders.urls')),
    path('payments/', include('payments.urls')),
    # API endpoints fetched by the frontend under /api/<app>/
    path('api/auth/', include('accounts.api_urls')),
    path('api/orders/', include('orders.api_urls')),
    path('api/stores/', include('stores.api_urls')),
    path('api/catalog/', include('catalog.api_urls')),
    path('sitemap.xml', sitemap, {'sitemaps': sitemaps}, name='sitemap'),
    path('robots.txt', robots_txt, name='robots_txt'),
    path('google9b00928d4752cd62.html', google_search_console_verification, name='google_search_console_verification'),
    path('privacy-policy/', privacy_policy, name='privacy_policy'),
    path('terms-and-conditions/', terms_and_conditions, name='terms_and_conditions'),
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler403 = 'good_price.views.custom_403'
handler404 = 'good_price.views.custom_404'
handler500 = 'good_price.views.custom_500'
