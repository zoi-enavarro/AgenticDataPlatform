"""Unit tests for sgb-dp-mcp tasks.py CLI harness and security gates.

Tests:
1. validate_mcp_yaml: schema version, required fields, service_name, dataplex_policy_tag, leanix_app_id, risk_tier.
2. check_ast_auth_guardrail: ensures sgb_mcp_core.auth is mounted and zero ambient ADC.
3. check_named_users_only: named users on the SGB domain (ADR-014); rejects groups.
4. check_tool_descriptions: length (30-1000), forbidden vague phrases, low ambiguity against peer tools.
5. diff_schema: detects breaking schema changes (added required fields, removed properties/tools) unless major SemVer bumped.
6. new-mcp, generate-catalog, register, doctor commands.
"""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tasks


class TestValidateMcpYaml(unittest.TestCase):
    """Tests for validate_mcp_yaml gate."""

    def setUp(self):
        self.valid_manifest = {
            "schema_version": 1,
            "name": "sgb-docx-templater-mcp",
            "display_name": "Legal Contract DOCX Templater",
            "description": "Generates branded DOCX contract review reports and stores them in Cloud Storage",
            "owner": "sgb-legal-team",
            "category": "internal",
            "leanix_app_id": "LX-SGB-DOCX-001",
            "status": "active",
            "runtime": {
                "service_name": "sgb-docx-templater-mcp",
                "region": "europe-west1",
                "cpu": "1",
                "memory": "1Gi",
                "min_instances": 0,
                "max_instances": 5,
            },
            "data_product": {
                "name": "legal_review_artifacts",
                "source_system": "cloud_storage",
                "dataplex_policy_tag": "projects/ssg-prj-data-dev/locations/europe-west1/taxonomies/sgb_governance/policyTags/confidential",
            },
            "rate_limiting": {
                "max_requests_per_minute": 60,
                "burst_capacity": 10,
            },
            "entitlements": {
                "visibility": {
                    "audiences": ["gemini_enterprise_internal", "pro_code_agents"],
                    "allowed_users": ["alice@sgb-smit.group"],
                },
                "execution": {
                    "allowed_invoker_service_accounts": [
                        "sa-agent-legal-dev@ssg-prj-agents-dev.iam.gserviceaccount.com"
                    ],
                },
            },
            "tools": [
                {
                    "name": "generate_contract_report",
                    "version": "1.0.0",
                    "description": "Populates an SGB Word contract review template with audited clauses and findings",
                    "access_level": "write",
                    "risk_tier": "tier2_mutate",
                },
                {
                    "name": "check_report_status",
                    "version": "1.0.0",
                    "description": "Returns processing status and signed download URL for an exported report",
                    "access_level": "read",
                    "risk_tier": "tier1_read",
                },
            ],
        }

    def test_valid_manifest_passes(self):
        problems = tasks.validate_mcp_yaml(self.valid_manifest)
        self.assertEqual(problems, [])

    def test_missing_schema_version_fails(self):
        bad = dict(self.valid_manifest)
        del bad["schema_version"]
        problems = tasks.validate_mcp_yaml(bad)
        self.assertTrue(any("schema_version" in p for p in problems))

    def test_invalid_schema_version_fails(self):
        bad = dict(self.valid_manifest, schema_version=2)
        problems = tasks.validate_mcp_yaml(bad)
        self.assertTrue(any("schema_version" in p for p in problems))

    def test_missing_leanix_app_id_fails(self):
        bad = dict(self.valid_manifest)
        del bad["leanix_app_id"]
        problems = tasks.validate_mcp_yaml(bad)
        self.assertTrue(any("leanix_app_id" in p for p in problems))

    def test_invalid_leanix_app_id_fails(self):
        bad = dict(self.valid_manifest, leanix_app_id="APP-1234")
        problems = tasks.validate_mcp_yaml(bad)
        self.assertTrue(any("LX-SGB-" in p for p in problems))

    def test_missing_dataplex_policy_tag_fails(self):
        bad = dict(self.valid_manifest)
        bad["data_product"] = {"name": "test", "source_system": "rest_api"}
        problems = tasks.validate_mcp_yaml(bad)
        self.assertTrue(any("dataplex_policy_tag" in p for p in problems))

    def test_invalid_dataplex_policy_tag_fails(self):
        bad = dict(self.valid_manifest)
        bad["data_product"] = {
            "name": "test",
            "source_system": "rest_api",
            "dataplex_policy_tag": "invalid-tag",
        }
        problems = tasks.validate_mcp_yaml(bad)
        self.assertTrue(any("dataplex_policy_tag" in p for p in problems))

    def test_missing_service_name_fails(self):
        bad = dict(self.valid_manifest)
        bad["runtime"] = {"region": "europe-west1"}
        problems = tasks.validate_mcp_yaml(bad)
        self.assertTrue(any("service_name" in p for p in problems))

    def test_invalid_risk_tier_fails(self):
        bad = dict(self.valid_manifest)
        bad["tools"] = [
            {
                "name": "tool_1",
                "version": "1.0.0",
                "description": "Valid description with plenty of characters and details",
                "access_level": "read",
                "risk_tier": "tier3_unknown",
            }
        ]
        problems = tasks.validate_mcp_yaml(bad)
        self.assertTrue(any("risk_tier" in p for p in problems))


