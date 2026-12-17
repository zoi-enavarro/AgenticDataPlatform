"""Agent Health Agent: root agent wiring. Decisions belong in rules/, not here."""

from __future__ import annotations

import os
import sys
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

from .tools.health_tools import LOCAL_TOOLS, USER_TOOLS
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
        *LOCAL_TOOLS,
        PreloadMemoryTool(),
        LoadMemoryTool(),
    ]
else:
    _llm = Gemini(
        model=_MODEL,
        base_url=_BASE_URL,
        client_kwargs={"credentials": DelegatedUserCredentials()},
    )
    # The two feedback tools run fixed read-only BigQuery queries (rules/queries.py) as the signed-in user, with
    # their own OAuth token; the model call runs as the user too. No service account reads data.
    _tools = [
        select_output_language,
        *USER_TOOLS,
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
    name="agent_health_agent",
    model=_llm,
    description="Agent Health Agent.",
    instruction=_INSTRUCTION,
    tools=_tools,
    before_model_callback=None if _ADK_LOCAL_DEV else require_user_oauth_before_model_callback,
    after_agent_callback=after_agent_memory_callback,
)


def configure_eval_finops_env(agent_name: str, argv: list[str] | None = None) -> None:
    """Tag `adk eval` CLI invocations as evaluation workload for FinOps billing attribution."""
    args = sys.argv if argv is None else argv
    if len(args) >= 2 and Path(args[0]).stem.lower() == "adk" and args[1] == "eval":
        os.environ["SGB_WORKLOAD"] = "evaluation"
        if not os.environ.get("SGB_AGENT_NAME"):
            os.environ["SGB_AGENT_NAME"] = f"{agent_name}_eval"


# ADR-011 (one shared log name and table): every agent
# reports standard turn telemetry and supports in-chat /feedback.
configure_eval_finops_env("agent_health_agent")
root_agent = with_feedback(
    root_agent,
    agent_name="agent_health_agent",
    agent_version=os.environ.get("AGENT_VERSION", "0.1.0"),
)
_feedback_before_model_callback = root_agent.before_model_callback


def _combined_before_model_callback_ge(callback_context, llm_request):
    resp = _feedback_before_model_callback(callback_context, llm_request)
    if resp is not None:
        return resp
    return require_user_oauth_before_model_callback(callback_context, llm_request)


if not _ADK_LOCAL_DEV:
    root_agent.before_model_callback = _combined_before_model_callback_ge

# What runs: `adk web`, the deployed server (fast_api_app.py) and Agent Runtime
# all run this App, so the feedback plugin is registered everywhere.
app = App(name="agent_health_agent", root_agent=root_agent, plugins=[root_agent.sgb_feedback_plugin])
