"""Unit tests for agent_deploy.py retire (smoke-agent and retired agent cleanup, engine-ID matching only)."""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import agent_deploy


class TestRetireAgent(unittest.TestCase):
    def test_retire_refuses_run_outside_pipeline(self) -> None:
        buf = io.StringIO()
        with patch.dict("os.environ", {"TF_BUILD": "", "SYSTEM_TEAMFOUNDATIONCOLLECTIONURI": ""}, clear=False):
            with redirect_stdout(buf):
                rc = agent_deploy.retire_agent(
                    "pipeline_smoke_agent", env="dev", slot="live", engine_id="5046817745119739904", run=True
                )
        self.assertEqual(rc, 1)
        self.assertIn("refused on a laptop", buf.getvalue())

    def test_retire_dry_run_prints_plan_without_mutating_cloud(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = agent_deploy.retire_agent(
                "pipeline_smoke_agent", env="dev", slot="live", engine_id="5046817745119739904", run=False
            )
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("5046817745119739904", out)
        self.assertIn("gs://ssg-tf-state-agents-dev/agent-engines/pipeline_smoke_agent/", out)
        self.assertIn("Dry run", out)

    def test_retire_matches_listing_strictly_by_engine_id_never_by_title(self) -> None:
        calls: list[tuple] = []

        def fake_ge_api(method: str, path: str, app: dict, body: dict | None = None) -> dict:
            calls.append(("ge", method, path))
            if method == "GET":
                return {
                    "agents": [
                        {
                            "name": "projects/111908506219/locations/eu/collections/default_collection/engines/app/assistants/default_assistant/agents/wrong-agent",
                            "displayName": "Pipeline Smoke Agent [DEV]",
                            "adkAgentDefinition": {
                                "provisionedReasoningEngine": {
                                    "reasoningEngine": "projects/203848094741/locations/europe-west1/reasoningEngines/9999999999999999999"
                                }
                            },
                        },
                        {
                            "name": "projects/111908506219/locations/eu/collections/default_collection/engines/app/assistants/default_assistant/agents/target-999",
                            "displayName": "Some Other Title",
                            "adkAgentDefinition": {
                                "provisionedReasoningEngine": {
                                    "reasoningEngine": "projects/203848094741/locations/europe-west1/reasoningEngines/5046817745119739904"
                                }
                            },
                        },
                    ]
                }
            return {}

        def fake_vertex_delete(project: str, region: str, path: str) -> dict:
            calls.append(("vertex_delete", project, region, path))
            return {"done": True}

        def fake_gcloud(*args: str) -> tuple[bool, str]:
            calls.append(("gcloud", *args))
            return True, ""

        with (
            patch.dict("os.environ", {"TF_BUILD": "True"}, clear=False),
            patch.object(agent_deploy, "_ge_api", side_effect=fake_ge_api),
            patch.object(agent_deploy, "_vertex_delete", side_effect=fake_vertex_delete),
            patch.object(agent_deploy, "_gcloud", side_effect=fake_gcloud),
            patch.object(agent_deploy, "_agent_registry_api",
                         side_effect=lambda method, project, region, path, body=None: calls.append(("registry", method, path)) or {}),
            patch.object(agent_deploy, "_agent_terraform",
                         side_effect=lambda name, env, action, run: calls.append(("terraform", action)) or 0),
        ):
            rc = agent_deploy.retire_agent(
                "pipeline_smoke_agent",
                env="dev",
                slot="live",
                engine_id="5046817745119739904",
                run=True,
            )

        self.assertEqual(rc, 0)
        self.assertIn(("terraform", "destroy"), calls)
        self.assertEqual(
            [c[2] for c in calls if c[0] == "registry" and c[1] == "DELETE"],
            ["services/pipeline-smoke-agent-live", "services/catalog-pipeline-smoke-agent-live"],
        )
        deleted_listings = [c[2] for c in calls if c[0] == "ge" and c[1] == "DELETE"]
        self.assertEqual(
            deleted_listings,
            ["projects/111908506219/locations/eu/collections/default_collection/engines/app/assistants/default_assistant/agents/target-999"],
        )
        self.assertIn(
            (
                "vertex_delete",
                "ssg-prj-agents-dev",
                "europe-west1",
                "projects/ssg-prj-agents-dev/locations/europe-west1/reasoningEngines/5046817745119739904",
            ),
            calls,
        )
        self.assertIn(
            ("gcloud", "storage", "rm", "--recursive", "gs://ssg-tf-state-agents-dev/agent-engines/pipeline_smoke_agent/"),
            calls,
        )

    def test_retire_normalizes_none_sentinel_to_gcs_state_lookup(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = agent_deploy.retire_agent(
                "pipeline_smoke_agent", env="dev", slot="live", engine_id="none", run=False
            )
        self.assertEqual(rc, 0)
        self.assertIn("<from-state>", buf.getvalue())
        self.assertNotIn("engine none", buf.getvalue())

    def test_cli_retire_normalizes_none_sentinel(self) -> None:
        with patch.object(agent_deploy, "retire_agent", return_value=0) as mock_retire:
            rc = agent_deploy.main(["retire", "pipeline_smoke_agent", "--env", "dev", "--slot", "live", "--engine", "none"])
            self.assertEqual(rc, 0)
            mock_retire.assert_called_once_with(
                "pipeline_smoke_agent", env="dev", slot="live", engine_id=None, run=False
            )


if __name__ == "__main__":
    unittest.main()