class TestAstAuthGuardrail(unittest.TestCase):
    """Tests for check_ast_auth_guardrail."""

    def test_valid_server_code_passes(self):
        code = '''
from sgb_mcp_core.auth import extract_security_context, get_delegated_user_token, check_emergency_killswitch

def my_tool(ctx=None):
    check_emergency_killswitch("my-service")
    sec_ctx = extract_security_context({})
    token = get_delegated_user_token(sec_ctx)
    return "done"
'''
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(code)
            tmp_path = Path(f.name)
        try:
            problems = tasks.check_ast_auth_guardrail(tmp_path)
            self.assertEqual(problems, [])
        finally:
            tmp_path.unlink()

    def test_missing_auth_import_fails(self):
        code = '''
import os

def my_tool():
    return "unprotected"
'''
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(code)
            tmp_path = Path(f.name)
        try:
            problems = tasks.check_ast_auth_guardrail(tmp_path)
            self.assertTrue(any("sgb_mcp_core.auth" in p for p in problems))
        finally:
            tmp_path.unlink()

    def test_ambient_adc_fallback_detected_and_fails(self):
        code = '''
from sgb_mcp_core.auth import extract_security_context, get_delegated_user_token
import google.auth

def my_tool():
    credentials, project = google.auth.default()
    return "ambient_fallback"
'''
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(code)
            tmp_path = Path(f.name)
        try:
            problems = tasks.check_ast_auth_guardrail(tmp_path)
            self.assertTrue(any("google.auth.default" in p or "ambient" in p.lower() for p in problems))
        finally:
            tmp_path.unlink()


class TestCheckNamedUsersOnly(unittest.TestCase):
    """Tests for check_named_users_only."""

    def test_named_users_pass(self):
        manifest = {
            "entitlements": {
                "visibility": {"allowed_users": ["alice@sgb-smit.group", "bob.m@sgb-smit.group"]},
                "execution": {
                    "allowed_invoker_service_accounts": [
                        "sa-legal-agent@ssg-prj-agents-dev.iam.gserviceaccount.com"
                    ]
                },
            }
        }
        self.assertEqual(tasks.check_named_users_only(manifest), [])

    def test_group_rejected(self):
        manifest = {"entitlements": {"visibility": {"allowed_users": ["grp-sgb-legal-team"]}}}
        problems = tasks.check_named_users_only(manifest)
        self.assertTrue(any("named user" in p for p in problems))

    def test_user_prefix_and_other_domain_rejected(self):
        manifest = {
            "entitlements": {
                "visibility": {"allowed_users": ["user:alice@sgb-smit.group", "alice@example.com"]}
            }
        }
        self.assertEqual(len(tasks.check_named_users_only(manifest)), 2)

    def test_retired_group_fields_rejected(self):
        manifest = {
            "entitlements": {
                "visibility": {
                    "allowed_users": ["alice@sgb-smit.group"],
                    "allowed_user_groups": ["grp-sgb-legal-team"],
                    "allowed_agent_groups": ["grp-sgb-legal-agents"],
                }
            }
        }
        problems = tasks.check_named_users_only(manifest)
        self.assertEqual(sum("retired per ADR-014" in p for p in problems), 2)

    def test_missing_users_rejected(self):
        manifest = {"entitlements": {"visibility": {"audiences": ["pro_code_agents"]}}}
        self.assertTrue(tasks.check_named_users_only(manifest))


