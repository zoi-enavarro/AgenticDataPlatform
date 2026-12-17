"""The evaluation gate in agents/deploy.yml keeps the GCP sign-in token fresh while a long eval runs."""

from __future__ import annotations

import unittest
from pathlib import Path

import yaml

DEPLOY_YML = Path(__file__).resolve().parent.parent / "agents" / "deploy.yml"


def _eval_gate_step() -> dict:
    found: list[dict] = []

    def walk(node) -> None:
        if isinstance(node, dict):
            if str(node.get("displayName", "")).startswith("Evaluation gate"):
                found.append(node)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(yaml.safe_load(DEPLOY_YML.read_text(encoding="utf-8")))
    assert len(found) == 1, "expected exactly one evaluation gate step"
    return found[0]


class EvalGateOidcRefreshTest(unittest.TestCase):
    def test_step_receives_the_inputs_the_refresher_needs(self):
        env = _eval_gate_step()["env"]
        self.assertEqual(env["SYSTEM_ACCESSTOKEN"], "$(System.AccessToken)")
        self.assertEqual(env["SYSTEM_OIDCREQUESTURI"], "$(System.OidcRequestUri)")

    def test_a_background_refresher_rewrites_the_token_file_and_is_cleaned_up(self):
        script = _eval_gate_step()["script"]
        self.assertIn("refresh_ado_oidc_token()", script)
        self.assertIn("mv -f \"${tmp_jwt}\" /tmp/ado_oidc_token.jwt", script)
        self.assertIn("sleep 240", script)
        self.assertIn("trap cleanup_oidc_refresher EXIT INT TERM", script)
        self.assertLess(script.index("OIDC_REFRESHER_PID=\"$!\""), script.index("eval \"$(AGENT)\""))

    def test_a_fresh_token_is_fetched_once_before_the_loop_starts(self):
        lines = [line.strip() for line in _eval_gate_step()["script"].splitlines()]
        calls = [i for i, line in enumerate(lines) if line == "refresh_ado_oidc_token"]
        self.assertEqual(len(calls), 2, "one call before the loop and one inside it")
        trap_line = next(i for i, line in enumerate(lines) if line.startswith("trap cleanup_oidc_refresher"))
        sleep_line = next(i for i, line in enumerate(lines) if line.startswith("sleep 240"))
        self.assertLess(trap_line, calls[0])
        self.assertLess(calls[0], sleep_line)

    def test_the_branch_code_under_eval_does_not_get_the_azure_devops_tokens(self):
        script = _eval_gate_step()["script"]
        self.assertIn("env -u SYSTEM_ACCESSTOKEN -u SYSTEM_OIDCREQUESTURI", script)
        run_line = next(line for line in script.splitlines() if "agent_check" in line or "$(checkScript)" in line)
        self.assertIn("python", run_line)

    def test_the_gate_is_still_fail_closed(self):
        script = _eval_gate_step()["script"]
        self.assertTrue(script.startswith("set -euo pipefail"))
        self.assertIn("ne(variables['SKIP_DEPLOY'], 'true')", _eval_gate_step()["condition"])


if __name__ == "__main__":
    unittest.main()
