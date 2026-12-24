"""
website/tasks.py
────────────────
Celery tasks: database backup, cleanup, health-checking, and worker ping.

Multi-database support
──────────────────────
All backup tasks automatically respect ``settings.DBBACKUP_DATABASES``.
Adding a new database to ``DATABASES`` + ``DBBACKUP_DATABASES`` in settings
is the only change needed to include it in every scheduled backup run.

"""

import logging
from datetime import UTC, datetime, timedelta

import requests
from celery import shared_task
from django.conf import settings
from django.core.management import call_command
from django.utils import timezone

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _backup_db_aliases() -> list[str]:
    """Return the list of database aliases to back up."""
    return list(getattr(settings, "DBBACKUP_DATABASES", ["default"]))


def _get_dbbackup_storage():
    """Return the primary (R2) dbbackup storage backend."""
    from django.core.files.storage import storages

    return storages["dbbackup"]


_BACKUP_EXTENSIONS = (".psql.gz", ".psql", ".sql.gz", ".sql", ".dump.gz", ".dump")

_METADATA_SUFFIX = ".metadata"


def _find_latest_backup_files(
    storage, db_alias: str, within_minutes: int = 20
) -> list[str]:
    """
    Return all files belonging to the most recent backup for *db_alias*
    written within the last *within_minutes* minutes.

    Returns a list that contains:
      - the primary dump file  (e.g. ``default-2026-07-10_10-58-41.psql.gz``)
      - its .metadata sidecar  (e.g. ``default-2026-07-10_10-58-41.psql.gz.metadata``)

    Only dump files (matching _BACKUP_EXTENSIONS) are used to find the
    latest candidate — metadata files are then collected as a bonus.
    Returns [] if nothing is found.
    """
    try:
        _dirs, files = storage.listdir("")
        cutoff = timezone.now() - timedelta(minutes=within_minutes)

        # ── 1. Find the latest *dump* file for this alias ─────────────────
        dump_candidates: list[tuple] = []
        for fname in files:
            if not fname.startswith(db_alias + "-"):
                continue
            if fname.endswith(_METADATA_SUFFIX):
                continue  # skip sidecars in this pass
            if not any(fname.endswith(ext) for ext in _BACKUP_EXTENSIONS):
                continue
            try:
                mtime = storage.get_modified_time(fname)
                if mtime >= cutoff:
                    dump_candidates.append((mtime, fname))
            except Exception:
                continue

        if not dump_candidates:
            logger.warning(
                "No recent dump file found for alias '%s' within %d min.",
                db_alias,
                within_minutes,
            )
            return []

        dump_candidates.sort(key=lambda x: x[0], reverse=True)
        latest_dump = dump_candidates[0][1]

        # ── 2. Collect the matching metadata sidecar if it exists ─────────
        result = [latest_dump]
        metadata_name = latest_dump + _METADATA_SUFFIX
        if metadata_name in files:
            result.append(metadata_name)

        logger.debug(
            "Found %d file(s) for alias '%s': %s",
            len(result),
            db_alias,
            result,
        )
        return result

    except Exception as exc:
        logger.error("Error locating backup files for alias '%s': %s", db_alias, exc)
        return []


def _backup_single_alias(alias: str, compress: bool = True) -> dict:
    """
    Run django-dbbackup for a single database alias (primary → R2).
    Returns a dict with ``alias``, ``status`` (``"ok"`` / ``"error"``).
    """
    try:
        cmd_args = ["--noinput", "--database", alias]
        if compress:
            cmd_args.append("--compress")
        call_command("dbbackup", *cmd_args, verbosity=1)
        logger.info("Primary backup of database '%s' succeeded (R2).", alias)
        return {"alias": alias, "status": "ok"}
    except Exception as exc:
        logger.error(
            "Primary backup of database '%s' failed: %s", alias, exc, exc_info=True
        )
        return {"alias": alias, "status": "error", "error": str(exc)}


# ---------------------------------------------------------------------------
# Public tasks
# ---------------------------------------------------------------------------


