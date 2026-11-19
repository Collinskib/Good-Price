"""Cloudflare Turnstile verification for human checks on public forms.

When TURNSTILE_SECRET_KEY is configured, submitted tokens are verified
against Cloudflare's siteverify endpoint. When it is not configured
(local development), verification is skipped and callers should fall
back to a simpler check such as a required checkbox.
"""
import json
import urllib.parse
import urllib.request

from django.conf import settings

VERIFY_URL = 'https://challenges.cloudflare.com/turnstile/v0/siteverify'


def turnstile_enabled():
    return bool(getattr(settings, 'TURNSTILE_SECRET_KEY', ''))


def verify_turnstile(token, remoteip=None):
    """Return True when the token passes Cloudflare's siteverify check."""
    secret = getattr(settings, 'TURNSTILE_SECRET_KEY', '')
    if not secret:
        return True
    if not token:
        return False
    payload = {'secret': secret, 'response': token}
    if remoteip:
        payload['remoteip'] = remoteip
    try:
        req = urllib.request.Request(
            VERIFY_URL,
            data=urllib.parse.urlencode(payload).encode(),
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return bool(json.loads(resp.read()).get('success'))
    except Exception:
        return False
