"""SGB Deal Desk Agent: root agent wiring. Decisions belong in rules/, not here."""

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
from sgb_agent_auth import is_adk_local_dev, require_user_oauth_before_model_callback
from sgb_agent_monitoring import with_feedback

from google.adk.tools.agent_tool import AgentTool

from .llm import build_llm
from .tools.language_tool import select_output_language
from .tools.negotiation_tool import analyze_price_drivers, analyze_rfq, build_negotiation_view, calculate_cbam_scenario
from .tools.risk_tool import assess_risk_level
from .workflow.risk_agent import risk_news_agent


def configure_eval_finops_env(agent_name: str, argv: list[str] | None = None) -> None:
    """Tag `adk eval` CLI invocations as evaluation workload for FinOps billing attribution."""
    args = sys.argv if argv is None else argv
    if len(args) >= 2 and Path(args[0]).stem.lower() == "adk" and args[1] == "eval":
        os.environ["SGB_WORKLOAD"] = "evaluation"
        if not os.environ.get("SGB_AGENT_NAME"):
            os.environ["SGB_AGENT_NAME"] = f"{agent_name}_eval"


configure_eval_finops_env("sgb_deal_desk_agent")

_INSTRUCTION = (Path(__file__).parent / "instructions" / "agent.md").read_text(encoding="utf-8")

_ADK_LOCAL_DEV = is_adk_local_dev()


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


# Memory Bank is OFF for this agent (developer decision 2026-10-09, spec section 7): buyer inputs, prices and news
# text are not stored beyond the session, so there are no memory tools and no save-on-turn callback. The service
# factory above stays because the container server (app_utils/services.py) wires it for every agent.


root_agent = LlmAgent(
    name="sgb_deal_desk_agent",
    model=build_llm(),
    description="Negotiation preparation for lead buyers: price, volume and CBAM trends for an RFQ, with news risk, shown as charts and key messages. Does not calculate a price.",
    instruction=_INSTRUCTION,
    tools=[
        select_output_language,
        analyze_rfq,
        analyze_price_drivers,
        calculate_cbam_scenario,
        AgentTool(agent=risk_news_agent),
        assess_risk_level,
        build_negotiation_view,
    ],
    before_model_callback=None if _ADK_LOCAL_DEV else require_user_oauth_before_model_callback,
)

# ADR-011 (shared sgb-agent-feedback log, see docs/01-agent-architecture/feedback-and-telemetry.md): every agent
# reports standard turn telemetry and supports in-chat /feedback.
root_agent = with_feedback(
    root_agent,
    agent_name="sgb_deal_desk_agent",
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
app = App(name="sgb_deal_desk_agent", root_agent=root_agent, plugins=[root_agent.sgb_feedback_plugin])
