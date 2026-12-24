"""
Tests for the restore_backup management command.
"""

from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase


class RestoreBackupCommandTest(TestCase):
    databases = {
        "default",
    }

    # ------------------------------------------------------------------
    # --list
    # ------------------------------------------------------------------

    @patch("website.management.commands.restore_backup._list_from_local")
    @patch("website.management.commands.restore_backup._get_storage_backend")
    def test_list_backups_local(self, mock_get_backend, mock_list_local):
        """Test listing local backups."""
        mock_get_backend.return_value = ("local_dict", {"location": "/tmp/backups"})
        mock_list_local.return_value = [
            ("backup_2023.psql.gz", 1048576, "2023-01-01 12:00:00")
        ]

        call_command("restore_backup", list=True)
        mock_list_local.assert_called_once_with("/tmp/backups")

    # ------------------------------------------------------------------
    # --latest
    # ------------------------------------------------------------------

    @patch("website.management.commands.restore_backup._restore_with_psql")
    @patch("website.management.commands.restore_backup._download_from_local")
    @patch("website.management.commands.restore_backup._list_from_local")
    @patch("website.management.commands.restore_backup._get_storage_backend")
    @patch("builtins.input", return_value="yes")
    def test_restore_latest_local(
        self, mock_input, mock_get_backend, mock_list_local, mock_download, mock_restore
    ):
        """Test restoring the latest local backup."""
        mock_get_backend.return_value = ("local_dict", {"location": "/tmp/backups"})
        mock_list_local.return_value = [
            ("default-2023.psql", 1048576, "2023-01-01 12:00:00")
        ]
        mock_restore.return_value = (True, "OK")

        def fake_download_local(location, filename, dest):
            dest.touch()

        mock_download.side_effect = fake_download_local

        call_command("restore_backup", latest=True)

        mock_input.assert_called_once()
        mock_download.assert_called_once()
        mock_restore.assert_called_once()

    # ------------------------------------------------------------------
    # --file (S3)
    # ------------------------------------------------------------------

    @patch("website.management.commands.restore_backup._restore_with_psql")
    @patch("website.management.commands.restore_backup._download_from_s3_dict")
    @patch("website.management.commands.restore_backup._is_gzip")
    @patch("website.management.commands.restore_backup._get_storage_backend")
    def test_restore_specific_s3(
        self, mock_get_backend, mock_is_gzip, mock_download_s3, mock_restore
    ):
        """Test restoring a specific file from S3."""
        mock_get_backend.return_value = (
            "s3_dict",
            {"bucket_name": "test-bucket", "prefix": "db/"},
        )
        mock_is_gzip.return_value = False
        mock_restore.return_value = (True, "OK")

        def fake_download_s3(cfg, filename, dest):
            dest.touch()

        mock_download_s3.side_effect = fake_download_s3

        call_command("restore_backup", file="backup.sql")

        mock_download_s3.assert_called_once()
        mock_restore.assert_called_once()

    # ------------------------------------------------------------------
    # --database flag validation
    # ------------------------------------------------------------------

    @patch("website.management.commands.restore_backup._get_storage_backend")
    def test_restore_invalid_database(self, mock_get_backend):
        """Test that invalid database alias is rejected."""
        # Should exit early without getting backend if database is invalid
        call_command("restore_backup", latest=True, database="nonexistent_db")
        mock_get_backend.assert_not_called()
