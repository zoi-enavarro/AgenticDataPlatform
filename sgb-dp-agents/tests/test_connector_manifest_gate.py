"""Unit tests for tools.connectors validation wired into tasks.py _check_manifest / _check_tools."""

from __future__ import annotations

from pathlib import Path
import unittest

import tasks


def _write_agent_yaml(agent_dir: Path, connectors_block: str = "") -> None:
    agent_dir.mkdir(parents=True, exist_ok=True)
    content = f"""schema_version: 2
template_version: 1.0.0
name: {agent_dir.name}
display_name: test-agent
description: Test agent for connector manifest validation
owner: Test Owner
department: legal
business_units:
  - SGB-SMIT
tools:
  own: []
  mcp: []
  google: []
  apis: []
  agents: []
{connectors_block}egress_hostnames: []
storage:
  bucket: sgb-test-bucket
feedback:
  dataset: sgb_feedback
feedback_readers: []
environments:
  dev:
    live:
      engine: cloud_run
      region: europe-west3
      protected: false
      gateway_attached: true
      listings:
        - dev
      listing_users:
        - test.user@sgb-smit.group
  prod: {{}}
quality:
  tool_trajectory_avg_score: 0.8
  response_match_score: 0.7
"""
    (agent_dir / "agent.yaml").write_text(content, encoding="utf-8")


class TestConnectorManifestGate(unittest.TestCase):
    def setUp(self) -> None:
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.agent_dir = Path(self._tmp.name) / "test_agent"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_manifest_without_connectors_passes(self) -> None:
        _write_agent_yaml(self.agent_dir)
        problems, manifest = tasks._check_manifest(self.agent_dir)
        self.assertEqual(problems, [])
        self.assertIsNotNone(manifest)

    def test_manifest_with_valid_connectors_passes(self) -> None:
        _write_agent_yaml(
            self.agent_dir,
            """  connectors:
    - name: outlook
      capabilities:
        - read_mail
        - download_attachments
    - name: onedrive
      capabilities:
        - read_files
        - stage_files
    - name: sharepoint
      capabilities:
        - read_documents
        - stage_documents
""",
        )
        problems, _ = tasks._check_manifest(self.agent_dir)
        self.assertEqual(problems, [])

    def test_unknown_connector_name_rejected_by_gate(self) -> None:
        _write_agent_yaml(
            self.agent_dir,
            """  connectors:
    - name: salesforce
      capabilities:
        - read_mail
""",
        )
        problems, _ = tasks._check_manifest(self.agent_dir)
        self.assertTrue(
            any("tools.connectors 'salesforce' must be one of" in p for p in problems),
            problems,
        )

    def test_empty_capabilities_rejected_by_gate(self) -> None:
        _write_agent_yaml(
            self.agent_dir,
            """  connectors:
    - name: outlook
      capabilities: []
""",
        )
        problems, _ = tasks._check_manifest(self.agent_dir)
        self.assertTrue(
            any("needs a non-empty capabilities list" in p for p in problems),
            problems,
        )

    def test_unknown_capability_rejected_by_gate(self) -> None:
        _write_agent_yaml(
            self.agent_dir,
            """  connectors:
    - name: outlook
      capabilities:
        - non_existent_capability
""",
        )
        problems, _ = tasks._check_manifest(self.agent_dir)
        self.assertTrue(
            any("Invalid capability 'non_existent_capability'" in p for p in problems),
            problems,
        )

    def test_blocked_tool_in_capabilities_rejected_by_gate(self) -> None:
        _write_agent_yaml(
            self.agent_dir,
            """  connectors:
    - name: outlook
      capabilities:
        - send_mail
""",
        )
        problems, _ = tasks._check_manifest(self.agent_dir)
        self.assertTrue(
            any("blocked by platform policy" in p for p in problems),
            problems,
        )

    def test_non_list_connectors_rejected_by_gate(self) -> None:
        _write_agent_yaml(
            self.agent_dir,
            """  connectors: not-a-list
""",
        )
        problems, _ = tasks._check_manifest(self.agent_dir)
        self.assertTrue(
            any("tools.connectors must be a list" in p for p in problems),
            problems,
        )


if __name__ == "__main__":
    unittest.main()
