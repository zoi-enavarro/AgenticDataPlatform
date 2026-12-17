"""HTTP server for the Agent Runtime container (Dockerfile CMD). Adapted from agents-cli 1.9.0.

Serves the ADK API, plus the reasoning_engine routes that Gemini Enterprise
calls. Locally, use `uv run adk web .` from the agent folder instead.

A2A (agent.yaml a2a: true): the A2A server (a2a_app.py, A2UI screen included) is mounted where the
pipeline and Gemini Enterprise expect it: <engine>/api/a2a/<agent name>, through the Agent Runtime passthrough.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from google.adk.cli.fast_api import get_fast_api_app

from .app_utils import services
from .app_utils.reasoning_engine_adapter import attach_reasoning_engine_routes

load_dotenv()

AGENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
allow_origins = os.getenv("ALLOW_ORIGINS", "").split(",") if os.getenv("ALLOW_ORIGINS") else None
otel_to_cloud = os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY", "").lower() in ("true", "1")
A2A_PATH = "/a2a/sgb_deal_desk_agent"


def a2a_service_url() -> str:
    """Public URL of the A2A endpoint, written into the agent card.

    agents-cli sets APP_URL (the engine's /api passthrough) when it updates an engine; on the very first deploy the
    engine ID is only known at runtime, so the URL is built from the variables Agent Runtime sets.
    """
    base = os.getenv("APP_URL", "").rstrip("/")
    engine = os.getenv("GOOGLE_CLOUD_AGENT_ENGINE_ID")
    project = os.getenv("GOOGLE_CLOUD_PROJECT")
    location = os.getenv("GOOGLE_CLOUD_AGENT_ENGINE_LOCATION")
    if not base and engine and project and location:
        base = (f"https://{location}-aiplatform.googleapis.com/reasoningEngines/v1/projects/{project}"
                f"/locations/{location}/reasoningEngines/{engine}/api")
    return f"{base or 'http://localhost:8080'}{A2A_PATH}"


def _build_a2a():
    from .a2a_app import build_app

    return build_app(a2a_service_url())


a2a_server = _build_a2a()  # UserTokenMiddleware around ADK's to_a2a Starlette app


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # ADK's to_a2a adds its card and JSON-RPC routes in its own lifespan, which Starlette does not run for a mounted
    # app, so the main app runs it.
    inner = a2a_server.app
    async with inner.router.lifespan_context(inner):
        yield


app: FastAPI = get_fast_api_app(
    agents_dir=AGENT_DIR,
    web=False,
    session_service_uri=services.SESSION_SERVICE_URI,
    artifact_service_uri=services.ARTIFACT_SERVICE_URI,
    memory_service_uri=services.MEMORY_SERVICE_URI,
    allow_origins=allow_origins,
    otel_to_cloud=otel_to_cloud,
    lifespan=lifespan,
)
app.title = "sgb-deal-desk-agent"
app.description = "API for the SGB Deal Desk Agent"

attach_reasoning_engine_routes(app)
app.mount(A2A_PATH, a2a_server)
