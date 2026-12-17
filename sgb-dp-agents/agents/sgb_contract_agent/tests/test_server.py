"""Tests for sgb_contract_agent container server entrypoint and ADK app exports."""

from __future__ import annotations

import os
import unittest
from unittest.mock import MagicMock, patch

from google.adk.apps import App
from google.adk.memory import InMemoryMemoryService, VertexAiMemoryBankService


class TestServerAndAppWiring(unittest.TestCase):
    def test_app_exported_from_agent_and_package(self) -> None:
        import sgb_contract_agent
        from sgb_contract_agent.agent import app, root_agent

        self.assertIsInstance(app, App)
        self.assertEqual(app.name, "sgb_contract_agent")
        self.assertIs(app.root_agent, root_agent)
        self.assertIn("app", sgb_contract_agent.__all__)
        self.assertIs(sgb_contract_agent.app, app)

    def test_get_memory_service_resolves_agent_runtime_env_vars(self) -> None:
        from sgb_contract_agent.agent import get_memory_service

        with patch.dict(
            os.environ,
            {
                "GOOGLE_CLOUD_AGENT_ENGINE_ID": "6784369373424386048",
                "GOOGLE_CLOUD_PROJECT": "ssg-prj-agents-dev",
                "GOOGLE_CLOUD_AGENT_ENGINE_LOCATION": "europe-west1",
            },
            clear=False,
        ):
            svc = get_memory_service()
            self.assertIsInstance(svc, VertexAiMemoryBankService)
            self.assertEqual(svc._agent_engine_id, "6784369373424386048")
            self.assertEqual(svc._project, "ssg-prj-agents-dev")
            self.assertEqual(svc._location, "europe-west1")

    def test_fast_api_app_routes_registered(self) -> None:
        with patch("google.auth.default", return_value=(MagicMock(), "ssg-prj-agents-dev")):
            from sgb_contract_agent.fast_api_app import app

            route_paths = {route.path for route in app.routes}
            self.assertIn("/api/stream_reasoning_engine", route_paths)
            self.assertIn("/api/reasoning_engine", route_paths)
            self.assertEqual(app.title, "sgb-contract-agent")

    def test_no_op_instrumentor_builder_accepts_project_id(self) -> None:
        from sgb_contract_agent.app_utils.reasoning_engine_adapter import _no_op_instrumentor_builder

        # Vertex AI AdkApp.set_up() calls instrumentor_builder(self.project_id())
        result = _no_op_instrumentor_builder("ssg-prj-agents-dev")
        self.assertIsNone(result)
        self.assertIsNone(_no_op_instrumentor_builder())

    def test_reasoning_engine_routes_dispatch(self) -> None:
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from sgb_contract_agent.app_utils.reasoning_engine_adapter import attach_reasoning_engine_routes

        mock_app = FastAPI()
        mock_runtime = MagicMock()
        mock_runtime.register_operations.return_value = {
            "stream": ["stream_query"],
            "": ["query"],
        }
        mock_runtime.stream_query.return_value = iter([{"event": "start"}])

        with patch("sgb_contract_agent.app_utils.reasoning_engine_adapter.AdkApp", return_value=mock_runtime):
            attach_reasoning_engine_routes(mock_app)
            client = TestClient(mock_app)
            # Route should reject unsupported method with 404 (from resolve_method)
            res = client.post("/api/stream_reasoning_engine", json={"class_method": "invalid_method"})
            self.assertEqual(res.status_code, 404)
            # Route should accept supported stream method
            res2 = client.post(
                "/api/stream_reasoning_engine",
                json={"class_method": "stream_query", "input": {"message": "Hi"}},
            )
            self.assertEqual(res2.status_code, 200)
            self.assertEqual(res2.text.strip(), '{"event": "start"}')




