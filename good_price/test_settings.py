from .settings import *

# Override database for testing
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

# Disable email during testing
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'

# Faster password hashing for tests
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.MD5PasswordHasher',
]

# Disable Celery for testing
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Use the mock SMS backend in tests
SMS_BACKEND = 'mock'

# Disable rate-limit/cache state in tests
CACHES = {'default': {'BACKEND': 'django.core.cache.backends.dummy.DummyCache'}}

# Use plain static storage in tests (no need for hashed/collectstatic).
STATICFILES_STORAGE = 'django.contrib.staticfiles.storage.StaticFilesStorage'

# Disable the production per-line quantity floor so low-quantity cart
# fixtures continue to work.
MINIMUM_ORDER_QUANTITY = 1

# Settings-based Google social app so tests exercising the social-login
# pipeline don't need SocialApp DB rows.
SOCIALACCOUNT_PROVIDERS = {
    'google': {
        'APP': {
            'client_id': 'test-google-client-id',
            'secret': 'test-google-secret',
            'key': '',
        }
    }
}

# Register the Google provider so simulated social logins resolve it.
INSTALLED_APPS = INSTALLED_APPS + ['allauth.socialaccount.providers.google']

# Let WhiteNoise resolve files straight from static/ in tests so no
# collectstatic step is needed (CI has none).
WHITENOISE_USE_FINDERS = True

# Tests use the lightweight background-removal model.
BG_REMOVAL_MODEL = 'u2netp'
