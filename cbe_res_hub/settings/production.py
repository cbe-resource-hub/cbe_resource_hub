"""
production.py — production environment settings.

Inherits everything from base and applies:
  - Security hardening (HTTPS cookies, proxy headers, HSTS)
  - Cloudflare R2 dual-bucket storage
  - Page-level cache middleware
  - JSON logging (dev_console handler removed)
"""

import os
from urllib.parse import urlparse, parse_qsl

import sentry_sdk
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration

from helpers.cloudflare import settings as cloudflare_settings

from .base import *  # noqa: F401, F403
from .base import (
    LOGGING,
    MAIN_MIDDLEWARE,
    environment,
)
from .functions import require_env

DEBUG = False

# ──────────────────────────────────────────────────────────────────────────────
# DATABASE  (PostgreSQL via DATABASE_URL)
# ──────────────────────────────────────────────────────────────────────────────
_db_url = urlparse(require_env("DATABASE_URL"))

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _db_url.path.lstrip("/"),
        "USER": _db_url.username,
        "PASSWORD": _db_url.password,
        "HOST": _db_url.hostname,
        "PORT": _db_url.port,
        "OPTIONS": {
            **dict(parse_qsl(_db_url.query)),
            "connect_timeout": 5,
            "options": "-c search_path=public",
        },
        "CONN_MAX_AGE": 600,
    }
}

# ── Security hardening ────────────────────────────────────────────────────────
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
USE_X_FORWARDED_HOST = True
USE_X_FORWARDED_PORT = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 1_209_600  # 2 weeks
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# ── Logging: strip dev_console from every logger ──────────────────────────────
for _logger_cfg in LOGGING["loggers"].values():
    if "dev_console" in _logger_cfg.get("handlers", []):
        _logger_cfg["handlers"].remove("dev_console")

# ── Middleware: add page-level caching ────────────────────────────────────────
MIDDLEWARE = list(MAIN_MIDDLEWARE)
MIDDLEWARE.insert(0, "django.middleware.cache.UpdateCacheMiddleware")
MIDDLEWARE.append("django.middleware.cache.FetchFromCacheMiddleware")

CACHE_MIDDLEWARE_KEY_PREFIX = ""
CACHE_MIDDLEWARE_SECONDS = 60 * 60 * 24  # 24 hours
CACHE_MIDDLEWARE_ALIAS = "default"


# ── Cloudflare R2 storage ──────────────────────────────────────────────────────
if (
    cloudflare_settings.CLOUDFLARE_R2_PUBLIC_MEDIA_CONFIG_OPTIONS
    and cloudflare_settings.CLOUDFLARE_R2_PUBLIC_STATIC_CONFIG_OPTIONS
    and cloudflare_settings.CLOUDFLARE_R2_PROTECTED_CONFIG_OPTIONS
):
    STORAGES = {
        # Private media / resource file uploads  (signed URLs, 1-hour TTL)
        "default": {
            "BACKEND": "helpers.cloudflare.storages.MediaFileStorage",
            "OPTIONS": cloudflare_settings.CLOUDFLARE_R2_PUBLIC_MEDIA_CONFIG_OPTIONS,
        },
        # Static files (CSS, JS) served from public CDN bucket
        "staticfiles": {
            "BACKEND": "helpers.cloudflare.storages.StaticFileStorage",
            "OPTIONS": cloudflare_settings.CLOUDFLARE_R2_PUBLIC_STATIC_CONFIG_OPTIONS,
        },
        # Protected uploads (admin-only docs) — private bucket, /protected/ prefix
        "protected": {
            "BACKEND": "helpers.cloudflare.storages.ProtectedMediaStorage",
            "OPTIONS": cloudflare_settings.CLOUDFLARE_R2_PROTECTED_CONFIG_OPTIONS,
        },
        # Database backups — dedicated isolated bucket
        "dbbackup": {
            "BACKEND": "storages.backends.s3boto3.S3Boto3Storage",
            "OPTIONS": {
                "access_key": os.getenv("BACKUP_R2_ACCESS_KEY_ID"),
                "secret_key": os.getenv("BACKUP_R2_SECRET_ACCESS_KEY"),
                "bucket_name": os.getenv("BACKUP_R2_BUCKET_NAME"),
                "region_name": os.getenv("BACKUP_R2_REGION", "auto"),
                "endpoint_url": os.getenv("BACKUP_R2_ENDPOINT"),
                "default_acl": "private",
                "file_overwrite": False,
                "location": "database-backups",
            },
        },
    }


# ── Sentry ─────────────────────────────────────────────────────────────────────

if os.getenv("SENTRY_DSN"):
    import sentry_sdk
    from sentry_sdk.integrations.celery import CeleryIntegration
    from sentry_sdk.integrations.django import DjangoIntegration

    sentry_sdk.init(
        dsn=os.getenv("SENTRY_DSN"),
        integrations=[DjangoIntegration(), CeleryIntegration()],
        traces_sample_rate=0.2,
        send_default_pii=False,
        environment=environment,
    )
