"""Structure tests for the sgb-dp-mcp CI/CD pipeline entry file (AB#54696).

The sgb-dp-mcp pipeline (.azuredevops/azure-pipelines.yml, Pipeline 147) is a thin
entry file that declares the 'Run pipeline' parameters and extends the canonical
MCP delivery pipeline in sgb-dp-pipeline-templates (pipelines/mcp-delivery.yml).
"""

from __future__ import annotations

import unittest
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None  # type: ignore[assignment]

REPO_ROOT = Path(__file__).resolve().parent.parent
ENTRY_PIPELINE = REPO_ROOT / ".azuredevops" / "azure-pipelines.yml"
INFRA_PIPELINE = REPO_ROOT / "pipelines" / "infra.yml"


class TestMcpDeliveryPipeline(unittest.TestCase):
    """Validates .azuredevops/azure-pipelines.yml against the mcp-delivery.yml contract."""

    def setUp(self) -> None:
        self.assertTrue(ENTRY_PIPELINE.is_file(), f"Missing {ENTRY_PIPELINE}")
        self.text = ENTRY_PIPELINE.read_text(encoding="utf-8")
        self.doc = yaml.safe_load(self.text) if yaml is not None else None

    def test_legacy_duplicate_pipeline_files_removed(self) -> None:
        """Duplicate root azure-pipelines.yml and local pipelines/mcp.yml must not exist."""
        self.assertFalse(
            (REPO_ROOT / "azure-pipelines.yml").exists(),
            "Root azure-pipelines.yml must be removed (Pipeline 147 uses .azuredevops/azure-pipelines.yml)",
        )
        self.assertFalse(
            (REPO_ROOT / "pipelines" / "mcp.yml").exists(),
            "Local pipelines/mcp.yml must be removed (consolidated into sgb-dp-pipeline-templates)",
        )
        self.assertTrue(
            INFRA_PIPELINE.is_file(),
            "pipelines/infra.yml must remain intact for Terraform infrastructure provisioning",
        )

    def test_extends_mcp_delivery_template_at_release_tag(self) -> None:
        self.assertIn("template: pipelines/mcp-delivery.yml@templates", self.text)
        self.assertIn("sgb-dp-pipeline-templates", self.text)
        self.assertIn("ref: refs/tags/v1.4.4", self.text)
        if self.doc is not None:
            self.assertEqual(self.doc["extends"]["template"], "pipelines/mcp-delivery.yml@templates")
            repo = self.doc["resources"]["repositories"][0]
            self.assertEqual(repo["repository"], "templates")
            self.assertTrue(repo["name"].endswith("sgb-dp-pipeline-templates"))
            self.assertEqual(str(repo["ref"]), "refs/tags/v1.4.4")

    def test_run_pipeline_parameters_and_passthrough(self) -> None:
        for param in ("mcpName", "environmentName", "action", "rollbackRevision"):
            self.assertIn(f"name: {param}", self.text)
            self.assertIn(f"{param}: ${{{{ parameters.{param} }}}}", self.text)

        if self.doc is not None:
            params = {p["name"]: p for p in self.doc["parameters"]}
            self.assertEqual(params["mcpName"]["default"], "")
            self.assertEqual(params["environmentName"]["default"], "dev")
            self.assertEqual(params["environmentName"]["values"], ["dev", "prod"])
            self.assertEqual(params["action"]["default"], "deploy")
            self.assertEqual(params["action"]["values"], ["deploy", "rollback"])
            self.assertEqual(params["rollbackRevision"]["default"], "")

            passed = self.doc["extends"]["parameters"]
            for name in ("mcpName", "environmentName", "action", "rollbackRevision"):
                self.assertEqual(passed[name], f"${{{{ parameters.{name} }}}}")

    def test_triggers_on_main_for_mcp_libs_and_infra(self) -> None:
        for path in ("mcp/**", "libs/**", "infra/**", "tasks.py", ".azuredevops/azure-pipelines.yml"):
            self.assertIn(path, self.text)
        if self.doc is not None:
            trigger = self.doc["trigger"]
            self.assertEqual(trigger["branches"]["include"], ["main"])
            for path in ("mcp/**", "libs/**", "infra/**"):
                self.assertIn(path, trigger["paths"]["include"])

    def test_entry_file_holds_no_inline_deploy_code(self) -> None:
        for forbidden in (
            "tasks.py deploy",
            "tasks.py build-image",
            "tasks.py register",
            "docker build",
            "gcloud ",
            "terraform ",
        ):
            self.assertNotIn(forbidden, self.text)

    def test_build_validation_policy_documented(self) -> None:
        self.assertIn("Build Validation", self.text)


if __name__ == "__main__":
    unittest.main()
