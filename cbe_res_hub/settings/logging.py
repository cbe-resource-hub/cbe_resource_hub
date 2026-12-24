"""
settings/logging.py
───────────────────
Structured logging to stdout/stderr only — no file handlers.
All output is container/12-factor friendly.

Formatters:
  production  → "json"   (machine-parseable, for log aggregators)
  development → "simple" (human-readable)
"""

import os
import sys

_prod = os.getenv("ENVIRONMENT") == "production"
_debug = os.getenv("DEBUG", "False").lower() in {"true", "1"}

SLOW_REQUEST_THRESHOLD = 4.0


def skip_static_media(record):
    msg = record.getMessage()
    # Catch Daphne/channels format:  HTTP GET /static/... 200 [...]
    # Catch performance-logger JSON: {"path": "/media/...", ...}
    return not (
        "GET /static/" in msg
        or "GET /media/" in msg
        or '"/static/' in msg
        or '"/media/' in msg
        or "GET /favicon.ico" in msg
        or "GET /health/" in msg
        or "GET /__debug__/" in msg
        or "jsi18n" in msg
        or "/silk/" in msg
        or "/.well-known/" in msg
    )


LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "require_debug_false": {"()": "django.utils.log.RequireDebugFalse"},
        "require_debug_true": {"()": "django.utils.log.RequireDebugTrue"},
        "skip_static_media": {
            "()": "django.utils.log.CallbackFilter",
            "callback": skip_static_media,
        },
    },
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname:8} {name:30} {module:15} {funcName:15} {lineno:4d} | {message}",
            "style": "{",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
        "simple": {
            "format": "[{asctime}] {levelname} {name} | {message}",
            "style": "{",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
        "json": {
            "()": "pythonjsonlogger.json.JsonFormatter",
            "format": "%(asctime)s %(name)s %(levelname)s %(module)s %(funcName)s %(lineno)d %(message)s",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
        "access": {
            "format": "[{asctime}] {message}",
            "style": "{",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
    },
    "handlers": {
        # ── Primary streams ────────────────────────────────────────────────────
        "stdout": {
            "level": "INFO",
            "class": "logging.StreamHandler",
            "stream": sys.stdout,
            "formatter": "json" if _prod else "simple",
            "filters": ["skip_static_media"],
        },
        "stderr": {
            "level": "ERROR",
            "class": "logging.StreamHandler",
            "stream": sys.stderr,
            "formatter": "verbose",
            "filters": ["skip_static_media"],
        },
        # ── Dev-only (no-op in production via filter) ──────────────────────────
        "dev_console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "formatter": "verbose",
            "filters": [
                "require_debug_true",
                "skip_static_media",
            ],
        },
        # ── Disable default Django email error logging (Sentry handles error tracking) ──
        "mail_admins": {
            "class": "logging.NullHandler",
        },
    },
    "loggers": {
        # ── Root ──────────────────────────────────────────────────────────────
        "": {
            "handlers": ["stdout", "stderr"],
            "level": "DEBUG" if _debug else "INFO",
            "propagate": False,
        },
        "django": {
            "handlers": ["stdout"],
            "level": "INFO",
            "propagate": False,
        },
        "django.request": {
            "handlers": ["stdout"],
            "level": "ERROR",
            "propagate": False,
        },
    },
}