class TestCheckToolDescriptions(unittest.TestCase):
    """Tests for check_tool_descriptions."""

    def test_valid_tool_descriptions_pass(self):
        manifest = {
            "tools": [
                {
                    "name": "generate_report",
                    "description": "Generates a comprehensive audited PDF contract report for corporate compliance teams",
                },
                {
                    "name": "lookup_customer_record",
                    "description": "Retrieves verified customer profile records and active contracts from the CRM system",
                },
            ]
        }
        problems = tasks.check_tool_descriptions(manifest)
        self.assertEqual(problems, [])

    def test_description_too_short_fails(self):
        manifest = {
            "tools": [
                {
                    "name": "short_tool",
                    "description": "Generates PDF report",  # 20 chars < 30 chars
                }
            ]
        }
        problems = tasks.check_tool_descriptions(manifest)
        self.assertTrue(any("at least 30" in p or "length" in p.lower() for p in problems))

    def test_vague_description_fails(self):
        manifest = {
            "tools": [
                {
                    "name": "vague_tool",
                    "description": "This tool fetches data from our internal storage system for downstream usage",
                }
            ]
        }
        problems = tasks.check_tool_descriptions(manifest)
        self.assertTrue(any("vague" in p.lower() or "fetches data" in p.lower() for p in problems))

    def test_ambiguous_peer_descriptions_fails(self):
        manifest = {
            "tools": [
                {
                    "name": "tool_alpha",
                    "description": "Retrieves verified customer profile records and active contracts from the CRM system",
                },
                {
                    "name": "tool_beta",
                    "description": "Retrieves verified customer profile records and active contracts from the CRM system",
                },
            ]
        }
        problems = tasks.check_tool_descriptions(manifest)
        self.assertTrue(any("ambiguity" in p.lower() or "collision" in p.lower() or "duplicate" in p.lower() for p in problems))


