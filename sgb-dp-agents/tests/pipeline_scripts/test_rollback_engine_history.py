"""Unit tests for tasks.py engine history tracking and rollback command."""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import agent_deploy


AGENT_YAML = """\
schema_version: 2
template_version: 1.3.0
name: sgb_example_agent
display_name: sgb-example-agent
description: Example agent.
owner: grp-sgb-team
user_group: grp-sgb-users
business_units: [IT]
tools:
  own: []
  mcp: []
  google: []
  apis: []
  agents: []
egress_hostnames: []
storage:
  bucket: my-bucket
feedback:
  dataset: my_dataset
  table: my_table
environments:
  dev:
    live:
      engine: "222"
      region: europe-west1
      protected: false
      gateway_attached: false
      listings: [dev]
  prod:
    live:
      engine: "888"
      region: europe-west1
      protected: false
      gateway_attached: true
      listings: [prod]
quality:
  tool_trajectory_avg_score: 0.8
  response_match_score: 0.8
"""


class TestEngineHistory(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.agent_dir = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_record_engine_history_creates_file_and_appends(self) -> None:
        agent_deploy._record_engine_history(self.agent_dir, "dev", "111")
        history_file = self.agent_dir / ".engine_history.json"
        self.assertTrue(history_file.is_file())
        data = json.loads(history_file.read_text(encoding="utf-8"))
        self.assertEqual(data, {"dev": ["111"]})

    def test_record_engine_history_avoids_duplicate_adjacent(self) -> None:
        agent_deploy._record_engine_history(self.agent_dir, "dev", "111")
        agent_deploy._record_engine_history(self.agent_dir, "dev", "111")
        history_file = self.agent_dir / ".engine_history.json"
        data = json.loads(history_file.read_text(encoding="utf-8"))
        self.assertEqual(data, {"dev": ["111"]})

        agent_deploy._record_engine_history(self.agent_dir, "dev", "222")
        data = json.loads(history_file.read_text(encoding="utf-8"))
        self.assertEqual(data, {"dev": ["111", "222"]})

    def test_record_engine_history_multiple_environments(self) -> None:
        agent_deploy._record_engine_history(self.agent_dir, "dev", "111")
        agent_deploy._record_engine_history(self.agent_dir, "prod", "333")
        data = json.loads((self.agent_dir / ".engine_history.json").read_text(encoding="utf-8"))
        self.assertEqual(data, {"dev": ["111"], "prod": ["333"]})


class TestRollbackAgent(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.agents_dir = root / "agents"
        self.agent_dir = self.agents_dir / "sgb_example_agent"
        self.agent_dir.mkdir(parents=True)
        (self.agent_dir / "agent.yaml").write_text(AGENT_YAML, encoding="utf-8")

        self.patches = [
            patch.object(agent_deploy, "ROOT", root),
            patch.object(agent_deploy, "AGENTS_DIR", self.agents_dir),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()
        self.temp.cleanup()

    def test_rollback_agent_missing_agent_returns_1(self) -> None:
        ret = agent_deploy.rollback_agent("non_existent_agent")
        self.assertEqual(ret, 1)

    def test_rollback_agent_missing_slot_returns_1(self) -> None:
        ret = agent_deploy.rollback_agent("sgb_example_agent", env="dev", slot="canary")
        self.assertEqual(ret, 1)

    def test_rollback_dry_run(self) -> None:
        history = {"dev": ["111", "222"]}
        (self.agent_dir / ".engine_history.json").write_text(json.dumps(history), encoding="utf-8")

        buf = io.StringIO()
        with patch("sys.stdout", buf):
            ret = agent_deploy.rollback_agent("sgb_example_agent", env="dev", slot="live", run=False)

        self.assertEqual(ret, 0)
        output = buf.getvalue()
        self.assertIn("Rolling back agent 'sgb_example_agent' on dev (slot: live): 222 -> 111", output)
        self.assertIn("Dry run. Nothing was rolled back. Add --run to execute.", output)

        manifest = agent_deploy.read_manifest(self.agent_dir / "agent.yaml")
        self.assertEqual(manifest["environments"]["dev"]["live"]["engine"], "222")

    @patch.object(agent_deploy, "_in_pipeline", return_value=True)
    def test_rollback_explicit_to_engine_run(self, _pipeline) -> None:
        with patch.object(agent_deploy, "publish_agent", return_value=0) as mock_pub, \
                patch.object(agent_deploy, "_gcloud", return_value=(True, "203848094741")), \
                patch.object(agent_deploy, "_grant_agent_runtime_iam", return_value=True) as mock_runtime_iam, \
                patch.object(agent_deploy, "_grant_mcp_egress", return_value=True) as mock_mcp_egress:
            buf = io.StringIO()
            with patch("sys.stdout", buf):
                ret = agent_deploy.rollback_agent("sgb_example_agent", env="dev", slot="live", to_engine="999", run=True)

            self.assertEqual(ret, 0)
            mock_pub.assert_called_once_with("sgb_example_agent", env="dev", slot="live", run=True)
            mock_runtime_iam.assert_called_once_with("ssg-prj-agents-dev", "203848094741", "europe-west1", "999")
            mock_mcp_egress.assert_called_once()

        manifest = agent_deploy.read_manifest(self.agent_dir / "agent.yaml")
        self.assertEqual(manifest["environments"]["dev"]["live"]["engine"], "999")

    @patch.object(agent_deploy, "_in_pipeline", return_value=True)
    def test_rollback_from_history_run(self, _pipeline) -> None:
        history = {"dev": ["100", "111", "222"]}
        (self.agent_dir / ".engine_history.json").write_text(json.dumps(history), encoding="utf-8")

        with patch.object(agent_deploy, "publish_agent", return_value=0) as mock_pub, \
                patch.object(agent_deploy, "_gcloud", return_value=(True, "203848094741")), \
                patch.object(agent_deploy, "_grant_agent_runtime_iam", return_value=True), \
                patch.object(agent_deploy, "_grant_mcp_egress", return_value=True):
            buf = io.StringIO()
            with patch("sys.stdout", buf):
                ret = agent_deploy.rollback_agent("sgb_example_agent", env="dev", slot="live", run=True)

            self.assertEqual(ret, 0)
            mock_pub.assert_called_once_with("sgb_example_agent", env="dev", slot="live", run=True)

        manifest = agent_deploy.read_manifest(self.agent_dir / "agent.yaml")
        self.assertEqual(manifest["environments"]["dev"]["live"]["engine"], "111")

    @patch.object(agent_deploy, "_in_pipeline", return_value=True)
    def test_rollback_in_the_pipeline_reads_and_records_the_engine_state(self, _pipeline) -> None:
        # A pipeline checkout has no engine in agent.yaml: the current engine comes from GCS state,
        # and the rollback target is written back there so the next deploy does not overwrite it.
        (self.agent_dir / "agent.yaml").write_text(AGENT_YAML.replace('engine: "222"', 'engine: ""'), encoding="utf-8")
        with patch.object(agent_deploy, "_load_engine_state", return_value="222"), \
                patch.object(agent_deploy, "publish_agent", return_value=0), \
                patch.object(agent_deploy, "_gcloud", return_value=(True, "203848094741")), \
                patch.object(agent_deploy, "_grant_agent_runtime_iam", return_value=True), \
                patch.object(agent_deploy, "_grant_mcp_egress", return_value=True), \
                patch.object(agent_deploy, "_persist_engine_state", return_value=True) as mock_persist:
            buf = io.StringIO()
            with patch("sys.stdout", buf):
                ret = agent_deploy.rollback_agent("sgb_example_agent", env="dev", slot="live", to_engine="111", run=True)
        self.assertEqual(ret, 0)
        self.assertIn("222 -> 111", buf.getvalue())
        mock_persist.assert_called_once_with("dev", "sgb_example_agent", "live", "111")

    @patch.object(agent_deploy, "_in_pipeline", return_value=True)
    def test_rollback_fails_when_the_engine_state_cannot_be_recorded(self, _pipeline) -> None:
        with patch.object(agent_deploy, "publish_agent", return_value=0), \
                patch.object(agent_deploy, "_gcloud", return_value=(True, "203848094741")), \
                patch.object(agent_deploy, "_grant_agent_runtime_iam", return_value=True), \
                patch.object(agent_deploy, "_grant_mcp_egress", return_value=True), \
                patch.object(agent_deploy, "_persist_engine_state", return_value=False):
            with patch("sys.stdout", io.StringIO()):
                ret = agent_deploy.rollback_agent("sgb_example_agent", env="dev", slot="live", to_engine="111", run=True)
        self.assertEqual(ret, 1)

    def test_rollback_no_history_no_to_engine_returns_1(self) -> None:
        with patch.object(agent_deploy, "_engines_with_display_name", return_value=[]):
            buf = io.StringIO()
            with patch("sys.stdout", buf):
                ret = agent_deploy.rollback_agent("sgb_example_agent", env="dev", slot="live")
            self.assertEqual(ret, 1)

    def test_rollback_dynamic_engine_fallback(self) -> None:
        with patch.object(agent_deploy, "_engines_with_display_name", return_value=["111", "222"]):
            buf = io.StringIO()
            with patch("sys.stdout", buf):
                ret = agent_deploy.rollback_agent("sgb_example_agent", env="dev", slot="live", run=False)
            self.assertEqual(ret, 0)
            output = buf.getvalue()
            self.assertIn("Rolling back agent 'sgb_example_agent' on dev (slot: live): 222 -> 111", output)

    def test_cli_rollback_subcommand(self) -> None:
        with patch.object(agent_deploy, "rollback_agent", return_value=0) as mock_rollback:
            ret = agent_deploy.main(["rollback", "sgb_example_agent", "--env", "prod", "--slot", "live", "--to-engine", "555", "--run"])
            self.assertEqual(ret, 0)
            mock_rollback.assert_called_once_with(
                "sgb_example_agent", env="prod", slot="live", to_engine="555", run=True
            )

    def test_cli_rollback_normalizes_none_sentinel(self) -> None:
        with patch.object(agent_deploy, "rollback_agent", return_value=0) as mock_rollback:
            ret = agent_deploy.main(["rollback", "sgb_example_agent", "--env", "dev", "--slot", "live", "--to-engine", "none"])
            self.assertEqual(ret, 0)
            mock_rollback.assert_called_once_with(
                "sgb_example_agent", env="dev", slot="live", to_engine=None, run=False
            )
