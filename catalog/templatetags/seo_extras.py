import json as _json

from django import template
from django.utils.html import _json_script_escapes, mark_safe


register = template.Library()


@register.filter(name='json')
def json_encode(value):
    """
    Return a value as a JSON-safe string (suitable for inserting in JS/JSON-LD).
    The output is marked safe and HTML-escaped to prevent </script> injection.
    """
    return mark_safe(_json.dumps(value, ensure_ascii=False, default=str).translate(_json_script_escapes))


@register.filter
def absolute_uri(value, request):
    """Convert a relative URL into an absolute URL using the current request."""
    if not value:
        return ''
    if value.startswith(('http://', 'https://')):
        return value
    return request.build_absolute_uri(value)