@shared_task(bind=True, max_retries=3, default_retry_delay=300)
def backup_database(self, backup_type: str = "daily"):
    """
    Back up **all** databases listed in ``settings.DBBACKUP_DATABASES``.

    Args:
        backup_type: ``"daily"``, ``"weekly"``, or ``"manual"`` — log messages only.

    Returns:
        ``{"status": "success"|"partial"|"failed", "databases": [...], ...}``
    """
    from notifications.tasks import send_system_task_notification

    start_time = timezone.now()
    aliases = _backup_db_aliases()
    logger.info("Starting %s backup for databases: %s", backup_type, ", ".join(aliases))

    results = []
    for alias in aliases:
        # ── Primary backup to R2 ──────────────────────────────────────────
        primary_result = _backup_single_alias(alias)
        entry = {
            **primary_result,
            "r2_status": primary_result["status"],
            "b2_status": "skipped",
        }

        results.append(entry)

    duration = (timezone.now() - start_time).total_seconds()

    failed = [r for r in results if r["r2_status"] != "ok"]
    succeeded = [r for r in results if r["r2_status"] == "ok"]

    if not failed:
        overall = "success"
    elif not succeeded:
        overall = "failed"
    else:
        overall = "partial"

    log_fn = logger.info if overall == "success" else logger.warning
    log_fn(
        "%s backup %s in %.2fs — R2: ok=%d failed=%d .",
        backup_type.capitalize(),
        overall,
        duration,
        len(succeeded),
        len(failed),
    )

    result = {
        "status": overall,
        "backup_type": backup_type,
        "duration": duration,
        "timestamp": start_time.isoformat(),
        "databases": results,
    }

    # Notify admins — fire-and-forget.
    is_success = overall != "failed"
    status_message = (
        f"{backup_type.capitalize()} backup {overall} in {duration:.1f}s — "
        f"R2: {len(succeeded)} ok, {len(failed)} failed."
    )
    send_system_task_notification.delay(
        task_name=f"Database Backup ({backup_type.capitalize()})",
        status_message=status_message,
        details={
            "Backup Type": backup_type,
            "Duration (s)": f"{duration:.2f}",
            "R2 OK": ", ".join(r["alias"] for r in succeeded) or "none",
            "R2 Failed": ", ".join(r["alias"] for r in failed) or "none",
        },
        is_success=is_success,
    )

    # Retry only if ALL primary (R2) backups failed.
    if overall == "failed":
        raise self.retry(
            exc=RuntimeError(f"All primary R2 database backups failed: {failed}"),
            countdown=min(300 * (2**self.request.retries), 3600),
        )

    return result


@shared_task(bind=True, max_retries=2, default_retry_delay=600)
def cleanup_old_backups(self, keep_days: int = 90):
    """
    Delete backup files older than *keep_days* from the configured storage.

    Uses ``storages["dbbackup"]`` (django-storages / django.core.files.storage).
    """
    from notifications.tasks import send_system_task_notification

    try:
        logger.info("Starting cleanup of backups older than %d days.", keep_days)

        storage = _get_dbbackup_storage()
        _dirs, files = storage.listdir("")

        backup_extensions = (
            ".psql",
            ".psql.gz",
            ".sql",
            ".sql.gz",
            ".dump",
            ".dump.gz",
        )

        now = timezone.now()
        deleted: list[str] = []
        kept: list[str] = []

        for file_name in files:
            if not file_name.endswith(backup_extensions):
                continue

            try:
                modified = storage.get_modified_time(file_name)
            except Exception:
                # Cannot determine age — keep it safe.
                kept.append(file_name)
                continue

            if (now - modified).days > keep_days:
                try:
                    storage.delete(file_name)
                    deleted.append(file_name)
                    logger.debug("Deleted old backup: %s", file_name)
                except Exception as exc:
                    logger.error("Failed to delete %s: %s", file_name, exc)
                    kept.append(file_name)
            else:
                kept.append(file_name)

        logger.info("Backup cleanup done. deleted=%d kept=%d", len(deleted), len(kept))

        send_system_task_notification.delay(
            task_name="Backup Cleanup",
            status_message=f"Cleanup complete — {len(deleted)} file(s) deleted, {len(kept)} kept.",
            details={
                "Keep Days": str(keep_days),
                "Deleted": str(len(deleted)),
                "Kept": str(len(kept)),
            },
            is_success=True,
        )

        return {
            "status": "success",
            "deleted": deleted,
            "kept": kept,
            "timestamp": timezone.now().isoformat(),
        }

    except Exception as exc:
        logger.error("Backup cleanup failed: %s", exc, exc_info=True)
        send_system_task_notification.delay(
            task_name="Backup Cleanup",
            status_message=f"Cleanup failed: {exc}",
            is_success=False,
        )
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=300)
def weekly_full_backup(self):
    """
    Kick off a weekly backup asynchronously via the main backup task.
    """
    return backup_database.apply_async(
        kwargs={"backup_type": "weekly"},
        expires=3600,
    )


