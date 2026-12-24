"""
Tests for the manual_backup management command.

The command no longer calls backup_database() directly in sync mode — it
calls website.tasks._backup_single_alias() for each alias in
DBBACKUP_DATABASES.  Async mode still queues backup_database via
apply_async, so that path is tested unchanged.
"""

from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.test import TestCase


class ManualBackupCommandTest(TestCase):
    databases = {
        "default",
    }

    # ------------------------------------------------------------------
    # --test flag
    # ------------------------------------------------------------------

    @patch("website.management.commands.manual_backup.test_backup_configuration")
    def test_manual_backup_test_flag_success(self, mock_test):
        """--test flag calls test_backup_configuration and prints success."""
        mock_test.return_value = {
            "status": "success",
            "storage_ok": True,
            "storage_error": None,
            "databases": [
                {"alias": "default", "status": "ok"},
            ],
            "timestamp": "2023-01-01",
        }
        call_command("manual_backup", test=True)
        mock_test.assert_called_once()

    @patch("website.management.commands.manual_backup.test_backup_configuration")
    def test_manual_backup_test_flag_failure(self, mock_test):
        """--test flag reports failure details when storage or DB is down."""
        mock_test.return_value = {
            "status": "failed",
            "storage_ok": False,
            "storage_error": "Connection failed",
            "databases": [],
            "timestamp": "2023-01-01",
        }
        call_command("manual_backup", test=True)
        mock_test.assert_called_once()

    # ------------------------------------------------------------------
    # Sync mode (default — no flags)
    # ------------------------------------------------------------------

    @patch("website.tasks._backup_single_alias")
    def test_manual_backup_sync_all_aliases(self, mock_single):
        """Sync mode without --database backs up every alias in DBBACKUP_DATABASES."""
        mock_single.return_value = {"alias": "default", "status": "ok"}

        call_command("manual_backup")

        # _backup_single_alias must be called once per configured alias.
        self.assertGreaterEqual(mock_single.call_count, 1)
        called_aliases = [c.args[0] for c in mock_single.call_args_list]
        self.assertIn("default", called_aliases)

    @patch("website.tasks._backup_single_alias")
    def test_manual_backup_sync_single_alias(self, mock_single):
        """--database ALIAS backs up only that alias."""
        mock_single.return_value = {"alias": "default", "status": "ok"}

        call_command("manual_backup", database="default")

        mock_single.assert_called_once_with("default")

    @patch("website.tasks._backup_single_alias")
    def test_manual_backup_sync_invalid_alias(self, mock_single):
        """--database with an alias not in DBBACKUP_DATABASES aborts without backup."""
        call_command("manual_backup", database="nonexistent_db")
        mock_single.assert_not_called()

    # ------------------------------------------------------------------
    # Async mode (--async)
    # ------------------------------------------------------------------

    @patch("website.management.commands.manual_backup.backup_database")
    def test_manual_backup_async(self, mock_backup):
        """--async queues backup_database via apply_async."""
        mock_task = MagicMock()
        mock_task.id = "task-123"
        mock_backup.apply_async.return_value = mock_task

        call_command("manual_backup", use_async=True)

        mock_backup.apply_async.assert_called_once_with(
            kwargs={"backup_type": "manual"}, expires=3600
        )
