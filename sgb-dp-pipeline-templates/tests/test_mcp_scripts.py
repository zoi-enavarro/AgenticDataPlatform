"""Unit tests for mcp/scripts/ (mcp_manifest.py, mcp_check.py, mcp_deploy.py)."""

from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "mcp" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import mcp_manifest  # noqa: E402
import mcp_check  # noqa: E402
import mcp_deploy  # noqa: E402


VALID_MCP_YAML = """\
schema_version: 1
name: sgb-docx-templater-mcp
display_name: "Legal Contract DOCX Templater"
description: "Generates branded DOCX contract review reports and stores them in Cloud Storage"
owner: sgb-legal-team
category: internal
leanix_app_id: "LX-SGB-DOCX-001"
status: active

runtime:
  service_name: legal-agent-docx-templater-mcp
  region: europe-west1
  cpu: "1"
  memory: "1Gi"
  min_instances: 0
  max_instances: 5

data_product:
  name: "legal_review_artifacts"
  source_system: "cloud_storage"
  dataplex_policy_tag: "projects/ssg-prj-data-dev/locations/europe-west1/taxonomies/sgb_governance/policyTags/confidential"

rate_limiting:
  max_requests_per_minute: 60
  burst_capacity: 10

entitlements:
  visibility:
    audiences: ["gemini_enterprise_internal", "pro_code_agents"]
    allowed_users: ["alice@sgb-smit.group"]
  execution:
    allowed_invoker_service_accounts:
      - "sa-agent-legal-dev@ssg-prj-agents-dev.iam.gserviceaccount.com"

tools:
  - name: generate_contract_review_reports_json
    version: "1.0.0"
    description: "Stage 1 primary entrypoint: generates both customer-facing and internal legal review Word documents in one atomic call from structured review JSON"
    access_level: write
    risk_tier: tier2_mutate
    input_schema:
      type: object
      required: ["review_json"]
      properties:
        review_json:
          type: string
  - name: generate_final_signed_checklist
    version: "1.0.0"
    description: "Stage 3 closing entrypoint: generates the final signed closing checklist document with Section A single status column and uploads to Cloud Storage"
    access_level: write
    risk_tier: tier2_mutate
"""

VALID_DOCKERFILE = """\
FROM python:3.12-slim AS builder
WORKDIR /build
COPY pyproject.toml ./
FROM python:3.12-slim AS runtime
WORKDIR /app
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["python3", "-m", "sgb_docx_templater_mcp.server"]
"""

VALID_SERVER_PY = """\
from sgb_mcp_core.auth import extract_security_context


def generate_contract_review_reports_json(headers: dict):
    ctx = extract_security_context(headers)
    return {"user": ctx}
"""


def _write_fixture_repo(root: Path) -> Path:
    svc = root / "mcp" / "sgb-docx-templater-mcp"
    (svc / "src" / "sgb_docx_templater_mcp").mkdir(parents=True, exist_ok=True)
    (svc / "tests").mkdir(parents=True, exist_ok=True)
    (svc / "mcp.yaml").write_text(VALID_MCP_YAML, encoding="utf-8")
    (svc / "Dockerfile").write_text(VALID_DOCKERFILE, encoding="utf-8")
    (svc / "pyproject.toml").write_text(
        '[project]\nname = "sgb-docx-templater-mcp"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    (svc / "src" / "sgb_docx_templater_mcp" / "server.py").write_text(
        VALID_SERVER_PY, encoding="utf-8"
    )
    return svc


class TestMcpManifest(unittest.TestCase):
    def test_parse_valid_mcp_yaml(self) -> None:
        data = mcp_manifest.parse_yaml_str(VALID_MCP_YAML)
        self.assertEqual(data["name"], "sgb-docx-templater-mcp")
        self.assertEqual(data["category"], "internal")
        self.assertEqual(data["runtime"]["region"], "europe-west1")
        self.assertEqual(len(data["tools"]), 2)
        self.assertEqual(data["tools"][0]["name"], "generate_contract_review_reports_json")
        self.assertEqual(data["tools"][0]["risk_tier"], "tier2_mutate")


