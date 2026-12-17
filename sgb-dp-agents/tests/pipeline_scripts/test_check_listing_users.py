"""Unit tests for ADR-014 named user lists per environment (agent_check.py & agent_deploy.py)."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import agent_check
import agent_deploy

NAME = "sgb_example_agent"
PIPELINE = {"TF_BUILD": "True"}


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
            with patch.object(agent_check, "read_manifest", return_value=manifest):
                return agent_check._check_manifest(agent_dir)[0]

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
        problems = agent_check._check_environments({"dev": {"live": slot}, "prod": {}})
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
        problems = agent_check._check_environments({"dev": {"live": slot}, "prod": {}})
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
            problems = agent_check._check_environments({"dev": {"live": slot}, "prod": {}})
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
        problems = agent_check._check_environments({"dev": {}, "prod": {"live": prod_slot}})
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
        problems = agent_check._check_environments({"dev": {}, "prod": {"live": prod_slot}})
        self.assertTrue(
            any("listing_users must be a non-empty list of valid @sgb-smit.group emails" in p for p in problems),
            problems,
        )

    def test_publish_binds_only_to_user_from_slot_and_never_group(self) -> None:
        manifest = {
            "environments": {
                "dev": {
                    "live": {
                        "engine": "9",
                        "region": "europe-west1",
                        "listings": ["dev"],
                        "listing_users": ["extern.daniel.rauser@sgb-smit.group"],
                    }
                }
            },
            "description": "d",
        }
        ok = type("R", (), {"returncode": 0})()
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / NAME).mkdir()
            (Path(tmp) / NAME / "agent.yaml").write_text("x: 1", encoding="utf-8")
            with patch.dict(os.environ, PIPELINE), \
                 patch.object(agent_deploy, "AGENTS_DIR", Path(tmp)), \
                 patch.object(agent_deploy, "read_manifest", return_value=manifest), \
                 patch.object(agent_deploy.shutil, "which", return_value="uvx"), \
                 patch.object(agent_deploy.subprocess, "run", return_value=ok), \
                 patch.object(agent_deploy, "_find_listing", return_value="listing/1"), \
                 patch.object(agent_deploy, "_sync_agent_registry"), \
                 patch.object(agent_deploy, "_share_listing") as share, \
                 patch("sys.stdout", new_callable=io.StringIO):
                self.assertEqual(agent_deploy.publish_agent(NAME, "dev", "live", True), 0)
        self.assertEqual([c.args[2] for c in share.call_args_list], ["user:extern.daniel.rauser@sgb-smit.group"])
        self.assertFalse(any(c.args[2].startswith("group:") for c in share.call_args_list))

    def test_publish_fails_closed_if_slot_listing_users_is_empty(self) -> None:
        manifest = {
            "environments": {
                "dev": {
                    "live": {
                        "engine": "9",
                        "region": "europe-west1",
                        "listings": ["dev"],
                        "listing_users": [],
                    }
                }
            },
            "description": "d",
        }
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / NAME).mkdir()
            (Path(tmp) / NAME / "agent.yaml").write_text("x: 1", encoding="utf-8")
            with patch.dict(os.environ, PIPELINE), \
                 patch.object(agent_deploy, "AGENTS_DIR", Path(tmp)), \
                 patch.object(agent_deploy, "read_manifest", return_value=manifest), \
                 patch.object(agent_deploy.shutil, "which", return_value="uvx"), \
                 patch("sys.stdout", new_callable=io.StringIO) as printed:
                self.assertEqual(agent_deploy.publish_agent(NAME, "dev", "live", True), 1)
        self.assertIn("listing_users", printed.getvalue())


if __name__ == "__main__":
    unittest.main()
