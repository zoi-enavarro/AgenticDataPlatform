"""`detect`: which agent a run deploys, and what happens when a change touches several or none."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agents" / "scripts"))
import agent_deploy  # noqa: E402


class TestDetectAgent(unittest.TestCase):
    def detect(self, changed: list[str], agents: tuple[str, ...] = ("a_agent", "b_agent")) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as tmp, patch.object(agent_deploy, "AGENTS_DIR", Path(tmp)), \
                patch.object(agent_deploy, "ROOT", Path(tmp)), \
                patch.object(agent_deploy.shutil, "which", return_value="git"), \
                patch.object(agent_deploy.subprocess, "run",
                             return_value=SimpleNamespace(returncode=0, stdout="\n".join(changed))):
            for name in agents:
                (Path(tmp) / name).mkdir()
                (Path(tmp) / name / "agent.yaml").write_text("name: x\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = agent_deploy.detect_agent()
        return code, out.getvalue()

    def test_one_changed_agent_is_deployed(self) -> None:
        code, out = self.detect(["agents/a_agent/agent.yaml", "README.md"])
        self.assertEqual(code, 0)
        self.assertIn("variable=AGENT]a_agent", out)
        self.assertIn("variable=SKIP_DEPLOY]false", out)
        self.assertIn("variable=HasDeployableChange;isOutput=true]true", out)

    def test_primary_agent_with_secondary_env_is_deployed(self) -> None:
        code, out = self.detect(["agents/a_agent/agent.yaml", "agents/b_agent/deploy/dev.env"])
        self.assertEqual(code, 0)
        self.assertIn("variable=AGENT]a_agent", out)
        self.assertIn("variable=SKIP_DEPLOY]false", out)
        self.assertIn("variable=HasDeployableChange;isOutput=true]true", out)

    def test_no_changed_agent_skips_the_deploy(self) -> None:
        code, out = self.detect(["README.md"])
        self.assertEqual(code, 0)
        self.assertIn("variable=SKIP_DEPLOY]true", out)
        self.assertIn("variable=HasDeployableChange;isOutput=true]false", out)

    def test_several_changed_agents_skip_the_deploy_with_a_warning(self) -> None:
        code, out = self.detect(["agents/a_agent/agent.yaml", "agents/b_agent/agent.yaml"])
        self.assertEqual(code, 0)
        self.assertIn("variable=SKIP_DEPLOY]true", out)
        self.assertIn("variable=HasDeployableChange;isOutput=true]false", out)
        self.assertNotIn("variable=AGENT]", out)
        self.assertIn("##vso[task.logissue type=warning]", out)
        self.assertIn("a_agent, b_agent", out)
        self.assertIn("agentName", out)

    def test_env_only_changes_across_multiple_agents_skip_deploy(self) -> None:
        code, out = self.detect(["agents/a_agent/deploy/dev.env", "agents/b_agent/deploy/dev.env"])
        self.assertEqual(code, 0)
        self.assertIn("variable=SKIP_DEPLOY]true", out)
        self.assertIn("variable=HasDeployableChange;isOutput=true]false", out)
        self.assertNotIn("variable=AGENT]", out)
        self.assertIn("##vso[task.logissue type=warning]", out)
        self.assertIn("a_agent, b_agent", out)
        self.assertIn("agentName", out)


class TestCheckPrFreshnessAndAmbiguousDeployTemplates(unittest.TestCase):
    """Verify fail-closed check-pr-freshness (Edge Cases 3 & 4) and ManualValidation@1 agent delivery YAML."""

    SHA_A = "a" * 40
    SHA_B = "b" * 40

    def _base_env(self, **overrides: str) -> dict[str, str]:
        env = {
            "BUILD_REASON": "PullRequest",
            "SYSTEM_ACCESSTOKEN": "ado-oauth-token",
            "SYSTEM_TEAMFOUNDATIONCOLLECTIONURI": "https://dev.azure.com/SGBSMIT/",
            "SYSTEM_TEAMPROJECT": "SGBSMIT Agentic Data and AI Platform",
            "BUILD_REPOSITORY_ID": "repo-guid-agents",
            "SYSTEM_PULLREQUEST_PULLREQUESTID": "18400",
            "SYSTEM_PULLREQUEST_SOURCECOMMITID": self.SHA_A,
        }
        env.update(overrides)
        return env

    def test_active_pr_with_matching_commit_sha_passes(self) -> None:
        out = io.StringIO()
        pr_payload = {"status": "active", "lastMergeSourceCommit": {"commitId": self.SHA_A}}
        with patch.dict("os.environ", self._base_env(), clear=False), patch.object(
            agent_deploy, "_ado_get_json", return_value=pr_payload
        ), contextlib.redirect_stdout(out):
            rc = agent_deploy.main(["check-pr-freshness"])
        self.assertEqual(rc, 0)
        self.assertNotIn("SKIP_DEPLOY]true", out.getvalue())
        self.assertIn("OK: Pull Request #18400 is active", out.getvalue())

    def test_abandoned_or_completed_pr_sets_skip_deploy_and_exits_zero(self) -> None:
        for terminal_status in ("abandoned", "completed"):
            with self.subTest(status=terminal_status):
                out = io.StringIO()
                pr_payload = {"status": terminal_status, "lastMergeSourceCommit": {"commitId": self.SHA_A}}
                with patch.dict("os.environ", self._base_env(), clear=False), patch.object(
                    agent_deploy, "_ado_get_json", return_value=pr_payload
                ), contextlib.redirect_stdout(out):
                    rc = agent_deploy.verify_pr_freshness()
                self.assertEqual(rc, 0)
                self.assertIn("##vso[task.setvariable variable=SKIP_DEPLOY]true", out.getvalue())
                self.assertIn("##vso[task.logissue type=warning]", out.getvalue())

    def test_superseded_commit_sha_sets_skip_deploy_and_exits_zero(self) -> None:
        out = io.StringIO()
        pr_payload = {"status": "active", "lastMergeSourceCommit": {"commitId": self.SHA_B}}
        with patch.dict("os.environ", self._base_env(), clear=False), patch.object(
            agent_deploy, "_ado_get_json", return_value=pr_payload
        ), contextlib.redirect_stdout(out):
            rc = agent_deploy.verify_pr_freshness()
        self.assertEqual(rc, 0)
        self.assertIn("##vso[task.setvariable variable=SKIP_DEPLOY]true", out.getvalue())
        self.assertIn("head moved", out.getvalue())

    def test_missing_token_invalid_metadata_or_http_error_fails_closed(self) -> None:
        # 1. Missing SYSTEM_ACCESSTOKEN
        out_no_tok = io.StringIO()
        with patch.dict(
            "os.environ", self._base_env(SYSTEM_ACCESSTOKEN="", SYSTEM_ACCESS_TOKEN=""), clear=False
        ), contextlib.redirect_stdout(out_no_tok):
            self.assertEqual(agent_deploy.verify_pr_freshness(), 1)
        self.assertIn("type=error", out_no_tok.getvalue())

        # 2. Invalid PR ID
        out_bad_pr = io.StringIO()
        with patch.dict(
            "os.environ", self._base_env(SYSTEM_PULLREQUEST_PULLREQUESTID="0"), clear=False
        ), contextlib.redirect_stdout(out_bad_pr):
            self.assertEqual(agent_deploy.verify_pr_freshness(), 1)

        # 3. Missing or malformed 40-char SHA
        out_empty_sha = io.StringIO()
        with patch.dict(
            "os.environ", self._base_env(SYSTEM_PULLREQUEST_SOURCECOMMITID=""), clear=False
        ), contextlib.redirect_stdout(out_empty_sha):
            self.assertEqual(agent_deploy.verify_pr_freshness(), 1)
        self.assertIn("type=error", out_empty_sha.getvalue())
        self.assertNotIn("SKIP_DEPLOY]true", out_empty_sha.getvalue())

        out_bad_sha = io.StringIO()
        with patch.dict(
            "os.environ", self._base_env(SYSTEM_PULLREQUEST_SOURCECOMMITID="not-a-sha"), clear=False
        ), contextlib.redirect_stdout(out_bad_sha):
            self.assertEqual(agent_deploy.verify_pr_freshness(), 1)

        # 4. HTTP / REST failure fails closed
        out_http_err = io.StringIO()
        with patch.dict("os.environ", self._base_env(), clear=False), patch.object(
            agent_deploy, "_ado_get_json", side_effect=RuntimeError("HTTP 503 Service Unavailable")
        ), contextlib.redirect_stdout(out_http_err):
            self.assertEqual(agent_deploy.verify_pr_freshness(), 1)
        self.assertIn("type=error", out_http_err.getvalue())
        self.assertNotIn("SKIP_DEPLOY]true", out_http_err.getvalue())

    def test_agent_delivery_and_deploy_yaml_wire_manual_validation_and_pre_wif_freshness(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        delivery = (repo_root / "pipelines" / "agent-delivery.yml").read_text(encoding="utf-8")
        deploy = (repo_root / "agents" / "deploy.yml").read_text(encoding="utf-8")

        self.assertIn("name: detect_target", delivery)
        self.assertIn("dependencies.CheckAndTest.outputs['check_and_test.detect_target.HasDeployableChange'], 'true'", delivery)
        self.assertIn(
            "eq(dependencies.CheckAndTest.outputs['check_and_test.pr_review.ReviewVerdict'], 'CLEAR_PASS')",
            delivery,
        )
        self.assertIn("ne('${{ parameters.devReviewMode }}', 'mandatory')", delivery)
        self.assertNotIn("job: approve_ambiguous_dev_deploy", delivery)
        self.assertNotIn("task: ManualValidation@1", delivery)
        self.assertNotIn("and(ne(variables['Build.Reason'], 'PullRequest'), succeeded())", delivery)
        self.assertLess(delivery.index("template: steps/antigravity-pr-review.yml"), delivery.index("name: detect_target"))

        self.assertIn("check-pr-freshness", deploy)
        self.assertLess(deploy.index("check-pr-freshness"), deploy.index("template: ../gcp/wif-auth.yml"))
        self.assertIn("skipOnSkipDeploy: true", deploy)
        self.assertIn("check-approval --ado-env", deploy)


if __name__ == "__main__":
    unittest.main()
