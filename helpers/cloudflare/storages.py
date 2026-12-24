# helpers/cloudflare/storages.py

from storages.backends.s3 import S3Storage

import helpers.storages.mixins as mixins


class CloudflareStorage(S3Storage):
    pass


class StaticFileStorage(mixins.DefaultACLMixin, CloudflareStorage):
    """
    For staticfiles (CSS, JS, TinyMCE) - PUBLIC bucket
    """

    location = "static"
    default_acl = "public-read"
    querystring_auth = False

    def get_object_parameters(self, name):
        params = super().get_object_parameters(name)
        params["CacheControl"] = "public, max-age=31536000, immutable"
        return params


class MediaFileStorage(mixins.DefaultACLMixin, CloudflareStorage):
    """
    For public user uploads (escort photos, logos) - PUBLIC bucket at media.domain.extension
    """

    location = "media"
    default_acl = "public-read"
    querystring_auth = False

    def get_object_parameters(self, name):
        """Set long-lived immutable caching for public media"""
        params = super().get_object_parameters(name)
        params["CacheControl"] = "public, max-age=31536000, immutable"
        return params


class ProtectedMediaStorage(mixins.DefaultACLMixin, CloudflareStorage):
    """
    For sensitive user uploads - PRIVATE bucket with signed URLs
    """

    location = "protected"
    default_acl = "private"
    querystring_auth = True
