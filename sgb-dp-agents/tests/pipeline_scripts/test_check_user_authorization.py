"""Unit tests for the shared Gemini Enterprise user authorization: manifest key, check rule, publish, template."""

from __future__ import annotations

import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import agent_check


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


class TestManifestKey(unittest.TestCase):
    def problems(self, slot: dict) -> list[str]:
        return agent_check._check_environments({"dev": {"live": slot}, "prod": {}})

    def test_key_is_optional(self) -> None:
        # Existing agents (for example sgb_contract_agent) have no such key and must keep passing.
        self.assertEqual(self.problems(_slot()), [])

    def test_true_and_false_are_valid(self) -> None:
        for value in (True, False):
            self.assertEqual(self.problems(_slot(user_authorization=value)), [], value)

    def test_must_be_boolean(self) -> None:
        for bad in ("true", "yes", 1, 0, None, []):
            problems = self.problems(_slot(user_authorization=bad))
            self.assertTrue(any("user_authorization must be true or false" in p for p in problems), bad)

    def test_unknown_keys_are_still_rejected(self) -> None:
        self.assertTrue(self.problems(_slot(authorization_id="x")))

    def test_required_keys_are_still_required(self) -> None:
        slot = _slot(user_authorization=True)
        del slot["engine"]
        self.assertTrue(self.problems(slot))




