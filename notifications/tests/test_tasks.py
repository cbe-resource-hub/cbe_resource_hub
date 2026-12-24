import logging
from unittest.mock import patch

from django.conf import settings
from django.test import TestCase, override_settings
from django.utils.log import AdminEmailHandler

from notifications.models import NotificationLog
from notifications.tasks import send_notification_email


class NotificationTasksTest(TestCase):
    def setUp(self):
        self.notification = NotificationLog.objects.create(
            notification_type="user_signup",
            recipient_email="user@example.com",
            subject="Welcome!",
            message="Hello user",
            html_message="<p>Hello user</p>",
            status="scheduled",
            max_retries=3,
        )

    @patch("django.core.mail.EmailMultiAlternatives.send")
    def test_quota_exceeded_aborts_retries(self, mock_send):
        """When email API quota (daily_quota_exceeded) is reached, task marks notification as failed and aborts retries without raising."""
        mock_send.side_effect = RuntimeError(
            "Resend API response 429 (Too Many Requests): daily_quota_exceeded"
        )

        result = send_notification_email(self.notification.id)

        mock_send.assert_called_once()
        self.assertEqual(result, {"success": False, "error": "Quota exceeded"})
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.status, "failed")
        self.assertEqual(self.notification.retry_count, 0)

    @patch("django.core.mail.EmailMultiAlternatives.send")
    def test_rate_limit_429_schedules_retry(self, mock_send):
        """Transient 429 rate limit errors (rate_limit_exceeded) still schedule retries and re-raise."""
        mock_send.side_effect = RuntimeError(
            "Resend API response 429 (Too Many Requests): rate_limit_exceeded"
        )

        with self.assertRaises(RuntimeError):
            send_notification_email(self.notification.id)

        mock_send.assert_called_once()
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.status, "scheduled")
        self.assertEqual(self.notification.retry_count, 1)

    @patch("django.core.mail.EmailMultiAlternatives.send")
    def test_generic_failure_schedules_retry_and_raises(self, mock_send):
        """Standard email failure schedules a retry and re-raises for Celery autoretry."""
        mock_send.side_effect = RuntimeError("SMTP Connection Timeout")

        with self.assertRaises(RuntimeError):
            send_notification_email(self.notification.id)

        mock_send.assert_called_once()
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.status, "scheduled")
        self.assertEqual(self.notification.retry_count, 1)

    @override_settings(
        ADMINS=[("Admin", "admin@example.com")],
        SERVER_EMAIL="server@example.com",
    )
    def test_mail_admins_logging_is_disabled(self):
        """Verify mail_admins handler is set to NullHandler and configured loggers do not route to AdminEmailHandler."""
        # 1. Inspect settings.LOGGING configuration
        mail_admins_cfg = settings.LOGGING["handlers"].get("mail_admins")
        self.assertIsNotNone(mail_admins_cfg)
        self.assertEqual(mail_admins_cfg.get("class"), "logging.NullHandler")

        django_req_cfg = settings.LOGGING["loggers"].get("django.request", {})
        self.assertNotIn("mail_admins", django_req_cfg.get("handlers", []))

        # 2. Inspect active logger objects configured in Python logging tree
        for logger_name in [
            "django",
            "django.request",
        ]:
            log_obj = logging.getLogger(logger_name)

            # Confirm propagate is False to prevent bubbling up to default handlers
            self.assertFalse(
                log_obj.propagate,
                f"Logger {logger_name} should have propagate=False",
            )

            # Confirm no AdminEmailHandler instance is attached to handlers
            has_admin_email_handler = any(
                isinstance(h, AdminEmailHandler) for h in log_obj.handlers
            )
            self.assertFalse(
                has_admin_email_handler,
                f"Logger {logger_name} should not have AdminEmailHandler attached",
            )


class SecurityAlertPrivacyTest(TestCase):
    @patch("notifications.tasks.send_notification_email.delay")
    def test_security_alert_does_not_store_raw_identity(self, mock_delay):
        from django.contrib.auth import get_user_model
        from notifications.tasks import send_security_alert

        user = get_user_model().objects.create_user(
            username="alert-user",
            email="alert-user@example.com",
            password="p",
        )
        send_security_alert(
            alert_type="Privacy Test Alert",
            user_id=user.id,
            details={"username": "alert-user", "email": "alert-user@example.com"},
        )
        notification = NotificationLog.objects.get(
            subject="Security Alert: Privacy Test Alert"
        )
        stored = str(notification.context_data)
        self.assertNotIn("alert-user@example.com", stored)
        self.assertNotIn('"username": "alert-user"', stored)
        mock_delay.assert_called_once_with(notification.id)
