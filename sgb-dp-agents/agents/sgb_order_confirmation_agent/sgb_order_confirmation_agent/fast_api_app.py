"""HTTP server for the Agent Runtime container (Dockerfile CMD). Adapted from agents-cli 1.9.0.

Serves the ADK API, plus the reasoning_engine routes that Gemini Enterprise
calls. Locally, use `uv run adk web .` from the agent folder instead.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from fastapi import FastAPI
from google.adk.cli.fast_api import get_fast_api_app

from .app_utils import services
from .app_utils.reasoning_engine_adapter import attach_reasoning_engine_routes

load_dotenv()

AGENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
allow_origins = os.getenv("ALLOW_ORIGINS", "").split(",") if os.getenv("ALLOW_ORIGINS") else None
otel_to_cloud = os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY", "").lower() in ("true", "1")

app: FastAPI = get_fast_api_app(
    agents_dir=AGENT_DIR,
    web=False,
    session_service_uri=services.SESSION_SERVICE_URI,
    artifact_service_uri=services.ARTIFACT_SERVICE_URI,
    memory_service_uri=services.MEMORY_SERVICE_URI,
    allow_origins=allow_origins,
    otel_to_cloud=otel_to_cloud,
)
app.title = "sgb-order-confirmation-agent"
app.description = "API for the SGB Order Confirmation Agent"

attach_reasoning_engine_routes(app)
