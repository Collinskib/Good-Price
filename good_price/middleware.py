from django.conf import settings
from django.utils.cache import patch_cache_control


class CacheControlMiddleware:
    """
    Set browser Cache-Control headers for dynamic pages, media files and the
    service worker. Static files are mainly handled by WhiteNoise via
    WHITENOISE_MAX_AGE; this middleware only overrides the service worker
    script so PWA updates are picked up immediately.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.private_prefixes = list(
            getattr(settings, "CACHE_CONTROL_PRIVATE_PREFIXES", [])
        )
        self.public_max_age = int(
            getattr(settings, "CACHE_CONTROL_PUBLIC_MAX_AGE", 300)
        )
        self.media_max_age = int(
            getattr(settings, "CACHE_CONTROL_MEDIA_MAX_AGE", 604800)
        )
        self.static_url = getattr(settings, "STATIC_URL", "/static/")
        self.media_url = getattr(settings, "MEDIA_URL", "/media/")
        self.service_worker_path = (
            self.static_url.rstrip("/") + "/js/service-worker.js"
        )

    def _vary_on_cookie(self, response):
        vary = response.get("Vary")
        if not vary:
            response["Vary"] = "Cookie"
        elif "Cookie" not in vary:
            response["Vary"] = f"{vary}, Cookie"

    def __call__(self, request):
        response = self.get_response(request)

        if request.method not in ("GET", "HEAD"):
            return response

        path = request.path

        # Service workers must be revalidated every time so updates deploy fast.
        if path == self.service_worker_path:
            response["Cache-Control"] = "no-cache, no-store, must-revalidate"
            return response

        # Leave WhiteNoise cache headers for all other static files.
        if path.startswith(self.static_url):
            return response

        # Media files: allow private browser caching.
        if path.startswith(self.media_url):
            if 200 <= response.status_code < 300:
                patch_cache_control(
                    response, private=True, max_age=self.media_max_age
                )
            return response

        # Error responses should not be cached.
        if response.status_code >= 400:
            patch_cache_control(
                response, no_cache=True, no_store=True, must_revalidate=True
            )
            return response

        # Private/sensitive paths (admin, auth, orders, payments, dashboards).
        if any(path.startswith(prefix) for prefix in self.private_prefixes):
            patch_cache_control(
                response,
                no_cache=True,
                no_store=True,
                must_revalidate=True,
                private=True,
            )
            return response

        # Authenticated users: never cache in the browser.
        # request.user is set by AuthenticationMiddleware before the view returns.
        if request.user.is_authenticated:
            patch_cache_control(response, no_cache=True, private=True)
            return response

        # Public pages: private browser cache so CSRF/session content stays safe.
        patch_cache_control(response, private=True, max_age=self.public_max_age)
        self._vary_on_cookie(response)
        return response
