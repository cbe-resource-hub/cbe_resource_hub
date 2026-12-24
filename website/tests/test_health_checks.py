from django.test import TestCase
from django.urls import reverse


class HealthChecksTest(TestCase):
    databases = {
        "default",
    }

    def test_health_check_200(self):
        url = reverse("health_check")
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["status"], "healthy")
        self.assertIn("databases", data["checks"])
        self.assertIn("cache", data["checks"])

    def test_liveness_check_200(self):
        url = reverse("liveness")
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["status"], "alive")

    def test_readiness_check_200(self):
        url = reverse("readiness")
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertTrue(data["ready"])

    def test_celery_health_200_or_503(self):
        # Celery health might be 503 if workers are not running in test env
        url = reverse("celery_health")
        r = self.client.get(url)
        self.assertIn(r.status_code, [200, 503])
