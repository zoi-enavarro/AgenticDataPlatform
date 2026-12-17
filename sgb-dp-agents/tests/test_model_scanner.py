"""Unit tests for Vertex AI EU model scanner."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.model_catalog import ModelCatalog
from scripts.model_scanner import (
    EU_ENDPOINT,
    MODEL_PATTERN,
    ScanResult,
    parse_model_id,
    scan_eu_models,
)


class TestModelScanner(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.temp_dir.name) / "supported-models.json"
        # Seed catalog with existing active models
        self.catalog = ModelCatalog(
            config_path=self.config_path,
            version="1.0",
            active_models={
                "flash": "gemini-3.8-flash",
                "pro": "gemini-2.5-pro",
            },
        )
        self.catalog.record_discovered_model(
            model_id="gemini-3.8-flash",
            family="flash",
            version_rank=3.8,
            first_seen_in_eu_utc="2026-09-01T00:00:00+00:00",
            status="active",
        )
        self.catalog.record_discovered_model(
            model_id="gemini-2.5-pro",
            family="pro",
            version_rank=2.5,
            first_seen_in_eu_utc="2026-09-01T00:00:00+00:00",
            status="active",
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_parse_model_id_valid_models(self) -> None:
        self.assertEqual(parse_model_id("gemini-3.8-flash"), ("flash", 3.8))
        self.assertEqual(parse_model_id("gemini-3.9-flash"), ("flash", 3.9))
        self.assertEqual(parse_model_id("gemini-3.5-pro"), ("pro", 3.5))
        self.assertEqual(parse_model_id("gemini-4-flash"), ("flash", 4.0))
        self.assertEqual(parse_model_id("gemini-4.0-pro"), ("pro", 4.0))

    def test_parse_model_id_with_resource_prefix(self) -> None:
        self.assertEqual(
            parse_model_id("publishers/google/models/gemini-3.9-flash"),
            ("flash", 3.9),
        )
        self.assertEqual(
            parse_model_id("projects/123/locations/eu/publishers/google/models/gemini-3.6-pro"),
            ("pro", 3.6),
        )

    def test_parse_model_id_ignores_invalid_and_experimental(self) -> None:
        invalid_ids = [
            "gemini-2.0-flash-exp",
            "gemini-1.5-flash-preview-0514",
            "gemini-experimental",
            "claude-3-5-sonnet",
            "text-bison@001",
            "gemini-pro-vision",
            "gemini-3.8-ultra",
            "gemini-flash",
            "",
        ]
        for mid in invalid_ids:
            with self.subTest(mid=mid):
                self.assertIsNone(parse_model_id(mid))

    @patch("scripts.model_scanner._fetch_json")
    def test_scan_eu_models_discovers_new_models_with_pending_bake(
        self, mock_fetch_json
    ) -> None:
        mock_fetch_json.return_value = {
            "models": [
                {"name": "publishers/google/models/gemini-3.8-flash"},  # already active
                {"name": "publishers/google/models/gemini-3.9-flash"},  # new
                {"name": "publishers/google/models/gemini-2.0-flash-exp"},  # should be ignored
                {"name": "publishers/google/models/text-embedding-004"},  # should be ignored
            ]
        }

        scan_time = datetime(2026, 10, 2, 10, 0, 0, tzinfo=timezone.utc)
        result = scan_eu_models(
            project_id="test-proj",
            auth_token="dummy-token",
            catalog=self.catalog,
            now=scan_time,
        )

        # Verify API called with expected URL and headers
        mock_fetch_json.assert_called_once_with(
            EU_ENDPOINT.format(project="test-proj"),
            {
                "Authorization": "Bearer dummy-token",
                "Content-Type": "application/json",
            },
        )

        # Check newly discovered
        self.assertIn("gemini-3.9-flash", result.newly_discovered)
        self.assertEqual(len(result.newly_discovered), 1)

        # Verify it was added to catalog with pending_bake status and correct timestamp
        entry = self.catalog.get_model("gemini-3.9-flash")
        self.assertIsNotNone(entry)
        self.assertEqual(entry.status, "pending_bake")
        self.assertEqual(entry.family, "flash")
        self.assertEqual(entry.version_rank, 3.9)
        self.assertEqual(entry.first_seen_in_eu_utc, scan_time.isoformat())

        # No upgrades eligible yet (bake period just started)
        self.assertEqual(len(result.eligible_upgrades), 0)

    @patch("scripts.model_scanner._fetch_json")
    def test_scan_eu_models_tracks_existing_pending(self, mock_fetch_json) -> None:
        # Pre-seed a pending model discovered 2 days ago
        two_days_ago = datetime(2026, 10, 2, 10, 0, 0, tzinfo=timezone.utc) - timedelta(days=2)
        self.catalog.record_discovered_model(
            model_id="gemini-3.9-flash",
            family="flash",
            version_rank=3.9,
            first_seen_in_eu_utc=two_days_ago.isoformat(),
            status="pending_bake",
        )

        mock_fetch_json.return_value = {
            "models": [
                {"name": "publishers/google/models/gemini-3.9-flash"},
            ]
        }

        now = datetime(2026, 10, 2, 10, 0, 0, tzinfo=timezone.utc)
        result = scan_eu_models(
            project_id="test-proj",
            auth_token="dummy-token",
            catalog=self.catalog,
            now=now,
        )

        # Should be in existing_pending, NOT newly_discovered
        self.assertEqual(result.newly_discovered, [])
        self.assertIn("gemini-3.9-flash", result.existing_pending)
        self.assertEqual(result.eligible_upgrades, [])

    @patch("scripts.model_scanner._fetch_json")
    def test_scan_eu_models_identifies_eligible_upgrades_after_7_days(
        self, mock_fetch_json
    ) -> None:
        # Model discovered 8 days ago
        now = datetime(2026, 10, 10, 12, 0, 0, tzinfo=timezone.utc)
        eight_days_ago = now - timedelta(days=8)

        self.catalog.record_discovered_model(
            model_id="gemini-3.9-flash",
            family="flash",
            version_rank=3.9,
            first_seen_in_eu_utc=eight_days_ago.isoformat(),
            status="pending_bake",
        )
        self.catalog.record_discovered_model(
            model_id="gemini-3.6-pro",
            family="pro",
            version_rank=3.6,
            first_seen_in_eu_utc=eight_days_ago.isoformat(),
            status="pending_bake",
        )

        mock_fetch_json.return_value = {
            "models": [
                {"name": "gemini-3.8-flash"},
                {"name": "gemini-3.9-flash"},
                {"name": "gemini-2.5-pro"},
                {"name": "gemini-3.6-pro"},
            ]
        }

        result = scan_eu_models(
            project_id="test-proj",
            auth_token="dummy-token",
            catalog=self.catalog,
            now=now,
        )

        self.assertEqual(result.newly_discovered, [])
        self.assertEqual(set(result.existing_pending), {"gemini-3.9-flash", "gemini-3.6-pro"})
        eligible_ids = {u.id for u in result.eligible_upgrades}
        self.assertEqual(eligible_ids, {"gemini-3.9-flash", "gemini-3.6-pro"})


if __name__ == "__main__":
    unittest.main()
