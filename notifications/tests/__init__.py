from notifications.tests.test_models import NotificationModelsTest
from notifications.tests.test_notifier import (
    GetAdminsTests,
    SendTemplateEmailTests,
    NotifyFunctionsTests,
)
from notifications.tests.test_tasks import (
    NotificationTasksTest,
    SecurityAlertPrivacyTest,
)
from notifications.tests.test_admin_views import (
    StaffRequiredMixinTests,
    AdminNotificationListViewTests,
    AdminNotificationRetryViewTests,
    AdminNotificationDeleteViewTests,
)
from notifications.tests.test_templates import (
    NotificationTemplateRenderingTest,
    SystemTaskNotificationSanitizationTest,
    ErrorReporterFilterTest,
)

__all__ = [
    # Models
    "NotificationModelsTest",
    # Notifier
    "GetAdminsTests",
    "SendTemplateEmailTests",
    "NotifyFunctionsTests",
    # Tasks
    "NotificationTasksTest",
    "SecurityAlertPrivacyTest",
    # Admin views
    "StaffRequiredMixinTests",
    "AdminNotificationListViewTests",
    "AdminNotificationRetryViewTests",
    "AdminNotificationDeleteViewTests",
    # Templates
    "NotificationTemplateRenderingTest",
    "SystemTaskNotificationSanitizationTest",
    "ErrorReporterFilterTest",
]
