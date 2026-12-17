"""Unit tests for placeholder_text and starter_prompts validation in tasks.py / agent_check.py."""

from __future__ import annotations

import tempfile
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tasks


def _write_manifest(agent_dir: Path, extra: str = "") -> None:
    agent_dir.mkdir(parents=True, exist_ok=True)
    content = f"""schema_version: 2
template_version: 1.0.0
name: {agent_dir.name}
display_name: test-agent
description: Test agent for manifest prompt validation
{extra}owner: Test Owner
department: legal
business_units:
  - SGB-SMIT
tools:
  own: []
  mcp: []
  google: []
  apis: []
  agents: []
egress_hostnames: []
storage:
  bucket: sgb-test-bucket
feedback:
  dataset: sgb_feedback
feedback_readers: []
environments:
  dev:
    live:
      engine: cloud_run
      region: europe-west1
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


class ManifestPromptsValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.agent_dir = Path(self.tmp.name) / "test_agent"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_valid_placeholder_and_starter_prompts(self) -> None:
        extra = """placeholder_text: "Ask a question..."
starter_prompts:
  - "Prompt 1"
  - "Prompt 2"
"""
        _write_manifest(self.agent_dir, extra)
        problems, manifest = tasks._check_manifest(self.agent_dir)
        self.assertEqual(problems, [])
        self.assertEqual(manifest.get("placeholder_text"), "Ask a question...")
        self.assertEqual(manifest.get("starter_prompts"), ["Prompt 1", "Prompt 2"])

    def test_empty_placeholder_text_rejected(self) -> None:
        extra = """placeholder_text: ""
"""
        _write_manifest(self.agent_dir, extra)
        problems, _ = tasks._check_manifest(self.agent_dir)
        self.assertTrue(any("placeholder_text must be a non-empty string" in p for p in problems), problems)

    def test_empty_starter_prompts_rejected(self) -> None:
        extra = """starter_prompts: []
"""
        _write_manifest(self.agent_dir, extra)
        problems, _ = tasks._check_manifest(self.agent_dir)
        self.assertTrue(any("starter_prompts must be a non-empty list of non-empty strings" in p for p in problems), problems)

    def test_starter_prompts_with_empty_string_rejected(self) -> None:
        extra = """starter_prompts:
  - "Valid prompt"
  - ""
"""
        _write_manifest(self.agent_dir, extra)
        problems, _ = tasks._check_manifest(self.agent_dir)
        self.assertTrue(any("starter_prompts must be a non-empty list of non-empty strings" in p for p in problems), problems)

    def test_starter_prompts_exceeding_five_items_rejected(self) -> None:
        extra = """starter_prompts:
  - "Prompt 1"
  - "Prompt 2"
  - "Prompt 3"
  - "Prompt 4"
  - "Prompt 5"
  - "Prompt 6"
"""
        _write_manifest(self.agent_dir, extra)
        problems, _ = tasks._check_manifest(self.agent_dir)
        self.assertTrue(any("starter_prompts has 6 prompts; Gemini Enterprise limit is at most 5" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
