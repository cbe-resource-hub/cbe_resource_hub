"""
base.py — shared settings loaded by every environment.
"""

import ast
import os
import ssl
from pathlib import Path

from django import VERSION as DJANGO_VERSION
from dotenv import load_dotenv

from .functions import require_env

load_dotenv()

# ── Resolve environment ────────────────────────────────────────────────────────
environment: str = require_env("ENVIRONMENT")
_prod: bool = environment == "production"
_testing: bool = environment == "testing"

# ──────────────────────────────────────────────────────────────────────────────
# CORE & SECURITY SETTINGS
# ──────────────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY: str = require_env("SECRET_KEY")

debug_env = os.getenv("DEBUG", "False")
DEBUG: bool = ast.literal_eval(debug_env) if debug_env else False
if (_prod or _testing) and DEBUG:
    raise RuntimeError("DEBUG must be False in production and testing environments")

allowed_hosts = require_env("ALLOWED_HOSTS")
ALLOWED_HOSTS: list[str] = [h.strip() for h in allowed_hosts.split(",") if h.strip()]

csrf_origins = os.getenv("CSRF_ORIGINS", "")
CSRF_TRUSTED_ORIGINS: list[str] = (
    [h.strip() for h in csrf_origins.split(",") if h.strip()] if csrf_origins else []
)

INTERNAL_IPS: list[str] = ["127.0.0.1"]

# ──────────────────────────────────────────────────────────────────────────────
# APPLICATIONS
# ──────────────────────────────────────────────────────────────────────────────
DEFAULT_APPS: list[str] = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "django.contrib.sitemaps",
    "django.contrib.redirects",
    "django.contrib.postgres",
]

THIRD_PARTY_APPS: list[str] = [
    "allauth_ui",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "slippers",
    "tinymce",
    "taggit",
    "widget_tweaks",
    "django_celery_results",
    "django_celery_beat",
    "storages",
    "axes",
    "django_smart_ratelimit",
    "dbbackup",
    "django_nh3",
]

MY_APPS: list[str] = [
    "accounts.apps.AccountsConfig",
    "cms.apps.CmsConfig",
    "resources.apps.ResourcesConfig",
    "website.apps.WebsiteConfig",
    "files.apps.FilesConfig",
    "seo.apps.SeoConfig",
    "notifications.apps.NotificationsConfig",
    "core.apps.CoreConfig",
]

WAGTAIL_APPS: list[str] = [
    "wagtail.contrib.forms",
    "wagtail.contrib.redirects",
    "wagtail.contrib.table_block",
    "wagtail.embeds",
    "wagtail.sites",
    "wagtail.users",
    "wagtail.snippets",
    "wagtail.documents",
    "wagtail.images",
    "wagtail.search",
    "wagtail.admin",
    "wagtail",
    "modelcluster",
    "wagtail.locales",
]

INSTALLED_APPS: list[str] = DEFAULT_APPS + THIRD_PARTY_APPS + WAGTAIL_APPS + MY_APPS

# ──────────────────────────────────────────────────────────────────────────────
# MIDDLEWARES
# ──────────────────────────────────────────────────────────────────────────────
MAIN_MIDDLEWARE: list[str] = [
    "django_smart_ratelimit.middleware.RateLimitMiddleware",
    "utils.logging.SecurityLoggingMiddleware",
    "utils.logging.PerformanceMiddleware",
    "notifications.middleware.RequestMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.contrib.redirects.middleware.RedirectFallbackMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "axes.middleware.AxesMiddleware",
    "cbe_res_hub.middleware.ForcePasswordChangeMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "seo.middleware.SlugRedirectMiddleware",
    "wagtail.contrib.redirects.middleware.RedirectMiddleware",
]

# MIDDLEWARE is overridden in each environment module.
MIDDLEWARE: list[str] = MAIN_MIDDLEWARE

