from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.account.utils import user_email, user_field, perform_login
from django.contrib.auth import get_user_model
from django.db import models, transaction

User = get_user_model()


class CustomSocialAccountAdapter(DefaultSocialAccountAdapter):
    """
    Custom social account adapter to handle custom User model fields and
    de-duplicate social apps configured both in the database and in settings.
    """

    def list_apps(self, request, provider=None, client_id=None):
        """
        Prefer database-backed SocialApps over apps defined in
        SOCIALACCOUNT_PROVIDERS. This prevents MultipleObjectsReturned when
        the same provider is configured in both places (e.g. local dev DB
        vs. production environment variables).
        """
        apps = super().list_apps(request, provider=provider, client_id=client_id)
        db_apps = [app for app in apps if app.pk is not None]
        settings_apps = [app for app in apps if app.pk is None]
        if db_apps:
            return db_apps
        return settings_apps

    def pre_social_login(self, request, sociallogin):
        """
        Called after social login is validated but before the user is logged in.
        This allows us to customize the user before the login is finalized.
        """
        if not sociallogin.is_existing:
            user = sociallogin.user
            email = user_email(user) or user_field(user, 'email')

            # If a local account already exists with this email, connect the
            # social account to it instead of forcing the user through the
            # "sign in first" loop.
            if email:
                try:
                    existing = User.objects.get(email__iexact=email)
                except User.DoesNotExist:
                    existing = None

                if existing:
                    # The email already belongs to a local account. Switch the
                    # social login to that existing user so the signup form acts
                    # as an "edit details" flow rather than trying to insert a
                    # new user with a duplicate primary key.
                    sociallogin.user = existing
                    return

            # Set default role for new users signing up via social accounts
            if not user.roles:
                user.roles = ['buyer']

            # Ensure username is set (required field)
            if not user.username:
                if email:
                    user.username = email.split('@')[0]
                else:
                    user.username = user.get_full_name() or f"user_{user.id}"

    def save_user(self, request, sociallogin, form=None):
        """
        Override save_user to ensure custom fields are saved properly.
        For existing users (e.g., email already in DB) this updates them
        instead of attempting an INSERT with a stale/deserialized pk.
        """
        user = sociallogin.user
        if user.pk is not None and User.objects.filter(pk=user.pk).exists():
            # Editing an existing local account (e.g., connecting a social login).
            # Reload the real DB instance so Django treats save() as an UPDATE.
            user = User.objects.get(pk=user.pk)
            sociallogin.user = user
            if form:
                from allauth.account.utils import user_email, user_field, user_username
                data = form.cleaned_data
                user_email(user, data.get("email"))
                user_username(user, data.get("username"))
                for fname in ("first_name", "last_name"):
                    val = data.get(fname)
                    if val:
                        user_field(user, fname, val)
                if "phone_number" in data:
                    user.phone_number = data["phone_number"]
                if "terms_accepted" in data:
                    user.terms_accepted = data["terms_accepted"]
                    user.terms_accepted_at = timezone.now()
                if not user.roles:
                    user.roles = ["buyer"]
            sociallogin.save(request)
            return user

        # Ensure default role is set before saving for new users
        if not user.roles:
            user.roles = ["buyer"]

        user = super().save_user(request, sociallogin, form)
        return user
