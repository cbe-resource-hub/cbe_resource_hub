"""Helpers for avoiding personal data in logs and third-party payloads."""

import hashlib

from django.conf import settings


def pseudonymize(value) -> str:
    """Return a short, stable, non-reversible identifier for logs."""
    if value is None:
        return "unknown"
    digest = hashlib.sha256(
        f"{settings.SECRET_KEY}:{value}".encode("utf-8", errors="ignore")
    ).hexdigest()
    return digest[:12]


def redact_email(email: str | None) -> str:
    """Return a log-safe representation of an email address."""
    if not email:
        return "unknown"
    return f"email:{pseudonymize(email.strip().lower())}"
