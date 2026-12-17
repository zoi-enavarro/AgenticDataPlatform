"""Unit tests for T04 (#55090): Dev uses dev, prod uses prod environment isolation check in agent_check.py."""

from __future__ import annotations

import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import agent_check


def _write_env_files(agent_dir: Path, dev_lines: str, prod_lines: str) -> None:
    deploy_dir = agent_dir / "deploy"
    deploy_dir.mkdir(parents=True, exist_ok=True)
    (deploy_dir / "dev.env").write_text(dev_lines, encoding="utf-8")
    (deploy_dir / "prod.env").write_text(prod_lines, encoding="utf-8")


VALID_DEV_ENV = (
    "GOOGLE_GENAI_USE_VERTEXAI=TRUE\n"
    "GOOGLE_CLOUD_PROJECT=ssg-prj-agents-dev\n"
    "AGENT_PROJECT_ID=ssg-prj-agents-dev\n"
    "DATA_PLATFORM_PROJECT=ssg-prj-data-dev\n"
    "GOOGLE_CLOUD_LOCATION=eu\n"
    "GCS_BUCKET=agents-legal_agent-output\n"
    "DOCX_MCP_URL=https://sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app/mcp\n"
    "GE_HOST_PROJECT=ssg-prj-agent-apps-prod\n"
    "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true\n"
    "ENVIRONMENT=dev\n"
    "SGB_FEEDBACK_SALT=\n"
    "GOOGLE_API_USE_CLIENT_CERTIFICATE=false\n"
    "GRPC_DNS_RESOLVER=native\n"
)

VALID_PROD_ENV = (
    "GOOGLE_GENAI_USE_VERTEXAI=TRUE\n"
    "GOOGLE_CLOUD_PROJECT=ssg-prj-agents-prod\n"
    "AGENT_PROJECT_ID=ssg-prj-agents-prod\n"
    "DATA_PLATFORM_PROJECT=ssg-prj-data-prod\n"
    "GOOGLE_CLOUD_LOCATION=eu\n"
    "GCS_BUCKET=agents-legal_agent-output-prod\n"
    "DOCX_MCP_URL=https://sgb-docx-templater-mcp-osjohcnuxq-ew.a.run.app/mcp\n"
    "GE_HOST_PROJECT=ssg-prj-agent-apps-prod\n"
    "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false\n"
    "ENVIRONMENT=prod\n"
    "SGB_FEEDBACK_SALT=\n"
    "GOOGLE_API_USE_CLIENT_CERTIFICATE=false\n"
    "GRPC_DNS_RESOLVER=native\n"
)