class TestMcpCheck(unittest.TestCase):
    def test_valid_service_passes_all_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_fixture_repo(root)
            errors = mcp_check.check_mcp("sgb-docx-templater-mcp", repo_root=root, run_tests=False)
            self.assertEqual(errors, [])

    def test_group_in_visibility_fails_gate_1b(self) -> None:
        bad_yaml = VALID_MCP_YAML.replace('"alice@sgb-smit.group"', '"grp-sgb-legal-team"')
        data = mcp_manifest.parse_yaml_str(bad_yaml)
        errors = mcp_check.check_named_users_only(data)
        self.assertTrue(
            any("named user" in e for e in errors),
            f"Expected named-user error, got: {errors}",
        )

    def test_retired_group_fields_fail_gate_1b(self) -> None:
        bad_yaml = VALID_MCP_YAML.replace(
            "    allowed_users:",
            '    allowed_user_groups: ["grp-sgb-legal-team"]\n    allowed_users:',
        )
        data = mcp_manifest.parse_yaml_str(bad_yaml)
        errors = mcp_check.check_named_users_only(data)
        self.assertTrue(any("retired per ADR-014" in e for e in errors), errors)

    def test_wrong_domain_user_fails_gate_1b(self) -> None:
        bad_yaml = VALID_MCP_YAML.replace("alice@sgb-smit.group", "alice@example.com")
        data = mcp_manifest.parse_yaml_str(bad_yaml)
        self.assertTrue(mcp_check.check_named_users_only(data))

    def test_missing_ast_auth_guardrail_fails_gate_1c(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svc = _write_fixture_repo(root)
            server_py = svc / "src" / "sgb_docx_templater_mcp" / "server.py"
            server_py.write_text(
                "def generate_contract_review_reports_json():\n    return {}\n",
                encoding="utf-8",
            )
            errors = mcp_check.check_ast_auth_guardrail(server_py)
            self.assertTrue(
                any("Missing mandatory 'sgb_mcp_core.auth' import" in e for e in errors),
                f"Expected AST guardrail error, got: {errors}",
            )

    def test_unapproved_dockerfile_base_image_fails_gate_1e(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svc = _write_fixture_repo(root)
            dockerfile = svc / "Dockerfile"
            dockerfile.write_text(
                "FROM ubuntu:22.04\nUSER root\nEXPOSE 8080\n",
                encoding="utf-8",
            )
            errors = mcp_check.check_dockerfile(dockerfile, strict_nonroot=True)
            self.assertTrue(any("python:3.12-slim" in e for e in errors))
            self.assertTrue(any("root execution" in e for e in errors))

    def test_diff_schema_detects_removed_tool_and_added_required_field(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svc = _write_fixture_repo(root)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@sgb-smit.group"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "--no-gpg-sign", "-q", "-m", "init"], cwd=root, check=True)

            # Mutate mcp.yaml in second commit: remove a tool & add a required field without major bump
            mutated = VALID_MCP_YAML.replace(
                '      required: ["review_json"]',
                '      required: ["review_json", "new_mandatory_field"]',
            ).replace(
                "  - name: generate_final_signed_checklist\n",
                "  - name: renamed_checklist_tool\n",
            )
            (svc / "mcp.yaml").write_text(mutated, encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "--no-gpg-sign", "-q", "-m", "breaking"], cwd=root, check=True)

            breaking = mcp_check.diff_schema("sgb-docx-templater-mcp", base_ref="HEAD~1", repo_root=root)
            self.assertTrue(any("was removed without a major version bump" in b for b in breaking))
            self.assertTrue(any("Added required input field" in b for b in breaking))


class TestMcpDeploy(unittest.TestCase):
    def test_dry_run_build_deploy_rollback_and_register(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_fixture_repo(root)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc_build = mcp_deploy.build_image(
                    "sgb-docx-templater-mcp", env="dev", run=False, repo_root=root
                )
                rc_deploy = mcp_deploy.deploy_mcp(
                    "sgb-docx-templater-mcp", env="dev", image_tag="1234", run=False, repo_root=root
                )
                rc_rollback = mcp_deploy.rollback_mcp(
                    "sgb-docx-templater-mcp",
                    env="dev",
                    to_revision="legal-agent-docx-templater-mcp-00001-abc",
                    run=False,
                    repo_root=root,
                )
                rc_register = mcp_deploy.register_mcp(
                    "sgb-docx-templater-mcp", env="dev", run=False, repo_root=root
                )
            output = buf.getvalue()
            self.assertEqual(rc_build, 0)
            self.assertEqual(rc_deploy, 0)
            self.assertEqual(rc_rollback, 0)
            self.assertEqual(rc_register, 0)
            self.assertIn("docker build", output)
            self.assertIn("terraform -chdir=infra apply", output)
            self.assertIn("--to-revisions=legal-agent-docx-templater-mcp-00001-abc=100", output)
            self.assertIn("catalog-sgb-docx-templater-mcp-generate_contract_review_reports_json", output)

    def _run_detect(self, changed_paths: list[str]) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_fixture_repo(root)
            svc_b = root / "mcp" / "sgb-sap-query-mcp"
            svc_b.mkdir(parents=True, exist_ok=True)
            (svc_b / "mcp.yaml").write_text(
                VALID_MCP_YAML.replace("sgb-docx-templater-mcp", "sgb-sap-query-mcp"),
                encoding="utf-8",
            )
            buf = io.StringIO()
            with patch.object(mcp_deploy.shutil, "which", return_value="git"), patch.object(
                mcp_deploy.subprocess,
                "run",
                return_value=SimpleNamespace(returncode=0, stdout="\n".join(changed_paths)),
            ), redirect_stdout(buf):
                rc = mcp_deploy.detect_mcp(repo_root=root)
            return rc, buf.getvalue()

    def test_detect_mcp_single_service_emits_has_deployable_change_true(self) -> None:
        rc, out = self._run_detect(
            [
                "mcp/sgb-docx-templater-mcp/src/sgb_docx_templater_mcp/server.py",
                "mcp/sgb-sap-query-mcp/docs/architecture.md",
                "mcp/sgb-sap-query-mcp/README.md",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertIn("##vso[task.setvariable variable=MCP_SERVICE]sgb-docx-templater-mcp", out)
        self.assertIn("##vso[task.setvariable variable=SKIP_DEPLOY]false", out)
        self.assertIn("##vso[task.setvariable variable=HasDeployableChange;isOutput=true]true", out)

    def test_detect_mcp_multi_service_skips_gracefully_with_warning(self) -> None:
        rc, out = self._run_detect(
            [
                "mcp/sgb-docx-templater-mcp/mcp.yaml",
                "mcp/sgb-sap-query-mcp/mcp.yaml",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertIn("##vso[task.logissue type=warning]", out)
        self.assertIn("##vso[task.setvariable variable=SKIP_DEPLOY]true", out)
        self.assertIn("##vso[task.setvariable variable=HasDeployableChange;isOutput=true]false", out)
        self.assertNotIn("variable=MCP_SERVICE]", out)

    def test_detect_mcp_docs_only_skips_gracefully(self) -> None:
        rc, out = self._run_detect(
            [
                "mcp/sgb-docx-templater-mcp/docs/runbook.md",
                "mcp/sgb-docx-templater-mcp/README.md",
                "mcp/sgb-docx-templater-mcp/.okf/concepts/auth.md",
                "docs/catalog.md",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertIn("##vso[task.setvariable variable=SKIP_DEPLOY]true", out)
        self.assertIn("##vso[task.setvariable variable=HasDeployableChange;isOutput=true]false", out)
        self.assertNotIn("variable=MCP_SERVICE]", out)


class TestMcpChangeDetection(unittest.TestCase):
    def test_docs_only_paths_are_ignored(self) -> None:
        paths = [
            "mcp/sgb-docx-templater-mcp/docs/index.md",
            "mcp/sgb-onedrive-mcp/docs/architecture/overview.md",
            "docs/index.md",
        ]
        self.assertEqual(mcp_deploy.changed_mcps(paths), [])

    def test_code_change_still_detected_next_to_docs(self) -> None:
        paths = [
            "mcp/sgb-docx-templater-mcp/src/server.py",
            "mcp/sgb-onedrive-mcp/docs/index.md",
        ]
        self.assertEqual(mcp_deploy.changed_mcps(paths), ["sgb-docx-templater-mcp"])

    def test_service_root_readme_and_changelog_are_ignored(self) -> None:
        paths = ["mcp/sgb-onedrive-mcp/README.md", "mcp/sgb-docx-templater-mcp/CHANGELOG.md"]
        self.assertEqual(mcp_deploy.changed_mcps(paths), [])

    def test_dockerfile_and_nested_readme_still_count(self) -> None:
        self.assertEqual(mcp_deploy.changed_mcps(["mcp/sgb-onedrive-mcp/Dockerfile"]), ["sgb-onedrive-mcp"])
        self.assertEqual(mcp_deploy.changed_mcps(["mcp/sgb-onedrive-mcp/src/README.md"]), ["sgb-onedrive-mcp"])

    def test_leading_slash_is_normalised_and_dot_dirs_stay_ignored(self) -> None:
        self.assertEqual(mcp_deploy.changed_mcps(["/mcp/sgb-onedrive-mcp/src/server.py"]), ["sgb-onedrive-mcp"])
        self.assertEqual(mcp_deploy.changed_mcps(["mcp/.okf/concepts/x.md"]), [])


class TestDetectMcpDocsOnly(unittest.TestCase):
    def detect(self, changed: list[str]) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("sgb-docx-templater-mcp", "sgb-onedrive-mcp"):
                (Path(tmp) / "mcp" / name).mkdir(parents=True)
                (Path(tmp) / "mcp" / name / "mcp.yaml").write_text("name: x\n")
            with patch.object(mcp_deploy.shutil, "which", return_value="git"), \
                    patch.object(mcp_deploy.subprocess, "run",
                                 return_value=SimpleNamespace(returncode=0, stdout="\n".join(changed))):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = mcp_deploy.detect_mcp(Path(tmp))
        return code, out.getvalue()

    def test_docs_only_change_in_two_services_is_skipped(self) -> None:
        code, out = self.detect([
            "mcp/sgb-docx-templater-mcp/docs/index.md",
            "mcp/sgb-onedrive-mcp/README.md",
            "docs/index.md",
        ])
        self.assertEqual(code, 0)
        self.assertIn("variable=SKIP_DEPLOY]true", out)
        self.assertNotIn("variable=MCP_SERVICE", out)

    def test_code_change_next_to_docs_is_deployed(self) -> None:
        code, out = self.detect(["mcp/sgb-onedrive-mcp/src/server.py", "mcp/sgb-docx-templater-mcp/docs/a.md"])
        self.assertEqual(code, 0)
        self.assertIn("variable=MCP_SERVICE]sgb-onedrive-mcp", out)
        self.assertIn("variable=SKIP_DEPLOY]false", out)


class TestPipelineTemplatesExist(unittest.TestCase):
    def test_mcp_templates_exist_and_declare_parameters(self) -> None:
        delivery = (REPO_ROOT / "pipelines" / "mcp-delivery.yml").read_text(encoding="utf-8")
        deploy = (REPO_ROOT / "mcp" / "deploy.yml").read_text(encoding="utf-8")
        rollback = (REPO_ROOT / "mcp" / "rollback.yml").read_text(encoding="utf-8")

        for content in (delivery, deploy, rollback):
            self.assertIn("name: mcpName", content)
            self.assertIn("name: mcpService", content)
            self.assertIn("name: environmentName", content)

        self.assertIn("stage: CheckAndTest", delivery)
        self.assertIn("stage: DeployMcp", delivery)
        self.assertIn("stage: RollbackMcp", delivery)
        self.assertIn("name: ambiguousDeployTimeoutMinutes", delivery)
        self.assertIn("name: useDevelopBranch", delivery)
        self.assertIn("name: devBranch", delivery)
        self.assertIn("name: devReviewMode", delivery)
        self.assertIn("name: prodReviewMode", delivery)
        self.assertIn("name: detect_target", delivery)
        self.assertIn("dependencies.CheckAndTest.outputs['check_and_test.detect_target.HasDeployableChange'], 'true'", delivery)
        self.assertIn(
            "eq(dependencies.CheckAndTest.outputs['check_and_test.pr_review.ReviewVerdict'], 'CLEAR_PASS')",
            delivery,
        )
        self.assertIn(
            "eq(dependencies.CheckAndTest.outputs['check_and_test.pr_review.ReviewVerdict'], 'SKIPPED_OFF')",
            delivery,
        )
        self.assertIn(
            "eq(dependencies.CheckAndTest.outputs['check_and_test.pr_review.NeedsHumanDevDeployConfirm'], 'true')",
            delivery,
        )
        self.assertIn(
            "eq(dependencies.CheckAndTest.outputs['check_and_test.pr_review.AllowAmbiguousDevDeploy'], 'true')",
            delivery,
        )
        self.assertIn(
            "eq(stageDependencies.CheckAndTest.check_and_test.outputs['pr_review.AllowAmbiguousDevDeploy'], 'true')",
            delivery,
        )
        self.assertIn(
            "eq(stageDependencies.CheckAndTest.check_and_test.outputs['pr_review.NeedsHumanDevDeployConfirm'], 'true')",
            delivery,
        )
        self.assertIn("eq(variables['Build.SourceBranch'], 'refs/heads/${{ parameters.devBranch }}')", delivery)
        self.assertIn("eq(variables['System.PullRequest.TargetBranch'], 'refs/heads/${{ parameters.devBranch }}')", delivery)
        self.assertIn("environmentName: 'prod'", delivery)
        self.assertIn("--base \"origin/${TARGET_SHORT}\"", delivery)
        self.assertIn("reviewSummary: $[ stageDependencies.CheckAndTest.check_and_test.outputs['pr_review.ReviewSummary'] ]", delivery)
        self.assertIn("job: approve_ambiguous_dev_deploy", delivery)
        self.assertIn("pool: server", delivery)
        self.assertIn("task: ManualValidation@1", delivery)
        self.assertIn("allowApproversToApproveTheirOwnRuns: true", delivery)
        self.assertIn("continueOnError: true", delivery)
        self.assertIn("onTimeout: 'reject'", delivery)
        self.assertIn("$(reviewSummary)", delivery)
        self.assertIn("eq(dependencies.approve_ambiguous_dev_deploy.result, 'Succeeded')", delivery)
        self.assertIn("in(dependencies.approve_ambiguous_dev_deploy.result, 'Succeeded', 'Skipped')", delivery)
        self.assertNotIn("and(ne(variables['Build.Reason'], 'PullRequest'), succeeded())", delivery)
        self.assertLess(delivery.index("template: steps/antigravity-pr-review.yml"), delivery.index("name: detect_target"))

        # FR-001: Terraform Format Check (infra/) must fail fast (no continueOnError: true) before antigravity-pr-review.yml
        tf_fmt_idx = delivery.index("displayName: 'Terraform Format Check (infra/)'")
        pr_review_idx = delivery.index("template: steps/antigravity-pr-review.yml")
        self.assertLess(tf_fmt_idx, pr_review_idx)
        self.assertNotIn("continueOnError: true", delivery[tf_fmt_idx:pr_review_idx])

        self.assertIn("check-pr-freshness", deploy)
        self.assertLess(deploy.index("check-pr-freshness"), deploy.index("template: ../gcp/wif-auth.yml"))
        self.assertIn("skipOnSkipDeploy: true", deploy)
        self.assertIn("check-approval --ado-env", deploy)
        self.assertIn('-backend-config="prefix=sgb-dp-mcp"', deploy)
        self.assertNotIn('-backend-config="prefix=sgb-dp-mcp/${{ parameters.environmentName }}"', deploy)

    def test_all_templates_pin_ubuntu_26_04_runner_image(self) -> None:
        yaml_files = sorted(REPO_ROOT.rglob("*.yml"))
        self.assertTrue(yaml_files)
        found_vm_image = False
        for yml in yaml_files:
            content = yml.read_text(encoding="utf-8")
            self.assertNotIn(
                "ubuntu-latest",
                content,
                f"{yml.relative_to(REPO_ROOT)} still references floating ubuntu-latest",
            )
            if "vmImage:" in content:
                found_vm_image = True
                self.assertIn(
                    "vmImage: 'ubuntu-26.04'",
                    content,
                    f"{yml.relative_to(REPO_ROOT)} must pin vmImage: 'ubuntu-26.04'",
                )
        self.assertTrue(found_vm_image)

    def test_all_templates_parse_as_valid_yaml(self) -> None:
        try:
            import yaml
        except ImportError:  # pragma: no cover
            self.skipTest("pyyaml not installed")
        for yml in sorted(REPO_ROOT.rglob("*.yml")):
            parsed = yaml.safe_load(yml.read_text(encoding="utf-8"))
            self.assertIsInstance(parsed, dict, f"{yml.relative_to(REPO_ROOT)} did not parse as a YAML mapping")


if __name__ == "__main__":
    unittest.main()

