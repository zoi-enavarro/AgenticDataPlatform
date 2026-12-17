"""Unit tests for tasks.py model sync and bump commands."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from scripts.model_catalog import ModelCatalog, ModelEntry
from scripts.model_scanner import ScanResult
import tasks


class TestTasksModelSync(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.temp_dir.name) / "supported-models.json"

        self.initial_catalog = {
            "version": "1.0",
            "active_models": {
                "flash": "gemini-3.8-flash",
                "pro": "gemini-2.5-pro",
            },
            "discovered_models": [
                {
                    "id": "gemini-3.8-flash",
                    "family": "flash",
                    "version_rank": 3.8,
                    "first_seen_in_eu_utc": "2026-09-01T00:00:00+00:00",
                    "status": "active",
                },
                {
                    "id": "gemini-2.5-pro",
                    "family": "pro",
                    "version_rank": 2.5,
                    "first_seen_in_eu_utc": "2026-09-01T00:00:00+00:00",
                    "status": "active",
                },
            ],
        }
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(self.initial_catalog, f)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_sync_models_dry_run_output_and_return_code(self) -> None:
        stdout_capture = io.StringIO()
        with patch("sys.stdout", stdout_capture):
            ret = tasks.sync_models_cmd(dry_run=True, catalog_path=self.config_path)

        self.assertEqual(ret, 0)
        output = stdout_capture.getvalue()
        self.assertIn("=== SGB Model Sync Status ===", output)
        self.assertIn("Active models:", output)
        self.assertIn("flash: gemini-3.8-flash", output)
        self.assertIn("pro: gemini-2.5-pro", output)
        self.assertIn("[Dry-run mode: skipping remote Vertex AI model scan]", output)
        self.assertIn("Eligible upgrades:", output)

    def test_sync_models_dry_run_with_pending_and_eligible(self) -> None:
        # Add a pending model and an eligible upgrade
        catalog = ModelCatalog.load(self.config_path)
        catalog.record_discovered_model(
            model_id="gemini-3.9-flash",
            family="flash",
            version_rank=3.9,
            first_seen_in_eu_utc="2026-09-01T00:00:00+00:00",
            status="pending_bake",
        )
        catalog.save()

        stdout_capture = io.StringIO()
        with patch("sys.stdout", stdout_capture):
            ret = tasks.sync_models_cmd(dry_run=True, catalog_path=self.config_path)

        self.assertEqual(ret, 0)
        output = stdout_capture.getvalue()
        self.assertIn("gemini-3.9-flash", output)
        self.assertIn("gemini-3.8-flash -> gemini-3.9-flash", output)

    @patch("tasks._get_auth_token")
    @patch("tasks.scan_eu_models")
    def test_sync_models_live_scan(self, mock_scan, mock_auth) -> None:
        mock_auth.return_value = "mocked-token-xyz"
        mock_scan.return_value = ScanResult(
            newly_discovered=["gemini-4.0-flash"],
            existing_pending=[],
            eligible_upgrades=[
                ModelEntry(
                    id="gemini-3.9-flash",
                    family="flash",
                    version_rank=3.9,
                    first_seen_in_eu_utc="2026-09-01T00:00:00+00:00",
                    status="pending_bake",
                )
            ],
        )

        stdout_capture = io.StringIO()
        with patch("sys.stdout", stdout_capture):
            ret = tasks.sync_models_cmd(
                project_id="sgb-test-proj",
                dry_run=False,
                catalog_path=self.config_path,
            )

        self.assertEqual(ret, 0)
        mock_auth.assert_called_once()
        mock_scan.assert_called_once()

        output = stdout_capture.getvalue()
        self.assertIn("Scanning Vertex AI EU models for project: sgb-test-proj...", output)
        self.assertIn("Newly discovered (1):", output)
        self.assertIn("gemini-4.0-flash", output)
        self.assertIn("Eligible upgrades:", output)
        self.assertIn("gemini-3.9-flash", output)

    def test_bump_model_updates_active_model_and_persists(self) -> None:
        # First register an eligible model in catalog
        catalog = ModelCatalog.load(self.config_path)
        catalog.record_discovered_model(
            model_id="gemini-3.9-flash",
            family="flash",
            version_rank=3.9,
            first_seen_in_eu_utc="2026-09-01T00:00:00+00:00",
            status="pending_bake",
        )
        catalog.save()

        stdout_capture = io.StringIO()
        with patch("sys.stdout", stdout_capture):
            ret = tasks.bump_model_cmd(
                family="flash",
                model_id="gemini-3.9-flash",
                catalog_path=self.config_path,
            )

        self.assertEqual(ret, 0)
        output = stdout_capture.getvalue()
        self.assertIn("Successfully bumped 'flash' model from 'gemini-3.8-flash' to 'gemini-3.9-flash'", output)

        # Verify persisted changes
        reloaded = ModelCatalog.load(self.config_path)
        self.assertEqual(reloaded.active_models["flash"], "gemini-3.9-flash")
        entry = reloaded.get_model("gemini-3.9-flash")
        self.assertIsNotNone(entry)
        self.assertEqual(entry.status, "active")

    def test_bump_model_fails_on_unknown_model(self) -> None:
        stderr_capture = io.StringIO()
        with patch("sys.stderr", stderr_capture):
            ret = tasks.bump_model_cmd(
                family="flash",
                model_id="unknown-model",
                catalog_path=self.config_path,
            )

        self.assertEqual(ret, 1)
        self.assertIn("Model 'unknown-model' was not found in catalog", stderr_capture.getvalue())

    def test_bump_model_fails_on_family_mismatch(self) -> None:
        stderr_capture = io.StringIO()
        with patch("sys.stderr", stderr_capture):
            # Try bumping gemini-2.5-pro with family 'flash'
            ret = tasks.bump_model_cmd(
                family="flash",
                model_id="gemini-2.5-pro",
                catalog_path=self.config_path,
            )

        self.assertEqual(ret, 1)
        self.assertIn("Model family mismatch", stderr_capture.getvalue())

    def test_cli_dispatch_sync_models(self) -> None:
        with patch("tasks.sync_models_cmd") as mock_cmd:
            mock_cmd.return_value = 0
            ret = tasks.main(["sync-models", "--dry-run"])
            self.assertEqual(ret, 0)
            mock_cmd.assert_called_once_with(project_id=None, dry_run=True)

    def test_cli_dispatch_bump_model(self) -> None:
        with patch("tasks.bump_model_cmd") as mock_cmd:
            mock_cmd.return_value = 0
            ret = tasks.main(["bump-model", "flash", "gemini-3.9-flash"])
            self.assertEqual(ret, 0)
            mock_cmd.assert_called_once_with(family="flash", model_id="gemini-3.9-flash")


if __name__ == "__main__":
    unittest.main()
