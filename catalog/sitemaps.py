from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from catalog.models import Product, Category
from stores.models import Store


class BaseGeoPASitemap(Sitemap):
    """Base sitemap that pins URLs to the production domain."""
    protocol = 'https'

    def get_domain(self, site=None):
        return getattr(settings, 'SITE_DOMAIN', 'geopa.co.ke')


class ProductSitemap(BaseGeoPASitemap):
    """Sitemap for active product detail pages."""
    changefreq = 'weekly'
    priority = 0.9

    def items(self):
        return Product.objects.filter(is_active=True).select_related('store', 'category')

    def lastmod(self, obj):
        return obj.updated_at

    def location(self, obj):
        return reverse(
            'catalog:product_detail',
            kwargs={'store_slug': obj.store.slug, 'product_slug': obj.slug}
        )


class CategorySitemap(BaseGeoPASitemap):
    """Sitemap for active category browse pages."""
    changefreq = 'weekly'
    priority = 0.8

    def items(self):
        return Category.objects.filter(is_active=True)

    def lastmod(self, obj):
        return obj.updated_at

    def location(self, obj):
        return reverse('catalog:category', kwargs={'category_slug': obj.slug})


class StoreSitemap(BaseGeoPASitemap):
    """Sitemap for approved store profile pages."""
    changefreq = 'monthly'
    priority = 0.7

    def items(self):
        return Store.objects.filter(status=Store.Status.APPROVED)

    def lastmod(self, obj):
        return obj.updated_at

    def location(self, obj):
        return reverse('catalog:store_profile', kwargs={'store_slug': obj.slug})


class StaticViewSitemap(BaseGeoPASitemap):
    """Sitemap for static/public listing pages."""
    changefreq = 'daily'
    priority = 1.0

    def items(self):
        return [
            'home',
            'about',
            'catalog:browse',
            'privacy_policy',
            'terms_and_conditions',
        ]

    def location(self, item):
        return reverse(item)
