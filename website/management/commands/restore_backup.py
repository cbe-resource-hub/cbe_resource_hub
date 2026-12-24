"""
Restore database backup(s) from Cloudflare R2 (S3) or local storage.

Usage
─────
  # List all available backups
  python manage.py restore_backup --list

  # Restore the latest backup of the *default* database
  python manage.py restore_backup --latest

  # Restore the latest backup of the *analytics* database
  python manage.py restore_backup --latest --database analytics

  # Restore a specific file into the default database
  python manage.py restore_backup --file esc_main-2025-06-15_03-00-00.psql.gz

  # Restore a specific file into a named database
  python manage.py restore_backup --file analytics-2025-06-15_03-00-00.psql.gz --database analytics

Notes
─────
- Presigned-URL download is used for R2/S3 to avoid botocore checksum issues.
- Gzip detection is done by magic bytes (\\x1f\\x8b), not file extension.
- Every database declared in settings.DBBACKUP_DATABASES is supported.
- The command reads connection details from settings.DATABASES[alias], so
  no credentials need to be provided on the command line.
"""

import gzip
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Tuple

import boto3
import requests
from botocore.config import Config
from django.conf import settings
from django.core.management.base import BaseCommand

logger = logging.getLogger(__name__)

# Optional django-storages import (may not be installed in every environment).
try:
    from django.core.files.storage import storages as _dj_storages
    from storages.backends.s3boto3 import S3Boto3Storage

    _HAS_STORAGES = True
except Exception:
    _dj_storages = {}  # type: ignore[assignment]
    S3Boto3Storage = None  # type: ignore[assignment,misc]
    _HAS_STORAGES = False

# ---------------------------------------------------------------------------
# Valid backup file extensions (same list used in tasks.py)
# ---------------------------------------------------------------------------
_BACKUP_EXTS: Tuple[str, ...] = (
    ".psql",
    ".psql.gz",
    ".sql",
    ".sql.gz",
    ".dump",
    ".dump.gz",
)


# ---------------------------------------------------------------------------
# Storage-backend helpers
# ---------------------------------------------------------------------------


def _get_storage_backend() -> Tuple[str, Any]:
    """
    Detect and return ``(backend_type, backend_config)``.

    ``backend_type`` is one of:
        ``"django_storage"``  - a live ``django.core.files.storage`` object
        ``"s3_dict"``         - dict with S3/R2 credentials
        ``"local_dict"``      - dict with ``{"location": "/path/..."}``

    Raises ``RuntimeError`` when no ``dbbackup`` storage can be resolved.
    """
    # ── Try live django-storages object first ──────────────────────────────
    if _HAS_STORAGES:
        try:
            st = _dj_storages["dbbackup"]  # type: ignore[index]
            return "django_storage", st
        except Exception:
            pass

    # ── Fall back to reading settings.STORAGES["dbbackup"] directly ───────
    cfg: dict = getattr(settings, "STORAGES", {}).get("dbbackup") or {}
    if not cfg:
        raise RuntimeError(
            "No 'dbbackup' storage configured. "
            "Add STORAGES['dbbackup'] to your settings or install django-storages."
        )

    backend_path: str = cfg.get("BACKEND", "")
    opts: dict = cfg.get("OPTIONS", {}) or {}

    # S3 / R2 backend?
    if "s3boto3" in backend_path.lower() or "s3" in backend_path.lower():
        return "s3_dict", {
            "access_key": opts.get("access_key")
            or os.getenv("BACKUP_R2_ACCESS_KEY_ID"),
            "secret_key": opts.get("secret_key")
            or os.getenv("BACKUP_R2_SECRET_ACCESS_KEY"),
            "bucket_name": opts.get("bucket_name")
            or os.getenv("BACKUP_R2_BUCKET_NAME"),
            "endpoint_url": (
                opts.get("endpoint_url")
                or opts.get("endpoint")
                or os.getenv("BACKUP_R2_ENDPOINT")
            ),
            "region_name": opts.get("region_name") or os.getenv("BACKUP_R2_REGION"),
            "prefix": opts.get("location") or opts.get("prefix") or "",
        }

    # Local filesystem backend.
    location = (
        opts.get("location")
        or os.getenv("DBBACKUP_LOCAL_DIR")
        or str(Path(settings.BASE_DIR) / "backups")
    )
    return "local_dict", {"location": location}