@shared_task
def test_backup_configuration():
    """
    Smoke-test the backup system without writing any real backup.

    Checks:
    - R2 / storage bucket is reachable and listable.
    - Every database alias in ``DBBACKUP_DATABASES`` responds to a trivial
      ``SELECT 1`` query.

    Returns a detailed dict so the management command can display results.
    """
    from django.db import connections  # noqa: PLC0415

    try:
        logger.info("Testing backup configuration …")

        # ── Storage check ──────────────────────────────────────────────────
        storage = _get_dbbackup_storage()
        try:
            storage.listdir("")
            storage_ok = True
            storage_error = None
            logger.info("✓ Storage backend is reachable.")
        except Exception as exc:
            storage_ok = False
            storage_error = str(exc)
            logger.error("✗ Storage backend unreachable: %s", exc)

        # ── Database checks ────────────────────────────────────────────────
        aliases = _backup_db_aliases()
        db_results: list[dict] = []
        for alias in aliases:
            try:
                with connections[alias].cursor() as cur:
                    cur.execute("SELECT 1")
                db_results.append({"alias": alias, "status": "ok"})
                logger.info("✓ Database '%s' connection successful.", alias)
            except Exception as exc:
                db_results.append(
                    {"alias": alias, "status": "error", "error": str(exc)}
                )
                logger.error("✗ Database '%s' connection failed: %s", alias, exc)

        all_ok = storage_ok and all(r["status"] == "ok" for r in db_results)

        return {
            "status": "success" if all_ok else "failed",
            "storage_ok": storage_ok,
            "storage_error": storage_error,
            "databases": db_results,
            "timestamp": timezone.now().isoformat(),
        }

    except Exception as exc:
        logger.error("Configuration test failed: %s", exc, exc_info=True)
        return {
            "status": "failed",
            "error": str(exc),
            "timestamp": timezone.now().isoformat(),
        }


