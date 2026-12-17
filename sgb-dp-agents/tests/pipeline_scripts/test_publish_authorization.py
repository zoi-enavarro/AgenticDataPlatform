"""Unit tests for the per-agent Gemini Enterprise user authorization: manifest key, check rule, publish, template."""

from __future__ import annotations

import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import agent_deploy


def _slot(**extra) -> dict:
    slot = {
        "engine": "",
        "region": "europe-west1",
        "protected": False,
        "gateway_attached": False,
        "listings": ["dev"],
        "listing_users": ["extern.daniel.rauser@sgb-smit.group"],
    }
    slot.update(extra)
    return slot




class TestAuthorizationResource(unittest.TestCase):
    def test_resource_name_uses_project_number_the_app_location_and_the_agent(self) -> None:
        self.assertEqual(
            agent_deploy._user_authorization_resource(agent_deploy.GE_APPS["dev"], "sgb_example_agent", env="dev"),
            "projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth-sgb-example-agent",
        )
        self.assertEqual(
            agent_deploy._user_authorization_resource(agent_deploy.GE_APPS["prod"], "sgb_example_agent", env="prod"),
            "projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth-sgb-example-agent-prod",
        )

    def test_each_agent_gets_its_own_authorization(self) -> None:
        # Discovery Engine binds an authorization to one agent ("is used by another agent").
        app = agent_deploy.GE_APPS["dev"]
        self.assertNotEqual(
            agent_deploy._user_authorization_resource(app, "sgb_example_agent", env="dev"),
            agent_deploy._user_authorization_resource(app, "sgb_other_agent", env="dev"),
        )

    def test_the_contract_agent_keeps_the_original_shared_authorization_on_dev_and_scopes_on_prod(self) -> None:
        self.assertEqual(
            agent_deploy._user_authorization_resource(agent_deploy.GE_APPS["dev"], "sgb_contract_agent", env="dev"),
            "projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth",
        )
        self.assertEqual(
            agent_deploy._user_authorization_resource(agent_deploy.GE_APPS["prod"], "sgb_contract_agent", env="prod"),
            "projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth-sgb-contract-agent-prod",
        )

    def test_location_always_follows_the_app(self) -> None:
        # The authorization lives in the same location as the Gemini Enterprise app (eu); it has no setting of its own.
        resource = agent_deploy._user_authorization_resource({"location": "europe-west4"}, "sgb_example_agent", env="dev")
        self.assertIn("/locations/europe-west4/", resource)

    def test_every_gemini_enterprise_app_is_in_eu(self) -> None:
        for env, app in agent_deploy.GE_APPS.items():
            self.assertEqual(app["location"], "eu", env)




AGENT_YAML = """\
name: sgb_example_agent
display_name: sgb-example-agent
description: Example.
owner: grp-sgb-team
environments:
  dev:
    live:
      engine: "123"
      region: europe-west1
      protected: false
      gateway_attached: false
      listings: [dev]
      listing_users:
        - extern.daniel.rauser@sgb-smit.group
{extra}  prod: {{}}
"""

RESOURCE = "projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth-sgb-example-agent"


class TestPublish(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "sgb_example_agent").mkdir()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def dry_run(self, switch: str | None, ge_api=None) -> tuple[int, str, object]:
        extra = "" if switch is None else f"      user_authorization: {switch}\n"
        (self.root / "sgb_example_agent" / "agent.yaml").write_text(AGENT_YAML.format(extra=extra), encoding="utf-8")
        api = ge_api or (lambda *a, **k: {})
        with patch.object(agent_deploy, "AGENTS_DIR", self.root), \
                patch.object(agent_deploy.shutil, "which", return_value="uvx"), \
                patch.object(agent_deploy, "_ge_api", side_effect=api) as ge, \
                patch("sys.stdout", new_callable=io.StringIO) as printed:
            result = agent_deploy.publish_agent("sgb_example_agent", "dev", "live", False)
        return result, printed.getvalue(), ge

    def test_switch_on_and_configured_passes_the_authorization(self) -> None:
        result, printed, ge = self.dry_run("true")
        self.assertEqual(result, 0, printed)
        self.assertIn(f"--authorization-id {RESOURCE}", printed)
        ge.assert_called_once_with("GET", RESOURCE, agent_deploy.GE_APPS["dev"])

    def test_authorization_not_found_blocks_publish(self) -> None:
        def not_found(*args, **kwargs):
            raise RuntimeError("GET ... failed: 404 not found")

        result, printed, _ = self.dry_run("true", ge_api=not_found)
        self.assertEqual(result, 1)
        self.assertIn("Missing:", printed)
        self.assertIn("cannot be read", printed)
        self.assertIn("404", printed)

    def test_offline_blocks_publish_with_a_message_not_a_traceback(self) -> None:
        import urllib.error

        def offline(*args, **kwargs):
            raise urllib.error.URLError("no network")

        result, printed, _ = self.dry_run("true", ge_api=offline)
        self.assertEqual(result, 1)
        self.assertIn("cannot be read", printed)

    def test_switch_off_is_unchanged(self) -> None:
        result, printed, ge = self.dry_run("false")
        self.assertEqual(result, 0, printed)
        self.assertNotIn("--authorization-id", printed)
        ge.assert_not_called()

    def test_switch_absent_is_unchanged(self) -> None:
        result, printed, ge = self.dry_run(None)
        self.assertEqual(result, 0, printed)
        self.assertNotIn("--authorization-id", printed)
        ge.assert_not_called()




if __name__ == "__main__":
    unittest.main()
