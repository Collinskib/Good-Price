import json
from django import template
from django.urls import reverse
from django.utils.safestring import mark_safe
from catalog.models import Category

register = template.Library()


@register.simple_tag
def nav_categories():
    """Return active top-level categories as a JSON string for the navigation bar."""
    cats = Category.objects.filter(is_active=True, parent__isnull=True)
    data = [
        {
            'name': cat.name,
            'slug': cat.slug,
            'url': reverse('catalog:category', args=[cat.slug]),
        }
        for cat in cats
    ]
    return mark_safe(json.dumps(data))
