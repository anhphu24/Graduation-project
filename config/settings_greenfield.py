"""Food Rescue isolated local PostgreSQL development settings."""
from copy import deepcopy

from django.core.exceptions import ImproperlyConfigured
import os
from pathlib import Path

from django.utils.log import DEFAULT_LOGGING


def env_bool(name, default=False):
    """Read a boolean environment variable using explicit truthy values."""
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {'1', 'true', 'yes', 'on'}


def env_list(name, default=''):
    """Read a comma-separated environment variable and discard empty items."""
    return [item.strip() for item in os.environ.get(name, default).split(',') if item.strip()]


BASE_DIR = Path(__file__).resolve().parent.parent


def load_local_env(path):
    """Load simple KEY=VALUE entries without overriding process environment."""
    if not path.is_file():
        return
    for line_number, raw_line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue
        key, separator, value = line.partition('=')
        key = key.strip()
        if not separator or not key.isascii() or not key.isidentifier():
            raise ImproperlyConfigured(f'Invalid .env entry on line {line_number}.')
        os.environ.setdefault(key, value.strip())


load_local_env(BASE_DIR / '.env')

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'dev-only-change-me-before-production')
DEBUG = env_bool('DJANGO_DEBUG', True)
ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', '127.0.0.1,localhost')

LOGGING = deepcopy(DEFAULT_LOGGING)
LOGGING['filters']['password_reset_redaction'] = {
    '()': 'accounts.logging.PasswordResetLogFilter',
}
for handler in LOGGING['handlers'].values():
    handler.setdefault('filters', []).append('password_reset_redaction')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'accounts',
    'stores',
    'catalog',
    'recipes',
    'coupons',
    'rest_framework',
    'drf_spectacular',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls_greenfield'
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]
WSGI_APPLICATION = 'config.wsgi.application'

# Only these named local PostgreSQL databases are valid. The integration target
# is separate from the existing Phase 2 application database.
target = os.environ.get('FOOD_RESCUE_DB_TARGET')
name = os.environ.get('FOOD_RESCUE_PG_NAME')
host = os.environ.get('FOOD_RESCUE_PG_HOST', 'localhost')
port = os.environ.get('FOOD_RESCUE_PG_PORT', '5432')
local_targets = {
    'phase2_dev': ('food_rescue_phase2_dev', 'test_food_rescue_phase2_dev'),
    'integration_dev': ('food_rescue_integration_dev', 'test_food_rescue_integration_dev'),
}
if (target not in local_targets or name != local_targets[target][0]
        or host not in {'127.0.0.1', 'localhost'} or port != '5432'):
    raise ImproperlyConfigured(
        'Use an exact named local PostgreSQL target: phase2_dev / '
        'food_rescue_phase2_dev or integration_dev / food_rescue_integration_dev.'
    )
DATABASES = {'default': {
    'ENGINE': 'django.db.backends.postgresql',
    'NAME': name,
    'USER': os.environ.get('FOOD_RESCUE_PG_USER', 'food_rescue_dev'),
    'PASSWORD': os.environ.get('FOOD_RESCUE_PG_PASSWORD', ''),
    'HOST': host,
    'PORT': port,
    'CONN_MAX_AGE': 0,
    'TEST': {'NAME': local_targets[target][1]},
}}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'ja'
TIME_ZONE = 'Asia/Tokyo'
CURRENCY = os.environ.get('CURRENCY', 'JPY')
USE_I18N = True
USE_TZ = True
STATIC_URL = '/static/'
STATICFILES_DIRS = []
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.ManifestStaticFilesStorage',
    },
}
MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Password reset email defaults to the console in local debug mode. The
# non-debug Resend backend is retained for a separately reviewed deployment.
EMAIL_BACKEND = os.environ.get(
    'DJANGO_EMAIL_BACKEND',
    (
        'django.core.mail.backends.console.EmailBackend'
        if DEBUG
        else 'anymail.backends.resend.EmailBackend'
    ),
)
ANYMAIL = {
    'RESEND_API_KEY': os.environ.get('RESEND_API_KEY', ''),
    'REQUESTS_TIMEOUT': (5, 15),
}
DEFAULT_FROM_EMAIL = os.environ.get(
    'DEFAULT_FROM_EMAIL',
    'Food Rescue <noreply@notify.phule.dev>',
)
PASSWORD_RESET_TIMEOUT = 1800
PASSWORD_RESET_DOMAIN = os.environ.get(
    'PASSWORD_RESET_DOMAIN',
    'localhost:8000' if DEBUG else 'foodrescue.duckdns.org',
)
PASSWORD_RESET_USE_HTTPS = env_bool('PASSWORD_RESET_USE_HTTPS', not DEBUG)
PASSWORD_RESET_RATE_LIMIT_WINDOW = int(
    os.environ.get('PASSWORD_RESET_RATE_LIMIT_WINDOW', '900')
)
PASSWORD_RESET_IP_LIMIT = int(os.environ.get('PASSWORD_RESET_IP_LIMIT', '10'))
PASSWORD_RESET_EMAIL_LIMIT = int(os.environ.get('PASSWORD_RESET_EMAIL_LIMIT', '3'))
PASSWORD_RESET_TRUSTED_PROXY_IPS = env_list(
    'PASSWORD_RESET_TRUSTED_PROXY_IPS',
    '127.0.0.1,::1',
)
LOGIN_RATE_LIMIT_WINDOW = int(os.environ.get('LOGIN_RATE_LIMIT_WINDOW', '900'))
LOGIN_IP_LIMIT = int(os.environ.get('LOGIN_IP_LIMIT', '20'))
LOGIN_ACCOUNT_LIMIT = int(os.environ.get('LOGIN_ACCOUNT_LIMIT', '5'))

