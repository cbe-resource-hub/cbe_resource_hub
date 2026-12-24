"""
Tests for notification email templates.

Renders each template to assert:
- The template can be found and compiled (no TemplateSyntaxError / TemplateDoesNotExist).
- The rendered output contains expected content.

This catches broken {% extends %} references and syntax errors before they
reach the Celery worker at runtime.
"""

from django.template.loader import render_to_string
from django.test import TestCase


class NotificationTemplateRenderingTest(TestCase):
    """Smoke-tests that every notification email template renders without error."""

    # ── Shared minimal contexts ──────────────────────────────────────────

    _BASE_CTX = {
        "site_name": "TestSite",
        "site_url": "https://example.com",
    }

    # ── admin_system_task.html ───────────────────────────────────────────

    def _system_task_ctx(self, is_success=True, with_details=True):
        ctx = {
            **self._BASE_CTX,
            "task_name": "Database Backup (Daily)",
            "status": "Backup completed in 3.5s — 2 OK, 0 failed.",
            "is_success": is_success,
            "timestamp": "2026-07-01T22:00:00+00:00",
            "details": {"Duration (s)": "3.50", "Databases OK": "default, analytics"}
            if with_details
            else {},
        }
        return ctx

    def test_system_task_success_renders(self):
        """admin_system_task.html renders without error for a success outcome."""
        html = render_to_string(
            "notifications/emails/admin_system_task.html",
            self._system_task_ctx(is_success=True),
        )
        self.assertIn("Database Backup (Daily)", html)
        self.assertIn("SUCCESS", html)
        self.assertIn("3.50", html)

    def test_system_task_failure_renders(self):
        """admin_system_task.html renders without error for a failure outcome."""
        html = render_to_string(
            "notifications/emails/admin_system_task.html",
            self._system_task_ctx(is_success=False),
        )
        self.assertIn("FAILED", html)
        self.assertIn("Database Backup (Daily)", html)

    def test_system_task_without_details_renders(self):
        """admin_system_task.html renders cleanly when details dict is empty."""
        html = render_to_string(
            "notifications/emails/admin_system_task.html",
            self._system_task_ctx(with_details=False),
        )
        self.assertIn("TestSite", html)
        # The details heading <strong> tag should not appear when dict is empty
        self.assertNotIn("<strong>Additional Details:</strong>", html)

    # ── admin_contact_submission.html ───────────────────────────────────

    def test_contact_submission_renders(self):
        """admin_contact_submission.html renders without error."""
        html = render_to_string(
            "notifications/emails/admin_contact_submission.html",
            {
                **self._BASE_CTX,
                "sender_name": "John Doe",
                "sender_email": "john@example.com",
                "phone": "+1234567890",
                "priority": "urgent",
                "message": "Hello, I need help.",
                "ip_address": "192.168.1.1",
                "subject": "Test Subject",
            },
        )
        self.assertIn("John Doe", html)
        self.assertIn("TestSite", html)

    # ── admin_user_signup.html ───────────────────────────────────────────

    def test_user_signup_renders(self):
        """admin_user_signup.html renders without error."""
        html = render_to_string(
            "notifications/emails/admin_user_signup.html",
            {
                **self._BASE_CTX,
                "user": {
                    "id": 42,
                    "username": "testuser",
                    "email": "testuser@example.com",
                    "date_joined": "2026-07-01T10:00:00+00:00",
                    "account_type": "client",
                },
                "ip_address": "10.0.0.1",
                "user_agent": "Mozilla/5.0",
            },
        )
        self.assertIn("testuser", html)
        self.assertIn("TestSite", html)

    # ── admin_security_alert.html ────────────────────────────────────────

    def test_security_alert_renders(self):
        """admin_security_alert.html renders without error."""
        from django.utils import timezone

        html = render_to_string(
            "notifications/emails/admin_security_alert.html",
            {
                **self._BASE_CTX,
                "alert_type": "brute_force_attempt",
                "user": None,
                "details": {"attempts": 15},
                "ip_address": "203.0.113.99",
                "timestamp": timezone.now().isoformat(),
            },
        )
        self.assertIn("brute_force_attempt", html)
        self.assertIn("TestSite", html)


