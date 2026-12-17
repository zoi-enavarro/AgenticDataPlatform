"""Unit tests for per-engine output GCS bucket IAM lifecycle (`AB#56075`)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "agents" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import agent_check  # noqa: E402
import agent_deploy  # noqa: E402


def _write_agent_fixture(
    root: Path,
    name: str = "demo_agent",
    *,
    dev_engine: str = "",
    prod_engine: str = "",
    dev_tfvars_bucket: str | None = "agents-demo_agent-output",
    prod_tfvars_bucket: str | None = "agents-demo_agent-output-prod",
    dev_env_bucket: str | None = "agents-demo_agent-output",
    prod_env_bucket: str | None = "agents-demo_agent-output-prod",
    dev_signer_sa: str | None = None,
    prod_signer_sa: str | None = None,
    with_bucket_resource: bool = True,
    extra_main_tf: str = "",
    extra_vars_tf: str = "",
    extra_tfvars: str = "",
    with_infra: bool = True,
    with_fast_api: bool = True,
) -> Path:
    agent_dir = root / "agents" / name
    pkg_dir = agent_dir / name
    pkg_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
    if with_fast_api:
        (pkg_dir / "fast_api_app.py").write_text("app = None\n", encoding="utf-8")

    (agent_dir / "pyproject.toml").write_text('[project]\nname = "demo-agent"\nversion = "0.1.0"\n', encoding="utf-8")
    (agent_dir / ".env.example").write_text(
        "GOOGLE_CLOUD_PROJECT=ssg-prj-agents-dev\nAGENT_PROJECT_ID=ssg-prj-agents-dev\n",
        encoding="utf-8",
    )
    (agent_dir / "agent.yaml").write_text(
        f"""schema_version: 2
template_version: 1.4.0
name: {name}
display_name: {name.replace('_', '-')}
description: "Demo agent"
owner: "Owner Name"
business_units: [dt]
department: sales
tools:
  own: [do_work]
  mcp: []
  google: []
  apis: []
  agents: []
egress_hostnames: []
storage:
  bucket: agents-{name}-output
feedback:
  dataset: agent_feedback
feedback_readers: []
environments:
  dev:
    live:
      engine: "{dev_engine}"
      region: europe-west1
      protected: false
      gateway_attached: false
      user_authorization: true
      listings: [dev]
      listing_users:
        - demo.user@sgb-smit.group
  prod:
    live:
      engine: "{prod_engine}"
      region: europe-west1
      protected: false
      gateway_attached: false
      user_authorization: true
      listings: [prod]
      listing_users:
        - demo.user@sgb-smit.group
quality:
  tool_trajectory_avg_score: 0.90
  response_match_score: 0.85
