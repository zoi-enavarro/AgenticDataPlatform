"""infra/ is delivered by the central Terraform pipeline (sgb-dp-pipeline-templates, pipelines/terraform.yml)."""

import unittest
from pathlib import Path

PIPELINE = Path(__file__).resolve().parent.parent / "pipelines" / "infra.yml"


class TestInfraPipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.content = PIPELINE.read_text(encoding="utf-8")

    def test_it_extends_the_terraform_pipeline_at_a_release_tag(self) -> None:
        self.assertIn("template: pipelines/terraform.yml@templates", self.content)
        self.assertIn("name: 'sgb-dp-pipeline-templates'", self.content)
        self.assertIn("ref: refs/tags/", self.content)

    def test_it_uses_the_mcp_state_prefix_and_workload_variable_groups(self) -> None:
        self.assertIn("appName: 'sgb-dp-mcp'", self.content)
        self.assertIn("devVariableGroup: 'vg-gcp-mcp-dev'", self.content)
        self.assertIn("prodVariableGroup: 'vg-gcp-mcp-prod'", self.content)
        self.assertIn("devAdoEnvironment: 'agentic-apps-dev'", self.content)
        self.assertIn("prodAdoEnvironment: 'agentic-apps-prod'", self.content)

    def test_changes_to_infra_or_the_pipeline_run_it(self) -> None:
        self.assertEqual(self.content.count("- infra/**\n"), 2)
        self.assertEqual(self.content.count("- pipelines/infra.yml\n"), 2)


if __name__ == "__main__":
    unittest.main()
