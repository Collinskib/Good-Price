from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

from .serializers import phone_number_variants


class FlexibleAuthBackend(ModelBackend):
    """
    Authenticate by phone number (primary identifier) or, for staff/admin
    accounts that still use passwords, by email or username.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        User = get_user_model()
        identifier = (
            username
            or kwargs.get(User.USERNAME_FIELD)
            or kwargs.get('email')
            or ''
        ).strip()
        if not identifier or password is None:
            return None

        user = User.objects.filter(
            phone_number__in=phone_number_variants(identifier)
        ).first()
        if not user:
            user = User.objects.filter(email__iexact=identifier).first()
        if not user:
            user = User.objects.filter(username=identifier).first()

        if user and user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
