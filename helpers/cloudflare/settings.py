# helpers/cloudflare/settings.py

import logging
import os

logger = logging.getLogger(__name__)

# ============ PRIVATE BUCKET (for sensitive/user uploads) ============
private_bucket = os.getenv("CLOUDFLARE_R2_PRIVATE_BUCKET") or os.getenv(
    "CLOUDFLARE_R2_BUCKET"
)
private_endpoint = os.getenv("CLOUDFLARE_R2_PRIVATE_BUCKET_ENDPOINT") or os.getenv(
    "CLOUDFLARE_R2_BUCKET_ENDPOINT"
)
private_access_key = os.getenv("CLOUDFLARE_R2_PRIVATE_ACCESS_KEY") or os.getenv(
    "CLOUDFLARE_R2_ACCESS_KEY"
)
private_secret_key = os.getenv("CLOUDFLARE_R2_PRIVATE_SECRET_KEY") or os.getenv(
    "CLOUDFLARE_R2_SECRET_KEY"
)

# ============ PUBLIC BUCKET (for static files/TinyMCE) ============
public_static_bucket = os.getenv("CLOUDFLARE_R2_PUBLIC_STATIC_BUCKET") or os.getenv(
    "CLOUDFLARE_R2_PUBLIC_BUCKET"
)
public_static_endpoint = os.getenv(
    "CLOUDFLARE_R2_PUBLIC_STATIC_BUCKET_ENDPOINT"
) or os.getenv("CLOUDFLARE_R2_PUBLIC_BUCKET_ENDPOINT")
public_static_access_key = os.getenv(
    "CLOUDFLARE_R2_PUBLIC_STATIC_ACCESS_KEY"
) or os.getenv("CLOUDFLARE_R2_PUBLIC_ACCESS_KEY")
public_static_secret_key = os.getenv(
    "CLOUDFLARE_R2_PUBLIC_STATIC_SECRET_KEY"
) or os.getenv("CLOUDFLARE_R2_PUBLIC_SECRET_KEY")
public_static_custom_domain = os.getenv(
    "CLOUDFLARE_R2_PUBLIC_STATIC_CUSTOM_DOMAIN"
) or os.getenv("CLOUDFLARE_R2_PUBLIC_CUSTOM_DOMAIN")

# ============ PUBLIC MEDIA BUCKET CONFIG (media.domain.extension) ============
public_media_bucket = os.getenv("CLOUDFLARE_R2_PUBLIC_MEDIA_BUCKET")
public_media_endpoint = os.getenv("CLOUDFLARE_R2_PUBLIC_MEDIA_BUCKET_ENDPOINT")
public_media_access_key = os.getenv("CLOUDFLARE_R2_PUBLIC_MEDIA_ACCESS_KEY")
public_media_secret_key = os.getenv("CLOUDFLARE_R2_PUBLIC_MEDIA_SECRET_KEY")
public_media_custom_domain = os.getenv("CLOUDFLARE_R2_PUBLIC_MEDIA_CUSTOM_DOMAIN")

# ============ PRIVATE BUCKET CONFIG ============

CLOUDFLARE_R2_PROTECTED_CONFIG_OPTIONS = {}

if all(
    [
        private_bucket,
        private_endpoint,
        private_access_key,
        private_secret_key,
    ]
):
    # Sensitive protected uploads (ID cards, verification selfies) - PRIVATE bucket with signed URLs
    CLOUDFLARE_R2_PROTECTED_CONFIG_OPTIONS = {
        "bucket_name": private_bucket,
        "signature_version": "s3v4",
        "endpoint_url": private_endpoint,
        "access_key": private_access_key,
        "secret_key": private_secret_key,
        "default_acl": "private",
        "querystring_auth": True,
        "querystring_expire": 3600,
    }

else:
    missing = []
    # Check if private bucket is configured
    if not private_bucket:
        missing.append("CLOUDFLARE_R2_PRIVATE_BUCKET")
    if not private_endpoint:
        missing.append("CLOUDFLARE_R2_PRIVATE_BUCKET_ENDPOINT")
    if not private_access_key:
        missing.append("CLOUDFLARE_R2_PRIVATE_ACCESS_KEY")
    if not private_secret_key:
        missing.append("CLOUDFLARE_R2_PRIVATE_SECRET_KEY")
    logger.warning(f"Private R2 bucket not configured. Missing: {', '.join(missing)}")


# ============ PUBLIC MEDIA BUCKET CONFIG ============
CLOUDFLARE_R2_PUBLIC_MEDIA_CONFIG_OPTIONS = {}

if all(
    [
        public_media_bucket,
        public_media_endpoint,
        public_media_access_key,
        public_media_secret_key,
    ]
):
    config = {
        "bucket_name": public_media_bucket,
        "signature_version": "s3v4",
        "endpoint_url": public_media_endpoint,
        "access_key": public_media_access_key,
        "secret_key": public_media_secret_key,
        "default_acl": "public-read",
        "querystring_auth": False,  # No signed URLs needed
    }
    if public_media_custom_domain:
        config["custom_domain"] = public_media_custom_domain
        logger.info(
            f"✓ Public R2 media bucket configured with custom domain: {public_media_custom_domain}"
        )
    CLOUDFLARE_R2_PUBLIC_MEDIA_CONFIG_OPTIONS = config
else:
    missing = []
    if not public_media_bucket:
        missing.append("CLOUDFLARE_R2_PUBLIC_MEDIA_BUCKET")
    if not public_media_endpoint:
        missing.append("CLOUDFLARE_R2_PUBLIC_MEDIA_BUCKET_ENDPOINT")
    if not public_media_access_key:
        missing.append("CLOUDFLARE_R2_PUBLIC_MEDIA_ACCESS_KEY")
    if not public_media_secret_key:
        missing.append("CLOUDFLARE_R2_PUBLIC_MEDIA_SECRET_KEY")
    logger.warning(
        f"Public R2 media bucket not configured. Missing: {', '.join(missing)}"
    )


# ============ PUBLIC STATIC BUCKET CONFIG ============
CLOUDFLARE_R2_PUBLIC_STATIC_CONFIG_OPTIONS = {}

if all(
    [
        public_static_bucket,
        public_static_endpoint,
        public_static_access_key,
        public_static_secret_key,
    ]
):
    config = {
        "bucket_name": public_static_bucket,
        "signature_version": "s3v4",
        "endpoint_url": public_static_endpoint,
        "access_key": public_static_access_key,
        "secret_key": public_static_secret_key,
        "default_acl": "public-read",
        "querystring_auth": False,  # No signed URLs needed
    }

    # ← CRITICAL: Use custom_domain to override URL generation
    if public_static_custom_domain:
        config["custom_domain"] = public_static_custom_domain
        logger.info(
            f"✓ Public R2 static bucket configured with custom domain: {public_static_custom_domain}"
        )

    CLOUDFLARE_R2_PUBLIC_STATIC_CONFIG_OPTIONS = config
else:
    missing = []
    if not public_static_bucket:
        missing.append("CLOUDFLARE_R2_PUBLIC_STATIC_BUCKET")
    if not public_static_endpoint:
        missing.append("CLOUDFLARE_R2_PUBLIC_STATIC_BUCKET_ENDPOINT")
    if not public_static_access_key:
        missing.append("CLOUDFLARE_R2_PUBLIC_STATIC_ACCESS_KEY")
    if not public_static_secret_key:
        missing.append("CLOUDFLARE_R2_PUBLIC_STATIC_SECRET_KEY")
    logger.warning(f"Public R2 bucket not configured. Missing: {', '.join(missing)}")