""",
        encoding="utf-8",
    )

    deploy_dir = agent_dir / "deploy"
    deploy_dir.mkdir(parents=True, exist_ok=True)
    for env, env_bucket, signer_sa, agent_proj, data_proj in (
        ("dev", dev_env_bucket, dev_signer_sa, "ssg-prj-agents-dev", "ssg-prj-data-dev"),
        ("prod", prod_env_bucket, prod_signer_sa, "ssg-prj-agents-prod", "ssg-prj-data-prod"),
    ):
        lines = [
            f"GOOGLE_CLOUD_PROJECT={agent_proj}",
            f"AGENT_PROJECT_ID={agent_proj}",
            f"DATA_PLATFORM_PROJECT={data_proj}",
            "GRPC_DNS_RESOLVER=native",
            f"ENVIRONMENT={env}",
            "SGB_FEEDBACK_SALT=",
            "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false",
        ]
        if env_bucket is not None:
            lines.append(f"GCS_BUCKET={env_bucket}")
        if signer_sa is not None:
            lines.append(f"GCS_REPORT_SIGNER_SA={signer_sa}")
        (deploy_dir / f"{env}.env").write_text("\n".join(lines) + "\n", encoding="utf-8")

    if with_infra:
        infra_dir = agent_dir / "infra"
        envs_dir = infra_dir / "environments"
        envs_dir.mkdir(parents=True, exist_ok=True)
        (infra_dir / "terraform.tf").write_text('terraform {\n  backend "gcs" {}\n}\n', encoding="utf-8")
        bucket_tf = (
            'resource "google_storage_bucket" "output" {\n'
            '  name = var.output_bucket\n'
            '}\n'
            if with_bucket_resource
            else ""
        )
        (infra_dir / "main.tf").write_text(
            'provider "google" {\n'
            '  default_labels = {\n'
            '    managed_by  = "terraform"\n'
            '    cost_center = var.cost_center\n'
            '  }\n'
            '}\n'
            + bucket_tf
            + extra_main_tf,
            encoding="utf-8",
        )
        (infra_dir / "variables.tf").write_text(
            'variable "project_id" { type = string }\n'
            'variable "cost_center" { type = string }\n'
            'variable "output_bucket" { type = string }\n'
            + extra_vars_tf,
            encoding="utf-8",
        )
        for env, tfvars_bucket, agent_proj in (
            ("dev", dev_tfvars_bucket, "ssg-prj-agents-dev"),
            ("prod", prod_tfvars_bucket, "ssg-prj-agents-prod"),
        ):
            tf_lines = [
                f'project_id  = "{agent_proj}"',
                'cost_center = "sgb-agent-engineering"',
            ]
            if tfvars_bucket is not None:
                tf_lines.append(f'output_bucket = "{tfvars_bucket}"')
            if extra_tfvars:
                tf_lines.append(extra_tfvars)
            (envs_dir / f"{env}.tfvars").write_text("\n".join(tf_lines) + "\n", encoding="utf-8")
    return agent_dir


class ResolveOutputBucketTests(unittest.TestCase):
    def test_resolves_from_tfvars_and_env_when_matching(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = _write_agent_fixture(Path(tmp))
            self.assertEqual(agent_deploy._resolve_output_bucket(agent_dir, "dev"), "agents-demo_agent-output")
            self.assertEqual(agent_deploy._resolve_output_bucket(agent_dir, "prod"), "agents-demo_agent-output-prod")

    def test_ignores_agent_yaml_storage_bucket_and_env_gcs_bucket_when_tfvars_has_no_output_bucket(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Both when infra/ is absent AND when tfvars omits output_bucket while deploy/*.env keeps scaffolded GCS_BUCKET
            no_infra_dir = _write_agent_fixture(
                root,
                name="no_infra_agent",
                with_infra=False,
            )
            self.assertIsNone(agent_deploy._resolve_output_bucket(no_infra_dir, "dev"))
            self.assertIsNone(agent_deploy._resolve_output_bucket(no_infra_dir, "prod"))

            no_tfvars_bucket_dir = _write_agent_fixture(
                root,
                name="no_tfvars_bucket_agent",
                dev_tfvars_bucket=None,
                prod_tfvars_bucket=None,
            )
            self.assertIsNone(agent_deploy._resolve_output_bucket(no_tfvars_bucket_dir, "dev"))
            self.assertIsNone(agent_deploy._resolve_output_bucket(no_tfvars_bucket_dir, "prod"))

            # When infra/main.tf does NOT declare google_storage_bucket, even populated tfvars/env are ignored
            no_tf_bucket_res_dir = _write_agent_fixture(
                root,
                name="no_tf_bucket_res_agent",
                with_bucket_resource=False,
            )
            self.assertIsNone(agent_deploy._resolve_output_bucket(no_tf_bucket_res_dir, "dev"))
            self.assertIsNone(agent_deploy._resolve_output_bucket(no_tf_bucket_res_dir, "prod"))

    def test_raises_manifest_error_on_tfvars_and_env_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = _write_agent_fixture(
                Path(tmp),
                prod_tfvars_bucket="agents-demo_agent-output-prod",
                prod_env_bucket="agents-different-output-prod",
            )
            with self.assertRaises(agent_deploy.ManifestError):
                agent_deploy._resolve_output_bucket(agent_dir, "prod")


class OutputBucketGrantAndVerifyTests(unittest.TestCase):
    def test_grant_binds_only_non_destructive_object_creator_and_viewer(self) -> None:
        self.assertEqual(
            agent_deploy.OUTPUT_BUCKET_ROLES,
            ("roles/storage.objectCreator", "roles/storage.objectViewer"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = _write_agent_fixture(Path(tmp))
            manifest = agent_deploy.read_manifest(agent_dir / "agent.yaml")
            cfg = manifest["environments"]["prod"]["live"]
            calls: list[tuple[str, ...]] = []

            def fake_gcloud(*args: str):
                calls.append(args)
                return True, ""

            with mock.patch.object(agent_deploy, "_gcloud", side_effect=fake_gcloud):
                ok = agent_deploy._grant_output_bucket_iam(agent_dir, manifest, "prod", cfg, "871764286756618240")

            self.assertTrue(ok)
            expected_member = (
                "principal://agents.global.org-800773337081.system.id.goog/"
                "resources/aiplatform/projects/630363036273/locations/europe-west1/"
                "reasoningEngines/871764286756618240"
            )
            self.assertEqual(
                calls,
                [
                    (
                        "storage", "buckets", "add-iam-policy-binding",
                        "gs://agents-demo_agent-output-prod",
                        f"--member={expected_member}",
                        "--role=roles/storage.objectCreator",
                        "--condition=None",
                    ),
                    (
                        "storage", "buckets", "add-iam-policy-binding",
                        "gs://agents-demo_agent-output-prod",
                        f"--member={expected_member}",
                        "--role=roles/storage.objectViewer",
                        "--condition=None",
                    ),
                ],
            )

    def test_deploy_persists_engine_state_and_fails_closed_when_bucket_iam_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = _write_agent_fixture(root)
            (agent_dir / "deploy" / "prod.env").write_text(
                (agent_dir / "deploy" / "prod.env").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            manifest = agent_deploy.read_manifest(agent_dir / "agent.yaml")
            cfg = manifest["environments"]["prod"]["live"]
            events: list[str] = []

            class FakeProc:
                returncode = 0
                stdout = iter(["Created projects/ssg-prj-agents-prod/locations/europe-west1/reasoningEngines/9988776655\n"])

                def wait(self) -> int:
                    return 0

            def fake_persist(env: str, name: str, slot: str, engine_id: str) -> bool:
                events.append(f"persist:{engine_id}")
                return True

            def fake_grant_bucket(*args, **kwargs) -> bool:
                events.append("grant_bucket")
                return False

            with mock.patch.object(agent_deploy, "ROOT", root), \
                    mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_in_pipeline", return_value=True), \
                    mock.patch.object(agent_deploy, "_engines_with_display_name", return_value=[]), \
                    mock.patch.object(agent_deploy.shutil, "which", return_value="/usr/bin/fake"), \
                    mock.patch.object(agent_deploy.subprocess, "run", return_value=mock.Mock(returncode=0)), \
                    mock.patch.object(agent_deploy.subprocess, "Popen", return_value=FakeProc()), \
                    mock.patch.object(agent_deploy, "_persist_engine_state", side_effect=fake_persist), \
                    mock.patch.object(agent_deploy, "_grant_agent_runtime_iam", return_value=True), \
                    mock.patch.object(agent_deploy, "_grant_mcp_egress", return_value=True), \
                    mock.patch.object(agent_deploy, "_grant_output_bucket_iam", side_effect=fake_grant_bucket):
                rc = agent_deploy._deploy_with_agents_cli(
                    "demo_agent", "prod", "live", True, manifest, cfg, agent_dir / "deploy" / "prod.env"
                )

            self.assertEqual(rc, 1)
            self.assertEqual(events, ["persist:9988776655", "grant_bucket"])

    def test_cleanup_deleted_prior_engine_only_revokes_when_vertex_returns_404(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = _write_agent_fixture(Path(tmp), prod_engine="111111")
            manifest = agent_deploy.read_manifest(agent_dir / "agent.yaml")
            cfg = manifest["environments"]["prod"]["live"]

            # Live prior engine (rollback-eligible) is NOT revoked
            with mock.patch.object(agent_deploy, "_vertex_get", return_value={"name": "exists"}), \
                    mock.patch.object(agent_deploy, "_revoke_output_bucket_iam") as mock_revoke:
                agent_deploy._cleanup_deleted_prior_engine_bucket_iam(agent_dir, manifest, "prod", cfg, "111111")
                mock_revoke.assert_not_called()

            # Deleted prior engine (404) IS revoked
            with mock.patch.object(agent_deploy, "_vertex_get", side_effect=RuntimeError("GET failed: 404 Not Found")), \
                    mock.patch.object(agent_deploy, "_revoke_output_bucket_iam") as mock_revoke:
                agent_deploy._cleanup_deleted_prior_engine_bucket_iam(agent_dir, manifest, "prod", cfg, "111111")
                mock_revoke.assert_called_once_with(agent_dir, manifest, "prod", cfg, "111111")

    def test_verify_agent_requires_both_bucket_roles_for_engine_principal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = _write_agent_fixture(root, prod_engine="871764286756618240")
            member = (
                "principal://agents.global.org-800773337081.system.id.goog/"
                "resources/aiplatform/projects/630363036273/locations/europe-west1/"
                "reasoningEngines/871764286756618240"
            )
            full_policy = json.dumps({
                "bindings": [
                    {"role": "roles/storage.objectCreator", "members": [member]},
                    {"role": "roles/storage.objectViewer", "members": [member]},
                ]
            })
            partial_policy = json.dumps({
                "bindings": [
                    {"role": "roles/storage.objectCreator", "members": [member]},
                ]
            })

            with mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_vertex_get", return_value={"name": "ok"}), \
                    mock.patch.object(agent_deploy, "_find_in_agent_registry", return_value="svc"), \
                    mock.patch.object(agent_deploy, "_find_listing", return_value="listing"):
                with mock.patch.object(agent_deploy, "_gcloud", return_value=(True, full_policy)):
                    self.assertEqual(agent_deploy.verify_agent("demo_agent", "prod", "live"), 0)
                with mock.patch.object(agent_deploy, "_gcloud", return_value=(True, partial_policy)):
                    self.assertEqual(agent_deploy.verify_agent("demo_agent", "prod", "live"), 1)

    def test_bucketless_agent_skips_bucket_iam_and_verify_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = _write_agent_fixture(
                root,
                prod_engine="871764286756618240",
                with_infra=False,
            )
            manifest = agent_deploy.read_manifest(agent_dir / "agent.yaml")
            cfg = manifest["environments"]["prod"]["live"]
            with mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_gcloud") as mock_gcloud, \
                    mock.patch.object(agent_deploy, "_vertex_get", return_value={"name": "ok"}), \
                    mock.patch.object(agent_deploy, "_find_in_agent_registry", return_value="svc"), \
                    mock.patch.object(agent_deploy, "_find_listing", return_value="listing"):
                self.assertTrue(agent_deploy._grant_output_bucket_iam(agent_dir, manifest, "prod", cfg, "871764286756618240"))
                self.assertEqual(agent_deploy.verify_agent("demo_agent", "prod", "live"), 0)
                mock_gcloud.assert_not_called()

    def test_pr_build_skips_planned_bucket_404_but_fails_closed_on_403_and_post_merge_404(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = _write_agent_fixture(root, dev_engine="871764286756618240", prod_engine="871764286756618240")
            manifest = agent_deploy.read_manifest(agent_dir / "agent.yaml")
            dev_cfg = manifest["environments"]["dev"]["live"]
            prod_cfg = manifest["environments"]["prod"]["live"]
            not_found_err = "ERROR: HTTPError 404: The specified bucket does not exist."
            forbidden_err = (
                "ERROR: (gcloud.storage.buckets.add-iam-policy-binding) HTTPError 403: "
                "sa@example.iam.gserviceaccount.com does not have storage.buckets.setIamPolicy access."
            )

            with mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_vertex_get", return_value={"name": "ok"}), \
                    mock.patch.object(agent_deploy, "_find_in_agent_registry", return_value="svc"), \
                    mock.patch.object(agent_deploy, "_find_listing", return_value="listing"):
                # Open PR (`BUILD_REASON=PullRequest`) with 404 skips planned-only bucket in dev, but NOT in prod
                with mock.patch.dict(os.environ, {"BUILD_REASON": "PullRequest"}, clear=False):
                    with mock.patch.object(agent_deploy, "_gcloud", return_value=(False, not_found_err)):
                        self.assertTrue(agent_deploy._grant_output_bucket_iam(agent_dir, manifest, "dev", dev_cfg, "871764286756618240"))
                        self.assertEqual(agent_deploy.verify_agent("demo_agent", "dev", "live"), 0)
                        self.assertFalse(agent_deploy._grant_output_bucket_iam(agent_dir, manifest, "prod", prod_cfg, "871764286756618240"))
                        self.assertEqual(agent_deploy.verify_agent("demo_agent", "prod", "live"), 1)
                    # Open PR with 403 PermissionDenied MUST still fail closed (note "does not have" phrasing)
                    with mock.patch.object(agent_deploy, "_gcloud", return_value=(False, forbidden_err)):
                        self.assertFalse(agent_deploy._grant_output_bucket_iam(agent_dir, manifest, "dev", dev_cfg, "871764286756618240"))
                        self.assertEqual(agent_deploy.verify_agent("demo_agent", "dev", "live"), 1)

                # Post-merge (`IndividualCI` or prod) MUST still fail closed on 404
                with mock.patch.dict(os.environ, {"BUILD_REASON": "IndividualCI"}, clear=False):
                    with mock.patch.object(agent_deploy, "_gcloud", return_value=(False, not_found_err)):
                        self.assertFalse(agent_deploy._grant_output_bucket_iam(agent_dir, manifest, "prod", prod_cfg, "871764286756618240"))
                        self.assertEqual(agent_deploy.verify_agent("demo_agent", "prod", "live"), 1)

    def test_bucket_iam_bindings_merges_duplicate_role_entries(self) -> None:
        policy = json.dumps({
            "bindings": [
                {"role": "roles/storage.objectViewer", "members": ["user:a@sgb-smit.group"]},
                {"role": "roles/storage.objectViewer", "members": ["principal://engine/1"]},
            ]
        })
        with mock.patch.object(agent_deploy, "_gcloud", return_value=(True, policy)):
            ok, bindings, err = agent_deploy._bucket_iam_bindings("b")
        self.assertTrue(ok)
        self.assertEqual(err, "")
        self.assertEqual(
            bindings["roles/storage.objectViewer"],
            {"user:a@sgb-smit.group", "principal://engine/1"},
        )


class OutputBucketIsolationCheckTests(unittest.TestCase):
    def test_agent_check_rejects_engine_id_and_per_engine_bucket_iam_and_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with mock.patch.object(agent_check, "_terraform_validate", return_value=[]):
                # Clean config passes
                clean_dir = _write_agent_fixture(root, name="clean_agent")
                manifest = agent_check.read_manifest(clean_dir / "agent.yaml")
                self.assertEqual(agent_check._check_env_isolation(clean_dir, manifest), [])

                # variable "engine_id" and engine_id = "..." in tfvars fail
                bad_var_dir = _write_agent_fixture(
                    root,
                    name="bad_var_agent",
                    extra_vars_tf='variable "engine_id" {\n  type = string\n}\n',
                    extra_tfvars='engine_id = "123456"\n',
                )
                problems = agent_check._check_env_isolation(bad_var_dir, agent_check.read_manifest(bad_var_dir / "agent.yaml"))
                self.assertTrue(any("engine_id" in p for p in problems), problems)

                # Per-engine bucket IAM (even with nested condition block) and signer SA IAM in Terraform fail
                bad_iam_dir = _write_agent_fixture(
                    root,
                    name="bad_iam_agent",
                    extra_main_tf=(
                        'resource "google_storage_bucket_iam_member" "engine_create" {\n'
                        '  bucket = "b"\n'
                        '  condition {\n'
                        '    title = "t"\n'
                        '    expression = "true"\n'
                        '  }\n'
                        '  role   = "roles/storage.objectCreator"\n'
                        '  member = "principal://agents.global.org-1.system.id.goog/resources/aiplatform/projects/1/locations/europe-west1/reasoningEngines/2"\n'
                        '}\n'
                    ),
                )
                problems = agent_check._check_env_isolation(bad_iam_dir, agent_check.read_manifest(bad_iam_dir / "agent.yaml"))
                self.assertTrue(any("google_storage_bucket_iam_" in p for p in problems), problems)

                bad_sa_iam_dir = _write_agent_fixture(
                    root,
                    name="bad_sa_iam_agent",
                    extra_main_tf=(
                        'resource "google_service_account_iam_member" "engine_signs" {\n'
                        '  service_account_id = "sa"\n'
                        '  role               = "roles/iam.serviceAccountTokenCreator"\n'
                        '  member             = local.engine_principal\n'
                        '}\n'
                    ),
                )
                problems = agent_check._check_env_isolation(bad_sa_iam_dir, agent_check.read_manifest(bad_sa_iam_dir / "agent.yaml"))
                self.assertTrue(any("google_service_account_iam_" in p for p in problems), problems)

                # Cross-env GCS_REPORT_SIGNER_SA fails
                bad_signer_dir = _write_agent_fixture(
                    root,
                    name="bad_signer_agent",
                    prod_signer_sa="oc-report-signer@ssg-prj-agents-dev.iam.gserviceaccount.com",
                )
                problems = agent_check._check_env_isolation(bad_signer_dir, agent_check.read_manifest(bad_signer_dir / "agent.yaml"))
                self.assertTrue(any("GCS_REPORT_SIGNER_SA" in p for p in problems), problems)

                # output_bucket != GCS_BUCKET fails
                mismatch_dir = _write_agent_fixture(
                    root,
                    name="mismatch_agent",
                    prod_tfvars_bucket="agents-mismatch_agent-output-prod",
                    prod_env_bucket="agents-other-output-prod",
                )
                problems = agent_check._check_env_isolation(mismatch_dir, agent_check.read_manifest(mismatch_dir / "agent.yaml"))
                self.assertTrue(any("output_bucket" in p and "GCS_BUCKET" in p for p in problems), problems)


class OutputBucketRollbackAndRetireTests(unittest.TestCase):
    def test_rollback_grants_bucket_iam_and_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = _write_agent_fixture(root, prod_engine="222222")
            with mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    mock.patch.object(agent_deploy, "_in_pipeline", return_value=True), \
                    mock.patch.object(agent_deploy, "_grant_agent_runtime_iam", return_value=True), \
                    mock.patch.object(agent_deploy, "_grant_mcp_egress", return_value=True), \
                    mock.patch.object(agent_deploy, "publish_agent", return_value=0) as mock_publish, \
                    mock.patch.object(agent_deploy, "_persist_engine_state", return_value=True):
                with mock.patch.object(agent_deploy, "_grant_output_bucket_iam", return_value=False) as mock_grant:
                    self.assertEqual(agent_deploy.rollback_agent("demo_agent", "prod", "live", to_engine="111111", run=True), 1)
                    mock_grant.assert_called_once()
                    mock_publish.assert_not_called()

                with mock.patch.object(agent_deploy, "_grant_output_bucket_iam", return_value=True) as mock_grant:
                    self.assertEqual(agent_deploy.rollback_agent("demo_agent", "prod", "live", to_engine="111111", run=True), 0)
                    mock_grant.assert_called_once()
                    mock_publish.assert_called_once()

    def test_rollback_and_retire_skip_bucket_calls_for_bucketless_agent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_agent_fixture(
                root,
                name="bucketless_agent",
                prod_engine="222222",
                with_infra=False,
            )
            with mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    mock.patch.object(agent_deploy, "_in_pipeline", return_value=True), \
                    mock.patch.object(agent_deploy, "_grant_agent_runtime_iam", return_value=True), \
                    mock.patch.object(agent_deploy, "_grant_mcp_egress", return_value=True), \
                    mock.patch.object(agent_deploy, "publish_agent", return_value=0), \
                    mock.patch.object(agent_deploy, "_persist_engine_state", return_value=True), \
                    mock.patch.object(agent_deploy, "_find_listings", return_value=[]), \
                    mock.patch.object(agent_deploy, "_vertex_delete", return_value={}), \
                    mock.patch.object(agent_deploy, "_agent_registry_api", return_value={}), \
                    mock.patch.object(agent_deploy, "_agent_terraform", return_value=0), \
                    mock.patch.object(agent_deploy, "_gcloud", return_value=(True, "")) as mock_gcloud:
                self.assertEqual(agent_deploy.rollback_agent("bucketless_agent", "prod", "live", to_engine="111111", run=True), 0)
                self.assertEqual(agent_deploy.retire_agent("bucketless_agent", "prod", "live", engine_id="111111", run=True), 0)
                bucket_calls = [c for c in mock_gcloud.call_args_list if c.args[:2] == ("storage", "buckets")]
                self.assertEqual(bucket_calls, [])

    def test_retire_revokes_bucket_iam_before_terraform_destroy_and_handles_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_agent_fixture(root, prod_engine="222222")
            order: list[str] = []

            def fake_revoke(*args, **kwargs) -> bool:
                order.append("revoke")
                return True

            def fake_tf(name: str, env: str, action: str, run: bool = False) -> int:
                order.append(f"tf:{action}")
                return 0

            with mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    mock.patch.object(agent_deploy, "_find_listings", return_value=[]), \
                    mock.patch.object(agent_deploy, "_vertex_delete", return_value={}), \
                    mock.patch.object(agent_deploy, "_agent_registry_api", return_value={}), \
                    mock.patch.object(agent_deploy, "_revoke_output_bucket_iam", side_effect=fake_revoke), \
                    mock.patch.object(agent_deploy, "_agent_terraform", side_effect=fake_tf), \
                    mock.patch.object(agent_deploy, "_gcloud", return_value=(True, "")):
                self.assertEqual(agent_deploy.retire_agent("demo_agent", "prod", "live", engine_id="222222", run=True), 0)
            self.assertEqual(order, ["revoke", "tf:destroy"])

            # Idempotent when bucket is already gone (404 / NotFound), but fails closed on empty gcloud error
            agent_dir = root / "agents" / "demo_agent"
            manifest = agent_deploy.read_manifest(agent_dir / "agent.yaml")
            cfg = manifest["environments"]["prod"]["live"]
            with mock.patch.object(agent_deploy, "_gcloud", return_value=(False, "ERROR: HTTPError 404: The specified bucket does not exist.")):
                self.assertTrue(agent_deploy._revoke_output_bucket_iam(agent_dir, manifest, "prod", cfg, "222222"))
            with mock.patch.object(agent_deploy, "_gcloud", return_value=(False, "")):
                self.assertFalse(agent_deploy._revoke_output_bucket_iam(agent_dir, manifest, "prod", cfg, "222222"))
            with mock.patch.object(agent_deploy, "_gcloud", return_value=(True, json.dumps({"bindings": []}))) as mock_empty:
                self.assertTrue(agent_deploy._revoke_output_bucket_iam(agent_dir, manifest, "prod", cfg, "222222"))
                self.assertEqual(mock_empty.call_count, 1)

    def test_custom_storage_roles_object_user_supported_and_admin_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = _write_agent_fixture(root, prod_engine="333333")
            manifest_path = agent_dir / "agent.yaml"
            text = manifest_path.read_text(encoding="utf-8")
            manifest_path.write_text(
                text.replace(
                    "storage:\n  bucket: agents-demo_agent-output\n",
                    "storage:\n  bucket: agents-demo_agent-output\n  roles:\n    - roles/storage.objectUser\n",
                ),
                encoding="utf-8",
            )
            manifest = agent_deploy.read_manifest(manifest_path)
            cfg = manifest["environments"]["prod"]["live"]
            self.assertEqual(agent_deploy.resolve_output_bucket_roles(manifest), ("roles/storage.objectUser",))
            problems, _ = agent_check._check_manifest(agent_dir)
            self.assertFalse(any("storage" in p for p in problems), problems)

            with mock.patch.object(agent_deploy, "_gcloud", return_value=(True, "")) as mock_gcloud:
                self.assertTrue(agent_deploy._grant_output_bucket_iam(agent_dir, manifest, "prod", cfg, "333333"))
                self.assertEqual(mock_gcloud.call_count, 1)
                self.assertIn("--role=roles/storage.objectUser", mock_gcloud.call_args.args)

            # Reject overly permissive roles in both check and deploy
            manifest_path.write_text(
                text.replace(
                    "storage:\n  bucket: agents-demo_agent-output\n",
                    "storage:\n  bucket: agents-demo_agent-output\n  roles:\n    - roles/storage.admin\n",
                ),
                encoding="utf-8",
            )
            bad_manifest = agent_deploy.read_manifest(manifest_path)
            bad_problems, _ = agent_check._check_manifest(agent_dir)
            self.assertTrue(any("storage.roles" in p and "not allowed" in p for p in bad_problems), bad_problems)
            self.assertFalse(agent_deploy._grant_output_bucket_iam(agent_dir, bad_manifest, "prod", cfg, "333333"))

    def test_revoke_output_bucket_iam_passes_condition_none(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = _write_agent_fixture(Path(tmp), prod_engine="222222")
            manifest = agent_deploy.read_manifest(agent_dir / "agent.yaml")
            cfg = manifest["environments"]["prod"]["live"]
            prod_member = (
                "principal://agents.global.org-800773337081.system.id.goog/"
                "resources/aiplatform/projects/630363036273/locations/europe-west1/"
                "reasoningEngines/222222"
            )
            calls: list[tuple[str, ...]] = []

            def fake_gcloud(*args: str):
                calls.append(args)
                if args[:3] == ("storage", "buckets", "get-iam-policy"):
                    return True, json.dumps({
                        "bindings": [{"role": "roles/storage.objectCreator", "members": [prod_member]}]
                    })
                return True, ""

            with mock.patch.object(agent_deploy, "_gcloud", side_effect=fake_gcloud):
                self.assertTrue(agent_deploy._revoke_output_bucket_iam(agent_dir, manifest, "prod", cfg, "222222"))

            self.assertIn(
                (
                    "storage", "buckets", "remove-iam-policy-binding",
                    "gs://agents-demo_agent-output-prod",
                    f"--member={prod_member}",
                    "--role=roles/storage.objectCreator",
                    "--condition=None",
                ),
                calls,
            )

    def test_conditional_iam_bindings_are_ignored_in_verify_and_revoke(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = _write_agent_fixture(root, prod_engine="222222")
            manifest = agent_deploy.read_manifest(agent_dir / "agent.yaml")
            cfg = manifest["environments"]["prod"]["live"]
            prod_member = (
                "principal://agents.global.org-800773337081.system.id.goog/"
                "resources/aiplatform/projects/630363036273/locations/europe-west1/"
                "reasoningEngines/222222"
            )
            conditional_policy = json.dumps({
                "bindings": [
                    {
                        "role": "roles/storage.objectCreator",
                        "members": [prod_member],
                        "condition": {
                            "title": "temp",
                            "expression": "request.time < timestamp('2026-01-01T00:00:00Z')",
                        },
                    },
                    {
                        "role": "roles/storage.objectViewer",
                        "members": [prod_member],
                        "condition": {
                            "title": "temp",
                            "expression": "request.time < timestamp('2026-01-01T00:00:00Z')",
                        },
                    },
                ]
            })

            ok, parsed, err = agent_deploy._parse_iam_policy_bindings(conditional_policy)
            self.assertTrue(ok)
            self.assertEqual(err, "")
            self.assertEqual(parsed, {})

            with mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_vertex_get", return_value={"name": "ok"}), \
                    mock.patch.object(agent_deploy, "_find_in_agent_registry", return_value="svc"), \
                    mock.patch.object(agent_deploy, "_find_listing", return_value="lst"), \
                    mock.patch.object(agent_deploy, "_gcloud", return_value=(True, conditional_policy)):
                self.assertEqual(agent_deploy.verify_agent("demo_agent", "prod", "live"), 1)

            calls: list[tuple[str, ...]] = []

            def fake_revoke_gcloud(*args: str):
                calls.append(args)
                if args[:3] == ("storage", "buckets", "get-iam-policy"):
                    return True, conditional_policy
                return True, ""

            with mock.patch.object(agent_deploy, "_gcloud", side_effect=fake_revoke_gcloud):
                self.assertTrue(agent_deploy._revoke_output_bucket_iam(agent_dir, manifest, "prod", cfg, "222222"))
            self.assertEqual([c for c in calls if "remove-iam-policy-binding" in c], [])


class ReportSignerIamTests(unittest.TestCase):
    def test_grant_verify_rollback_and_retire_manage_report_signer_iam(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            signer_dev = "oc-report-signer@ssg-prj-agents-dev.iam.gserviceaccount.com"
            signer_prod = "oc-report-signer@ssg-prj-agents-prod.iam.gserviceaccount.com"
            agent_dir = _write_agent_fixture(
                root,
                dev_engine="111111",
                prod_engine="222222",
                dev_signer_sa=signer_dev,
                prod_signer_sa=signer_prod,
            )
            manifest = agent_deploy.read_manifest(agent_dir / "agent.yaml")
            prod_cfg = manifest["environments"]["prod"]["live"]
            dev_cfg = manifest["environments"]["dev"]["live"]
            prod_member = (
                "principal://agents.global.org-800773337081.system.id.goog/"
                "resources/aiplatform/projects/630363036273/locations/europe-west1/"
                "reasoningEngines/222222"
            )

            with mock.patch.object(agent_deploy, "_gcloud", return_value=(True, "")) as mock_gcloud:
                self.assertTrue(agent_deploy._grant_report_signer_iam(agent_dir, "prod", prod_cfg, "222222"))
                self.assertEqual(
                    mock_gcloud.call_args.args,
                    (
                        "iam", "service-accounts", "add-iam-policy-binding",
                        signer_prod,
                        "--project=ssg-prj-agents-prod",
                        f"--member={prod_member}",
                        "--role=roles/iam.serviceAccountTokenCreator",
                        "--condition=None",
                    ),
                )

            bucket_ok = json.dumps({
                "bindings": [
                    {"role": "roles/storage.objectCreator", "members": [prod_member]},
                    {"role": "roles/storage.objectViewer", "members": [prod_member]},
                ]
            })
            signer_ok = json.dumps({
                "bindings": [
                    {"role": "roles/iam.serviceAccountTokenCreator", "members": [prod_member]},
                ]
            })
            signer_empty = json.dumps({"bindings": []})

            def fake_verify_gcloud(*args: str):
                if args[:2] == ("storage", "buckets"):
                    return True, bucket_ok
                if args[:3] == ("iam", "service-accounts", "get-iam-policy"):
                    return True, signer_ok
                return False, "unexpected call"

            with mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_vertex_get", return_value={"name": "ok"}), \
                    mock.patch.object(agent_deploy, "_find_in_agent_registry", return_value="svc"), \
                    mock.patch.object(agent_deploy, "_find_listing", return_value="listing"):
                with mock.patch.object(agent_deploy, "_gcloud", side_effect=fake_verify_gcloud):
                    self.assertEqual(agent_deploy.verify_agent("demo_agent", "prod", "live"), 0)

                with mock.patch.object(
                    agent_deploy,
                    "_gcloud",
                    side_effect=lambda *args: (True, bucket_ok) if args[0] == "storage" else (True, signer_empty),
                ):
                    self.assertEqual(agent_deploy.verify_agent("demo_agent", "prod", "live"), 1)

                # Dev PR skips 404 on planned-only signer SA, while prod still fails closed
                with mock.patch.dict(os.environ, {"BUILD_REASON": "PullRequest"}, clear=False):
                    with mock.patch.object(
                        agent_deploy,
                        "_gcloud",
                        return_value=(False, "ERROR: HTTPError 404: Unknown service account"),
                    ):
                        self.assertTrue(agent_deploy._grant_report_signer_iam(agent_dir, "dev", dev_cfg, "111111"))
                        self.assertFalse(agent_deploy._grant_report_signer_iam(agent_dir, "prod", prod_cfg, "222222"))

            # Retire revokes TokenCreator before terraform destroy
            revoke_calls: list[tuple[str, ...]] = []

            def fake_retire_gcloud(*args: str):
                revoke_calls.append(args)
                if args[:3] == ("iam", "service-accounts", "get-iam-policy"):
                    return True, signer_ok
                return True, ""

            with mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    mock.patch.object(agent_deploy, "_find_listings", return_value=[]), \
                    mock.patch.object(agent_deploy, "_vertex_delete", return_value={}), \
                    mock.patch.object(agent_deploy, "_agent_registry_api", return_value={}), \
                    mock.patch.object(agent_deploy, "_revoke_output_bucket_iam", return_value=True), \
                    mock.patch.object(agent_deploy, "_agent_terraform", return_value=0), \
                    mock.patch.object(agent_deploy, "_gcloud", side_effect=fake_retire_gcloud):
                self.assertEqual(agent_deploy.retire_agent("demo_agent", "prod", "live", engine_id="222222", run=True), 0)

            self.assertIn(
                (
                    "iam", "service-accounts", "remove-iam-policy-binding",
                    signer_prod,
                    "--project=ssg-prj-agents-prod",
                    f"--member={prod_member}",
                    "--role=roles/iam.serviceAccountTokenCreator",
                    "--condition=None",
                ),
                revoke_calls,
            )


class McpEgressIamTests(unittest.TestCase):
    def test_grant_mcp_egress_passes_condition_none_to_cloud_run_and_gateway(self) -> None:
        manifest = {"tools": {"mcp": [{"name": "orders-mcp"}]}}
        cfg = {"region": "europe-west1", "gateway_attached": True}
        expected_member = (
            "--member=principal://agents.global.org-800773337081.system.id.goog/"
            "resources/aiplatform/projects/630363036273/locations/europe-west1/"
            "reasoningEngines/222222"
        )
        calls: list[tuple[str, ...]] = []

        def fake_gcloud(*args: str):
            calls.append(args)
            return True, ""

        with mock.patch.object(agent_deploy, "_gcloud", side_effect=fake_gcloud):
            self.assertTrue(agent_deploy._grant_mcp_egress(manifest, "prod", cfg, "222222"))

        self.assertEqual(
            calls,
            [
                (
                    "projects", "add-iam-policy-binding",
                    agent_deploy.GATEWAY_HOST_PROJECT,
                    expected_member,
                    "--role=roles/iap.egressor",
                    "--condition=None",
                ),
                (
                    "run", "services", "add-iam-policy-binding",
                    "orders-mcp",
                    "--project=ssg-prj-agents-prod",
                    "--region=europe-west1",
                    expected_member,
                    "--role=roles/run.invoker",
                    "--condition=None",
                ),
            ],
        )

    def test_deploy_cli_legacy_and_rollback_fail_closed_when_mcp_egress_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli_dir = _write_agent_fixture(root, name="cli_agent", prod_engine="111111")
            cli_manifest = agent_deploy.read_manifest(cli_dir / "agent.yaml")
            cli_cfg = cli_manifest["environments"]["prod"]["live"]

            class FakeCliProc:
                returncode = 0
                stdout = iter(["Updated projects/ssg-prj-agents-prod/locations/europe-west1/reasoningEngines/111111\n"])

                def wait(self) -> int:
                    return 0

            with mock.patch.object(agent_deploy, "ROOT", root), \
                    mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_in_pipeline", return_value=True), \
                    mock.patch.object(agent_deploy.shutil, "which", return_value="/usr/bin/fake"), \
                    mock.patch.object(agent_deploy.subprocess, "run", return_value=mock.Mock(returncode=0)), \
                    mock.patch.object(agent_deploy.subprocess, "Popen", return_value=FakeCliProc()), \
                    mock.patch.object(agent_deploy, "_persist_engine_state", return_value=True), \
                    mock.patch.object(agent_deploy, "_grant_agent_runtime_iam", return_value=True), \
                    mock.patch.object(agent_deploy, "_grant_mcp_egress", return_value=False), \
                    mock.patch.object(agent_deploy, "_grant_output_bucket_iam") as mock_cli_bucket:
                self.assertEqual(
                    agent_deploy._deploy_with_agents_cli(
                        "cli_agent", "prod", "live", True, cli_manifest, cli_cfg, cli_dir / "deploy" / "prod.env"
                    ),
                    1,
                )
                mock_cli_bucket.assert_not_called()

            legacy_dir = _write_agent_fixture(root, name="legacy_agent", prod_engine="222222", with_fast_api=False)
            (legacy_dir / "legacy_agent" / ".env.prod").write_text(
                (legacy_dir / "deploy" / "prod.env").read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            class FakeLegacyProc:
                returncode = 0
                stdout = iter(["projects/ssg-prj-agents-prod/locations/europe-west1/reasoningEngines/222222\n"])

                def wait(self) -> int:
                    return 0

            with mock.patch.object(agent_deploy, "ROOT", root), \
                    mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    mock.patch.object(agent_deploy, "_in_pipeline", return_value=True), \
                    mock.patch.object(agent_deploy, "_verify_required_secrets", return_value=[]), \
                    mock.patch.object(agent_deploy.shutil, "which", return_value="/usr/bin/fake"), \
                    mock.patch.object(agent_deploy.subprocess, "Popen", return_value=FakeLegacyProc()), \
                    mock.patch.object(agent_deploy, "_persist_engine_state", return_value=True), \
                    mock.patch.object(agent_deploy, "_grant_agent_runtime_iam", return_value=True), \
                    mock.patch.object(agent_deploy, "_grant_mcp_egress", return_value=False), \
                    mock.patch.object(agent_deploy, "_grant_output_bucket_iam") as mock_legacy_bucket:
                self.assertEqual(agent_deploy.deploy_agent("legacy_agent", "prod", "live", True), 1)
                mock_legacy_bucket.assert_not_called()

            with mock.patch.object(agent_deploy, "AGENTS_DIR", root / "agents"), \
                    mock.patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    mock.patch.object(agent_deploy, "_in_pipeline", return_value=True), \
                    mock.patch.object(agent_deploy, "_grant_agent_runtime_iam", return_value=True), \
                    mock.patch.object(agent_deploy, "_grant_mcp_egress", return_value=False), \
                    mock.patch.object(agent_deploy, "_grant_output_bucket_iam") as mock_rb_bucket, \
                    mock.patch.object(agent_deploy, "publish_agent") as mock_publish:
                self.assertEqual(
                    agent_deploy.rollback_agent("cli_agent", "prod", "live", to_engine="333333", run=True),
                    1,
                )
                mock_rb_bucket.assert_not_called()
                mock_publish.assert_not_called()


if __name__ == "__main__":
    unittest.main()
