from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse


class CustomerTypeMiddleware:
    """
    Force authenticated buyer users to pick a customer type (retail/wholesale)
    before they can use the rest of the site.
    """

    EXEMPT_PATH_PREFIXES = (
        '/admin/',
        '/static/',
        '/media/',
        '/accounts/',  # allauth URLs (login/callback/logout)
        '/auth/login/',
        '/auth/register/',
        '/auth/password/',
        '/auth/api/',
        '/auth/dj-rest-auth/',
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not getattr(settings, 'CUSTOMER_TYPE_REQUIRED', True):
            return self.get_response(request)

        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated:
            return self.get_response(request)

        # Only buyers need to choose a customer type.
        if not user.is_buyer():
            return self.get_response(request)

        if user.customer_type:
            return self.get_response(request)

        choose_path = reverse('accounts:choose_customer_type')
        if request.path == choose_path:
            return self.get_response(request)

        if any(request.path.startswith(prefix) for prefix in self.EXEMPT_PATH_PREFIXES):
            return self.get_response(request)

        return redirect(choose_path)