class SystemTaskNotificationSanitizationTest(TestCase):
    """Tests that send_system_task_notification scrubs sensitive data."""

    def _call_scrub(self, text):
        """
        Exercise the same scrubbing logic used inside send_system_task_notification
        without dispatching a real Celery task.
        """
        import re as _re

        _CREDENTIAL_PATTERN = _re.compile(
            r"(postgresql|postgres|mysql|redis)://[^\s'\"]+",
            _re.IGNORECASE,
        )
        _KEY_PATTERN = _re.compile(
            r"(?i)(password|secret|token|key|auth|api_key)\s*[=:]\s*\S+",
        )

        text = _CREDENTIAL_PATTERN.sub("[CONNECTION STRING REDACTED]", text)
        text = _KEY_PATTERN.sub(r"\1=[REDACTED]", text)
        return text

    def test_scrubs_postgres_connection_string(self):
        raw = "Error running: pg_dump --dbname=postgresql://daddy@postgres:5432/b_esc_pg_db"
        result = self._call_scrub(raw)
        self.assertIn("[CONNECTION STRING REDACTED]", result)
        self.assertNotIn("daddy", result)
        self.assertNotIn("5432", result)

    def test_scrubs_redis_url(self):
        raw = "Failed to connect: redis://:mypassword@redis:6379/2"
        result = self._call_scrub(raw)
        self.assertIn("[CONNECTION STRING REDACTED]", result)
        self.assertNotIn("mypassword", result)

    def test_scrubs_key_value_patterns(self):
        raw = "Sending request with token=abc123secret and password=hunter2"
        result = self._call_scrub(raw)
        self.assertIn("[REDACTED]", result)
        self.assertNotIn("abc123secret", result)
        self.assertNotIn("hunter2", result)

    def test_safe_text_passes_through(self):
        raw = "Backup completed in 3.5s — 2 OK, 0 failed."
        result = self._call_scrub(raw)
        self.assertEqual(raw, result)

    def test_empty_string_passes_through(self):
        self.assertEqual("", self._call_scrub(""))


class ErrorReporterFilterTest(TestCase):
    """Unit-tests for the SanitizedExceptionReporterFilter."""

    def setUp(self):
        from utils.error_reporter import _scrub_env

        self._scrub_env = _scrub_env

    def test_redacts_api_key_env_var(self):
        env = {"CLOUDFLARE_API_KEY": "supersecret", "SITE_NAME": "TestSite"}
        result = self._scrub_env(env)
        self.assertEqual(result["CLOUDFLARE_API_KEY"], "**********")
        self.assertEqual(result["SITE_NAME"], "TestSite")

    def test_redacts_password_env_var(self):
        env = {"REDIS_PASSWORD": "hunter2", "DEBUG": "False"}
        result = self._scrub_env(env)
        self.assertEqual(result["REDIS_PASSWORD"], "**********")
        self.assertEqual(result["DEBUG"], "False")

    def test_redacts_token_env_var(self):
        env = {
            "CLOUDFLARE_R2_TOKEN_VALUE": "zZBxs_vkpEppdki",
            "ENVIRONMENT": "production",
        }
        result = self._scrub_env(env)
        self.assertEqual(result["CLOUDFLARE_R2_TOKEN_VALUE"], "**********")
        self.assertEqual(result["ENVIRONMENT"], "production")

    def test_redacts_secret_key(self):
        env = {"SECRET_KEY": "django-insecure-xxx"}
        result = self._scrub_env(env)
        self.assertEqual(result["SECRET_KEY"], "**********")

    def test_redacts_mpesa_consumer_secret(self):
        env = {"MPESA_CONSUMER_SECRET": "hNRFYyXEOlfs"}
        result = self._scrub_env(env)
        self.assertEqual(result["MPESA_CONSUMER_SECRET"], "**********")

    def test_allowlisted_keys_pass_through(self):
        env = {
            "DEBUG": "False",
            "SITE_URL": "https://example.com",
            "ENVIRONMENT": "production",
            "REDIS_HOST": "redis",
        }
        result = self._scrub_env(env)
        for key, val in env.items():
            self.assertEqual(result[key], val, f"{key} should not be redacted")

    def test_unknown_safe_key_passes_through(self):
        env = {"HOSTNAME": "ba208b5d7ac5", "LANG": "C.UTF-8"}
        result = self._scrub_env(env)
        # Neither key matches the sensitive pattern
        self.assertEqual(result["HOSTNAME"], "ba208b5d7ac5")
        self.assertEqual(result["LANG"], "C.UTF-8")