class TestDiffSchema(unittest.TestCase):
    """Tests for diff_schema breaking change detection."""

    def test_backward_compatible_minor_update_passes(self):
        old_yaml = """
schema_version: 1
name: sgb-test-mcp
tools:
  - name: test_tool
    version: "1.0.0"
    description: "Performs tested operations and returns structured output payloads"
    input_schema:
      type: object
      properties:
        query:
          type: string
      required:
        - query
"""
        new_yaml = """
schema_version: 1
name: sgb-test-mcp
tools:
  - name: test_tool
    version: "1.1.0"
    description: "Performs tested operations and returns structured output payloads"
    input_schema:
      type: object
      properties:
        query:
          type: string
        filter_type:
          type: string
      required:
        - query
"""
        with patch.object(tasks, "_get_git_file_content", return_value=old_yaml):
            with tempfile.TemporaryDirectory() as tmp_dir:
                mcp_dir = Path(tmp_dir) / "sgb-test-mcp"
                mcp_dir.mkdir()
                (mcp_dir / "mcp.yaml").write_text(new_yaml, encoding="utf-8")
                problems = tasks.diff_schema("sgb-test-mcp", base_ref="HEAD", mcp_base_dir=Path(tmp_dir))
                self.assertEqual(problems, [])

    def test_adding_required_field_without_major_bump_fails(self):
        old_yaml = """
schema_version: 1
name: sgb-test-mcp
tools:
  - name: test_tool
    version: "1.0.0"
    description: "Performs tested operations and returns structured output payloads"
    input_schema:
      type: object
      properties:
        query:
          type: string
      required:
        - query
"""
        new_yaml = """
schema_version: 1
name: sgb-test-mcp
tools:
  - name: test_tool
    version: "1.1.0"
    description: "Performs tested operations and returns structured output payloads"
    input_schema:
      type: object
      properties:
        query:
          type: string
        mandatory_param:
          type: string
      required:
        - query
        - mandatory_param
"""
        with patch.object(tasks, "_get_git_file_content", return_value=old_yaml):
            with tempfile.TemporaryDirectory() as tmp_dir:
                mcp_dir = Path(tmp_dir) / "sgb-test-mcp"
                mcp_dir.mkdir()
                (mcp_dir / "mcp.yaml").write_text(new_yaml, encoding="utf-8")
                problems = tasks.diff_schema("sgb-test-mcp", base_ref="HEAD", mcp_base_dir=Path(tmp_dir))
                self.assertTrue(any("breaking change" in p.lower() or "required" in p.lower() for p in problems))

    def test_removing_tool_without_major_bump_fails(self):
        old_yaml = """
schema_version: 1
name: sgb-test-mcp
tools:
  - name: tool_one
    version: "1.0.0"
    description: "First tool performing primary actions and returning status payload"
  - name: tool_two
    version: "1.0.0"
    description: "Second tool performing secondary actions and returning status payload"
"""
        new_yaml = """
schema_version: 1
name: sgb-test-mcp
tools:
  - name: tool_one
    version: "1.1.0"
    description: "First tool performing primary actions and returning status payload"
"""
        with patch.object(tasks, "_get_git_file_content", return_value=old_yaml):
            with tempfile.TemporaryDirectory() as tmp_dir:
                mcp_dir = Path(tmp_dir) / "sgb-test-mcp"
                mcp_dir.mkdir()
                (mcp_dir / "mcp.yaml").write_text(new_yaml, encoding="utf-8")
                problems = tasks.diff_schema("sgb-test-mcp", base_ref="HEAD", mcp_base_dir=Path(tmp_dir))
                self.assertTrue(any("removed" in p.lower() or "breaking" in p.lower() for p in problems))

    def test_breaking_change_allowed_with_major_bump(self):
        old_yaml = """
schema_version: 1
name: sgb-test-mcp
tools:
  - name: test_tool
    version: "1.0.0"
    description: "Performs tested operations and returns structured output payloads"
    input_schema:
      type: object
      properties:
        query:
          type: string
      required:
        - query
"""
        new_yaml = """
schema_version: 1
name: sgb-test-mcp
tools:
  - name: test_tool
    version: "2.0.0"
    description: "Performs tested operations and returns structured output payloads"
    input_schema:
      type: object
      properties:
        query:
          type: string
        mandatory_param:
          type: string
      required:
        - query
        - mandatory_param
"""
        with patch.object(tasks, "_get_git_file_content", return_value=old_yaml):
            with tempfile.TemporaryDirectory() as tmp_dir:
                mcp_dir = Path(tmp_dir) / "sgb-test-mcp"
                mcp_dir.mkdir()
                (mcp_dir / "mcp.yaml").write_text(new_yaml, encoding="utf-8")
                problems = tasks.diff_schema("sgb-test-mcp", base_ref="HEAD", mcp_base_dir=Path(tmp_dir))
                self.assertEqual(problems, [])


