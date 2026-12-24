from io import StringIO
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.test import TestCase


class CheckHealthCommandTest(TestCase):
    @patch("website.management.commands.check_health.Client.get")
    def test_check_health_healthy(self, mock_get):
        """Test the health check command when the endpoint is healthy."""
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "status": "healthy",
            "checks": {
                "db": {"healthy": True, "latency": "5ms"},
                "cache": {"healthy": True},
            },
        }
        mock_get.return_value = mock_response

        out = StringIO()
        call_command("check_health", stdout=out)
        output = out.getvalue()

        self.assertIn("Status: healthy", output)
        self.assertIn("db: healthy", output)
        self.assertIn("cache: healthy", output)

    @patch("website.management.commands.check_health.Client.get")
    @patch("sys.exit")
    def test_check_health_unhealthy_fail(self, mock_sys_exit, mock_get):
        """Test the health check command when the endpoint is unhealthy and fail_on_unhealthy is True."""
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "status": "unhealthy",
            "checks": {"db": {"healthy": False, "error": "Connection refused"}},
        }
        mock_get.return_value = mock_response

        out = StringIO()
        err = StringIO()
        call_command("check_health", fail_on_unhealthy=True, stdout=out, stderr=err)

        output = out.getvalue()
        self.assertIn("db: unhealthy", output)
        mock_sys_exit.assert_called_once_with(1)

    @patch(
        "website.management.commands.check_health.Client.get",
        side_effect=Exception("Timeout"),
    )
    @patch("sys.exit")
    def test_check_health_exception(self, mock_sys_exit, mock_get):
        """Test the health check command when an exception occurs."""
        out = StringIO()
        err = StringIO()
        call_command("check_health", fail_on_unhealthy=True, stdout=out, stderr=err)

        mock_sys_exit.assert_called_once_with(1)
