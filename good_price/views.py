from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import get_resolver, reverse


def about(request):
    """Render the About page with marketplace stats."""
    from catalog.models import Product
    from stores.models import Store

    total_products = Product.objects.filter(is_active=True).count()
    total_stores = Store.objects.filter(status=Store.Status.APPROVED).count()

    return render(request, 'about.html', {
        'total_products': total_products,
        'total_stores': total_stores,
    })


def privacy_policy(request):
    """Render the accessible privacy policy page."""
    return render(request, 'privacy_policy.html')


def terms_and_conditions(request):
    """Render the accessible terms and conditions page."""
    return render(request, 'terms_and_conditions.html')


def _discover_disallowed_prefixes():
    """Walk the root URL resolver and collect prefixes that should be disallowed.

    Includes explicitly configured prefixes in ROBOTS_DISALLOWED_PATHS and
    any included URLconf whose route prefix matches one of those configured
    prefixes, so robots.txt stays in sync as new private routes are added.
    """
    configured = set(
        getattr(settings, 'ROBOTS_DISALLOWED_PATHS', [])
    )
    discovered = set()

    try:
        resolver = get_resolver()
    except Exception:
        return configured

    for pattern in getattr(resolver, 'url_patterns', []):
        # URLResolvers (created by include()) have a pattern describing their prefix.
        if hasattr(pattern, 'url_patterns'):
            route = ''
            if hasattr(pattern, 'pattern') and hasattr(pattern.pattern, '_route'):
                route = pattern.pattern._route
            elif hasattr(pattern, 'pattern') and hasattr(pattern.pattern, 'pattern'):
                route = str(pattern.pattern.pattern)

            if not route:
                continue

            normalized = route.lstrip('/')
            # If the route itself starts with any configured prefix, disallow it.
            for prefix in configured:
                if normalized.startswith(prefix) or normalized == prefix.rstrip('/'):
                    discovered.add(normalized if normalized.endswith('/') else normalized + '/')
                    break

    return configured | discovered


def robots_txt(request):
    """Return a dynamically generated robots.txt.

    The sitemap URL and disallowed paths are resolved at request time so the
    file auto-updates when URLs or settings change.
    """
    lines = ['User-agent: *']

    disallowed = sorted(_discover_disallowed_prefixes())
    for prefix in disallowed:
        lines.append(f'Disallow: /{prefix.lstrip("/")}')

    # Allow the root and public pages explicitly (crawlers default to allow,
    # but this makes the policy clearer next to the Disallow rules).
    if disallowed:
        lines.append('Allow: /')

    lines.append('')

    # Build the sitemap URL using the canonical public domain so robots.txt
    # always advertises the correct site, regardless of which host accessed it.
    site_domain = getattr(settings, 'SITE_DOMAIN', request.get_host())
    sitemap_path = reverse('sitemap')
    sitemap_url = f'https://{site_domain}{sitemap_path}'
    lines.append(f'Sitemap: {sitemap_url}')

    return HttpResponse('\n'.join(lines), content_type='text/plain')


def google_search_console_verification(request):
    """Serve the Google Search Console HTML verification file."""
    token = 'google9b00928d4752cd62'
    html = (
        '<!DOCTYPE html>'
        '<html>'
        '<head>'
        f'<meta name="google-site-verification" content="{token}" />'
        '<title>Google Search Console Verification</title>'
        '</head>'
        '<body>'
        f'google-site-verification: {token}'
        '</body>'
        '</html>'
    )
    return HttpResponse(html, content_type='text/html')


def custom_403(request, reason=""):
    """Custom 403 / CSRF-failure error handler."""
    return render(request, 'errors/403.html', status=403)


def custom_404(request, exception):
    """Custom 404 error handler."""
    return render(request, 'errors/404.html', status=404)


def custom_500(request):
    """Custom 500 error handler."""
    return render(request, 'errors/500.html', status=500)
