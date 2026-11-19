import json
from decimal import Decimal, InvalidOperation
from django import template
from django.core.cache import cache
from django.urls import reverse
from django.utils.safestring import mark_safe
from catalog.models import Category

register = template.Library()

NAV_CATEGORIES_CACHE_KEY = 'nav_categories'
NAV_CATEGORIES_TTL = 600  # categories change rarely; stale for at most 10 min


def _nav_categories():
    cats = Category.objects.filter(is_active=True, parent__isnull=True)
    return [
        {
            'name': cat.name,
            'slug': cat.slug,
            'url': reverse('catalog:category', args=[cat.slug]),
        }
        for cat in cats
    ]


@register.simple_tag
def nav_categories():
    """Return active top-level categories for the navigation bar (cached)."""
    return cache.get_or_set(NAV_CATEGORIES_CACHE_KEY, _nav_categories, NAV_CATEGORIES_TTL)


@register.filter
def kes(value):
    """Format a price as KES with comma separators and no trailing zeros."""
    try:
        value = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return value

    if value == value.to_integral_value():
        return f"KES {value:,.0f}"

    formatted = f"KES {value:,.2f}"
    return formatted.rstrip("0").rstrip(".")
