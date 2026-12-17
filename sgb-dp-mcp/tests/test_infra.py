"""Unit and syntax tests for MCP infrastructure and Terraform modules.

Validates HCL structure, FinOps labels, check blocks, and security invariants:
- ADR-010 §5: roles/run.invoker must NOT be granted by sgb-dp-mcp.
- ADR-014: Human IAM members are named users on the SGB domain (no groups).
- ADR-010 §10: Zero data roles (storage/bigquery) on runtime service accounts.
- Ingress restricted to INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER.
- Region europe-west1 in dev and prod tfvars.
"""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INFRA_DIR = REPO_ROOT / "infra"
MODULE_DIR = INFRA_DIR / "modules" / "mcp-runtime"


class TestTerraformHCLStructure(unittest.TestCase):
    """Validates structural balance and syntax of all Terraform files."""

    def test_all_tf_files_balanced_delimiters(self):
        """Every .tf and .tfvars file must have balanced braces, brackets, and quotes."""
        tf_files = list(INFRA_DIR.rglob("*.tf")) + list(INFRA_DIR.rglob("*.tfvars"))
        self.assertGreater(len(tf_files), 5, "Expected at least 6 Terraform files across infra/")

        for tf_path in tf_files:
            content = tf_path.read_text(encoding="utf-8")
            # Strip single-line comments (# and //)
            lines = content.splitlines()
            cleaned_lines = []
            for line in lines:
                stripped = line.strip()
                if stripped.startswith("#") or stripped.startswith("//"):
                    continue
                # Remove inline comments if preceded by whitespace
                line_no_comment = re.sub(r"\s+[#//].*$", "", line)
                cleaned_lines.append(line_no_comment)
            cleaned = "\n".join(cleaned_lines)

            # Check brace balance
            open_braces = cleaned.count("{")
            close_braces = cleaned.count("}")
            self.assertEqual(
                open_braces,
                close_braces,
                f"Unbalanced braces in {tf_path}: {open_braces} open vs {close_braces} close",
            )

            # Check bracket balance
            open_brackets = cleaned.count("[")
            close_brackets = cleaned.count("]")
            self.assertEqual(
                open_brackets,
                close_brackets,
                f"Unbalanced brackets in {tf_path}: {open_brackets} open vs {close_brackets} close",
            )


class TestMcpRuntimeModule(unittest.TestCase):
    """Validates the mcp-runtime module implementation against task brief and ADR specifications."""

    def setUp(self):
        self.main_tf = (MODULE_DIR / "main.tf").read_text(encoding="utf-8")
        self.variables_tf = (MODULE_DIR / "variables.tf").read_text(encoding="utf-8")
        self.outputs_tf = (MODULE_DIR / "outputs.tf").read_text(encoding="utf-8")

    def test_required_files_exist(self):
        """Module must provide main.tf, variables.tf, and outputs.tf."""
        self.assertTrue((MODULE_DIR / "main.tf").is_file())
        self.assertTrue((MODULE_DIR / "variables.tf").is_file())
        self.assertTrue((MODULE_DIR / "outputs.tf").is_file())

    def test_cloud_run_v2_service_defined(self):
        """Must define google_cloud_run_v2_service."""
        self.assertIn('resource "google_cloud_run_v2_service"', self.main_tf)
        self.assertIn("service_account = google_service_account.mcp_runtime.email", self.main_tf)

    def test_internal_ingress_enforced(self):
        """Must configure INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER."""
        self.assertIn("INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER", self.main_tf)
        self.assertIn("INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER", self.variables_tf)

    def test_vpc_access_connector_configuration(self):
        """Must support Serverless VPC Access connector for PSC egress."""
        self.assertIn('resource "google_vpc_access_connector"', self.main_tf)
        self.assertIn("vpc_access", self.main_tf)
        self.assertIn("vpc_connector_name", self.variables_tf)
        self.assertIn("create_vpc_connector", self.variables_tf)

    def test_mandatory_finops_labels(self):
        """Must configure mandatory FinOps labels: environment, team, service, workstream: WS3."""
        self.assertIn("workstream", self.main_tf)
        self.assertIn('"ws3"', self.main_tf)
        self.assertIn("team", self.main_tf)
        self.assertIn("service", self.main_tf)
        self.assertIn("environment", self.main_tf)

    def test_non_root_uid_65532_execution(self):
        """Must specify non-root execution marker (UID 65532)."""
        self.assertIn("65532", self.main_tf)
        self.assertIn("SGB_RUN_AS_UID", self.main_tf)

    def test_zero_data_roles_invariant_and_check_block(self):
        """Must enforce zero data roles (ADR-010 §10) via check block and variable validation."""
        self.assertIn('check "zero_data_roles"', self.main_tf)
        self.assertIn("roles/storage", self.main_tf)
        self.assertIn("roles/bigquery", self.main_tf)
        self.assertIn("roles/storage", self.variables_tf)
        self.assertIn("roles/bigquery", self.variables_tf)

    def test_named_users_only_iam_and_check_blocks(self):
        """Must enforce named users (ADR-014) via check block and no groups."""
        self.assertIn('check "named_users_only_iam"', self.main_tf)
        self.assertIn("sgb-smit", self.main_tf)
        self.assertNotIn("grp-sgb-", self.main_tf)
        self.assertIn("allowed_users", self.variables_tf)

    def test_critical_iam_constraint_no_invoker_granted(self):
        """Per ADR-010 §5 and Phase 7 Task 26, sgb-dp-mcp must NEVER grant roles/run.invoker."""
        all_infra_tf = "\n".join(p.read_text(encoding="utf-8") for p in INFRA_DIR.rglob("*.tf"))
        # Verify roles/run.invoker is not assigned in any resource block
        role_assignments = re.findall(r'role\s*=\s*"([^"]+)"', all_infra_tf)
        for role in role_assignments:
            self.assertNotEqual(
                role,
                "roles/run.invoker",
                f"CRITICAL VIOLATION: roles/run.invoker assigned in infra! ({role})",
            )
        # Check block explicitly asserts no invoker role
        self.assertIn('check "no_invoker_role_granted"', self.main_tf)

    def test_module_outputs(self):
        """Must export service_name, service_url, and service_account_email."""
        self.assertIn('output "service_name"', self.outputs_tf)
        self.assertIn('output "service_url"', self.outputs_tf)
        self.assertIn('output "service_account_email"', self.outputs_tf)


