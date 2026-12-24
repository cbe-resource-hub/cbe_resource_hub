"""
utils/error_reporter.py
────────────────────────
Custom Django exception reporter filter that sanitizes sensitive environment
variables before they appear in error emails or the debug page.

Django's default SafeExceptionReporterFilter already hides POST parameters
whose names match HIDDEN_SETTINGS, but it passes the *entire* os.environ
dict to the traceback reporter verbatim. This subclass overrides that
behaviour to ensure secrets never leak into error emails.

Usage in settings (base.py):
    DEFAULT_EXCEPTION_REPORTER_FILTER = "utils.error_reporter.SanitizedExceptionReporterFilter"
"""

import re

from django.views.debug import SafeExceptionReporterFilter

# ── Keys to scrub ──────────────────────────────────────────────────────────────
# Any env-var key matching these patterns will be replaced with '**********'.
# Patterns are case-insensitive and match partial key names.
_SENSITIVE_PATTERNS = re.compile(
    r"""
    (
        secret |
        password | passwd |
        token   | api_key | apikey |
        key     |
        auth    |
        access  |
        signing |
        private |
        credential |
        stripe  |
        mpesa   |
        cloudflare |
        r2_     |
        backup_ |
        posthog |
        sentry  |
        recaptcha |
        database_url | db_url |
        postgres | pgpassword | pguser |
        smtp    |
        email_host_password |
        redis_password |
        consumer_key | consumer_secret |
        passkey
    )
    """,
    re.VERBOSE | re.IGNORECASE,
)

# ── Keys that are safe to display verbatim ────────────────────────────────────
# Allowlist overrides the above patterns when the full key name matches exactly.
_SAFE_KEYS = frozenset(
    {
        "DEBUG",
        "ENVIRONMENT",
        "DJANGO_SETTINGS_MODULE",
        "SITE_NAME",
        "SITE_URL",
        "SITE_ID",
        "LANGUAGE_CODE",
        "TIME_ZONE",
        "ALLOWED_HOSTS",
        "REDIS_HOST",
        "REDIS_URL",
        "POSTGRES_DB",
        "GEOIP_PATH",
        "EMAIL_HOST",
        "EMAIL_PORT",
        "DEFAULT_FROM_EMAIL",
        "POSTHOG_HOST",
        "POSTHOG_ENABLED",
        "PYTHON_VERSION",
        "PYTHONUNBUFFERED",
        "PYTHONDONTWRITEBYTECODE",
        "PATH",
        "HOME",
        "LANG",
        "TZ",
        "UID",
    }
)

_REDACTED = "**********"


def _scrub_env(env: dict) -> dict:
    """Return a copy of *env* with sensitive values replaced."""
    result = {}
    for key, value in env.items():
        if key in _SAFE_KEYS:
            result[key] = value
        elif _SENSITIVE_PATTERNS.search(key):
            result[key] = _REDACTED
        else:
            result[key] = value
    return result


class SanitizedExceptionReporterFilter(SafeExceptionReporterFilter):
    """
    Extends SafeExceptionReporterFilter to also sanitize os.environ so that
    no API keys, passwords, or secrets ever appear in Django error emails.
    """

    def get_safe_settings(self):
        """Sanitize the Django settings dict (already done by parent)."""
        return super().get_safe_settings()

    def get_post_parameters(self, request):
        """Parent already hides HIDDEN_SETTINGS from POST; keep that."""
        return super().get_post_parameters(request)

    def get_traceback_frame_variables(self, request, tb_frame):
        """
        Scrub any local variable that looks like an env dict
        (e.g. the ``env`` / ``full_env`` / ``kw['env']`` variables visible
        in the pg_dump traceback) as well as the standard frame variables.
        """
        cleaner = super().get_traceback_frame_variables(request, tb_frame)
        # cleaner is a list of (key, value) pairs after the parent filter runs
        scrubbed = []
        for key, value in cleaner:
            # If the value itself is a dict that looks like an env mapping,
            # scrub it in place.
            if isinstance(value, dict) and any(
                k in value for k in ("PATH", "HOME", "DJANGO_SETTINGS_MODULE")
            ):
                scrubbed.append((key, _scrub_env(value)))
            else:
                scrubbed.append((key, value))
        return scrubbed