ROOT_URLCONF = "cbe_res_hub.urls"
WSGI_APPLICATION = "cbe_res_hub.wsgi.application"

# ──────────────────────────────────────────────────────────────────────────────
# TEMPLATES
# ──────────────────────────────────────────────────────────────────────────────
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            BASE_DIR / "website/templates",
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "cms.context_processors.global_settings",
            ],
        },
    },
]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ──────────────────────────────────────────────────────────────────────────────
# CACHE  (Redis)
# ──────────────────────────────────────────────────────────────────────────────
_redis_url: str = require_env("REDIS_URL")
_redis_password: str = os.getenv("REDIS_PASSWORD", "")
_redis_port_raw = os.getenv("REDIS_PORT")
_redis_port: int | None = int(_redis_port_raw) if _redis_port_raw else None
_redis_host: str = require_env("REDIS_HOST")
CACHE_VERSION = DJANGO_VERSION[0] * 10000 + DJANGO_VERSION[1] * 100 + DJANGO_VERSION[2]

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": f"{_redis_url}/0",
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "PASSWORD": _redis_password or None,
            "IGNORE_EXCEPTIONS": True,
            "CONNECTION_POOL_KWARGS": {
                "retry_on_timeout": True,
                "socket_connect_timeout": 30,
                "socket_timeout": 300,
                "max_connections": 100,
            },
        },
        "KEY_PREFIX": "cbe",
        "KEY_FUNCTION": "core.cache.safe_cache_key",
        "VERSION": CACHE_VERSION,
        "TIMEOUT": 60 * 60,  # 1 hour
    }
}

SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"
SESSION_CACHE_ALIAS = "default"


# ──────────────────────────────────────────────────────────────────────────────
# STATIC & MEDIA ASSETS CONFIGURATIONS
# ──────────────────────────────────────────────────────────────────────────────
STATIC_ROOT = BASE_DIR / "static"
STATICFILES_DIRS = [
    BASE_DIR / "website/static",
    "seo/static",
]
STATICFILES_FINDERS = (
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
)
STATIC_URL = "static/"
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"


SITE_ID: int = int(os.getenv("SITE_ID", "1"))

# ──────────────────────────────────────────────────────────────────────────────
# INTERNATIONALISATION
# ──────────────────────────────────────────────────────────────────────────────
LANGUAGE_CODE = "en-us"
LANGUAGES = [
    ("en", "English"),
    ("sw", "Swahili"),
]
LANGUAGES_BIDI: list = []
TIME_ZONE = "Africa/Nairobi"
USE_I18N = True
USE_TZ = True