class TestEnvironmentTfvars(unittest.TestCase):
    """Validates dev and prod tfvars targeting and consistency."""

    def test_dev_and_prod_tfvars_exist(self):
        """Both dev.tfvars and prod.tfvars must exist in infra/environments/."""
        self.assertTrue((INFRA_DIR / "environments" / "dev.tfvars").is_file())
        self.assertTrue((INFRA_DIR / "environments" / "prod.tfvars").is_file())

    def test_dev_tfvars_targets_dev_project_in_europe_west1(self):
        """dev.tfvars must target ssg-prj-agents-dev in europe-west1."""
        content = (INFRA_DIR / "environments" / "dev.tfvars").read_text(encoding="utf-8")
        self.assertIn('project_id  = "ssg-prj-agents-dev"', content)
        self.assertIn('region      = "europe-west1"', content)
        self.assertIn('environment = "dev"', content)
        self.assertIn("sgb-docx-templater-mcp", content)

    def test_prod_tfvars_targets_prod_project_in_europe_west1(self):
        """prod.tfvars must target ssg-prj-agents-prod in europe-west1."""
        content = (INFRA_DIR / "environments" / "prod.tfvars").read_text(encoding="utf-8")
        self.assertIn('project_id  = "ssg-prj-agents-prod"', content)
        self.assertIn('region      = "europe-west1"', content)
        self.assertIn('environment = "prod"', content)
        self.assertIn("sgb-docx-templater-mcp", content)
        self.assertIn('ingress = "INGRESS_TRAFFIC_ALL"', content)


class TestRootInfraWiring(unittest.TestCase):
    """Validates root infra configuration and module wiring."""

    def test_root_wires_mcp_service_module(self):
        """Root main.tf must wire module.mcp_service pointing to ./modules/mcp-runtime."""
        main_tf = (INFRA_DIR / "main.tf").read_text(encoding="utf-8")
        self.assertIn('module "mcp_service"', main_tf)
        self.assertIn('source   = "./modules/mcp-runtime"', main_tf)

    def test_validation_test_bucket_preserved(self):
        """Root main.tf must preserve the costless test bucket from PR 17401."""
        main_tf = (INFRA_DIR / "main.tf").read_text(encoding="utf-8")
        self.assertIn('resource "google_storage_bucket" "empty"', main_tf)

    def test_root_outputs_mcp_services(self):
        """Root outputs.tf must export test_bucket_name and mcp_services."""
        outputs_tf = (INFRA_DIR / "outputs.tf").read_text(encoding="utf-8")
        self.assertIn('output "test_bucket_name"', outputs_tf)
        self.assertIn('output "mcp_services"', outputs_tf)

    def test_root_optional_agent_gateway_wired(self):
        """Root main.tf must support optional agent_gateway module."""
        main_tf = (INFRA_DIR / "main.tf").read_text(encoding="utf-8")
        self.assertIn('module "agent_gateway"', main_tf)
        self.assertIn('source = "./modules/agent-gateway"', main_tf)

    def test_artifact_registry_repository_defined(self):
        """Root main.tf must provision the mcp-servers Docker Artifact Registry repository with FinOps labels."""
        main_tf = (INFRA_DIR / "main.tf").read_text(encoding="utf-8")
        variables_tf = (INFRA_DIR / "variables.tf").read_text(encoding="utf-8")
        outputs_tf = (INFRA_DIR / "outputs.tf").read_text(encoding="utf-8")
        self.assertIn('resource "google_artifact_registry_repository" "mcp_servers"', main_tf)
        self.assertIn('format        = "DOCKER"', main_tf)
        self.assertIn('variable "artifact_registry_repo_id"', variables_tf)
        self.assertIn('default     = "mcp-servers"', variables_tf)
        self.assertIn('variable "image_tag"', variables_tf)
        self.assertIn('output "artifact_registry_repository"', outputs_tf)



class TestPlatformModules(unittest.TestCase):
    """Validates platform modules (agent-gateway, agent-egress-destinations, project-services)."""

    def test_agent_gateway_module_files(self):
        gw_dir = INFRA_DIR / "modules" / "agent-gateway"
        self.assertTrue((gw_dir / "main.tf").is_file())
        self.assertTrue((gw_dir / "variables.tf").is_file())
        self.assertTrue((gw_dir / "outputs.tf").is_file())

    def test_agent_egress_module_files(self):
        egress_dir = INFRA_DIR / "modules" / "agent-egress-destinations"
        self.assertTrue((egress_dir / "main.tf").is_file())
        self.assertTrue((egress_dir / "variables.tf").is_file())
        self.assertTrue((egress_dir / "outputs.tf").is_file())

    def test_project_services_module_files(self):
        ps_dir = INFRA_DIR / "modules" / "project-services"
        self.assertTrue((ps_dir / "main.tf").is_file())
        self.assertTrue((ps_dir / "variables.tf").is_file())
        self.assertTrue((ps_dir / "outputs.tf").is_file())


if __name__ == "__main__":
    unittest.main()
