"""Per-agent Terraform runner: name validation and read-only plan."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agents" / "scripts"))
import agent_deploy  # noqa: E402


class TestAgentTerraform(unittest.TestCase):
    def test_rejects_path_traversal_in_the_agent_name(self) -> None:
        for bad in ("../x", "Agent", "a/b", "", "1a"):
            self.assertEqual(agent_deploy._agent_terraform(bad, "dev", "plan", run=False), 1, bad)

    def test_dry_run_prints_commands_and_runs_nothing(self) -> None:
        with patch.object(agent_deploy.subprocess, "run") as run, \
                patch.object(agent_deploy, "AGENTS_DIR", Path(__file__).parent / "nope"):
            self.assertEqual(agent_deploy._agent_terraform("my_agent", "dev", "plan", run=False), 1)
            run.assert_not_called()

    def test_apply_agent_infra_reconciles_existing_engine_iam_after_apply(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = root / "my_agent"
            (agent_dir / "infra").mkdir(parents=True)
            (agent_dir / "infra" / "main.tf").write_text("# tf\n", encoding="utf-8")
            (agent_dir / "agent.yaml").write_text("name: my_agent\n", encoding="utf-8")
            fake_manifest = {"environments": {"dev": {"live": {"region": "europe-west1", "engine": ""}}}}

            with patch.object(agent_deploy, "AGENTS_DIR", root), \
                    patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    patch.object(agent_deploy, "_agent_terraform", return_value=0) as tf, \
                    patch.object(agent_deploy, "read_manifest", return_value=fake_manifest), \
                    patch.object(agent_deploy, "_load_engine_state", return_value="123456789"), \
                    patch.object(agent_deploy, "_grant_output_bucket_iam", return_value=True) as grant_bucket, \
                    patch.object(agent_deploy, "_grant_report_signer_iam", return_value=True) as grant_signer:
                rc = agent_deploy.apply_agent_infra(
                    "my_agent", env="dev", run=True, plan_only=False, slot="live", reconcile_iam=True
                )
            self.assertEqual(rc, 0)
            tf.assert_called_once_with("my_agent", "dev", "apply", True)
            grant_bucket.assert_called_once_with(
                agent_dir, fake_manifest, "dev", fake_manifest["environments"]["dev"]["live"], "123456789"
            )
            grant_signer.assert_called_once_with(
                agent_dir, "dev", fake_manifest["environments"]["dev"]["live"], "123456789"
            )

    def test_apply_agent_infra_reconcile_iam_fails_closed_or_skips_on_plan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = root / "my_agent"
            (agent_dir / "infra").mkdir(parents=True)
            (agent_dir / "infra" / "main.tf").write_text("# tf\n", encoding="utf-8")
            (agent_dir / "agent.yaml").write_text("name: my_agent\n", encoding="utf-8")
            fake_manifest = {"environments": {"dev": {"live": {"region": "europe-west1", "engine": ""}}}}

            # Plan-only never grants IAM even if reconcile_iam=True
            with patch.object(agent_deploy, "AGENTS_DIR", root), \
                    patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    patch.object(agent_deploy, "_agent_terraform", return_value=0), \
                    patch.object(agent_deploy, "_grant_output_bucket_iam") as grant_bucket:
                rc_plan = agent_deploy.apply_agent_infra(
                    "my_agent", env="dev", run=True, plan_only=True, slot="live", reconcile_iam=True
                )
            self.assertEqual(rc_plan, 0)
            grant_bucket.assert_not_called()

            # Fails closed if bucket IAM binding fails on post-merge apply
            with patch.object(agent_deploy, "AGENTS_DIR", root), \
                    patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    patch.object(agent_deploy, "_agent_terraform", return_value=0), \
                    patch.object(agent_deploy, "read_manifest", return_value=fake_manifest), \
                    patch.object(agent_deploy, "_load_engine_state", return_value="123456789"), \
                    patch.object(agent_deploy, "_grant_output_bucket_iam", return_value=False):
                rc_fail = agent_deploy.apply_agent_infra(
                    "my_agent", env="dev", run=True, plan_only=False, slot="live", reconcile_iam=True
                )
            self.assertEqual(rc_fail, 1)


if __name__ == "__main__":
    unittest.main()
