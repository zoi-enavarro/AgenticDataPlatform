"""{{title}}: root agent wiring. Decisions belong in rules/, not here."""

from __future__ import annotations

import os
from pathlib import Path

from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.apps import App
from google.adk.memory import (
    BaseMemoryService,
    InMemoryMemoryService,
    VertexAiMemoryBankService,
)
from google.adk.models.google_llm import Gemini
from google.adk.tools.load_memory_tool import LoadMemoryTool
from google.adk.tools.preload_memory_tool import PreloadMemoryTool
from sgb_agent_auth import (
    DelegatedUserCredentials,
    is_adk_local_dev,
    require_user_oauth_before_model_callback,
)
from sgb_agent_monitoring import with_feedback

from .tools.language_tool import select_output_language

_INSTRUCTION = (Path(__file__).parent / "instructions" / "agent.md").read_text(encoding="utf-8")

# Keep AGENT_MODEL and GOOGLE_CLOUD_LOCATION in sync: see .env.example.
_MODEL = os.environ.get("AGENT_MODEL", "gemini-3.8-flash")
_BASE_URL = os.environ.get(
    "GOOGLE_GENAI_BASE_URL",
    "https://aiplatform.eu.rep.googleapis.com"
    if os.environ.get("GOOGLE_CLOUD_LOCATION", "eu") == "eu"
    else None,
)
_ADK_LOCAL_DEV = is_adk_local_dev()

if _ADK_LOCAL_DEV:
    _llm = Gemini(
        model=_MODEL,
        base_url=_BASE_URL,
    )
    _tools = [
        select_output_language,
        PreloadMemoryTool(),
        LoadMemoryTool(),
    ]
else:
    _llm = Gemini(
        model=_MODEL,
        base_url=_BASE_URL,
        client_kwargs={"credentials": DelegatedUserCredentials()},
    )
    # Wrap any tool that calls corporate resources in GeminiEnterpriseUserAuthorizedTool(func=...) here.
    _tools = [
        select_output_language,
        PreloadMemoryTool(),
        LoadMemoryTool(),
    ]


def get_memory_service() -> BaseMemoryService:
    """Return configured MemoryService: VertexAiMemoryBankService when deployed, else InMemoryMemoryService.

    Agent Runtime injects GOOGLE_CLOUD_AGENT_ENGINE_ID and _LOCATION into the
    deployed container; AGENT_ENGINE_ID is the manual override for local runs.
    Memory Bank lives in the engine's region, not in GOOGLE_CLOUD_LOCATION
    (which is 'eu' for model calls).
    """
    agent_engine_id = os.environ.get("AGENT_ENGINE_ID") or os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_ID")
    project = os.environ.get("GOOGLE_CLOUD_PROJECT")
    location = os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_LOCATION") or os.environ.get("GOOGLE_CLOUD_LOCATION")
    if agent_engine_id and project:
        return VertexAiMemoryBankService(
            project=project,
            location=location,
            agent_engine_id=agent_engine_id,
        )
    return InMemoryMemoryService()


memory_service: BaseMemoryService = get_memory_service()


async def after_agent_memory_callback(callback_context: CallbackContext) -> None:
    """Send current session events to Memory Bank for long-term cross-session recall."""
    await callback_context.add_session_to_memory()


root_agent = LlmAgent(
    name="{{name}}",
    model=_llm,
    description="{{title}}.",
    instruction=_INSTRUCTION,
    tools=_tools,
    before_model_callback=None if _ADK_LOCAL_DEV else require_user_oauth_before_model_callback,
    after_agent_callback=after_agent_memory_callback,
)

# ADR-011 (one shared log name, see docs/01-agent-architecture/feedback-and-telemetry.md): every agent
# reports standard turn telemetry and supports in-chat /feedback.
# with_feedback also automatically attaches FinOps billing labels to all LLM calls.
root_agent = with_feedback(root_agent, agent_name="{{name}}", agent_version="0.1.0")

# What runs: `adk web`, the deployed server (fast_api_app.py) and Agent Runtime
# all run this App, so the feedback plugin is registered everywhere.
app = App(name="{{name}}", root_agent=root_agent, plugins=[root_agent.sgb_feedback_plugin])
