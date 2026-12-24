from website.tests.test_models import (
    ContactMessageModelTests,
    PartnerModelTests,
    EmailSubscriberModelTests,
    FAQModelTests,
    TestimonialModelTests,
)
from website.tests.test_forms import ContactFormTests, EmailSubscriptionFormTests
from website.tests.test_views import (
    HomePageViewTests,
    ContactViewTests,
    EmailSubscriptionViewTests,
    PartnerListViewTests,
    FAQPageViewTests,
    TestimonialsPageViewTests,
    HomePageFAQTestimonialContextTests,
)
from website.tests.test_admin_views import (
    AdminWebsiteAccessControlTests,
    AdminDashboardViewTests,
    AdminContactMessageListViewTests,
    AdminContactMessageDetailViewTests,
    AdminContactMessageDeleteViewTests,
    AdminPartnerListViewTests,
    AdminPartnerCreateViewTests,
    AdminPartnerUpdateViewTests,
    AdminPartnerDeleteViewTests,
    AdminEmailSubscribersListViewTests,
    AdminEmailSubscriberCreateViewTests,
    AdminEmailSubscriberEditViewTests,
    AdminEmailSubscriberDeleteViewTests,
    AdminTestimonialListViewTests,
    AdminTestimonialCreateViewTests,
    AdminTestimonialUpdateViewTests,
    AdminTestimonialDeleteViewTests,
    AdminFAQListViewTests,
    AdminFAQCreateViewTests,
    AdminFAQUpdateViewTests,
    AdminFAQDeleteViewTests,
    AdminEmailSubscribersExportCSVViewTests,
    AdminBlogCommentListViewTests,
    AdminBlogCommentUpdateViewTests,
    AdminBlogCommentDeleteViewTests,
)
from website.tests.test_sitemaps import (
    StaticViewSitemapTests,
    PageSitemapTests,
    ResourceSitemapTests,
    ResourceTypeSitemapTests,
    GradeSitemapTests,
    LearningAreaSitemapTests,
    AcademicSessionSitemapTests,
    EducationLevelSitemapTests,
    PartnerSitemapTests,
    SitemapsRegistryTests,
)
from website.tests.test_cache import CacheInvalidationTests

from website.tests.test_sanitization import SanitizationTests

from website.tests.test_manual_backup import ManualBackupCommandTest

from website.tests.test_restore_backup import RestoreBackupCommandTest

from website.tests.test_health_checks import HealthChecksTest

from website.tests.test_check_health import CheckHealthCommandTest

__all__ = [
    # Models
    "ContactMessageModelTests",
    "PartnerModelTests",
    "EmailSubscriberModelTests",
    "FAQModelTests",
    "TestimonialModelTests",
    # Forms
    "ContactFormTests",
    "EmailSubscriptionFormTests",
    # Public views
    "HomePageViewTests",
    "ContactViewTests",
    "EmailSubscriptionViewTests",
    "PartnerListViewTests",
    "FAQPageViewTests",
    "TestimonialsPageViewTests",
    "HomePageFAQTestimonialContextTests",
    # Admin views
    "AdminWebsiteAccessControlTests",
    "AdminDashboardViewTests",
    "AdminContactMessageListViewTests",
    "AdminContactMessageDetailViewTests",
    "AdminContactMessageDeleteViewTests",
    "AdminPartnerListViewTests",
    "AdminPartnerCreateViewTests",
    "AdminPartnerUpdateViewTests",
    "AdminPartnerDeleteViewTests",
    "AdminEmailSubscribersListViewTests",
    "AdminEmailSubscriberCreateViewTests",
    "AdminEmailSubscriberEditViewTests",
    "AdminEmailSubscriberDeleteViewTests",
    "AdminTestimonialListViewTests",
    "AdminTestimonialCreateViewTests",
    "AdminTestimonialUpdateViewTests",
    "AdminTestimonialDeleteViewTests",
    "AdminFAQListViewTests",
    "AdminFAQCreateViewTests",
    "AdminFAQUpdateViewTests",
    "AdminFAQDeleteViewTests",
    # Sitemaps
    "StaticViewSitemapTests",
    "PageSitemapTests",
    "ResourceSitemapTests",
    "ResourceTypeSitemapTests",
    "GradeSitemapTests",
    "LearningAreaSitemapTests",
    "AcademicSessionSitemapTests",
    "EducationLevelSitemapTests",
    "PartnerSitemapTests",
    "SitemapsRegistryTests",
    # Cache
    "CacheInvalidationTests",
    # Sanitization
    "SanitizationTests",
    # Email Subscribers Export CSV
    "AdminEmailSubscribersExportCSVViewTests",
    # Blog Comments
    "AdminBlogCommentListViewTests",
    "AdminBlogCommentUpdateViewTests",
    "AdminBlogCommentDeleteViewTests",
    # Backup & Restore Command Tests
    "ManualBackupCommandTest",
    "RestoreBackupCommandTest",
    # Health Check Test
    "HealthChecksTest",
    "CheckHealthCommandTest",
]
