"""
Management command for manual database backups.

Usage
─────
  # Back up all databases (mirrors DBBACKUP_DATABASES in settings)
  python manage.py manual_backup

  # Back up a single database alias
  python manage.py manual_backup --database default
  python manage.py manual_backup --database analytics

  # Queue an async Celery task instead of running synchronously
  python manage.py manual_backup --async

  # Smoke-test storage + DB connectivity (no actual dump written)
  python manage.py manual_backup --test
"""

import logging

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from website.tasks import backup_database, test_backup_configuration

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Manually trigger database backup(s) to the configured storage backend "
        "(Cloudflare R2 in production, local filesystem in development)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--test",
            action="store_true",
            help=(
                "Smoke-test storage connectivity and database connections "
                "without writing any actual backup."
            ),
        )
        parser.add_argument(
            "--async",
            action="store_true",
            dest="use_async",
            help="Queue the backup as an async Celery task instead of running synchronously.",
        )
        parser.add_argument(
            "--database",
            metavar="ALIAS",
            default=None,
            help=(
                "Back up only the named database alias (e.g. 'default' or 'analytics'). "
                "Defaults to all aliases in settings.DBBACKUP_DATABASES."
            ),
        )

    # ------------------------------------------------------------------
    # Entry point
    # ------------------------------------------------------------------
    def handle(self, *args, **options):
        if options["test"]:
            self._run_test()
            return

        if options["use_async"]:
            self._run_async(options)
        else:
            self._run_sync(options)

    # ------------------------------------------------------------------
    # Test mode
    # ------------------------------------------------------------------
    def _run_test(self):
        self.stdout.write(self.style.WARNING("Testing backup configuration …"))
        result = test_backup_configuration()

        storage_ok = result.get("storage_ok", False)
        storage_error = result.get("storage_error")
        db_results = result.get("databases", [])

        # Storage
        if storage_ok:
            self.stdout.write(self.style.SUCCESS("  ✓ Storage backend reachable"))
        else:
            self.stdout.write(
                self.style.ERROR(f"  ✗ Storage backend error: {storage_error}")
            )

        # Databases
        for entry in db_results:
            alias = entry["alias"]
            if entry["status"] == "ok":
                self.stdout.write(
                    self.style.SUCCESS(f"  ✓ Database '{alias}' connected")
                )
            else:
                self.stdout.write(
                    self.style.ERROR(
                        f"  ✗ Database '{alias}' failed: {entry.get('error', '?')}"
                    )
                )

        overall = result.get("status", "failed")
        self.stdout.write(
            self.style.SUCCESS(
                f"\nResult: {overall}  (timestamp: {result.get('timestamp')})"
            )
            if overall == "success"
            else self.style.ERROR(
                f"\nResult: {overall}  (timestamp: {result.get('timestamp')})"
            )
        )

    # ------------------------------------------------------------------
    # Async mode
    # ------------------------------------------------------------------
    def _run_async(self, options):
        alias_hint = options.get("database") or "all"
        self.stdout.write(
            self.style.WARNING(
                f"Queueing async backup task (databases: {alias_hint}) …"
            )
        )
        kwargs: dict = {"backup_type": "manual"}
        task = backup_database.apply_async(kwargs=kwargs, expires=3600)
        self.stdout.write(self.style.SUCCESS(f"  ✓ Task queued: {task.id}"))
        self.stdout.write("  Monitor progress via Celery logs or Flower.")

    # ------------------------------------------------------------------
    # Synchronous mode
    # ------------------------------------------------------------------
    def _run_sync(self, options):
        from website.tasks import _backup_single_alias  # local import for portability

        alias_filter = options.get("database")
        all_aliases: list[str] = list(
            getattr(settings, "DBBACKUP_DATABASES", ["default"])
        )

        if alias_filter:
            if alias_filter not in all_aliases:
                self.stdout.write(
                    self.style.ERROR(
                        f"  ✗ '{alias_filter}' is not in DBBACKUP_DATABASES "
                        f"({', '.join(all_aliases)}).  Aborting."
                    )
                )
                return
            aliases = [alias_filter]
        else:
            aliases = all_aliases

        self.stdout.write(
            self.style.WARNING(f"Starting manual backup for: {', '.join(aliases)} …")
        )
        start_time = timezone.now()

        results = []
        for alias in aliases:
            self.stdout.write(f"  Backing up '{alias}' …", ending=" ")
            self.stdout.flush()
            result = _backup_single_alias(alias)
            results.append(result)
            if result["status"] == "ok":
                self.stdout.write(self.style.SUCCESS("done"))
            else:
                self.stdout.write(
                    self.style.ERROR(f"FAILED: {result.get('error', '?')}")
                )

        duration = (timezone.now() - start_time).total_seconds()
        failed = [r for r in results if r["status"] != "ok"]

        self.stdout.write("")
        if not failed:
            self.stdout.write(
                self.style.SUCCESS(
                    f"✓ All {len(results)} backup(s) completed in {duration:.2f} s."
                )
            )
        else:
            self.stdout.write(
                self.style.ERROR(
                    f"✗ {len(failed)}/{len(results)} backup(s) failed "
                    f"(took {duration:.2f} s). Check logs for details."
                )
            )
        self.stdout.write(
            self.style.WARNING("Backups uploaded to configured storage backend.")
        )
