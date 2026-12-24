"""
Notification models for tracking email notifications and task execution.

This model tracks all notification tasks to enable:
- Retry logic for failed notifications
- Audit trail for security events
- Cost optimization by preventing duplicate sends
- Cleanup of old records
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone

User = get_user_model()


class NotificationLog(models.Model):
    """
    Tracks all notification tasks (emails, SMS, etc.) for audit and retry.

    Design principles:
    - Idempotent: Prevents duplicate notifications
    - Retryable: Supports configurable retry logic
    - Auditable: Full history of notification attempts
    - Self-cleaning: Auto-delete old records
    """

    class Type(models.TextChoices):
        USER_SIGNUP = "user_signup", "User Signup"
        USER_LOGIN_SUSPICIOUS = "user_login_suspicious", "Suspicious Login"
        PASSWORD_RESET = "password_reset", "Password Reset"
        PASSWORD_CHANGED = "password_changed", "Password Changed"
        ACCOUNT_LOCKED = "account_locked", "Account Locked"
        CONTACT_SUBMISSION = "contact_submission", "Contact Form Submission"
        SUPPORT_TICKET = "support_ticket", "Support Ticket"
        SUBSCRIPTION_CREATED = "subscription_created", "Subscription Created"
        SUBSCRIPTION_EXPIRED = "subscription_expired", "Subscription Expired"
        SUBSCRIPTION_EXPIRING = "subscription_expiring", "Subscription Expiring Soon"
        PAYMENT_FAILED = "payment_failed", "Payment Failed"
        PAYMENT_SUCCESS = "payment_success", "Payment Success"
        VERIFICATION_SUBMITTED = "verification_submitted", "Verification Submitted"
        VERIFICATION_APPROVED = "verification_approved", "Verification Approved"
        VERIFICATION_REJECTED = "verification_rejected", "Verification Rejected"
        SECURITY_ALERT = "security_alert", "Security Alert"
        ADMIN_ALERT = "admin_alert", "Admin Alert"
        SYSTEM_TASK_STATUS = "system_task_status", "System Task Status"
        CUSTOM = "custom", "Custom Notification"
        EMAIL_SUBSCRIPTION = "email_subscription", "Email Subscription"
        EMAIL_UNSUBSCRIPTION = "email_unsubscription", "Email Unsubscription"
        RESOURCE_UPLOAD = "resource_upload", "Resource Upload"

    TYPE_CHOICES = Type.choices

    # Priority levels
    PRIORITY_CHOICES = [
        ("low", "Low"),
        ("normal", "Normal"),
        ("high", "High"),
        ("critical", "Critical"),
    ]

    # Status choices
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SCHEDULED = "scheduled", "Scheduled"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    # Choice metadata is for Django forms; application code should use Status values.
    STATUS_CHOICES = Status.choices
    STATUS_PENDING = Status.PENDING
    STATUS_SCHEDULED = Status.SCHEDULED
    STATUS_SENDING = Status.SENDING
    STATUS_SENT = Status.SENT
    STATUS_FAILED = Status.FAILED
    STATUS_CANCELLED = Status.CANCELLED

    # Core fields
    notification_type = models.CharField(
        max_length=50, choices=TYPE_CHOICES, db_index=True
    )
    priority = models.CharField(
        max_length=20, choices=PRIORITY_CHOICES, default="normal", db_index=True
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=Status.PENDING, db_index=True
    )

    # Recipients
    recipient_email = models.EmailField(db_index=True)
    recipient_name = models.CharField(max_length=255, blank=True)
    recipient_user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )

    # Admin notification flag
    is_admin_notification = models.BooleanField(
        default=False,
        db_index=True,
        help_text="If True, sends to all admins in settings.ADMINS",
    )

    # Content
    subject = models.CharField(max_length=255)
    message = models.TextField()
    html_message = models.TextField(blank=True)
    template_name = models.CharField(max_length=255, blank=True)
    context_data = models.JSONField(
        default=dict, blank=True, help_text="Template context as JSON"
    )

    # Related object (generic foreign key)
    content_type = models.ForeignKey(
        ContentType, on_delete=models.CASCADE, null=True, blank=True
    )
    object_id = models.PositiveIntegerField(null=True, blank=True)
    related_object = GenericForeignKey("content_type", "object_id")

    # Task tracking
    celery_task_id = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        default="",
        db_index=True,
        help_text="Celery task ID for async tracking",
    )

    # Retry logic
    retry_count = models.PositiveIntegerField(default=0)
    max_retries = models.PositiveIntegerField(default=3)
    next_retry_at = models.DateTimeField(null=True, blank=True)

    # Error tracking
    last_error = models.TextField(blank=True)
    error_count = models.PositiveIntegerField(default=0)

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    scheduled_for = models.DateTimeField(
        default=timezone.now, db_index=True, help_text="When to send this notification"
    )
    sent_at = models.DateTimeField(null=True, blank=True)

    # Metadata
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True, default="", null=True)
    metadata = models.JSONField(
        default=dict, blank=True, help_text="Additional metadata as JSON"
    )

    # Deduplication
    idempotency_key = models.CharField(
        max_length=255,
        blank=True,
        db_index=True,
        help_text="Unique key to prevent duplicate notifications",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "scheduled_for"]),
            models.Index(fields=["notification_type", "created_at"]),
            models.Index(fields=["recipient_email", "notification_type"]),
            models.Index(fields=["is_admin_notification", "status"]),
            models.Index(fields=["idempotency_key"]),
            models.Index(fields=["created_at"]),  # For cleanup queries
        ]
        verbose_name = "Notification Log"
        verbose_name_plural = "Notification Logs"

    def __str__(self):
        return f"{self.get_notification_type_display()} to {self.recipient_email} - {self.status}"

    def mark_as_sent(self):
        """Mark notification as successfully sent"""
        self.status = self.Status.SENT
        self.sent_at = timezone.now()
        self.save(update_fields=["status", "sent_at"])

    def mark_as_failed(self, error_message):
        """Mark notification as failed with error"""
        self.status = self.Status.FAILED
        self.last_error = str(error_message)[:1000]  # Limit error length
        self.error_count += 1
        self.save(update_fields=["status", "last_error", "error_count"])

    def can_retry(self):
        """Check if notification can be retried"""
        return (
            self.status in [self.Status.FAILED, self.Status.PENDING]
            and self.retry_count < self.max_retries
            and (self.next_retry_at is None or timezone.now() >= self.next_retry_at)
        )

    def schedule_retry(self, delay_minutes=5):
        """Schedule a retry attempt"""
        if self.can_retry():
            self.retry_count += 1
            # Exponential backoff: 5min, 15min, 45min
            delay = delay_minutes * (3 ** (self.retry_count - 1))
            self.next_retry_at = timezone.now() + timedelta(minutes=delay)
            self.status = self.Status.SCHEDULED
            self.save(update_fields=["retry_count", "next_retry_at", "status"])
            return True
        return False

    @classmethod
    def should_send(
        cls, notification_type, recipient_email, idempotency_key=None, window_minutes=60
    ):
        """
        Check if notification should be sent (deduplication).

        Args:
            notification_type: Type of notification
            recipient_email: Recipient email address
            idempotency_key: Optional unique key
            window_minutes: Time window to check for duplicates

        Returns:
            bool: True if should send, False if duplicate
        """
        window_start = timezone.now() - timedelta(minutes=window_minutes)

        # Check by idempotency key first
        if idempotency_key:
            exists = cls.objects.filter(
                idempotency_key=idempotency_key,
                status__in=[cls.Status.SENT, cls.Status.SENDING, cls.Status.SCHEDULED],
                created_at__gte=window_start,
            ).exists()
            if exists:
                return False

        # Check by type and recipient
        exists = cls.objects.filter(
            notification_type=notification_type,
            recipient_email=recipient_email,
            status__in=[cls.Status.SENT, cls.Status.SENDING, cls.Status.SCHEDULED],
            created_at__gte=window_start,
        ).exists()

        return not exists