class TestCheckRule(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.agent_dir = Path(self.temp.name) / "sgb_example_agent"
        (self.agent_dir / "sgb_example_agent" / "tools").mkdir(parents=True)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def tool(self, text: str) -> None:
        (self.agent_dir / "sgb_example_agent" / "tools" / "t.py").write_text(text, encoding="utf-8")

    def manifest(self, dev=None, prod=None) -> dict:
        return {"environments": {"dev": {"live": dev} if dev is not None else {}, "prod": {"live": prod} if prod is not None else {}}}

    USES = "from sgb_agent_auth import ge_authorized_tool\n\n@ge_authorized_tool\ndef t(credential=None):\n    return {}\n"

    def test_every_slot_requires_user_authorization_even_without_tool(self) -> None:
        self.tool("def t():\n    return {}\n")
        problems = agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot()))
        self.assertEqual(len(problems), 1)
        self.assertIn("environments.dev.live.user_authorization is not true", problems[0])

    def test_tool_using_the_token_with_the_switch_off_fails(self) -> None:
        self.tool(self.USES)
        problems = agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot(user_authorization=False)))
        self.assertEqual(len(problems), 1)
        self.assertIn("environments.dev.live.user_authorization is not true", problems[0])

    def test_missing_key_counts_as_off(self) -> None:
        self.tool(self.USES)
        self.assertEqual(len(agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot()))), 1)

    def test_tool_using_the_token_with_the_switch_on_passes(self) -> None:
        self.tool(self.USES)
        self.assertEqual(agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot(user_authorization=True))), [])

    def test_empty_prod_slot_is_ignored(self) -> None:
        # Only slots that exist are checked: prod is `{}` until the agent is promoted.
        self.tool(self.USES)
        manifest = {"environments": {"dev": {"live": _slot(user_authorization=True)}, "prod": {}}}
        self.assertEqual(agent_check._check_user_authorization(self.agent_dir, manifest), [])

    def test_every_existing_slot_is_checked(self) -> None:
        self.tool(self.USES)
        problems = agent_check._check_user_authorization(
            self.agent_dir, self.manifest(dev=_slot(user_authorization=True), prod=_slot(user_authorization=False))
        )
        self.assertEqual(len(problems), 1)
        self.assertIn("environments.prod.live", problems[0])

    def test_switch_on_without_a_tool_requires_agent_auth_wiring(self) -> None:
        self.tool("def t():\n    return {}\n")
        problems = agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot(user_authorization=True)))
        self.assertEqual(len(problems), 1)
        self.assertIn("user_authorization: true is set", problems[0])
        (self.agent_dir / "sgb_example_agent" / "agent.py").write_text(
            "from sgb_agent_auth import require_user_oauth_before_model_callback\n",
            encoding="utf-8",
        )
        self.assertEqual(agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot(user_authorization=True))), [])

    def test_a_mention_in_a_comment_counts(self) -> None:
        self.tool("# TODO wrap with ge_authorized_tool later\ndef t():\n    return {}\n")
        self.assertEqual(len(agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot()))), 1)

    def test_a_tool_in_a_subfolder_is_ignored_unless_top_level_tools_or_agent_wires_auth(self) -> None:
        sub = self.agent_dir / "sgb_example_agent" / "tools" / "gmail"
        sub.mkdir()
        (sub / "x.py").write_text(self.USES, encoding="utf-8")
        self.assertEqual(len(agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot()))), 1)

    def test_a_tool_built_with_the_wrapper_class_counts(self) -> None:
        self.tool("from sgb_agent_auth import GeminiEnterpriseUserAuthorizedTool\n\nTOOL = GeminiEnterpriseUserAuthorizedTool(func=print)\n")
        self.assertEqual(len(agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot()))), 1)

    def test_agent_without_a_tools_folder_still_requires_slot_flag_and_agent_py_auth(self) -> None:
        (self.agent_dir / "sgb_example_agent" / "tools").rmdir()
        (self.agent_dir / "sgb_example_agent" / "agent.py").write_text(
            "from sgb_agent_auth import require_user_oauth_before_model_callback\n",
            encoding="utf-8",
        )
        self.assertEqual(
            agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot(user_authorization=True))),
            [],
        )
        self.assertEqual(len(agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot()))), 1)

    def test_malformed_environments_do_not_crash(self) -> None:
        self.tool(self.USES)
        self.assertEqual(agent_check._check_user_authorization(self.agent_dir, {"environments": {"dev": "oops", "prod": None}}), [])

    def test_get_delegated_access_token_in_package_module_counts(self) -> None:
        (self.agent_dir / "sgb_example_agent" / "mcp_client.py").write_text(
            "from sgb_agent_auth import get_delegated_access_token\n", encoding="utf-8"
        )
        self.assertEqual(len(agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot()))), 1)

    def test_mcp_in_manifest_requires_user_authorization_and_auth_wiring(self) -> None:
        manifest = self.manifest(dev=_slot(user_authorization=False))
        manifest["tools"] = {"mcp": [{"name": "sgb-docx-templater-mcp", "env_var": "DOCX_MCP_URL"}]}
        problems = agent_check._check_user_authorization(self.agent_dir, manifest)
        self.assertEqual(len(problems), 2)
        self.assertTrue(any("must wire sgb_agent_auth" in p for p in problems))
        self.assertTrue(any("environments.dev.live.user_authorization is not true" in p for p in problems))

    def test_mixed_delegated_and_local_fallback_in_same_function_fails(self) -> None:
        self.tool(
            "from sgb_agent_auth import get_delegated_access_token, get_local_bearer_token, is_adk_local_dev\n\n"
            "def bad_tool(state):\n"
            "    tok = get_delegated_access_token(state)\n"
            "    if not tok and is_adk_local_dev():\n"
            "        tok = get_local_bearer_token()\n"
            "    return tok\n"
        )
        problems = agent_check._check_user_authorization(
            self.agent_dir, self.manifest(dev=_slot(user_authorization=True))
        )
        self.assertEqual(len(problems), 1)
        self.assertIn("bad_tool: mixes delegated OAuth auth with local ADC/gcloud fallback", problems[0])

    def test_separate_local_and_ge_functions_pass(self) -> None:
        self.tool(
            "from sgb_agent_auth import get_delegated_access_token, get_local_bearer_token\n\n"
            "def tool_ge(state):\n"
            "    return get_delegated_access_token(state)\n\n"
            "def tool_local():\n"
            "    return get_local_bearer_token()\n"
        )
        self.assertEqual(
            agent_check._check_user_authorization(self.agent_dir, self.manifest(dev=_slot(user_authorization=True))),
            [],
        )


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

RESOURCE = "projects/111908506219/locations/eu/authorizations/ge-user-oauth"




class TestTemplate(unittest.TestCase):
    def test_template_ships_the_switch_on_and_stays_valid(self) -> None:
        root = Path(__file__).resolve().parents[2]  # this repo: templates/agent is here, the scripts are not
        text = (root / "templates" / "agent" / "agent.yaml").read_text(encoding="utf-8")
        rendered = re.sub(r"\{\{\s*\w+\s*\}\}", "x", text)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "agent.yaml"
            path.write_text(rendered, encoding="utf-8")
            manifest = agent_check.read_manifest(path)
        slot = manifest["environments"]["dev"]["live"]
        self.assertIs(slot["user_authorization"], True)
        self.assertEqual(agent_check._check_environments(manifest["environments"]), [])

    def test_template_version_is_bumped(self) -> None:
        root = Path(__file__).resolve().parents[2]  # this repo: templates/agent is here, the scripts are not
        version = (root / "templates" / "agent" / "VERSION").read_text(encoding="utf-8").strip()
        self.assertGreaterEqual(tuple(int(part) for part in version.split(".")), (1, 4, 0))


if __name__ == "__main__":
    unittest.main()