def _build_s3_client(cfg: dict):
    """Create a boto3 S3 client from a credential dict."""
    botocore_cfg = Config(
        signature_version="s3v4",
        s3={
            "addressing_style": "path",
            # Disable checksum validation — R2 does not support all algorithms.
            "checksum_validation": False,
        },
    )
    client_args: dict = {
        "aws_access_key_id": cfg.get("access_key"),
        "aws_secret_access_key": cfg.get("secret_key"),
        "config": botocore_cfg,
    }
    if cfg.get("region_name"):
        client_args["region_name"] = cfg["region_name"]
    if cfg.get("endpoint_url"):
        client_args["endpoint_url"] = cfg["endpoint_url"]
    return boto3.client("s3", **client_args)


def _s3_key(prefix: str, filename: str) -> str:
    prefix = (prefix or "").strip().rstrip("/")
    return f"{prefix}/{filename}" if prefix else filename


def _is_gzip(path: Path) -> bool:
    """Detect gzip by magic bytes rather than extension."""
    try:
        with open(path, "rb") as fh:
            return fh.read(2) == b"\x1f\x8b"
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Download helpers — one function per backend type
# ---------------------------------------------------------------------------


def _download_from_django_storage(storage: Any, filename: str, dest: Path) -> None:
    """Download *filename* from a django-storage object to *dest*."""
    if S3Boto3Storage is not None and isinstance(storage, S3Boto3Storage):
        # Build an ad-hoc S3 config from the live storage instance so we can
        # use presigned URLs (avoids botocore checksum issues with R2).
        s3_cfg = {
            "access_key": getattr(storage, "access_key", None)
            or os.getenv("BACKUP_R2_ACCESS_KEY_ID"),
            "secret_key": getattr(storage, "secret_key", None)
            or os.getenv("BACKUP_R2_SECRET_ACCESS_KEY"),
            "bucket_name": getattr(storage, "bucket_name", None)
            or os.getenv("BACKUP_R2_BUCKET_NAME"),
            "endpoint_url": getattr(storage, "endpoint_url", None)
            or os.getenv("BACKUP_R2_ENDPOINT"),
            "region_name": getattr(storage, "region_name", None),
            "prefix": getattr(storage, "location", "") or "",
        }
        bucket = s3_cfg["bucket_name"]
        key = _s3_key(s3_cfg["prefix"], filename)
        _download_via_presigned(s3_cfg, bucket, key, dest)
        return

    # Generic django storage — open() should work.
    tried: list[str] = [filename]
    loc = getattr(storage, "location", "") or ""
    if loc and not filename.startswith(loc):
        alt = f"{loc.rstrip('/')}/{filename}"
        tried.append(alt)
    else:
        alt = filename

    for key in tried:
        try:
            with storage.open(key, "rb") as remote, open(dest, "wb") as out:
                shutil.copyfileobj(remote, out)
            return
        except Exception:
            continue

    raise RuntimeError(
        f"Failed to download '{filename}' via django storage (tried: {tried})."
    )


def _download_via_presigned(s3_cfg: dict, bucket: str, key: str, dest: Path) -> None:
    """Download from S3/R2 using a presigned URL (no checksum issues)."""
    client = _build_s3_client(s3_cfg)
    try:
        url = client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=3600,
        )
        with requests.get(url, stream=True, timeout=300) as resp:
            resp.raise_for_status()
            with open(dest, "wb") as out:
                for chunk in resp.iter_content(chunk_size=65536):
                    if chunk:
                        out.write(chunk)
    except requests.exceptions.HTTPError as exc:
        # Fallback: direct get_object.
        logger.warning("Presigned URL failed (%s), falling back to get_object.", exc)
        try:
            obj = client.get_object(Bucket=bucket, Key=key)
            dest.write_bytes(obj["Body"].read())
        except Exception as exc2:
            raise RuntimeError(
                f"S3 download failed via presigned URL ({exc}) "
                f"and direct get_object ({exc2})."
            ) from exc2


def _download_from_s3_dict(cfg: dict, filename: str, dest: Path) -> None:
    bucket = cfg["bucket_name"]
    key = _s3_key(cfg.get("prefix") or "", filename)
    _download_via_presigned(cfg, bucket, key, dest)


def _download_from_local(location: str, filename: str, dest: Path) -> None:
    src = Path(location) / filename
    if not src.exists():
        raise FileNotFoundError(f"Local backup file not found: {src}")
    shutil.copy(src, dest)


# ---------------------------------------------------------------------------
# Listing helpers
# ---------------------------------------------------------------------------