# Security settings remain opt-in for local development. A future production
# deployment must validate them separately before use.
CSRF_TRUSTED_ORIGINS = env_list('DJANGO_CSRF_TRUSTED_ORIGINS')
SECURE_SSL_REDIRECT = env_bool('DJANGO_SECURE_SSL_REDIRECT', False)
SESSION_COOKIE_SECURE = env_bool('DJANGO_SESSION_COOKIE_SECURE', False)
CSRF_COOKIE_SECURE = env_bool('DJANGO_CSRF_COOKIE_SECURE', False)
SECURE_HSTS_SECONDS = int(os.environ.get('DJANGO_SECURE_HSTS_SECONDS', '0'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool('DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS', False)
SECURE_HSTS_PRELOAD = env_bool('DJANGO_SECURE_HSTS_PRELOAD', False)

if env_bool('DJANGO_SECURE_PROXY_SSL_HEADER', False):
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# API defaults apply only to /api/v1/ views; existing Admin behavior is unchanged.
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': ['rest_framework.authentication.SessionAuthentication'],
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'],
    'DEFAULT_PAGINATION_CLASS': 'api.pagination.SafePageNumberPagination',
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'EXCEPTION_HANDLER': 'api.errors.api_exception_handler',
}
SPECTACULAR_SETTINGS = {
    'TITLE': 'Food Rescue API',
    'DESCRIPTION': 'Session authentication, recipe sets, coupon issuance and manual cashier verification.',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'SERVE_PERMISSIONS': ['rest_framework.permissions.AllowAny'],
    'ENUM_NAME_OVERRIDES': {
        'CouponDiscountKindEnum': [('yen', 'Yen'), ('percent', 'Percent')],
        'TimeSaleDiscountKindEnum': [('fixed', 'Fixed yen'), ('percent', 'Percent')],
    },
}

CSRF_FAILURE_VIEW = 'api.errors.csrf_failure'

# Optional server-side AI. Empty provider disables external requests.
FOOD_RESCUE_AI_PROVIDER = os.environ.get('FOOD_RESCUE_AI_PROVIDER', '').strip()
FOOD_RESCUE_AI_MODEL = os.environ.get('FOOD_RESCUE_AI_MODEL', 'gemini-3.5-flash-lite').strip()
FOOD_RESCUE_AI_API_KEY = os.environ.get('GEMINI_API_KEY', '').strip()
FOOD_RESCUE_AI_TIMEOUT_SECONDS = min(max(int(os.environ.get('FOOD_RESCUE_AI_TIMEOUT_SECONDS', '12')), 1), 30)

# Optional source search. A key alone never enables outbound requests.
FOOD_RESCUE_SEARCH_PROVIDER = os.environ.get('FOOD_RESCUE_SEARCH_PROVIDER', '').strip()
FOOD_RESCUE_SEARCH_API_KEY = os.environ.get('TAVILY_API_KEY', '').strip()
FOOD_RESCUE_SEARCH_TIMEOUT_SECONDS = min(max(int(os.environ.get('FOOD_RESCUE_SEARCH_TIMEOUT_SECONDS', '8')), 1), 15)
