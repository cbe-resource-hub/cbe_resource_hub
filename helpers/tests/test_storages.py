import pytest

from helpers.cloudflare.storages import (
    MediaFileStorage,
    ProtectedMediaStorage,
    StaticFileStorage,
)
from helpers.storages.mixins import DefaultACLMixin


class DummyBaseStorage:
    def get_default_settings(self):
        return {}


class DummyStorage(DefaultACLMixin, DummyBaseStorage):
    pass


class TestDefaultACLMixin:
    def test_valid_default_acl(self):
        """Test with valid default ACL."""
        storage = DummyStorage()
        storage.default_acl = "public-read"

        settings = storage.get_default_settings()
        assert settings["default_acl"] == "public-read"

    def test_invalid_default_acl(self):
        """Test with invalid default ACL."""
        storage = DummyStorage()
        storage.default_acl = "invalid-acl"

        with pytest.raises(
            Exception, match='The default_acl of "invalid-acl" is invalid'
        ):
            storage.get_default_settings()

    def test_none_default_acl(self):
        """Test with None default ACL."""
        storage = DummyStorage()
        storage.default_acl = None

        settings = storage.get_default_settings()
        assert settings["default_acl"] is None


class TestCloudflareStorages:
    def test_static_file_storage(self):
        storage = StaticFileStorage()
        assert storage.location == "static"
        assert storage.default_acl == "public-read"
        assert storage.querystring_auth is False

        # Test object parameters
        params = storage.get_object_parameters("test.css")
        assert "CacheControl" in params
        assert "public" in params["CacheControl"]

    def test_media_file_storage(self):
        storage = MediaFileStorage()
        assert storage.location == "media"
        assert storage.default_acl == "public-read"
        assert storage.querystring_auth is False

        # Test object parameters
        params = storage.get_object_parameters("test.jpg")
        assert "CacheControl" in params
        assert "public" in params["CacheControl"]

    def test_protected_media_storage(self):
        storage = ProtectedMediaStorage()
        assert storage.location == "protected"
        assert storage.default_acl == "private"
        assert storage.querystring_auth is True
