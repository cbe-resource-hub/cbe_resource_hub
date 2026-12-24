from django.test import TestCase

from notifications.models import NotificationLog


class NotificationModelsTest(TestCase):
    def test_should_send_deduplication(self):
        # Create a notification
        NotificationLog.objects.create(
            notification_type="user_signup",
            recipient_email="test@test.com",
            status="sent",
        )

        # Check if should send another of same type to same recipient
        self.assertFalse(NotificationLog.should_send("user_signup", "test@test.com"))

        # Check if should send different type
        self.assertTrue(NotificationLog.should_send("password_reset", "test@test.com"))

        # Check if should send to different recipient
        self.assertTrue(NotificationLog.should_send("user_signup", "other@test.com"))

    def test_idempotency_key(self):
        key = "unique-key-123"
        NotificationLog.objects.create(
            notification_type="custom",
            recipient_email="test@test.com",
            idempotency_key=key,
            status="scheduled",
        )

        # Should not send with same key
        self.assertFalse(
            NotificationLog.should_send("custom", "test@test.com", idempotency_key=key)
        )

    def test_retry_scheduling(self):
        notif = NotificationLog.objects.create(
            notification_type="user_signup",
            recipient_email="test@test.com",
            status="failed",
            max_retries=3,
        )

        self.assertTrue(notif.can_retry())
        notif.schedule_retry()

        notif.refresh_from_db()
        self.assertEqual(notif.retry_count, 1)
        self.assertEqual(notif.status, "scheduled")
        self.assertIsNotNone(notif.next_retry_at)
