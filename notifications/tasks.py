"""
Celery tasks for sending notifications.

Key features:
- Intelligent deduplication
- Automatic retry with exponential backoff
- Template rendering
- Cost optimization (selective sending)
- Admin notification routing
"""

import hashlib

import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings

from utils.privacy import pseudonymize, redact_email
from django.contrib.auth import get_user_model
from django.core.mail import EmailMultiAlternatives, send_mail
from django.db import models, transaction
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import strip_tags

from .models import NotificationLog

User = get_user_model()
logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=300,  # 5 minutes
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=1800,  # 30 minutes max
)
def send_notification_email(self, notification_log_id, force_send=False):
    """
    Send a notification email based on NotificationLog record.

    Args:
        notification_log_id: ID of NotificationLog instance
        force_send: Skip deduplication check
        self: Self

    Returns:
        dict: Result with status and details
    """
    try:
        notification = NotificationLog.objects.get(id=notification_log_id)
    except NotificationLog.DoesNotExist:
        logger.error(f"NotificationLog {notification_log_id} not found")
        return {"success": False, "error": "Notification not found"}

    # Update task ID
    if not notification.celery_task_id:
        notification.celery_task_id = self.request.id
        notification.save(update_fields=["celery_task_id"])

    # Mark as sending
    notification.status = "sending"
    notification.save(update_fields=["status"])

    try:
        # Render message if template provided
        if notification.template_name and notification.context_data:
            html_message = render_to_string(
                notification.template_name, notification.context_data
            )
            plain_message = strip_tags(html_message)
        else:
            html_message = notification.html_message
            plain_message = notification.message

        # Determine recipients
        if notification.is_admin_notification:
            # Send to all admins
            recipients = [email for name, email in settings.ADMINS]
            if not recipients:
                logger.warning("No admins configured in settings.ADMINS")
                notification.mark_as_failed("No admin emails configured")
                return {"success": False, "error": "No admin emails"}
        else:
            recipients = [notification.recipient_email]

        # Send email
        if html_message:
            # Send multipart email
            email = EmailMultiAlternatives(
                subject=notification.subject,
                body=plain_message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=recipients,
            )
            email.attach_alternative(html_message, "text/html")
            email.send(fail_silently=False)
        else:
            # Send plain text email
            send_mail(
                subject=notification.subject,
                message=plain_message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=recipients,
                fail_silently=False,
            )

        # Mark as sent
        notification.mark_as_sent()

        logger.info(
            f"Notification {notification.id} ({notification.notification_type}) "
            f"sent to {', '.join(recipients)}"
        )

        return {
            "success": True,
            "notification_id": notification.id,
            "recipients": recipients,
            "sent_at": notification.sent_at.isoformat(),
        }

    except Exception as exc:
        logger.error(
            f"Failed to send notification {notification.id}: {str(exc)}", exc_info=True
        )

        # Mark as failed
        notification.mark_as_failed(str(exc))

        # Handle daily quota limits gracefully without triggering Celery retries
        if "daily_quota_exceeded" in str(exc):
            logger.warning(
                f"Email API daily quota exceeded while sending notification {notification.id}. Aborting retries."
            )
            return {"success": False, "error": "Quota exceeded"}

        # Schedule retry if possible
        if notification.can_retry():
            notification.schedule_retry()
            logger.info(
                f"Scheduled retry {notification.retry_count}/{notification.max_retries} "
                f"for notification {notification.id}"
            )

        # Re-raise for Celery retry mechanism
        raise


@shared_task
def send_user_signup_notification(user_id, ip_address=None, user_agent=None):
    """
    Send admin notification when a new user signs up.

    Args:
        user_id: ID of the new user
        ip_address: IP address of signup
        user_agent: User agent string
    """
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        logger.error(f"User {user_id} not found for signup notification")
        return

    # Create idempotency key
    idempotency_key = f"user_signup_{user.id}_{user.date_joined.date()}"

    # Check if should send
    if not NotificationLog.should_send(
        notification_type="user_signup",
        recipient_email="admin",
        idempotency_key=idempotency_key,
        window_minutes=1440,  # 24 hours
    ):
        logger.info(f"Skipping duplicate signup notification for user {user.id}")
        return

    # Create notification log
    notification = NotificationLog.objects.create(
        notification_type="user_signup",
        priority="normal",
        is_admin_notification=True,
        recipient_email="admin@system",  # Placeholder
        subject=f"New User Signup: {user.username}",
        template_name="notifications/emails/admin_user_signup.html",
        context_data={
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "date_joined": user.date_joined.isoformat(),
            },
            "ip_address": ip_address,
            "user_agent": user_agent,
            "site_name": settings.SITE_NAME,
            "site_url": settings.SITE_URL,
        },
        recipient_user=user,
        ip_address=ip_address,
        user_agent=user_agent,
        idempotency_key=idempotency_key,
        metadata={
            "event": "user_signup",
            "user_id": user.id,
        },
    )

    # Send immediately for high-priority notifications
    send_notification_email.apply_async(
        args=[notification.id],
        countdown=5,  # 5-second delay to ensure DB commit
    )


