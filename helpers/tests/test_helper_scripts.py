import importlib.util
import json
import os
import sys
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

from django.conf import settings

BASE_DIR = str(settings.BASE_DIR)

# Load docker-health-check.py
spec_docker = importlib.util.spec_from_file_location(
    "docker_health_check", os.path.join(BASE_DIR, "docker-health-check.py")
)
docker_health_check = importlib.util.module_from_spec(spec_docker)
sys.modules["docker_health_check"] = docker_health_check
spec_docker.loader.exec_module(docker_health_check)

# Load req_test.py
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)
import req_test


class TestDockerHealthCheck:
    @patch("docker_health_check.urlopen")
    def test_health_check_success(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.read.return_value = json.dumps({"ready": True}).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_response

        assert docker_health_check.check_health() is True

    @patch("docker_health_check.urlopen")
    def test_health_check_not_ready(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.read.return_value = json.dumps({"ready": False}).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_response

        assert docker_health_check.check_health() is False

    @patch("docker_health_check.urlopen")
    def test_health_check_http_error(self, mock_urlopen):
        mock_urlopen.side_effect = HTTPError(
            url="http://localhost:8000/health/ready/",
            code=500,
            msg="Internal Server Error",
            hdrs={},
            fp=None,
        )

        assert docker_health_check.check_health() is False

    @patch("docker_health_check.urlopen")
    def test_health_check_url_error(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("Connection Refused")

        assert docker_health_check.check_health() is False


class TestReqTest:
    @patch("req_test.requests.get")
    def test_probe_success(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        result = req_test.probe("http://example.com", timeout=5)

        assert result.ok is True
        assert result.status_code == 200
        assert result.error is None

    @patch("req_test.requests.get")
    def test_probe_timeout(self, mock_get):
        mock_get.side_effect = req_test.Timeout("Request timed out")

        result = req_test.probe("http://example.com", timeout=5)

        assert result.ok is False
        assert result.status_code is None
        assert result.error == "Timeout"

    @patch("req_test.requests.get")
    def test_probe_connection_error(self, mock_get):
        mock_get.side_effect = req_test.ConnectionError("Connection failed")

        result = req_test.probe("http://example.com", timeout=5)

        assert result.ok is False
        assert result.status_code is None
        assert result.error == "ConnectionError"
