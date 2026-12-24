"""
Signal handlers for automatic notifications.

Listens to model signals and triggers appropriate notifications.
"""

import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from utils.net import get_client_ip
from utils.privacy import pseudonymize, redact_email

from .tasks import send_security_alert, send_user_signup_notification

User = get_user_model()
logger = logging.getLogger(__name__)


def get_user_agent(request):
    """Extract user agent from request"""
    return request.META.get("HTTP_USER_AGENT", "")[:500]  # Limit length


@receiver(post_save, sender=User)
def notify_on_user_signup(sender, instance, created, **kwargs):
    """
    Send notification to admins when a new user signs up.

    Only sends for new users, not updates.
    """
    # Skip if not a new user or if loading fixtures
    if not created or kwargs.get("raw", False):
        return

    # Get request from thread-local storage if available
    # This is set by custom middleware
    try:
        from threading import local

        _thread_locals = local()
        request = getattr(_thread_locals, "request", None)

        if request:
            ip_address = get_client_ip(request)
            user_agent = get_user_agent(request)
        else:
            ip_address = None
            user_agent = None
    except Exception:
        ip_address = None
        user_agent = None

    # Schedule notification after transaction commits
    transaction.on_commit(
        lambda: send_user_signup_notification.apply_async(
            args=[instance.id],
            kwargs={
                "ip_address": ip_address,
                "user_agent": user_agent,
            },
            countdown=10,  # 10-second delay
        )
    )

    logger.info("Scheduled signup notification for user %s", instance.pk)


@receiver(user_login_failed)
def notify_on_failed_login_attempts(sender, credentials, request, **kwargs):
    """
    Monitor failed login attempts and send security alert if threshold exceeded.

    This works with django-axes to detect brute force attempts.
    """
    from django.core.cache import cache

    username = credentials.get("username", "unknown")
    ip_address = get_client_ip(request)

    # Track failed attempts per IP
    cache_key = f"failed_login_attempts_{ip_address}"
    attempts = cache.get(cache_key, 0) + 1
    cache.set(cache_key, attempts, timeout=3600)  # 1 hour

    # Send alert after 5 failed attempts from same IP
    if attempts == 5:
        transaction.on_commit(
            lambda: send_security_alert.delay(
                alert_type="Brute Force Login Attempt",
                details={
                    "username_attempted": pseudonymize(username),
                    "attempts": attempts,
                    "timeframe": "1 hour",
                },
                ip_address=ip_address,
            )
        )
        logger.warning(
            f"Security alert: {attempts} failed login attempts from {ip_address}"
        )


@receiver(user_logged_in)
def check_suspicious_login(sender, request, user, **kwargs):
    """
    Check for suspicious login patterns and notify admins.

    Examples:
    - Login from new country/region
    - Login after long inactivity
    - Login after password reset
    """
    from django.core.cache import cache
    from django.utils import timezone

    ip_address = get_client_ip(request)

    # Check if IP is new for this user
    cache_key = f"user_known_ips_{user.id}"
    known_ips = cache.get(cache_key, set())

    is_new_ip = ip_address not in known_ips

    if is_new_ip:
        # Add IP to known IPs
        known_ips.add(ip_address)
        cache.set(cache_key, known_ips, timeout=86400 * 90)  # 90 days

        # Check if user has other known IPs (not first login)
        if len(known_ips) > 1:
            # Suspicious: login from new IP
            transaction.on_commit(
                lambda: send_security_alert.delay(
                    alert_type="Login from New IP Address",
                    user_id=user.id,
                    details={
                        "username": pseudonymize(user.username),
                        "email": redact_email(user.email),
                        "previous_ips_count": len(known_ips) - 1,
                    },
                    ip_address=ip_address,
                )
            )
            logger.info("New IP login detected for user %s", user.pk)

    # Check for login after long inactivity (e.g., >90 days)
    if user.last_login:
        days_since_last = (timezone.now() - user.last_login).days
        if days_since_last > 90:
            transaction.on_commit(
                lambda: send_security_alert.delay(
                    alert_type="Login After Long Inactivity",
                    user_id=user.id,
                    details={
                        "username": pseudonymize(user.username),
                        "email": redact_email(user.email),
                        "days_inactive": days_since_last,
                    },
                    ip_address=ip_address,
                )
            )
