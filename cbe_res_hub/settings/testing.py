"""
testing.py — settings used during ``pytest`` / ``manage.py test`` runs.

Inherits base, then:
  - Disables rate-limiting blocks
  - Runs Celery tasks synchronously (no broker needed)
  - Switches all storage to local filesystem
  - Strips optional middleware to keep the stack minimal
  Uses:
    - Sqlite3
    - In-memory cache
    - In-memory email backend
    - Debug mode is turned off
    - Password hashing is faster
"""

from .base import *  # noqa: F401, F403
from .base import (
    BASE_DIR,
    CACHE_VERSION,
    DEFAULT_APPS,
    MY_APPS,
    THIRD_PARTY_APPS,
    WAGTAIL_APPS,
    MAIN_MIDDLEWARE,
)

DEBUG = False

# ── Default to SQLITE for testing ─────────────────────────────────────
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# ── Rate limiting: non-blocking in tests ─────────────────────────────────────
RATELIMIT_MIDDLEWARE = {
    "DEFAULT_RATE": "180/m",
    "SKIP_PATHS": [
        "/admin/",
        "/wagtail-admin/",
        "/health/",
        "/static/",
        "/favicon.ico",
        "/media/",
    ],
    "BLOCK": False,
    "KEY_FUNCTION": "django_smart_ratelimit.utils.get_ip_key",
}

RATELIMIT_BACKEND = "memory"
RATELIMIT_REDIS = {}

# Maximum number of keys to store (default: 10000)
RATELIMIT_MEMORY_MAX_KEYS = 10000

# Cleanup interval in seconds (default: 300)
RATELIMIT_MEMORY_CLEANUP_INTERVAL = 300

# ── Faster password hashing ────────────────────────────────────────────────────
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


# ── Local memory cache — no Redis dependency in CI ────────────────────────────
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "KEY_FUNCTION": "core.cache.safe_cache_key",
        "VERSION": CACHE_VERSION,
    }
}

# ── Celery — execute tasks synchronously during tests ────────────────────────
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"

# ── App ordering consistent with original test override ──────────────────────
INSTALLED_APPS = DEFAULT_APPS + MY_APPS + THIRD_PARTY_APPS + WAGTAIL_APPS

# ── Minimal middleware stack ──────────────────────────────────────────────────
MIDDLEWARE = list(MAIN_MIDDLEWARE)

# ── Local filesystem storage — no external deps ───────────────────────────────
# All paths are relative to the container's WORKDIR (/app).
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": "media/test/default"},
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
    "protected": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": "media/test/protected"},
    },
    "dbbackup": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": "media/test/database-backups"},
    },
}

DBBACKUP_CONNECTORS = {
    "default": {"CONNECTOR": "dbbackup.db.sqlite.SqliteBackupConnector"}
}
