"""Unit tests for A2A agents (environments.<env>.<slot>.a2a: true) in the pipelines repo's agent_check.py and agent_deploy.py."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import agent_check
import agent_deploy

NAME = "sgb_example_agent"
ENGINE = "1234567890"
RPC_URL = (
    "https://europe-west1-aiplatform.googleapis.com/reasoningEngines/v1/"
    f"projects/203848094741/locations/europe-west1/reasoningEngines/{ENGINE}/api/a2a/{NAME}"
)
CARD_URL = f"{RPC_URL}/.well-known/agent-card.json"
CARD = {
    "name": "Example Agent",
    "url": RPC_URL,
    "protocolVersion": "0.3.0",
    "version": "1.0.0",
    "capabilities": {"extensions": [{"uri": "https://a2ui.org/a2a-extension/a2ui/v0.9"}]},
    "skills": [{"id": "example", "name": "Example", "description": "Example.", "tags": []}],
}


def _slot(**extra) -> dict:
    slot = {
        "engine": ENGINE,
        "region": "europe-west1",
        "protected": False,
        "gateway_attached": False,
        "listings": ["dev"],
        "listing_users": ["extern.daniel.rauser@sgb-smit.group"],
        "user_authorization": True,
    }
    slot.update(extra)
    return slot


class TestCheck(unittest.TestCase):
    def problems(self, slot: dict) -> list[str]:
        return agent_check._check_environments({"dev": {"live": slot}, "prod": {}})

    def test_key_is_optional(self) -> None:
        self.assertEqual(self.problems(_slot()), [])
        self.assertEqual(self.problems(_slot(a2a=True)), [])

    def test_must_be_boolean(self) -> None:
        self.assertEqual(self.problems(_slot(a2a="yes")), ["environments.dev.live.a2a must be true or false"])

    def test_a2a_needs_user_authorization(self) -> None:
        self.assertIn("a2a needs user_authorization: true", self.problems(_slot(a2a=True, user_authorization=False))[0])


class TestDeploy(unittest.TestCase):
    def test_agents_cli_manifest_follows_the_slot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "agents-cli-manifest.yaml"
            manifest = {"name": NAME, "display_name": "Example Agent"}
            agent_deploy._write_agents_cli_manifest(path, manifest, "europe-west1")
            self.assertIn("  is_a2a: false\n", path.read_text(encoding="utf-8"))
            agent_deploy._write_agents_cli_manifest(path, manifest, "europe-west1", a2a=True)
            self.assertIn("  is_a2a: true\n", path.read_text(encoding="utf-8"))

    def test_card_url_is_the_engine_passthrough(self) -> None:
        self.assertEqual(agent_deploy._a2a_card_url(NAME, "ssg-prj-agents-dev", "europe-west1", ENGINE), CARD_URL)

    def test_card_must_point_at_this_engine(self) -> None:
        self.assertEqual(agent_deploy._a2a_card_problems(CARD, ENGINE), [])
        self.assertTrue(agent_deploy._a2a_card_problems({**CARD, "url": "http://0.0.0.0:8000/a2a/x"}, ENGINE))


class TestPublish(unittest.TestCase):
    def publish(self, slot: dict) -> tuple[int, list[str], Mock]:
        manifest = {"description": "Example.", "environments": {"dev": {"live": slot}}}
        with tempfile.TemporaryDirectory() as tmp:
            agents = Path(tmp)
            (agents / NAME).mkdir()
            (agents / NAME / "agent.yaml").write_text(f"name: {NAME}\n", encoding="utf-8")
            with patch.object(agent_deploy, "AGENTS_DIR", agents), \
                    patch.object(agent_deploy, "ROOT", agents), \
                    patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    patch.object(agent_deploy, "read_manifest", return_value=manifest), \
                    patch.object(agent_deploy.shutil, "which", return_value="uvx"), \
                    patch.object(agent_deploy.subprocess, "run", return_value=Mock(returncode=0)) as run, \
                    patch.object(agent_deploy, "_fetch_agent_card", return_value=CARD), \
                    patch.object(agent_deploy, "_ge_api", return_value={}), \
                    patch.object(agent_deploy, "_find_listing", return_value="agents/1"), \
                    patch.object(agent_deploy, "_set_listing_agent_authorization") as bind, \
                    patch.object(agent_deploy, "_share_listing"), \
                    patch.object(agent_deploy, "_set_listing_starter_prompts_and_placeholder"), \
                    patch.object(agent_deploy, "_sync_agent_registry"), \
                    contextlib.redirect_stdout(io.StringIO()):
                code = agent_deploy.publish_agent(NAME, "dev", "live", run=True)
        return code, run.call_args.args[0], bind

    def test_a2a_slot_registers_as_an_a2a_agent(self) -> None:
        code, command, bind = self.publish(_slot(a2a=True))
        self.assertEqual(code, 0)
        self.assertEqual(command[command.index("--registration-type") + 1], "a2a")
        self.assertEqual(command[command.index("--agent-card-url") + 1], CARD_URL)
        self.assertNotIn("--agent-runtime-id", command)
        self.assertTrue(bind.call_args.kwargs["a2a"])

    def test_other_agents_still_register_as_adk(self) -> None:
        code, command, bind = self.publish(_slot())
        self.assertEqual(code, 0)
        self.assertEqual(command[command.index("--registration-type") + 1], "adk")
        self.assertIn("--agent-runtime-id", command)
        self.assertNotIn("--agent-card-url", command)
        self.assertFalse(bind.call_args.kwargs["a2a"])


class TestListing(unittest.TestCase):
    def test_find_listing_matches_an_a2a_listing_by_its_card(self) -> None:
        listing = {"name": "agents/7", "a2aAgentDefinition": {"jsonAgentCard": json.dumps(CARD)}}
        resource = f"projects/ssg-prj-agents-dev/locations/europe-west1/reasoningEngines/{ENGINE}"
        with patch.object(agent_deploy, "_ge_api", return_value={"agents": [listing]}):
            self.assertEqual(agent_deploy._find_listing(agent_deploy.GE_APPS["dev"], resource), "agents/7")


if __name__ == "__main__":
    unittest.main()
