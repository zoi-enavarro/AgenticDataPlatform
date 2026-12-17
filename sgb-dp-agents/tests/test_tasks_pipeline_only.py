"""Unit tests for ADR-014 named user lists per environment (tasks.py)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tasks


class TestADR014NamedUserLists(unittest.TestCase):
    BASE = {
        "schema_version": 2,
        "template_version": "1.4.0",
        "name": "x",
        "display_name": "x",
        "description": "desc",
        "owner": "grp-sgb-x",
        "business_units": ["bu"],
        "tools": {"own": [], "mcp": [], "google": [], "apis": [], "agents": []},
        "egress_hostnames": [],
        "storage": {"bucket": "b"},
        "feedback": {"dataset": "ds", "table": "tbl"},
        "environments": {
            "dev": {
                "live": {
                    "engine": "1",
                    "region": "europe-west1",
                    "protected": False,
                    "gateway_attached": False,
                    "listings": ["dev"],
                    "listing_users": ["extern.daniel.rauser@sgb-smit.group"],
                }
            },
            "prod": {},
        },
        "quality": {"tool_trajectory_avg_score": 0.9, "response_match_score": 0.7},
    }

    def check_manifest(self, manifest: dict) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "x"
            agent_dir.mkdir()
            (agent_dir / "agent.yaml").write_text("name: x", encoding="utf-8")
            with patch.object(tasks, "read_manifest", return_value=manifest):
                return tasks._check_manifest(agent_dir)[0]

    def test_user_group_is_rejected_with_adr014_error(self) -> None:
        manifest = {**self.BASE, "user_group": "grp-sgb-x-users"}
        problems = self.check_manifest(manifest)
        self.assertTrue(any("user_group is retired per ADR-014" in p for p in problems), problems)

    def test_service_account_is_rejected(self) -> None:
        manifest = {**self.BASE, "service_account": "sa-x"}
        problems = self.check_manifest(manifest)
        self.assertTrue(any("service_account is retired" in p for p in problems), problems)

    def test_top_level_listing_users_is_rejected_with_adr014_error(self) -> None:
        manifest = {**self.BASE, "listing_users": ["extern.daniel.rauser@sgb-smit.group"]}
        problems = self.check_manifest(manifest)
        self.assertTrue(any("top-level listing_users is retired per ADR-014" in p for p in problems), problems)

    def test_owner_is_required_but_any_text_is_fine(self) -> None:
        manifest = {**self.BASE, "owner": "Jane Doe"}
        self.assertEqual(self.check_manifest(manifest), [])
        manifest_empty = {**self.BASE, "owner": ""}
        self.assertTrue(any("owner must be a non-empty name" in p for p in self.check_manifest(manifest_empty)))

    def test_slot_requires_listing_users(self) -> None:
        slot = {
            "engine": "1",
            "region": "europe-west1",
            "protected": False,
            "gateway_attached": False,
            "listings": ["dev"],
        }
        problems = tasks._check_environments({"dev": {"live": slot}, "prod": {}})
        self.assertTrue(any("must have exactly" in p and "listing_users" in p for p in problems), problems)

    def test_slot_listing_users_must_be_non_empty(self) -> None:
        slot = {
            "engine": "1",
            "region": "europe-west1",
            "protected": False,
            "gateway_attached": False,
            "listings": ["dev"],
            "listing_users": [],
        }
        problems = tasks._check_environments({"dev": {"live": slot}, "prod": {}})
        self.assertTrue(
            any("listing_users must be a non-empty list of valid @sgb-smit.group emails" in p for p in problems),
            problems,
        )

    def test_slot_listing_users_rejects_invalid_domains(self) -> None:
        for bad_email in (
            "extern.daniel.rauser@sgb-trafo.de",
            "dev@zoi.tech",
            "user@example.com",
            "invalid@gmail.com",
        ):
            slot = {
                "engine": "1",
                "region": "europe-west1",
                "protected": False,
                "gateway_attached": False,
                "listings": ["dev"],
                "listing_users": [bad_email],
            }
            problems = tasks._check_environments({"dev": {"live": slot}, "prod": {}})
            self.assertTrue(
                any("listing_users must be a non-empty list of valid @sgb-smit.group emails" in p for p in problems),
                f"Failed to reject {bad_email}: {problems}",
            )

    def test_prod_slot_requires_valid_listing_users(self) -> None:
        prod_slot = {
            "engine": "",
            "region": "europe-west1",
            "protected": False,
            "gateway_attached": False,
            "listings": ["prod"],
            "listing_users": ["extern.daniel.rauser@sgb-smit.group"],
        }
        problems = tasks._check_environments({"dev": {}, "prod": {"live": prod_slot}})
        self.assertEqual(problems, [])

    def test_prod_slot_empty_listing_users_fails(self) -> None:
        prod_slot = {
            "engine": "",
            "region": "europe-west1",
            "protected": False,
            "gateway_attached": False,
            "listings": ["prod"],
            "listing_users": [],
        }
        problems = tasks._check_environments({"dev": {}, "prod": {"live": prod_slot}})
        self.assertTrue(
            any("listing_users must be a non-empty list of valid @sgb-smit.group emails" in p for p in problems),
            problems,
        )


if __name__ == "__main__":
    unittest.main()
