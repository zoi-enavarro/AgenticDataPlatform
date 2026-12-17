"""SGB Weld Inspection Agent: root agent wiring. Decisions belong in rules/, not here."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.memory import (
    BaseMemoryService,
    InMemoryMemoryService,
    VertexAiMemoryBankService,
)
from google.adk.models.google_llm import Gemini
from sgb_agent_auth import (
    DelegatedUserCredentials,
    is_adk_local_dev,
    require_user_oauth_before_model_callback,
)
from sgb_agent_monitoring import with_feedback

from .tools import build_inspection_pdf, evaluate_findings, save_to_onedrive, save_to_onedrive_local
from .tools.authorized import StatefulUserAuthorizedTool
from .tools.images import store_uploaded_images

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
# The local-dev variant must carry the same tool name as the deployed one (prompt and eval cases use it).
save_to_onedrive_local.__name__ = "save_to_onedrive"

if _ADK_LOCAL_DEV:
    _llm = Gemini(
        model=_MODEL,
        base_url=_BASE_URL,
    )
    _tools = [
        evaluate_findings,
        build_inspection_pdf,
        save_to_onedrive_local,
    ]
else:
    _llm = Gemini(
        model=_MODEL,
        base_url=_BASE_URL,
        client_kwargs={"credentials": DelegatedUserCredentials()},
    )
    # save_to_onedrive calls a corporate resource: it runs under the signed-in user's OAuth token.
    _tools = [
        evaluate_findings,
        build_inspection_pdf,
        StatefulUserAuthorizedTool(func=save_to_onedrive),
    ]
    # No PreloadMemoryTool/LoadMemoryTool: an old verdict from Memory Bank made the dev agent repeat it (2026-11-26).


def configure_eval_finops_env(agent_name: str, argv: list[str] | None = None) -> None:
    """Tag `adk eval` CLI invocations as evaluation workload for FinOps billing attribution."""
    args = sys.argv if argv is None else argv
    if len(args) >= 2 and Path(args[0]).stem.lower() == "adk" and args[1] == "eval":
        os.environ["SGB_WORKLOAD"] = "evaluation"
        if not os.environ.get("SGB_AGENT_NAME"):
            os.environ["SGB_AGENT_NAME"] = f"{agent_name}_eval"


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


root_agent = LlmAgent(
    name="sgb_weld_inspection_agent",
    model=_llm,
    description="Bewertet Schweißnahtfotos, erstellt den deutschen Prüfbericht als PDF mit eingebettetem Foto und speichert ihn in OneDrive.",
    instruction=_INSTRUCTION,
    tools=_tools,
    before_model_callback=None if _ADK_LOCAL_DEV else require_user_oauth_before_model_callback,
)

# ADR-011 (one shared log name, see docs/01-agent-architecture/feedback-and-telemetry.md): every agent
# reports standard turn telemetry and supports in-chat /feedback.
configure_eval_finops_env("sgb_weld_inspection_agent")
root_agent = with_feedback(
    root_agent,
    agent_name="sgb_weld_inspection_agent",
    agent_version=os.environ.get("AGENT_VERSION", "0.1.0"),
)
_feedback_before_model_callback = root_agent.before_model_callback


async def _before_model_callback(callback_context, llm_request):
    # Store uploaded photos first (tools embed and upload them), then feedback, then the user-OAuth check.
    await store_uploaded_images(callback_context, llm_request)
    if _feedback_before_model_callback is not None:
        resp = _feedback_before_model_callback(callback_context, llm_request)
        if hasattr(resp, "__await__"):
            resp = await resp
        if resp is not None:
            return resp
    if not _ADK_LOCAL_DEV:
        return require_user_oauth_before_model_callback(callback_context, llm_request)
    return None


root_agent.before_model_callback = _before_model_callback

# What runs: `adk web`, the deployed server (fast_api_app.py) and Agent Runtime
# all run this App, so the feedback plugin is registered everywhere.
app = App(name="sgb_weld_inspection_agent", root_agent=root_agent, plugins=[root_agent.sgb_feedback_plugin])