# ──────────────────────────────────────────────────────────────────────────────
# EMAIL
# ──────────────────────────────────────────────────────────────────────────────
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST: str = require_env("EMAIL_HOST")
EMAIL_PORT: int = int(require_env("EMAIL_PORT"))
_email_tls = require_env("EMAIL_USE_TLS")
EMAIL_USE_TLS: bool = ast.literal_eval(_email_tls) if _email_tls else True
EMAIL_HOST_USER: str = require_env("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD: str = require_env("EMAIL_HOST_PASSWORD")
DEFAULT_FROM_EMAIL: str = os.getenv("DEFAULT_FROM_EMAIL", EMAIL_HOST_USER)

# ──────────────────────────────────────────────────────────────────────────────
# CELERY
# ──────────────────────────────────────────────────────────────────────────────
CELERY_BROKER_URL: str = f"{_redis_url}/1"
CELERY_RESULT_BACKEND: str = f"{_redis_url}/2"
CELERY_ACCEPT_CONTENT: list[str] = ["json"]
CELERY_TASK_SERIALIZER: str = "json"
CELERY_RESULT_SERIALIZER: str = "json"
CELERY_TIMEZONE: str = TIME_ZONE
CELERY_TASK_TRACK_STARTED: bool = True
CELERY_TASK_TIME_LIMIT: int = 30 * 60
CELERY_TASK_SOFT_TIME_LIMIT: int = 25 * 60

CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"

if _redis_url and _redis_url.startswith("rediss://"):
    _ssl_config = {"ssl_cert_reqs": ssl.CERT_REQUIRED}
    CELERY_BROKER_USE_SSL = _ssl_config
    CELERY_REDIS_BACKEND_USE_SSL = _ssl_config

# ──────────────────────────────────────────────────────────────────────────────
# ASGI
# ──────────────────────────────────────────────────────────────────────────────
ASGI_APPLICATION = "cbe_res_hub.asgi.application"

SLOW_REQUEST_THRESHOLD: float = 4.0

# ──────────────────────────────────────────────────────────────────────────────
# RATE LIMITING
# ──────────────────────────────────────────────────────────────────────────────
RATELIMIT_BACKEND = "redis" if _redis_url else "cache"
RATELIMIT_REDIS = {
    "host": _redis_host,
    "port": _redis_port,
    "db": 3,
    "password": _redis_password or None,
    "socket_timeout": 0.1,
    "socket_connect_timeout": 0.1,
    "socket_keepalive": True,
    "health_check_interval": 30,
}
RATELIMIT_MIDDLEWARE = {
    "DEFAULT_RATE": "60/m",
    "SKIP_PATHS": [
        "/admin/",
        "/wagtail-admin/",
        "/health/",
        "/static/",
        "/favicon.ico",
        "/media/",
    ],
    "BLOCK": True,
    "KEY_FUNCTION": "django_smart_ratelimit.utils.get_ip_key",
}


# ──────────────────────────────────────────────────────────────────────────────
# MISC & SITE IDENTITY
# ──────────────────────────────────────────────────────────────────────────────
SITE_URL: str = require_env("SITE_URL")
SITE_NAME: str = require_env("SITE_NAME")
admin_email = require_env("ADMIN_EMAIL")
ADMINS: list[tuple[str, str]] = [(require_env("ADMIN_NAME"), admin_email)]
SERVER_EMAIL: str = admin_email

PHONENUMBER_DB_FORMAT: str = "E164"

cache_timeout_env_var = os.getenv("CACHE_TIMEOUT")
CACHE_TIMEOUT: int = int(cache_timeout_env_var) if cache_timeout_env_var else 2419200

contact_email_env_var = os.getenv("CONTACT_EMAIL")
CONTACT_EMAIL: str = str(contact_email_env_var) if contact_email_env_var else ""

contact_phone_env_var = os.getenv("CONTACT_PHONE")
CONTACT_PHONE: str = str(contact_phone_env_var) if contact_phone_env_var else ""

# ──────────────────────────────────────────────────────────────────────────────
# WAGTAIL
# ──────────────────────────────────────────────────────────────────────────────
WAGTAIL_SITE_NAME = SITE_NAME
WAGTAILADMIN_BASE_URL = SITE_URL
WAGTAILDOCS_SERVE_METHOD = "redirect"

WAGTAILIMAGES_IMAGE_MODEL = "website.CustomImage"
WAGTAILDOCS_DOCUMENT_MODEL = "website.CustomDocument"

WAGTAIL_CONTENT_LANGUAGES = LANGUAGES
WAGTAILADMIN_PERMITTED_LANGUAGES = WAGTAIL_CONTENT_LANGUAGES
WAGTAIL_I18N_ENABLED = USE_I18N

WAGTAIL_AUTO_UPDATE_PREVIEW_INTERVAL = 1500

WAGTAIL_EDITING_SESSION_PING_INTERVAL = 55000


# Import all sub-modules so a single `from settings.base import *` pulls everything.
# Each module appends/updates the namespace created above.
from .auth import *  # noqa: E402, F401, F403
from .logging import *  # noqa: E402, F401, F403
from .packages import *  # noqa: E402, F401, F403
from .storage import *  # noqa: E402, F401, F403
