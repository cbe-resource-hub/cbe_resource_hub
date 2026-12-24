"""
Django admin configuration for notifications app.
"""

from django.contrib import admin
from django.utils.html import format_html
from django.contrib.admin import ModelAdmin

from .models import NotificationLog
from .tasks import send_notification_email


@admin.register(NotificationLog)
class NotificationLogAdmin(ModelAdmin):
    list_display = [
        "id",
        "notification_type_badge",
        "priority_badge",
        "status_badge",
        "recipient_display",
        "subject_short",
        "retry_info",
        "created_at",
        "sent_at",
    ]

    list_filter = [
        "status",
        "notification_type",
        "priority",
        "is_admin_notification",
        "created_at",
    ]

    search_fields = [
        "recipient_email",
        "subject",
        "idempotency_key",
        "celery_task_id",
    ]

    readonly_fields = [
        "id",
        "celery_task_id",
        "created_at",
        "sent_at",
        "retry_count",
        "error_count",
        "last_error_display",
        "metadata_display",
        "context_data_display",
    ]

    fieldsets = (
        (
            "Notification Info",
            {
                "fields": (
                    "notification_type",
                    "priority",
                    "status",
                    "is_admin_notification",
                )
            },
        ),
        (
            "Recipient",
            {
                "fields": (
                    "recipient_email",
                    "recipient_name",
                    "recipient_user",
                )
            },
        ),
        (
            "Content",
            {
                "fields": (
                    "subject",
                    "message",
                    "html_message",
                    "template_name",
                    "context_data_display",
                )
            },
        ),
        (
            "Task Tracking",
            {
                "fields": (
                    "celery_task_id",
                    "retry_count",
                    "max_retries",
                    "next_retry_at",
                    "error_count",
                    "last_error_display",
                )
            },
        ),
        (
            "Timestamps",
            {
                "fields": (
                    "created_at",
                    "scheduled_for",
                    "sent_at",
                )
            },
        ),
        (
            "Metadata",
            {
                "fields": (
                    "ip_address",
                    "user_agent",
                    "idempotency_key",
                    "metadata_display",
                ),
                "classes": ("collapse",),
            },
        ),
    )

    actions = ["retry_selected", "mark_as_cancelled"]

    date_hierarchy = "created_at"

    def notification_type_badge(self, obj):
        colors = {
            "user_signup": "#3b82f6",  # blue
            "security_alert": "#ef4444",  # red
            "contact_submission": "#10b981",  # green
            "password_reset": "#f59e0b",  # amber
        }
        color = colors.get(obj.notification_type, "#6b7280")
        return format_html(
            '<span style="background-color: {}; color: white; '
            'padding: 3px 8px; border-radius: 4px; font-size: 11px;">{}</span>',
            color,
            obj.get_notification_type_display(),
        )

    notification_type_badge.short_description = "Type"

    def priority_badge(self, obj):
        colors = {
            "low": "#9ca3af",
            "normal": "#3b82f6",
            "high": "#f59e0b",
            "critical": "#ef4444",
        }
        return format_html(
            '<span style="background-color: {}; color: white; '
            'padding: 3px 8px; border-radius: 4px; font-size: 11px;">{}</span>',
            colors.get(obj.priority, "#6b7280"),
            obj.get_priority_display().upper(),
        )

    priority_badge.short_description = "Priority"

    def status_badge(self, obj):
        colors = {
            "pending": "#6b7280",
            "scheduled": "#3b82f6",
            "sending": "#f59e0b",
            "sent": "#10b981",
            "failed": "#ef4444",
            "cancelled": "#9ca3af",
        }
        return format_html(
            '<span style="background-color: {}; color: white; '
            'padding: 3px 8px; border-radius: 4px; font-size: 11px;">{}</span>',
            colors.get(obj.status, "#6b7280"),
            obj.get_status_display().upper(),
        )

    status_badge.short_description = "Status"

    def recipient_display(self, obj):
        if obj.is_admin_notification:
            return format_html(
                '<span style="color: #ef4444; font-weight: bold;">👑 ADMINS</span>'
            )
        email = obj.recipient_email
        if obj.recipient_user:
            return format_html(
                '{}<br><small style="color: #6b7280;">{}</small>',
                obj.recipient_user.username,
                email,
            )
        return email

    recipient_display.short_description = "Recipient"

    def subject_short(self, obj):
        if len(obj.subject) > 50:
            return obj.subject[:50] + "..."
        return obj.subject

    subject_short.short_description = "Subject"

    def retry_info(self, obj):
        if obj.status == "failed" and obj.can_retry():
            return format_html(
                '<span style="color: #f59e0b;">{}/{} ⟳</span>',
                obj.retry_count,
                obj.max_retries,
            )
        elif obj.retry_count > 0:
            return f"{obj.retry_count}/{obj.max_retries}"
        return "-"

    retry_info.short_description = "Retries"

    def last_error_display(self, obj):
        if obj.last_error:
            return format_html(
                '<pre style="background: #fef2f2; padding: 10px; '
                'border-left: 3px solid #ef4444; overflow-x: auto;">{}</pre>',
                obj.last_error,
            )
        return "-"

    last_error_display.short_description = "Last Error"

    def metadata_display(self, obj):
        if obj.metadata:
            import json

            return format_html("<pre>{}</pre>", json.dumps(obj.metadata, indent=2))
        return "-"

    metadata_display.short_description = "Metadata"

    def context_data_display(self, obj):
        if obj.context_data:
            import json

            return format_html("<pre>{}</pre>", json.dumps(obj.context_data, indent=2))
        return "-"

    context_data_display.short_description = "Context Data"

    def retry_selected(self, request, queryset):
        """Retry selected failed notifications"""
        count = 0
        for notification in queryset.filter(status__in=["failed", "pending"]):
            if notification.can_retry():
                send_notification_email.delay(notification.id)
                count += 1

        self.message_user(request, f"Scheduled {count} notification(s) for retry.")

    retry_selected.short_description = "Retry selected notifications"

    def mark_as_cancelled(self, request, queryset):
        """Mark selected notifications as canceled"""
        updated = queryset.filter(status__in=["pending", "scheduled", "failed"]).update(
            status="cancelled"
        )

        self.message_user(request, f"Marked {updated} notification(s) as cancelled.")

    mark_as_cancelled.short_description = "Mark as cancelled"