def _list_from_django_storage(storage: Any) -> list[Tuple[str, int, str]]:
    """Return list of (name, size_bytes, modified_str) for backup files."""
    _dirs, files = storage.listdir("")
    result = []
    for fn in files:
        if not fn.endswith(_BACKUP_EXTS):
            continue
        try:
            size = storage.size(fn) or 0
        except Exception:
            size = 0
        try:
            mod = storage.get_modified_time(fn)
            mod_str = mod.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            mod_str = "unknown"
        result.append((fn, size, mod_str))
    return sorted(result, reverse=True)


def _list_from_s3(cfg: dict) -> list[Tuple[str, int, str]]:
    client = _build_s3_client(cfg)
    paginator = client.get_paginator("list_objects_v2")
    result = []
    for page in paginator.paginate(
        Bucket=cfg["bucket_name"], Prefix=cfg.get("prefix") or ""
    ):
        for obj in page.get("Contents", []):
            name = obj["Key"].split("/")[-1]
            if not name.endswith(_BACKUP_EXTS):
                continue
            size = obj.get("Size") or 0
            mod = obj.get("LastModified")
            mod_str = mod.strftime("%Y-%m-%d %H:%M:%S") if mod else "unknown"
            result.append((name, size, mod_str))
    return sorted(result, reverse=True)


def _list_from_local(location: str) -> list[Tuple[str, int, str]]:
    p = Path(location)
    if not p.exists():
        return []
    files = [f for f in p.iterdir() if f.is_file() and f.name.endswith(_BACKUP_EXTS)]
    return [(f.name, f.stat().st_size, "") for f in sorted(files, reverse=True)]


# ---------------------------------------------------------------------------
# psql restore
# ---------------------------------------------------------------------------


def _restore_with_psql(sql_file: Path, alias: str) -> Tuple[bool, str]:
    """
    Restore *sql_file* into the database described by settings.DATABASES[alias].

    Returns ``(success: bool, message: str)``.
    """
    db = settings.DATABASES.get(alias)
    if not db:
        return False, f"No database settings found for alias '{alias}'."

    cmd = [
        "psql",
        "-h",
        db.get("HOST") or "localhost",
        "-p",
        str(db.get("PORT") or 5432),
        "-U",
        db.get("USER") or "",
        "-d",
        db.get("NAME") or "",
        "-f",
        str(sql_file),
    ]
    env = os.environ.copy()
    env["PGPASSWORD"] = db.get("PASSWORD") or env.get("PGPASSWORD", "")

    proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        return False, proc.stderr
    return True, "OK"


# ---------------------------------------------------------------------------
# Management command
# ---------------------------------------------------------------------------