@shared_task
def send_contact_submission_notification(
    name, email, phone, priority, message, ip_address=None
):
    """
    Send admin notification when contact form is submitted.

    Args:
        name: Sender name
        email: Sender email
        phone: Sender phone
        priority: Message priority
        message: Message content
        ip_address: Sender IP
    """
    import hashlib

    # Create idempotency key from content hash
    content_hash = hashlib.sha256(f"{email}{message}".encode()).hexdigest()[:16]
    idempotency_key = f"contact_{content_hash}"

    # Check if should send
    if not NotificationLog.should_send(
        notification_type="contact_submission",
        recipient_email="admin",
        idempotency_key=idempotency_key,
        window_minutes=60,
    ):
        logger.info(f"Skipping duplicate contact notification: {idempotency_key}")
        return

    # Create notification
    notification = NotificationLog.objects.create(
        notification_type="contact_submission",
        priority="high",
        is_admin_notification=True,
        recipient_email="admin@system",
        subject=f"New contact form submission with a priority of {priority.upper() if priority else 'Normal'} from {name}",
        template_name="notifications/emails/admin_contact_submission.html",
        context_data={
            "sender_name": name,
            "sender_email": email,
            "phone": phone,
            "priority": priority,
            "message": message,
            "ip_address": ip_address,
            "site_name": settings.SITE_NAME,
            "site_url": settings.SITE_URL,
        },
        ip_address=ip_address,
        idempotency_key=idempotency_key,
        metadata={
            "event": "contact_submission",
            "sender_email": email,
        },
    )

    send_notification_email.apply_async(args=[notification.id], countdown=5)


def _redact_alert_details(details):
    """Remove direct identifiers from alert details before persistence."""
    if not isinstance(details, dict):
        return {}
    redacted = {}
    for key, value in details.items():
        normalised = str(key).lower()
        if isinstance(value, dict):
            redacted[key] = _redact_alert_details(value)
        elif normalised in {"email", "user_email", "recipient_email"}:
            redacted[key] = redact_email(str(value)) if value else "unknown"
        elif normalised in {"username", "user_name", "username_attempted"}:
            redacted[key] = pseudonymize(value)
        else:
            redacted[key] = value
    return redacted


@shared_task
def send_security_alert(alert_type, user_id=None, details=None, ip_address=None):
    """
    Send critical security alert to admins.

    Args:
        alert_type: Type of security alert
        user_id: Related user ID (optional)
        details: Alert details dict
        ip_address: IP address involved
    """
    user = None
    if user_id:
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            pass

    # Create idempotency key
    alert_hash = hashlib.sha256(
        f"{alert_type}{user_id}{ip_address}{timezone.now().date()}".encode()
    ).hexdigest()[:16]
    idempotency_key = f"security_{alert_hash}"

    # Always send security alerts (shorter window)
    if not NotificationLog.should_send(
        notification_type="security_alert",
        recipient_email="admin",
        idempotency_key=idempotency_key,
        window_minutes=15,  # Only 15 min window for security
    ):
        return

    notification = NotificationLog.objects.create(
        notification_type="security_alert",
        priority="critical",
        is_admin_notification=True,
        recipient_email="admin@system",
        subject=f"Security Alert: {alert_type}",
        template_name="notifications/emails/admin_security_alert.html",
        context_data={
            "alert_type": alert_type,
            "user": (
                {
                    "id": user.id if user else None,
                    "username": pseudonymize(user.username) if user else "N/A",
                    "email": redact_email(user.email) if user else "N/A",
                }
                if user
                else None
            ),
            "details": _redact_alert_details(details),
            "ip_address": ip_address,
            "site_name": settings.SITE_NAME,
            "timestamp": timezone.now().isoformat(),
            "site_url": settings.SITE_URL,
        },
        recipient_user=user,
        ip_address=ip_address,
        idempotency_key=idempotency_key,
        max_retries=5,  # More retries for security alerts
        metadata={
            "event": "security_alert",
            "alert_type": alert_type,
        },
    )

    # Send immediately (no countdown for security)
    send_notification_email.delay(notification.id)


