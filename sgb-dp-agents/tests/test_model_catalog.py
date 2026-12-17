"""Unit tests for ModelCatalog and 7-day bake logic."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from scripts.model_catalog import ModelCatalog, ModelEntry


class TestModelCatalog(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.temp_dir.name) / "supported-models.json"
        self.initial_data = {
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
            json.dump(self.initial_data, f)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_load_and_save_catalog(self) -> None:
        catalog = ModelCatalog.load(self.config_path)
        self.assertEqual(catalog.version, "1.0")
        self.assertEqual(catalog.active_models["flash"], "gemini-3.8-flash")
        self.assertEqual(catalog.active_models["pro"], "gemini-2.5-pro")
        self.assertEqual(len(catalog.discovered_models), 2)

        # Save to new path and verify contents
        new_path = Path(self.temp_dir.name) / "saved-models.json"
        catalog.save(new_path)
        self.assertTrue(new_path.exists())

        reloaded = ModelCatalog.load(new_path)
        self.assertEqual(reloaded.active_models, catalog.active_models)
        self.assertEqual(len(reloaded.discovered_models), 2)
        self.assertEqual(reloaded.discovered_models[0].id, "gemini-3.8-flash")

    def test_record_discovered_model_initial_status_pending_bake(self) -> None:
        catalog = ModelCatalog.load(self.config_path)
        new_model = catalog.record_discovered_model(
            model_id="gemini-3.9-flash",
            family="flash",
            version_rank=3.9,
            first_seen_in_eu_utc="2026-10-01T12:00:00+00:00",
        )
        self.assertEqual(new_model.status, "pending_bake")
        self.assertEqual(new_model.version_rank, 3.9)
        self.assertEqual(len(catalog.discovered_models), 3)

        # Re-recording existing model returns existing entry without duplicate
        dup = catalog.record_discovered_model(
            model_id="gemini-3.9-flash",
            family="flash",
            version_rank=3.9,
        )
        self.assertEqual(dup.id, "gemini-3.9-flash")
        self.assertEqual(len(catalog.discovered_models), 3)

    def test_7_day_bake_requirement(self) -> None:
        catalog = ModelCatalog.load(self.config_path)
        first_seen = datetime(2026, 10, 1, 0, 0, 0, tzinfo=timezone.utc)

        # Discover a newer model: gemini-3.9-flash (rank 3.9 > active 3.8)
        catalog.record_discovered_model(
            model_id="gemini-3.9-flash",
            family="flash",
            version_rank=3.9,
            first_seen_in_eu_utc=first_seen.isoformat(),
        )

        # At Day 0: not eligible
        self.assertIsNone(catalog.get_eligible_upgrade("flash", current_time_utc=first_seen))

        # At 6 days 23 hours (167 hours): not eligible
        time_6d_23h = first_seen + timedelta(days=6, hours=23)
        self.assertIsNone(catalog.get_eligible_upgrade("flash", current_time_utc=time_6d_23h))

        # At exactly 7 days (168 hours): eligible
        time_7d = first_seen + timedelta(days=7)
        upgrade = catalog.get_eligible_upgrade("flash", current_time_utc=time_7d)
        self.assertIsNotNone(upgrade)
        self.assertEqual(upgrade.id, "gemini-3.9-flash")

        # After 10 days: still eligible
        time_10d = first_seen + timedelta(days=10)
        upgrade_10d = catalog.get_eligible_upgrade("flash", current_time_utc=time_10d)
        self.assertIsNotNone(upgrade_10d)
        self.assertEqual(upgrade_10d.id, "gemini-3.9-flash")

    def test_not_eligible_if_rank_not_higher(self) -> None:
        catalog = ModelCatalog.load(self.config_path)
        first_seen = datetime(2026, 9, 1, 0, 0, 0, tzinfo=timezone.utc)

        # Add an older model (rank 3.6 < active 3.8) seen well over 7 days ago
        catalog.record_discovered_model(
            model_id="gemini-3.6-flash",
            family="flash",
            version_rank=3.6,
            first_seen_in_eu_utc=first_seen.isoformat(),
        )
        now = first_seen + timedelta(days=30)
        self.assertIsNone(catalog.get_eligible_upgrade("flash", current_time_utc=now))

    def test_selects_highest_rank_among_eligible(self) -> None:
        catalog = ModelCatalog.load(self.config_path)
        seen_t0 = datetime(2026, 9, 1, 0, 0, 0, tzinfo=timezone.utc)

        catalog.record_discovered_model(
            model_id="gemini-3.9-flash",
            family="flash",
            version_rank=3.9,
            first_seen_in_eu_utc=seen_t0.isoformat(),
        )
        catalog.record_discovered_model(
            model_id="gemini-4.0-flash",
            family="flash",
            version_rank=4.0,
            first_seen_in_eu_utc=seen_t0.isoformat(),
        )

        now = seen_t0 + timedelta(days=10)
        upgrade = catalog.get_eligible_upgrade("flash", current_time_utc=now)
        self.assertIsNotNone(upgrade)
        self.assertEqual(upgrade.id, "gemini-4.0-flash")


if __name__ == "__main__":
    unittest.main()
