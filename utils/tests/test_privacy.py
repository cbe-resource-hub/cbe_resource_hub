from django.test import TestCase, override_settings

from utils.privacy import pseudonymize, redact_email


class PrivacyHelpersTest(TestCase):
    def test_pseudonymize_is_stable_and_not_raw(self):
        first = pseudonymize("person@example.com")
        second = pseudonymize("person@example.com")
        self.assertEqual(first, second)
        self.assertNotIn("person@example.com", first)
        self.assertEqual(len(first), 12)

    def test_pseudonymize_handles_none(self):
        self.assertEqual(pseudonymize(None), "unknown")

    @override_settings(SECRET_KEY="test-secret-key")
    def test_redact_email_hides_address(self):
        redacted = redact_email("Person@Example.com")
        self.assertTrue(redacted.startswith("email:"))
        self.assertNotIn("Person@Example.com", redacted)
        self.assertNotIn("person@example.com", redacted)
