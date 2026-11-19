import pytest
from allauth.account.models import EmailAddress
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.helpers import complete_social_login
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.contrib.auth import get_user_model
from django.contrib.messages.middleware import MessageMiddleware
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory
from django.urls import reverse

User = get_user_model()

pytestmark = pytest.mark.urls('tests.test_urls')


def _make_request(user=None):
    request = RequestFactory().get(reverse('socialaccount_signup'))
    SessionMiddleware(lambda r: r).process_request(request)
    MessageMiddleware(lambda r: r).process_request(request)
    request.user = user or User()
    return request


@pytest.mark.django_db
def test_simulate_google_login_existing_user_auto_connects():
    """Simulate a Google login for an e-mail that already has a local account."""
    existing = User.objects.create_user(
        email='simexisting@example.com',
        username='simexisting',
        password='testpass123',
        first_name='Sim',
    )

    # Build the social login payload as if it came from Google.
    new_user = User(email='simexisting@example.com', username='simnew', first_name='Sim')
    account = SocialAccount(
        provider='google',
        uid='google_sim_123',
        extra_data={'email': 'simexisting@example.com'},
    )
    account.user = new_user
    sociallogin = SocialLogin(
        user=new_user,
        account=account,
        email_addresses=[
            EmailAddress(email='simexisting@example.com', verified=True, primary=True)
        ],
    )

    request = _make_request(user=new_user)
    try:
        resp = complete_social_login(request, sociallogin)
    except ImmediateHttpResponse as e:
        resp = e.response

    # The adapter should auto-connect and log in the existing user.
    assert resp.status_code in (302, 301)
    assert SocialAccount.objects.filter(
        provider='google', uid='google_sim_123', user=existing
    ).exists()


@pytest.mark.django_db
def test_simulate_google_login_new_user_goes_to_signup():
    """Simulate a Google login for an e-mail that has no local account."""
    new_user = User(email='simnew@example.com', username='simnew', first_name='Sim')
    account = SocialAccount(
        provider='google',
        uid='google_sim_456',
        extra_data={'email': 'simnew@example.com'},
    )
    account.user = new_user
    sociallogin = SocialLogin(
        user=new_user,
        account=account,
        email_addresses=[
            EmailAddress(email='simnew@example.com', verified=True, primary=True)
        ],
    )

    request = _make_request(user=new_user)
    resp = complete_social_login(request, sociallogin)

    # No existing account; allauth should redirect to the social sign-up form.
    assert resp.status_code in (302, 301)
    assert '/accounts/3rdparty/signup/' in resp.url
