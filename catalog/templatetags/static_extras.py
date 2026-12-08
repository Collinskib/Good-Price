import hashlib
import os
from functools import lru_cache

from django import template
from django.conf import settings
from django.templatetags.static import static

register = template.Library()


@lru_cache(maxsize=None)
def _file_version(path):
    """Short content hash of a static file, read from whichever copy exists.

    Cached per process — content only changes on deploy, and deploys
    restart the app, so there is no staleness risk in practice.
    """
    candidates = [settings.STATIC_ROOT, os.path.join(settings.BASE_DIR, 'static')]
    for base in candidates:
        if not base:
            continue
        fpath = os.path.join(str(base), path)
        if os.path.exists(fpath):
            with open(fpath, 'rb') as fh:
                return hashlib.md5(fh.read()).hexdigest()[:8]
    return '1'


@register.simple_tag
def vstatic(path):
    """Static URL with a content-hash query param for cache busting.

    Works regardless of whether the manifest/hashed pipeline is healthy:
    every deploy changes the file content, hence the query param, hence
    browsers and CDNs fetch the fresh asset instead of serving a stale
    cached copy.
    """
    return static(path) + '?v=' + _file_version(path)
