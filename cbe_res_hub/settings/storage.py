"""
settings/storage.py
───────────────────
Default (development) storage backends.
production.py replaces STORAGES entirely with Cloudflare R2 backends.
testing.py replaces STORAGES with isolated per-test-run filesystem paths.
"""

from dotenv import load_dotenv

load_dotenv()

# ── Development defaults ───────────────────────────────────────────────────────
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
    "protected": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": "media/protected"},
    },
    # Explicit location so django-dbbackup writes to a predictable place
    # rather than the current working directory.
    "dbbackup": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": "media/dbbackup"},
    },
}