class TestCliCommands(unittest.TestCase):
    """Tests for CLI harness operations (doctor, new-mcp, generate-catalog, register)."""

    def test_doctor_runs_and_reports(self):
        ret = tasks.doctor()
        self.assertIn(ret, (0, 1))

    def test_new_mcp_scaffolds_service(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            template_dir = tmp_root / "templates" / "mcp"
            template_dir.mkdir(parents=True)
            (template_dir / "mcp.yaml").write_text(
                "schema_version: 1\nname: {{name}}\ndisplay_name: \"{{display_name}}\"\n"
                "description: \"{{description}}\"\nowner: {{owner}}\nleanix_app_id: \"LX-SGB-{{name_upper}}-001\"\n"
                "runtime:\n  service_name: {{service_name}}\n",
                encoding="utf-8",
            )
            src_dir = template_dir / "src" / "{{name}}"
            src_dir.mkdir(parents=True)
            (src_dir / "server.py").write_text("SERVICE = '{{service_name}}'\n", encoding="utf-8")

            mcp_target = tmp_root / "mcp"
            with patch.object(tasks, "ROOT", tmp_root), patch.object(tasks, "TEMPLATE_DIR", template_dir), patch.object(tasks, "MCP_DIR", mcp_target):
                exit_code = tasks.new_mcp("sgb-invoice-parser-mcp")
                self.assertEqual(exit_code, 0)

                target_dir = mcp_target / "sgb-invoice-parser-mcp"
                self.assertTrue(target_dir.is_dir())
                manifest_content = (target_dir / "mcp.yaml").read_text(encoding="utf-8")
                self.assertIn("name: sgb-invoice-parser-mcp", manifest_content)
                self.assertIn("LX-SGB-SGB_INVOICE_PARSER_MCP-001", manifest_content)
                self.assertTrue((target_dir / "src" / "sgb_invoice_parser_mcp" / "server.py").is_file())

    def test_generate_catalog_creates_markdown(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            mcp_dir = tmp_root / "mcp" / "sgb-test-mcp"
            mcp_dir.mkdir(parents=True)
            (mcp_dir / "mcp.yaml").write_text("""
schema_version: 1
name: sgb-test-mcp
display_name: "Test MCP Service"
description: "Service for catalog generation testing with full schema attributes"
owner: sgb-ai-team
category: internal
leanix_app_id: "LX-SGB-TEST-001"
status: active
runtime:
  service_name: test-mcp-service
  region: europe-west1
data_product:
  name: test_data
  source_system: bigquery
  dataplex_policy_tag: "projects/ssg-prj-data-dev/locations/europe-west1/taxonomies/sgb/policyTags/internal"
tools:
  - name: test_action
    version: "1.0.0"
    description: "Executes verified test operations and outputs catalog test responses"
    risk_tier: tier1_read
""", encoding="utf-8")

            docs_dir = tmp_root / "docs"
            with patch.object(tasks, "ROOT", tmp_root), patch.object(tasks, "MCP_DIR", tmp_root / "mcp"), patch.object(tasks, "DOCS_DIR", docs_dir):
                exit_code = tasks.generate_catalog()
                self.assertEqual(exit_code, 0)
                catalog_file = docs_dir / "catalog.md"
                self.assertTrue(catalog_file.is_file())
                content = catalog_file.read_text(encoding="utf-8")
                self.assertIn("sgb-test-mcp", content)
                self.assertIn("test_action", content)
                self.assertIn("tier1_read", content)

    def test_cmd_register_extracts_agent_registry_format(self):
        manifest = {
            "name": "sgb-docx-templater-mcp",
            "runtime": {"service_name": "sgb-docx-templater-mcp", "region": "europe-west1"},
            "tools": [
                {
                    "name": "generate_report",
                    "description": "Generates contract report",
                }
            ],
        }
        services = tasks.format_agent_registry_services(manifest)
        self.assertEqual(len(services), 1)
        self.assertEqual(services[0]["service_id"], "catalog-sgb-docx-templater-mcp-generate_report")
        self.assertEqual(services[0]["tool_name"], "generate_report")


class TestMovedCommands(unittest.TestCase):
    """build-image, deploy, register, rollback and verify moved to the sgb-dp-mcp pipeline."""

    def test_each_moved_command_points_at_the_pipeline_and_fails(self) -> None:
        import io

        for command in ("build-image", "deploy", "register", "rollback", "verify"):
            with self.subTest(command), patch("sys.stdout", new_callable=io.StringIO) as printed:
                self.assertEqual(tasks.main([command, "sgb-docx-templater-mcp", "--run"]), 1)
                self.assertIn("sgb-dp-mcp", printed.getvalue())
                self.assertIn("has moved", printed.getvalue())

    def test_the_deploy_code_is_gone_from_tasks_py(self) -> None:
        for name in ("build_image", "deploy", "register"):
            self.assertFalse(hasattr(tasks, name), name)


if __name__ == "__main__":
    unittest.main()
