"""Tests verifying Dockerfile entrypoint and agent manifest compliance for agents-cli deployment."""

from __future__ import annotations

from pathlib import Path
import unittest
import yaml

AGENT_ROOT = Path(__file__).resolve().parent.parent


class TestContainerPackaging(unittest.TestCase):
    def test_dockerfile_matches_agent_runtime_template_standard(self) -> None:
        dockerfile = (AGENT_ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("uvicorn", dockerfile)
        self.assertIn("sgb_contract_agent.fast_api_app:app", dockerfile)
        self.assertIn("COPY ./libs ./libs", dockerfile)
        self.assertIn("AGENT_GATEWAY_ROOT_CERTIFICATES", dockerfile)
        self.assertNotIn("start_api_server.sh", dockerfile)

    def test_agent_yaml_specifies_modern_template_version(self) -> None:
        manifest_text = (AGENT_ROOT / "agent.yaml").read_text(encoding="utf-8")
        data = yaml.safe_load(manifest_text)
        self.assertEqual(data.get("template_version"), "1.4.0")
        self.assertEqual(data.get("name"), "sgb_contract_agent")
