"""Agent users write and open their reports with their own identity (ADR-010 §6, §10)."""

import re
import unittest
from pathlib import Path

INFRA = Path(__file__).resolve().parent.parent / "infra"


class TestAgentOutputBuckets(unittest.TestCase):
    def setUp(self):
        self.main = (INFRA / "main.tf").read_text(encoding="utf-8")
        self.variables = (INFRA / "variables.tf").read_text(encoding="utf-8")
        self.dev = (INFRA / "environments" / "dev.tfvars").read_text(encoding="utf-8")

    def test_variable_requires_grp_sgb_groups(self):
        self.assertIn('variable "agent_output_buckets"', self.variables)
        self.assertIn("grp-sgb-", self.variables)

    def test_group_gets_create_and_view_only(self):
        self.assertIn('resource "google_storage_bucket_iam_member" "agent_output_users"', self.main)
        roles = set(re.findall(r'"(roles/storage\.[A-Za-z]+)"', self.main))
        self.assertEqual(roles, {"roles/storage.objectCreator", "roles/storage.objectViewer"})
        self.assertIn('"group:${cfg.user_group}"', self.main)

    def test_no_service_account_or_user_member(self):
        self.assertNotRegex(self.main, r'"(serviceAccount|user):')

    def test_contract_agent_bucket_and_group_in_dev(self):
        self.assertIn('bucket     = "agents-legal_agent-output"', self.dev)
        self.assertIn('user_group = "grp-sgb-agent-contract-review-users@sgb-smit.group"', self.dev)


class TestPerAgentInfra(unittest.TestCase):
    """Every agent owns its own Terraform directory at agents/<name>/infra/ (One-Agent-Per-Branch Rule)."""

    def setUp(self):
        root = Path(__file__).resolve().parent.parent
        self.agent_infra = root / "agents" / "sgb_contract_agent" / "infra"
        self.template_infra = root / "templates" / "agent" / "infra"

    def test_contract_agent_has_isolated_per_agent_infra(self):
        for rel in ("terraform.tf", "variables.tf", "main.tf", "environments/dev.tfvars", "environments/prod.tfvars"):
            self.assertTrue((self.agent_infra / rel).is_file(), f"missing agents/sgb_contract_agent/infra/{rel}")
        dev_tfvars = (self.agent_infra / "environments" / "dev.tfvars").read_text(encoding="utf-8")
        prod_tfvars = (self.agent_infra / "environments" / "prod.tfvars").read_text(encoding="utf-8")
        self.assertIn('project_id    = "ssg-prj-agents-dev"', dev_tfvars)
        self.assertIn('output_bucket = "agents-legal_agent-output"', dev_tfvars)
        self.assertIn('project_id    = "ssg-prj-agents-prod"', prod_tfvars)
        self.assertIn('output_bucket = "agents-legal_agent-output-prod"', prod_tfvars)

    def test_scaffold_template_includes_per_agent_infra(self):
        for rel in ("terraform.tf", "variables.tf", "main.tf", "environments/dev.tfvars", "environments/prod.tfvars"):
            self.assertTrue((self.template_infra / rel).is_file(), f"missing templates/agent/infra/{rel}")
        main_tf = (self.template_infra / "main.tf").read_text(encoding="utf-8")
        self.assertNotIn("agent_runtime_iam", main_tf)
        self.assertNotIn("service_account", main_tf)
        self.assertIn("module \"agent_registry\"", main_tf)


class TestAgentIdentityBaselineIam(unittest.TestCase):
    """Agent Identity Reasoning Engines get the 5 baseline runtime roles declaratively (AB#55340)."""

    BASELINE_ROLES = {
        "roles/aiplatform.user",
        "roles/logging.logWriter",
        "roles/monitoring.metricWriter",
        "roles/cloudtrace.agent",
        "roles/serviceusage.serviceUsageConsumer",
        "roles/iap.egressor",
    }

    def setUp(self):
        # One root for both environments (infra/), selected by environments/<env>.tfvars.
        self.feedback_tf = (INFRA / "feedback.tf").read_text(encoding="utf-8")
        self.variables_tf = (INFRA / "variables.tf").read_text(encoding="utf-8")
        self.dev_tfvars = (INFRA / "environments" / "dev.tfvars").read_text(encoding="utf-8")
        self.prod_tfvars = (INFRA / "environments" / "prod.tfvars").read_text(encoding="utf-8")

    def test_root_declares_baseline_roles_from_manifests(self):
        main_tf = self.feedback_tf
        self.assertIn("manifests", main_tf)
        self.assertIn("m.environments[var.environment].live.engine", main_tf)
        self.assertIn('resource "google_project_iam_member" "agent_identity_baseline"', main_tf)
        self.assertIn(
            "principal://agents.global.org-${var.organization_id}.system.id.goog/resources/aiplatform/projects/${var.project_number}/locations/${e.region}/reasoningEngines/${e.engine_id}",
            main_tf,
        )
        for role in self.BASELINE_ROLES:
            self.assertIn(f'"{role}"', main_tf)

    def test_old_environment_roots_are_gone(self):
        # They were never applied by a pipeline; everything is in infra/ now.
        envs = INFRA / "terraform" / "environments"
        self.assertFalse((envs / "agents-dev").exists())
        self.assertFalse((envs / "agents-prod").exists())

    def test_project_numbers_and_org_id_match_topology(self):
        self.assertIn('"203848094741"', self.dev_tfvars)
        self.assertIn('"630363036273"', self.prod_tfvars)
        self.assertIn('"800773337081"', self.variables_tf)


if __name__ == "__main__":
    unittest.main()