@shared_task
def send_system_task_notification(
    task_name, status_message, details=None, is_success=True
):
    """
    Send admin notification for system task execution (e.g., database backup).

    Args:
        task_name: Name of the task (e.g., 'Database Backup')
        status_message: Brief status message (e.g., 'Completed successfully')
        details: Additional details dict (e.g., file size, duration)
        is_success: Whether the task succeeded or failed
    """
    import hashlib
    import re as _re

    # ── Sanitize sensitive values from status/details ──────────────────────────
    # Patterns to detect connection strings, passwords, tokens, API keys etc.
    _CREDENTIAL_PATTERN = _re.compile(
        r"(postgresql|postgres|mysql|redis)://[^\s'\"]+",
        _re.IGNORECASE,
    )
    _KEY_PATTERN = _re.compile(
        r"(?i)(password|secret|token|key|auth|api_key)\s*[=:]\s*\S+",
    )

    def _scrub(text):
        """Replace known credential patterns with a placeholder."""
        if not isinstance(text, str):
            return text
        text = _CREDENTIAL_PATTERN.sub("[CONNECTION STRING REDACTED]", text)
        text = _KEY_PATTERN.sub(r"\1=[REDACTED]", text)
        return text

    clean_status = _scrub(str(status_message))

    clean_details = {}
    for k, v in (details or {}).items():
        clean_details[str(k)] = _scrub(str(v)) if isinstance(v, str) else v

    # Create idempotency key
    status_hash = hashlib.sha256(
        f"{task_name}{clean_status}{timezone.now().date()}".encode()
    ).hexdigest()[:16]
    idempotency_key = f"systask_{status_hash}"

    priority = "low" if is_success else "high"

    # For system tasks, standard deduplication window (60 min)
    if not NotificationLog.should_send(
        notification_type="system_task_status",
        recipient_email="admin",
        idempotency_key=idempotency_key,
        window_minutes=60,
    ):
        return

    notification = NotificationLog.objects.create(
        notification_type="system_task_status",
        priority=priority,
        is_admin_notification=True,
        recipient_email="admin@system",
        subject=f"[{'SUCCESS' if is_success else 'FAILED'}] System Task: {task_name}",
        template_name="notifications/emails/admin_system_task.html",
        context_data={
            "task_name": task_name,
            "status": clean_status,
            "details": clean_details,
            "is_success": is_success,
            "site_name": settings.SITE_NAME,
            "timestamp": timezone.now().isoformat(),
            "site_url": settings.SITE_URL,
        },
        idempotency_key=idempotency_key,
        metadata={
            "event": "system_task_status",
            "task_name": task_name,
            "is_success": is_success,
        },
    )

    send_notification_email.apply_async(args=[notification.id], countdown=5)


@shared_task
def retry_failed_notifications():
    """
    Retry failed notifications that are eligible for retry.
    Runs periodically via Celery Beat.
    """
    now = timezone.now()
    max_batch = 50

    # 1) Atomically select and claim up to max_batch eligible rows
    with transaction.atomic():
        qs = (
            NotificationLog.objects.select_for_update(skip_locked=True)
            .filter(
                status__in=["failed", "scheduled"],
                retry_count__lt=models.F("max_retries"),
                next_retry_at__lte=now,
            )
            .order_by("next_retry_at", "created_at")[:max_batch]
        )
        # collect ids while inside the transaction
        notification_ids = list(qs.values_list("id", flat=True))

        # mark them as 'scheduled' (or another intermediate status) so other workers won't pick them
        if notification_ids:
            NotificationLog.objects.filter(id__in=notification_ids).update(
                status="scheduled"
            )

    # 2) Outside the transaction, schedule retries
    count = 0
    for nid in notification_ids:
        try:
            send_notification_email.apply_async(
                args=[nid],
                countdown=10,  # small delay between retries
            )
            count += 1
        except Exception:
            logger.exception(f"Failed to schedule retry for NotificationLog {nid}")

    logger.info(f"Scheduled {count} notification retries")
    return {"retried": count}


@shared_task
def cleanup_old_notification_logs(days=30):
    """
    Delete notification logs older than specified days.

    Args:
        days: Number of days to retain (default 30)
    """
    cutoff_date = timezone.now() - timedelta(days=days)

    # Delete old sent notifications
    deleted_sent = NotificationLog.objects.filter(
        status="sent", created_at__lt=cutoff_date
    ).delete()

    # Delete old failed notifications (keep recent failures longer)
    failed_cutoff = timezone.now() - timedelta(days=days * 2)
    deleted_failed = NotificationLog.objects.filter(
        status="failed",
        created_at__lt=failed_cutoff,
        retry_count__gte=models.F("max_retries"),  # Only delete if max retries reached
    ).delete()

    # Delete old cancelled notifications
    deleted_cancelled = NotificationLog.objects.filter(
        status="cancelled", created_at__lt=cutoff_date
    ).delete()

    total_deleted = deleted_sent[0] + deleted_failed[0] + deleted_cancelled[0]

    logger.info(
        f"Cleaned up {total_deleted} old notification logs "
        f"(sent: {deleted_sent[0]}, failed: {deleted_failed[0]}, "
        f"cancelled: {deleted_cancelled[0]})"
    )

    return {
        "total_deleted": total_deleted,
        "sent": deleted_sent[0],
        "failed": deleted_failed[0],
        "cancelled": deleted_cancelled[0],
    }