class TestEnvironmentIsolation(unittest.TestCase):
    def test_valid_dev_and_prod_env_files_including_shared_ge_host_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "sgb_sample_agent"
            _write_env_files(agent_dir, VALID_DEV_ENV, VALID_PROD_ENV)
            manifest = {
                "environments": {
                    "dev": {"live": {"listings": ["dev"]}},
                    "prod": {"live": {"listings": ["prod"]}},
                }
            }
            self.assertEqual(agent_check._check_env_isolation(agent_dir, manifest), [])

    def test_dev_env_pointing_at_prod_data_project_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "sgb_sample_agent"
            bad_dev = VALID_DEV_ENV.replace("ssg-prj-data-dev", "ssg-prj-data-prod")
            _write_env_files(agent_dir, bad_dev, VALID_PROD_ENV)
            problems = agent_check._check_env_isolation(agent_dir, None)
            self.assertTrue(any("deploy/dev.env" in p and "ssg-prj-data-prod" in p for p in problems), problems)

    def test_prod_env_pointing_at_dev_mcp_url_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "sgb_sample_agent"
            bad_prod = VALID_PROD_ENV.replace("osjohcnuxq-ew.a.run.app", "wwivbulcca-ew.a.run.app")
            _write_env_files(agent_dir, VALID_DEV_ENV, bad_prod)
            problems = agent_check._check_env_isolation(agent_dir, None)
            self.assertTrue(any("deploy/prod.env" in p and "wwivbulcca-ew.a.run.app" in p for p in problems), problems)

    def test_prod_env_with_message_content_capture_true_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "sgb_sample_agent"
            bad_prod = VALID_PROD_ENV.replace(
                "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false",
                "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true",
            )
            _write_env_files(agent_dir, VALID_DEV_ENV, bad_prod)
            problems = agent_check._check_env_isolation(agent_dir, None)
            self.assertTrue(
                any("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT" in p for p in problems),
                problems,
            )

    def test_committed_feedback_salt_in_deploy_env_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "sgb_sample_agent"
            leaked_prod = VALID_PROD_ENV.replace("SGB_FEEDBACK_SALT=", "SGB_FEEDBACK_SALT=d086f99f5d")
            _write_env_files(agent_dir, VALID_DEV_ENV, leaked_prod)
            problems = agent_check._check_env_isolation(agent_dir, None)
            self.assertTrue(any("SGB_FEEDBACK_SALT" in p for p in problems), problems)

    def test_adk_local_dev_in_deploy_env_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "sgb_sample_agent"
            bad_dev = VALID_DEV_ENV + "\nADK_LOCAL_DEV=1\n"
            _write_env_files(agent_dir, bad_dev, VALID_PROD_ENV)
            problems = agent_check._check_env_isolation(agent_dir, None)
            self.assertTrue(any("ADK_LOCAL_DEV" in p for p in problems), problems)

    def test_per_agent_infra_valid_tfvars_pass_and_cross_env_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "sgb_sample_agent"
            _write_env_files(agent_dir, VALID_DEV_ENV, VALID_PROD_ENV)
            infra_dir = agent_dir / "infra"
            (infra_dir / "environments").mkdir(parents=True)
            for name in ("variables.tf", "terraform.tf"):
                (infra_dir / name).write_text("# tf\n", encoding="utf-8")
            (infra_dir / "main.tf").write_text(
                'locals {\n  labels = { managed_by = "terraform", cost_center = "x" }\n}\n', encoding="utf-8"
            )
            (infra_dir / "environments" / "dev.tfvars").write_text(
                'project_id = "ssg-prj-agents-dev"\n', encoding="utf-8"
            )
            (infra_dir / "environments" / "prod.tfvars").write_text(
                'project_id = "ssg-prj-agents-prod"\n', encoding="utf-8"
            )
            with patch.object(agent_check.shutil, "which", return_value=None):
                self.assertEqual(agent_check._check_env_isolation(agent_dir, None), [])

            # Cross-environment reference in dev.tfvars must fail
            (infra_dir / "environments" / "dev.tfvars").write_text(
                'project_id = "ssg-prj-agents-prod"\n', encoding="utf-8"
            )
            with patch.object(agent_check.shutil, "which", return_value=None):
                problems = agent_check._check_env_isolation(agent_dir, None)
            self.assertTrue(any("infra/environments/dev.tfvars" in p for p in problems), problems)

    def test_per_agent_infra_finops_labels_and_group_bindings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "sgb_sample_agent"
            _write_env_files(agent_dir, VALID_DEV_ENV, VALID_PROD_ENV)
            infra_dir = agent_dir / "infra"
            (infra_dir / "environments").mkdir(parents=True)
            for name in ("variables.tf", "terraform.tf"):
                (infra_dir / name).write_text("# tf\n", encoding="utf-8")
            (infra_dir / "main.tf").write_text('member = "group:${var.g}"\n', encoding="utf-8")
            for env in ("dev", "prod"):
                (infra_dir / "environments" / f"{env}.tfvars").write_text(
                    f'project_id = "ssg-prj-agents-{env}"\n', encoding="utf-8"
                )
            with patch.object(agent_check.shutil, "which", return_value=None):
                problems = agent_check._check_env_isolation(agent_dir, None)
            self.assertTrue(any("managed_by" in p for p in problems), problems)
            self.assertTrue(any("cost_center" in p for p in problems), problems)
            self.assertTrue(any("ADR-014" in p for p in problems), problems)

    def test_missing_or_mismatched_agent_project_id_and_grpc_dns_resolver_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "sgb_sample_agent"
            bad_dev = VALID_DEV_ENV.replace("AGENT_PROJECT_ID=ssg-prj-agents-dev\n", "")
            bad_prod = VALID_PROD_ENV.replace("GRPC_DNS_RESOLVER=native\n", "GRPC_DNS_RESOLVER=ares\n")
            _write_env_files(agent_dir, bad_dev, bad_prod)
            problems = agent_check._check_env_isolation(agent_dir, None)
            self.assertTrue(any("AGENT_PROJECT_ID" in p for p in problems), problems)
            self.assertTrue(any("GRPC_DNS_RESOLVER" in p for p in problems), problems)

    def test_prod_engine_matching_dev_engine_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "sgb_sample_agent"
            _write_env_files(agent_dir, VALID_DEV_ENV, VALID_PROD_ENV)
            manifest = {
                "environments": {
                    "dev": {"live": {"engine": "6302809668737564672", "listings": ["dev"]}},
                    "prod": {"live": {"engine": "6302809668737564672", "listings": ["prod"]}},
                }
            }
            problems = agent_check._check_env_isolation(agent_dir, manifest)
            self.assertTrue(any("must not equal a dev engine ID" in p for p in problems), problems)

    def test_mcp_placeholder_invalid_or_dev_project_number_in_prod_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "sgb_sample_agent"
            bad_dev = VALID_DEV_ENV.replace(
                "DOCX_MCP_URL=https://sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app/mcp",
                "DOCX_MCP_URL=https://sgb-docx-templater-mcp.placeholder.invalid/mcp",
            )
            bad_prod = VALID_PROD_ENV.replace(
                "DOCX_MCP_URL=https://sgb-docx-templater-mcp-osjohcnuxq-ew.a.run.app/mcp",
                "DOCX_MCP_URL=https://sgb-docx-templater-mcp-203848094741.europe-west1.run.app/mcp",
            )
            _write_env_files(agent_dir, bad_dev, bad_prod)
            manifest = {
                "tools": {"mcp": [{"name": "sgb-docx-templater-mcp", "env_var": "DOCX_MCP_URL"}]},
                "environments": {
                    "dev": {"live": {"gateway_attached": True, "listings": ["dev"]}},
                    "prod": {"live": {"gateway_attached": True, "listings": ["prod"]}},
                },
            }
            problems = agent_check._check_env_isolation(agent_dir, manifest)
            self.assertTrue(any("placeholder.invalid" in p for p in problems), problems)
            self.assertTrue(any("203848094741" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
