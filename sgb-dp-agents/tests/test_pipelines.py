"""Structure tests for the CI pipelines. They cannot run the pipelines; they pin the order and defaults that matter."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tasks


def _load(rel: str) -> dict:
    return yaml.safe_load((ROOT / rel).read_text(encoding="utf-8"))


def _scripts(stage_or_job: dict) -> str:
    """All script text of a stage or pipeline, for substring checks."""
    found: list[str] = []

    def walk(node) -> None:
        if isinstance(node, dict):
            if isinstance(node.get("script"), str):
                found.append(node["script"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(stage_or_job)
    return "\n".join(found)


def _deps(stage: dict) -> list[str]:
    value = stage.get("dependsOn", [])
    return [value] if isinstance(value, str) else list(value)


TARGET_OUTPUT = "dependencies.CheckAndTest.outputs['check_and_test.target.deploysTarget']"


class TestAgentPipeline(unittest.TestCase):
    """The sgb-dp-agents pipeline is a short entry file; the stages and deploy code live in sgb-dp-pipeline-templates."""

    def setUp(self) -> None:
        self.doc = _load(".azuredevops/azure-pipelines.yml")
        self.params = {p["name"]: p for p in self.doc["parameters"]}

    def test_it_extends_the_delivery_pipeline_in_the_templates_repo(self) -> None:
        self.assertEqual(self.doc["extends"]["template"], "pipelines/agent-delivery.yml@templates")
        repo = self.doc["resources"]["repositories"][0]
        self.assertEqual((repo["repository"], repo["name"]), ("templates", "sgb-dp-pipeline-templates"))
        self.assertRegex(repo["ref"], r"^refs/tags/v\d+\.\d+\.\d+$")
        self.assertEqual(repo["ref"], "refs/tags/v1.12.0")
        passed = self.doc["extends"]["parameters"]
        self.assertIs(passed["useDevelopBranch"], False)
        self.assertIs(passed["autoDeployProdOnMain"], True)
        self.assertEqual(passed["prodReviewMode"], "advisory")

    def test_central_agent_delivery_template_wires_auto_dev_pr_and_sync_dev_infra_when_present(self) -> None:
        templates_dir = next(
            (
                Path(c)
                for c in (os.environ.get("SGB_PIPELINE_TEMPLATES"), ROOT.parent / "sgb-dp-pipeline-templates")
                if c and (Path(c) / "pipelines" / "agent-delivery.yml").is_file()
            ),
            None,
        )
        if templates_dir is None:
            self.skipTest("sgb-dp-pipeline-templates checkout not present alongside sgb-dp-agents")
        delivery = (templates_dir / "pipelines" / "agent-delivery.yml").read_text(encoding="utf-8")
        deploy = (templates_dir / "agents" / "deploy.yml").read_text(encoding="utf-8")
        self.assertIn("name: detect_target", delivery)
        self.assertIn("HasDeployableChange", delivery)
        self.assertIn("autoDeployProdOnMain", delivery)
        self.assertIn("stage: SyncDevInfra", delivery)
        self.assertIn("--reconcile-iam", delivery)
        self.assertNotIn("job: approve_ambiguous_dev_deploy", delivery)
        self.assertNotIn("task: ManualValidation@1", delivery)
        self.assertIn("check-pr-freshness", deploy)
        self.assertIn("skipOnSkipDeploy: true", deploy)
        self.assertIn("Output deployment status & preview URL summary", deploy)

    def test_the_run_pipeline_fields_are_passed_through(self) -> None:
        passed = self.doc["extends"]["parameters"]
        for name in ("agentName", "environmentName", "slot", "action"):
            self.assertEqual(passed[name], "${{ parameters.%s }}" % name)

    def test_the_engine_id_fields_map_none_back_to_empty(self) -> None:
        passed = self.doc["extends"]["parameters"]
        for name in ("rollbackEngine", "retireEngine"):
            self.assertEqual(
                passed[name],
                "${{ iif(eq(parameters.%s, 'none'), '', parameters.%s) }}" % (name, name),
            )

    def test_agent_name_may_be_left_empty_to_use_the_changed_agent(self) -> None:
        self.assertEqual(self.params["agentName"]["default"], "")

    def test_the_environment_defaults_to_dev_and_offers_dev_and_prod(self) -> None:
        self.assertEqual(self.params["environmentName"]["default"], "dev")
        self.assertEqual(self.params["environmentName"]["values"], ["dev", "prod"])

    def test_rollback_is_a_manual_action_with_an_explicit_engine(self) -> None:
        self.assertEqual(self.params["action"]["default"], "deploy")
        self.assertEqual(self.params["action"]["values"], ["deploy", "rollback", "retire"])
        # "none" instead of "": ADO marks a parameter with an empty default as Required in the Run pipeline form.
        self.assertEqual(self.params["rollbackEngine"]["default"], "none")
        self.assertEqual(self.params["retireEngine"]["default"], "none")

    def test_only_the_live_slot_is_offered(self) -> None:
        self.assertEqual(self.params["slot"]["values"], ["live"])

    def test_a_push_to_main_that_changes_agents_or_libs_runs_it(self) -> None:
        trigger = self.doc["trigger"]
        self.assertEqual(trigger["branches"]["include"], ["*"])
        self.assertEqual(sorted(trigger["paths"]["include"]), ["agents/**", "libs/**"])

    def test_the_entry_holds_no_deploy_code(self) -> None:
        text = (ROOT / ".azuredevops" / "azure-pipelines.yml").read_text(encoding="utf-8")
        for command in ("tasks.py deploy", "tasks.py publish", "tasks.py rollback", "az ", "gcloud"):
            self.assertNotIn(command, text)

    def test_every_pull_request_into_main_is_covered_by_the_build_validation_policy_note(self) -> None:
        text = (ROOT / ".azuredevops" / "azure-pipelines.yml").read_text(encoding="utf-8")
        self.assertIn("Build Validation", text)




class TestInfraPipeline(unittest.TestCase):
    """infra/ is delivered by the central Terraform pipeline, pinned to a release tag."""

    def setUp(self) -> None:
        self.doc = _load("pipelines/infra.yml")

    def test_it_extends_the_terraform_pipeline_at_a_release_tag(self) -> None:
        self.assertEqual(self.doc["extends"]["template"], "pipelines/terraform.yml@templates")
        repo = self.doc["resources"]["repositories"][0]
        self.assertEqual(repo["name"], "sgb-dp-pipeline-templates")
        self.assertTrue(repo["ref"].startswith("refs/tags/"))

    def test_it_targets_the_agents_projects_with_workload_variable_groups(self) -> None:
        params = self.doc["extends"]["parameters"]
        self.assertEqual(params["appName"], "sgb-dp-agents")
        self.assertEqual((params["devGcpProjectId"], params["prodGcpProjectId"]), ("ssg-prj-agents-dev", "ssg-prj-agents-prod"))
        self.assertEqual((params["devVariableGroup"], params["prodVariableGroup"]), ("vg-gcp-agents-dev", "vg-gcp-agents-prod"))
        self.assertEqual((params["devAdoEnvironment"], params["prodAdoEnvironment"]), ("agentic-apps-dev", "agentic-apps-prod"))

    def test_changes_to_infra_or_the_pipeline_run_it(self) -> None:
        self.assertEqual(self.doc["trigger"]["paths"]["include"], ["infra/**", "pipelines/infra.yml"])
        self.assertNotIn("pr", self.doc)
        text = (ROOT / "pipelines" / "infra.yml").read_text(encoding="utf-8")
        self.assertIn("Build Validation", text)


class TestAgentManifest(unittest.TestCase):
    def test_dev_live_slot_is_unprotected_for_cicd(self) -> None:
        manifest = _load("agents/sgb_contract_agent/agent.yaml")
        dev_live = manifest["environments"]["dev"]["live"]
        self.assertIs(dev_live["protected"], False)
        prod_live = manifest["environments"]["prod"]["live"]
        self.assertIs(prod_live["protected"], False)


class TestPlatformProbePipeline(unittest.TestCase):
    """pipelines/platform-probe.yml schedules the hourly prod agent & MCP probe in sgb-dp-pipeline-templates."""

    def setUp(self) -> None:
        self.doc = _load("pipelines/platform-probe.yml")
        self.params = {p["name"]: p for p in self.doc["parameters"]}
        self.repos = {r["repository"]: r for r in self.doc["resources"]["repositories"]}

    def test_it_extends_the_probe_template_at_v1_12_0(self) -> None:
        self.assertEqual(self.doc["extends"]["template"], "pipelines/platform-probe.yml@templates")
        templates = self.repos["templates"]
        self.assertEqual(templates["name"], "sgb-dp-pipeline-templates")
        self.assertRegex(templates["ref"], r"^refs/tags/v\d+\.\d+\.\d+$")
        self.assertEqual(templates["ref"], "refs/tags/v1.12.0")
        mcp = self.repos["mcp"]
        self.assertEqual((mcp["name"], mcp["ref"]), ("sgb-dp-mcp", "refs/heads/main"))

    def test_it_runs_hourly_on_main_without_pr_override(self) -> None:
        self.assertEqual(self.doc["trigger"], "none")
        self.assertNotIn("pr", self.doc)
        schedule = self.doc["schedules"][0]
        self.assertEqual(schedule["cron"], "0 * * * *")
        self.assertEqual(schedule["branches"]["include"], ["main"])
        self.assertIs(schedule["always"], True)

    def test_notify_parameter_and_template_parameters_are_wired(self) -> None:
        notify = self.params["notify"]
        self.assertEqual(notify["default"], "auto")
        self.assertEqual(notify["values"], ["auto", "always", "never"])
        passed = self.doc["extends"]["parameters"]
        self.assertEqual(passed["environmentName"], "prod")
        self.assertEqual(passed["notify"], "${{ parameters.notify }}")
        self.assertEqual(passed["mcpRepository"], "mcp")


class TestPlatformProbeDevPipeline(unittest.TestCase):
    """pipelines/platform-probe-dev.yml schedules the dedicated dev agent & MCP probe (AB#56677)."""

    def setUp(self) -> None:
        self.doc = _load("pipelines/platform-probe-dev.yml")
        self.params = {p["name"]: p for p in self.doc["parameters"]}
        self.repos = {r["repository"]: r for r in self.doc["resources"]["repositories"]}

    def test_it_extends_the_probe_template_at_v1_12_0_for_dev(self) -> None:
        self.assertEqual(self.doc["extends"]["template"], "pipelines/platform-probe.yml@templates")
        templates = self.repos["templates"]
        self.assertEqual((templates["name"], templates["ref"]), ("sgb-dp-pipeline-templates", "refs/tags/v1.12.0"))
        mcp = self.repos["mcp"]
        self.assertEqual((mcp["name"], mcp["ref"]), ("sgb-dp-mcp", "refs/heads/main"))
        self.assertEqual(self.doc["trigger"], "none")
        self.assertNotIn("pr", self.doc)
        schedule = self.doc["schedules"][0]
        self.assertEqual(schedule["cron"], "0 * * * *")
        self.assertEqual(schedule["branches"]["include"], ["main"])
        self.assertIs(schedule["always"], True)
        passed = self.doc["extends"]["parameters"]
        self.assertEqual(passed["environmentName"], "dev")
        self.assertEqual(passed["notify"], "${{ parameters.notify }}")
        self.assertEqual(passed["mcpRepository"], "mcp")


class TestRepoPipeline(unittest.TestCase):
    def test_the_factory_and_library_tests_run_in_ci(self) -> None:
        text = _scripts(_load("azure-pipelines.yml"))
        self.assertIn("uv run --with pytest --with pyyaml python -m pytest -q tests", text)
        self.assertIn("for lib in libs/sgb_agent_auth libs/sgb_agent_monitoring libs/sgb_ge_connectors; do", text)
        self.assertIn('(cd "$lib" && uv run pytest -q)', text)


if __name__ == "__main__":
    unittest.main()