class Command(BaseCommand):
    help = (
        "Restore a database from Cloudflare R2 (S3) or local storage. "
        "Use --database to target a specific alias (default: 'default')."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--list",
            action="store_true",
            help="List available backup files.",
        )
        parser.add_argument(
            "--latest",
            action="store_true",
            help="Restore the most recent backup.",
        )
        parser.add_argument(
            "--file",
            metavar="FILENAME",
            help="Restore a specific backup file by name.",
        )
        parser.add_argument(
            "--database",
            metavar="ALIAS",
            default="default",
            help=(
                "Django database alias to restore into "
                "(default: 'default'). "
                "Must exist in settings.DATABASES."
            ),
        )

    # ------------------------------------------------------------------
    def handle(self, *args, **options):
        # Validate the --database alias early.
        alias = options["database"]
        if alias not in settings.DATABASES:
            self.stderr.write(
                self.style.ERROR(
                    f"Database alias '{alias}' not found in settings.DATABASES. "
                    f"Available: {', '.join(settings.DATABASES.keys())}"
                )
            )
            return

        try:
            backend_type, backend = _get_storage_backend()
        except Exception as exc:
            self.stderr.write(self.style.ERROR(f"Storage configuration error: {exc}"))
            logger.exception("Storage config error")
            return

        if options["list"]:
            self._list(backend_type, backend)
            return
        if options["latest"]:
            self._restore_latest(backend_type, backend, alias)
            return
        if options["file"]:
            self._restore_file(backend_type, backend, options["file"], alias)
            return

        self.stdout.write(
            self.style.WARNING("Specify --list, --latest, or --file FILENAME.")
        )

    # ------------------------------------------------------------------
    # List
    # ------------------------------------------------------------------
    def _list(self, backend_type: str, backend: Any) -> None:
        self.stdout.write(self.style.WARNING("Fetching backup list …"))
        try:
            if backend_type == "django_storage":
                entries = _list_from_django_storage(backend)
            elif backend_type == "s3_dict":
                entries = _list_from_s3(backend)
            else:
                entries = _list_from_local(backend["location"])

            if not entries:
                self.stdout.write(self.style.WARNING("No backup files found."))
                return

            for idx, (name, size, mod_str) in enumerate(entries, 1):
                size_mb = size / (1024 * 1024)
                line = f"{idx}. {name}  [{size_mb:.2f} MB]"
                if mod_str:
                    line += f"  modified: {mod_str}"
                self.stdout.write(line)
        except Exception as exc:
            self.stderr.write(self.style.ERROR(f"List failed: {exc}"))
            logger.exception("List backups error")

    # ------------------------------------------------------------------
    # Latest
    # ------------------------------------------------------------------
    def _restore_latest(self, backend_type: str, backend: Any, alias: str) -> None:
        self.stdout.write(self.style.WARNING(f"Finding latest backup for '{alias}' …"))
        try:
            if backend_type == "django_storage":
                entries = _list_from_django_storage(backend)
            elif backend_type == "s3_dict":
                entries = _list_from_s3(backend)
            else:
                entries = _list_from_local(backend["location"])

            # Filter backups that belong to the requested alias.
            # Backup filenames follow the pattern: {alias}-{datetime}.psql.gz
            alias_prefix = f"{alias}-"
            entries = [e for e in entries if e[0].startswith(alias_prefix)]

            if not entries:
                self.stdout.write(
                    self.style.ERROR(f"No backup files found for '{alias}'.")
                )
                return

            latest_name = entries[0][0]
            self.stdout.write(self.style.SUCCESS(f"Latest backup: {latest_name}"))
            confirm = input(
                f"\nThis will OVERWRITE the '{alias}' database. "
                "Type 'yes' to continue: "
            )
            if confirm.strip().lower() != "yes":
                self.stdout.write(self.style.WARNING("Restore cancelled."))
                return

            self._restore_file(backend_type, backend, latest_name, alias)

        except Exception as exc:
            self.stderr.write(self.style.ERROR(f"Failed to find latest backup: {exc}"))
            logger.exception("Restore latest error")

    # ------------------------------------------------------------------
    # Specific file
    # ------------------------------------------------------------------
    def _restore_file(
        self, backend_type: str, backend: Any, filename: str, alias: str
    ) -> None:
        self.stdout.write(
            self.style.WARNING(f"Restoring '{filename}' → database alias '{alias}' …")
        )
        tmpdir = Path(tempfile.mkdtemp(prefix="dbrestore_"))
        local_path = tmpdir / filename

        try:
            # ── Download ───────────────────────────────────────────────────
            self.stdout.write("  Downloading backup file …")
            if backend_type == "django_storage":
                _download_from_django_storage(backend, filename, local_path)
            elif backend_type == "s3_dict":
                _download_from_s3_dict(backend, filename, local_path)
            elif backend_type == "local_dict":
                _download_from_local(backend["location"], filename, local_path)
            else:
                raise RuntimeError(f"Unsupported backend type: {backend_type!r}")

            self.stdout.write(
                f"  Downloaded {local_path.stat().st_size / 1024:.1f} KB."
            )

            # ── Decompress if gzipped ──────────────────────────────────────
            if _is_gzip(local_path):
                self.stdout.write("  Detected gzip — decompressing …")
                decompressed = tmpdir / filename.removesuffix(".gz")
                with (
                    gzip.open(local_path, "rb") as gz_in,
                    open(decompressed, "wb") as out,
                ):
                    shutil.copyfileobj(gz_in, out)
                local_path.unlink(missing_ok=True)
                sql_file = decompressed
            else:
                self.stdout.write("  File is not gzipped — treating as plain SQL.")
                sql_file = local_path

            # ── Restore ───────────────────────────────────────────────────
            self.stdout.write(
                self.style.WARNING(f"  Running psql restore into '{alias}' database …")
            )
            ok, msg = _restore_with_psql(sql_file, alias)
            if ok:
                self.stdout.write(
                    self.style.SUCCESS("✓ Database restored successfully.")
                )
            else:
                self.stderr.write(self.style.ERROR(f"✗ Restore failed:\n{msg}"))
                logger.error("psql restore failed for alias '%s': %s", alias, msg)

        except FileNotFoundError as exc:
            self.stderr.write(self.style.ERROR(str(exc)))
            logger.error("Restore file not found: %s", exc)
        except Exception as exc:
            self.stderr.write(self.style.ERROR(f"Restore failed: {exc}"))
            logger.exception(
                "Restore error for file '%s' into alias '%s'", filename, alias
            )
        finally:
            # Always clean up the temp directory.
            try:
                shutil.rmtree(tmpdir, ignore_errors=True)
            except Exception:
                pass