@shared_task
def backup_health_check():
    """
    Verify that the most recent backup was created within the last 36 hours.
    Logs a warning (and emails admins) if it is stale or missing.
    """
    from notifications.tasks import send_system_task_notification

    try:
        storage = _get_dbbackup_storage()
        _dirs, files = storage.listdir("")

        backup_extensions = (
            ".psql",
            ".psql.gz",
            ".sql",
            ".sql.gz",
            ".dump",
            ".dump.gz",
        )
        backup_files = [f for f in files if f.endswith(backup_extensions)]

        if not backup_files:
            logger.warning("No backup files found in storage.")
            send_system_task_notification.delay(
                task_name="Backup Health Check",
                status_message="No backup files found in storage.",
                is_success=False,
            )
            return {
                "status": "warning",
                "message": "No backups found",
                "timestamp": timezone.now().isoformat(),
            }

        latest = sorted(backup_files, reverse=True)[0]

        try:
            modified = storage.get_modified_time(latest)
            hours_ago = (timezone.now() - modified).total_seconds() / 3600

            if hours_ago > 36:
                logger.warning(
                    "Last backup '%s' is %.1f hours old — expected ≤36 h.",
                    latest,
                    hours_ago,
                )
                send_system_task_notification.delay(
                    task_name="Backup Health Check",
                    status_message=f"Stale backup: last backup is {hours_ago:.1f} hours old (expected ≤36 h).",
                    details={
                        "Latest Backup": latest,
                        "Hours Since Backup": f"{hours_ago:.1f}",
                        "Total Backups": str(len(backup_files)),
                    },
                    is_success=False,
                )
                return {
                    "status": "warning",
                    "message": f"Last backup is {hours_ago:.1f} hours old",
                    "latest_backup": latest,
                    "hours_since_backup": hours_ago,
                    "total_backups": len(backup_files),
                    "timestamp": timezone.now().isoformat(),
                }

            logger.info(
                "Backup system healthy. Latest: %s (%.1f h ago).", latest, hours_ago
            )
            return {
                "status": "healthy",
                "message": f"Last backup {hours_ago:.1f} hours ago",
                "latest_backup": latest,
                "hours_since_backup": hours_ago,
                "total_backups": len(backup_files),
                "timestamp": timezone.now().isoformat(),
            }

        except Exception as exc:
            logger.warning("Could not determine backup age: %s", exc)
            return {
                "status": "warning",
                "message": f"Found {len(backup_files)} backups but could not verify dates",
                "latest_backup": latest,
                "total_backups": len(backup_files),
                "timestamp": timezone.now().isoformat(),
            }

    except Exception as exc:
        logger.error("Backup health check failed: %s", exc, exc_info=True)
        return {
            "status": "failed",
            "error": str(exc),
            "timestamp": timezone.now().isoformat(),
        }


# ---------------------------------------------------------------------------
# Application health tasks (unrelated to backups)
# ---------------------------------------------------------------------------


@shared_task(
    bind=True,
    autoretry_for=(requests.RequestException,),
    retry_kwargs={"max_retries": 3, "countdown": 30},
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
)
def health_check_task(self):
    """
    Periodic HTTP health check that calls the site's ``/health/`` endpoint.
    """
    try:
        site_url = settings.SITE_URL.rstrip("/")
        url = f"{site_url}/health/"
        logger.info("Starting health check for: %s", url)

        response = requests.get(url, timeout=45)
        response.raise_for_status()

        data = response.json()
        timestamp = datetime.now(UTC).isoformat()

        if data.get("status") == "healthy":
            logger.info(
                "Health check passed at %s. checks=%s",
                timestamp,
                data.get("checks", {}),
            )
        else:
            logger.warning(
                "Health check degraded at %s. status=%s checks=%s",
                timestamp,
                data.get("status"),
                data.get("checks", {}),
            )

        return {
            "success": True,
            "timestamp": timestamp,
            "status": data.get("status"),
            "checks": data.get("checks", {}),
        }

    except requests.Timeout:
        logger.error("Health check timed out after 45 s.")
        raise

    except requests.HTTPError as exc:
        logger.error("Health check HTTP error [%s]: %s", exc.response.status_code, exc)
        if exc.response.status_code == 503:
            try:
                logger.error("Service unhealthy details: %s", exc.response.json())
            except Exception:
                logger.error("Service unhealthy response: %s", exc.response.text)
        raise

    except requests.RequestException as exc:
        logger.error("Health check connection failed: %s", exc)
        raise

    except Exception as exc:
        logger.exception("Unexpected error during health check: %s", exc)
        return {
            "success": False,
            "timestamp": datetime.now(UTC).isoformat(),
            "error": str(exc),
        }


@shared_task(bind=True)
def celery_worker_health_check(self):
    """Simple ping task to verify the Celery worker is alive."""
    timestamp = datetime.now(UTC).isoformat()
    logger.info(
        "Celery worker health check passed on %s at %s.",
        self.request.hostname,
        timestamp,
    )
    return {
        "success": True,
        "timestamp": timestamp,
        "worker": self.request.hostname,
        "task_id": self.request.id,
    }
