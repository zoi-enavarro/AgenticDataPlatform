"""Unit tests for pipeline-only deploy: the --run guard, GCS engine state, verify and the dev/prod listing title."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import agent_deploy

NAME = "sgb_example_agent"
NO_PIPELINE = {"TF_BUILD": "", "SYSTEM_TEAMFOUNDATIONCOLLECTIONURI": ""}
PIPELINE = {"TF_BUILD": "True"}


def _run(fn, *args, env: dict[str, str] | None = None, **kwargs) -> tuple[int, str]:
    with patch.dict(os.environ, env or NO_PIPELINE), patch("sys.stdout", new_callable=io.StringIO) as printed:
        result = fn(*args, **kwargs)
    return result, printed.getvalue()


class TestGuard(unittest.TestCase):
    def test_every_state_changing_command_is_refused_on_a_laptop(self) -> None:
        for fn, args in ((agent_deploy.deploy_agent, (NAME, "dev", "live", True)),
                         (agent_deploy.publish_agent, (NAME, "dev", "live", True)),
                         (agent_deploy.rollback_agent, (NAME, "dev", "live", None, True)),
                         (agent_deploy.retire_agent, (NAME, "dev", "live", None, True))):
            with self.subTest(fn.__name__):
                result, printed = _run(fn, *args)
                self.assertEqual(result, 1)
                self.assertIn("refused on a laptop", printed)
                self.assertIn("agent-deploy", printed)

    def test_prod_is_refused_too_and_no_variable_reopens_it(self) -> None:
        for name in ("ALLOW_PROD_DEPLOY", "CI", "AZURE_PIPELINES_BUILD_ID"):
            with self.subTest(name):
                result, printed = _run(agent_deploy.deploy_agent, NAME, "prod", "live", True, env={**NO_PIPELINE, name: "1"})
                self.assertEqual(result, 1)
                self.assertIn("refused on a laptop", printed)

    def test_the_pipeline_passes_the_guard(self) -> None:
        with patch.dict(os.environ, PIPELINE):
            self.assertTrue(agent_deploy._pipeline_only("deploy", True))

    def test_a_dry_run_is_never_refused(self) -> None:
        with patch.dict(os.environ, NO_PIPELINE):
            self.assertTrue(agent_deploy._pipeline_only("deploy", False))


class TestEngineState(unittest.TestCase):
    def test_uri_is_per_environment_agent_and_slot(self) -> None:
        self.assertEqual(agent_deploy._engine_state_uri("dev", NAME, "live"),
                         f"gs://ssg-tf-state-agents-dev/agent-engines/{NAME}/live.json")
        self.assertEqual(agent_deploy._engine_state_uri("prod", NAME, "canary"),
                         f"gs://ssg-tf-state-agents-prod/agent-engines/{NAME}/canary.json")

    def test_load_reads_the_engine_id(self) -> None:
        with patch.object(agent_deploy, "_gcloud", return_value=(True, '{"engine": "123"}')) as gcloud:
            self.assertEqual(agent_deploy._load_engine_state("dev", NAME, "live"), "123")
        gcloud.assert_called_once_with("storage", "cat", agent_deploy._engine_state_uri("dev", NAME, "live"))

    def test_load_returns_empty_when_missing_or_malformed(self) -> None:
        for result in ((False, ""), (True, "not json"), (True, "[]")):
            with self.subTest(result), patch.object(agent_deploy, "_gcloud", return_value=result):
                self.assertEqual(agent_deploy._load_engine_state("dev", NAME, "live"), "")

    def test_save_writes_json_with_the_engine_to_the_uri(self) -> None:
        completed = type("R", (), {"returncode": 0})()
        with patch.object(agent_deploy.shutil, "which", return_value="gcloud"), \
                patch.object(agent_deploy.subprocess, "run", return_value=completed) as run:
            self.assertTrue(agent_deploy._save_engine_state("dev", NAME, "live", "456"))
        command = run.call_args.args[0]
        self.assertEqual(command[1:4], ["storage", "cp", "-"])
        self.assertEqual(command[4], agent_deploy._engine_state_uri("dev", NAME, "live"))
        self.assertIn('"engine": "456"', run.call_args.kwargs["input"])

    def test_a_failed_save_fails_the_deploy_so_no_second_engine_is_created_later(self) -> None:
        with patch.object(agent_deploy, "_save_engine_state", return_value=False):
            with patch("sys.stdout", new_callable=io.StringIO) as printed:
                self.assertFalse(agent_deploy._persist_engine_state("dev", NAME, "live", "1"))
        self.assertIn("second engine", printed.getvalue())


class TestListingTitle(unittest.TestCase):
    def test_dev_listing_is_tagged_and_prod_is_not(self) -> None:
        self.assertEqual(agent_deploy._listing_title("pipeline_smoke_agent", "dev"), "Pipeline Smoke Agent [DEV]")
        self.assertEqual(agent_deploy._listing_title("pipeline_smoke_agent", "prod"), "Pipeline Smoke Agent")


class TestListingUsers(unittest.TestCase):
    def test_publish_also_shares_with_named_users(self) -> None:
        manifest = {
            "environments": {
                "dev": {
                    "live": {
                        "engine": "9",
                        "region": "europe-west1",
                        "listings": ["dev"],
                        "listing_users": ["a@sgb-smit.group"],
                    }
                }
            },
            "description": "d",
        }
        ok = type("R", (), {"returncode": 0})()
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / NAME).mkdir()
            (Path(tmp) / NAME / "agent.yaml").write_text("x: 1", encoding="utf-8")
            with patch.dict(os.environ, PIPELINE), patch.object(agent_deploy, "AGENTS_DIR", Path(tmp)), \
                    patch.object(agent_deploy, "read_manifest", return_value=manifest), \
                    patch.object(agent_deploy.shutil, "which", return_value="uvx"), \
                    patch.object(agent_deploy.subprocess, "run", return_value=ok), \
                    patch.object(agent_deploy, "_find_listing", return_value="listing/1"), \
                    patch.object(agent_deploy, "_sync_agent_registry"), \
                    patch.object(agent_deploy, "_share_listing") as share, patch("sys.stdout", new_callable=io.StringIO):
                self.assertEqual(agent_deploy.publish_agent(NAME, "dev", "live", True), 0)
        self.assertEqual([c.args[2] for c in share.call_args_list], ["user:a@sgb-smit.group"])






class TestVerify(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        agent_dir = Path(self.temp.name) / "agents" / NAME
        agent_dir.mkdir(parents=True)
        (agent_dir / "agent.yaml").write_text("name: x\n", encoding="utf-8")
        patcher = patch.object(agent_deploy, "AGENTS_DIR", Path(self.temp.name) / "agents")
        patcher.start()
        self.addCleanup(patcher.stop)

    def manifest(self, engine: str = "999") -> dict:
        return {"environments": {"dev": {"live": {"engine": engine, "region": "europe-west1"}}}}

    def verify(self, engine_ok=True, listing="listing/1", engine="999", state="") -> tuple[int, str]:
        vertex = patch.object(agent_deploy, "_vertex_get", return_value={}) if engine_ok else \
            patch.object(agent_deploy, "_vertex_get", side_effect=RuntimeError("404"))
        with patch.object(agent_deploy, "read_manifest", return_value=self.manifest(engine)), vertex, \
                patch.object(agent_deploy, "_find_in_agent_registry", return_value="agents/1"), \
                patch.object(agent_deploy, "_find_listing", return_value=listing), \
                patch.object(agent_deploy, "_load_engine_state", return_value=state):
            return _run(agent_deploy.verify_agent, NAME, "dev", "live")

    def test_passes_when_the_engine_exists_and_is_listed(self) -> None:
        result, printed = self.verify()
        self.assertEqual(result, 0, printed)
        self.assertIn("DEV Gemini Enterprise app", printed)
        self.assertIn("gemini-enterprise-app-dev_1789459096736", printed)

    def test_fails_when_the_engine_is_missing(self) -> None:
        result, printed = self.verify(engine_ok=False)
        self.assertEqual(result, 1)
        self.assertIn("FAIL engine", printed)

    def test_fails_when_there_is_no_listing(self) -> None:
        result, printed = self.verify(listing=None)
        self.assertEqual(result, 1)
        self.assertIn("FAIL no listing", printed)

    def test_falls_back_to_the_gcs_state_when_agent_yaml_has_no_engine(self) -> None:
        result, printed = self.verify(engine="", state="777")
        self.assertEqual(result, 0, printed)
        self.assertIn("engine 777", printed)

    def test_fails_when_no_engine_is_known_anywhere(self) -> None:
        result, printed = self.verify(engine="", state="")
        self.assertEqual(result, 1)
        self.assertIn("no engine ID", printed)

    def test_fails_when_not_surfaced_in_agent_registry(self) -> None:
        with patch.object(agent_deploy, "read_manifest", return_value=self.manifest("999")), \
                patch.object(agent_deploy, "_vertex_get", return_value={}), \
                patch.object(agent_deploy, "_find_listing", return_value="listing/1"), \
                patch.object(agent_deploy, "_find_in_agent_registry", return_value=None):
            result, printed = _run(agent_deploy.verify_agent, NAME, "dev", "live")
        self.assertEqual(result, 1)
        self.assertIn("FAIL engine 999 is not surfaced in Google Cloud Agent Registry", printed)


class TestAgentRegistry(unittest.TestCase):
    def test_services_for_manifest_builds_engine_and_tool_entries_for_dev_and_prod(self) -> None:
        manifest = {
            "description": "Legal Contract Review Agent",
            "version": "1.2.0",
            "tools": {
                "mcp": [{"name": "sgb-docx-templater-mcp", "env_var": "DOCX_MCP_URL"}],
                "apis": [{"name": "sap-odata"}],
            },
        }
        cfg = {"engine": "6302809668737564672", "region": "europe-west1"}
        for env, expected_project in [("dev", "ssg-prj-agents-dev"), ("prod", "ssg-prj-agents-prod")]:
            with patch.object(agent_deploy, "_agent_env_vars", return_value={"DOCX_MCP_URL": "https://docx.example"}):
                entries = agent_deploy._agent_registry_services_for_manifest(
                    "sgb_contract_agent", manifest, env, "live", cfg
                )
            ids = [e["service_id"] for e in entries]
            self.assertEqual(
                ids,
                [
                    "sgb-contract-agent-live",
                    "catalog-sgb-contract-agent-live",
                    "catalog-sgb-contract-agent-sgb-docx-templater-mcp",
                ],
            )
            self.assertEqual(entries[0]["payload"]["agentSpec"]["type"], "A2A_AGENT_CARD")
            self.assertIn(expected_project, entries[0]["payload"]["agentSpec"]["content"]["url"])
            self.assertNotIn("ssg-prj-agent-apps-prod", entries[0]["payload"]["agentSpec"]["content"]["url"])
            self.assertIn(expected_project, entries[1]["payload"]["interfaces"][0]["url"])

    def test_sync_agent_registry_updates_existing_entry_in_place_and_targets_agents_prod(self) -> None:
        manifest = {"description": "Deal Desk Agent", "version": "0.1.0", "tools": {}}
        cfg = {"engine": "46313628785180672", "region": "europe-west1"}
        calls: list[tuple[str, str, str, str]] = []

        def fake_api(method: str, project: str, region: str, path: str, body: dict | None = None) -> dict:
            calls.append((method, project, region, path))
            return {}

        with patch.object(agent_deploy, "_agent_registry_api", side_effect=fake_api):
            agent_deploy._sync_agent_registry("sgb_deal_desk_agent", manifest, "prod", "live", cfg, run=True)

        # Target project for prod MUST be ssg-prj-agents-prod (never ssg-prj-agent-apps-prod)
        for _, proj, _, _ in calls:
            self.assertEqual(proj, "ssg-prj-agents-prod")
        # Existing entries (GET succeeds) are updated in-place via PATCH
        patch_paths = [p for m, _, _, p in calls if m == "PATCH"]
        self.assertEqual(
            patch_paths,
            [
                "services/sgb-deal-desk-agent-live?updateMask=displayName,description,agentSpec",
                "services/catalog-sgb-deal-desk-agent-live?updateMask=displayName,description,interfaces,mcpServerSpec",
            ],
        )

    def test_find_in_agent_registry_matches_reasoning_engine_urn(self) -> None:
        fake_agents = {
            "agents": [
                {
                    "name": "projects/ssg-prj-agents-dev/locations/europe-west1/agents/abc-123",
                    "agentId": "urn:agent:google:aiplatform:projects/203848094741/locations/europe-west1:reasoningEngines:6302809668737564672",
                }
            ]
        }
        with patch.object(agent_deploy, "_in_pipeline", return_value=True), \
                patch.object(agent_deploy, "_agent_registry_api", return_value=fake_agents):
            found = agent_deploy._find_in_agent_registry("ssg-prj-agents-dev", "europe-west1", "6302809668737564672")
        self.assertEqual(found, "projects/ssg-prj-agents-dev/locations/europe-west1/agents/abc-123")


class TestApplyAgentInfra(unittest.TestCase):
    """Per-agent Terraform in agents/<name>/infra/ uses isolated GCS state prefix agents/<name>."""

    def test_infra_run_refused_outside_pipeline(self) -> None:
        with patch.dict(os.environ, {}, clear=True), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            rc = agent_deploy.apply_agent_infra("sgb_contract_agent", env="dev", run=True)
        self.assertEqual(rc, 1)
        self.assertIn("refused on a laptop", out.getvalue())

    def test_infra_dry_run_prints_isolated_state_bucket_and_prefix(self) -> None:
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            rc = agent_deploy.apply_agent_infra("sgb_contract_agent", env="prod", run=False)
        self.assertEqual(rc, 0)
        printed = out.getvalue()
        self.assertIn("gs://ssg-tf-state-agents-prod/agents/sgb_contract_agent", printed)
        self.assertIn("-backend-config=bucket=ssg-tf-state-agents-prod", printed)
        self.assertIn("-backend-config=prefix=agents/sgb_contract_agent", printed)
        self.assertIn("-var-file=environments/prod.tfvars", printed)

    def test_stage_skip_top_excludes_infra_and_terraform_cache(self) -> None:
        self.assertIn("infra", agent_deploy._STAGE_SKIP_TOP)
        self.assertIn(".terraform", agent_deploy._STAGE_SKIP_ANYWHERE)


if __name__ == "__main__":
    unittest.main()
