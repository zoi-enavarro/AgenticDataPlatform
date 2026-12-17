"""SGB contract review agent."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from google.adk.agents import BaseAgent, LlmAgent
from google.adk.apps import App
from google.adk.memory import BaseMemoryService, InMemoryMemoryService, VertexAiMemoryBankService
from google.adk.tools.load_memory_tool import LoadMemoryTool
from google.adk.tools.preload_memory_tool import PreloadMemoryTool
from google.genai import types as genai_types

from .callbacks import (
    after_agent_memory_callback,
    after_model_callback,
    after_tool_callback,
    before_model_callback,
)
from .mcp_docx import build_docx_mcp_toolset, build_docx_mcp_toolset_local
from .tools.bu_tool import load_business_unit_checklist
from .tools.docx_report_tool import extract_previous_report_from_docx
from .tools.pdf_input_tool import extract_contract_text_from_pdf
from .tools.report_export_tool import (
    AUTH_REQUIRED_MESSAGE,
    _generate_contract_review_reports_ge,
    generate_contract_review_reports_local,
)
from .tools.validate_docx_json_tool import validate_contract_review_data
from sgb_agent_auth import (
    DelegatedUserCredentials,
    GeminiEnterpriseUserAuthorizedTool,
    is_adk_local_dev,
    require_user_oauth_before_model_callback,
)
from sgb_agent_monitoring import with_feedback

_AGENT_DIR = Path(__file__).resolve().parent

try:
    from dotenv import find_dotenv, load_dotenv

    _dotenv = find_dotenv(usecwd=True)
    if _dotenv:
        load_dotenv(_dotenv)
    else:
        for _candidate in (_AGENT_DIR.parent / ".env", _AGENT_DIR.parent / ".env.example"):
            if _candidate.is_file():
                load_dotenv(_candidate)
                break
except Exception:
    pass


def configure_eval_finops_env(agent_name: str, argv: list[str] | None = None) -> None:
    """Tag `adk eval` CLI invocations as evaluation workload for FinOps billing attribution."""
    args = sys.argv if argv is None else argv
    if len(args) >= 2 and Path(args[0]).stem.lower() == "adk" and args[1] == "eval":
        os.environ["SGB_WORKLOAD"] = "evaluation"
        if not os.environ.get("SGB_AGENT_NAME"):
            os.environ["SGB_AGENT_NAME"] = f"{agent_name}_eval"


configure_eval_finops_env("sgb_contract_agent")

# Ensure fallbacks for local/dry-run imports without crashing
if not (os.environ.get("DOCX_MCP_URL") or "").strip():
    os.environ["DOCX_MCP_URL"] = "http://localhost:8080/mcp"
if not (os.environ.get("SGB_FEEDBACK_SALT") or "").strip():
    os.environ["SGB_FEEDBACK_SALT"] = "sgb-dev-feedback-salt-2026"
if "SGB_FEEDBACK_DISABLED" not in os.environ:
    os.environ["SGB_FEEDBACK_DISABLED"] = "false"

_INSTRUCTION_PATH = _AGENT_DIR / "instructions" / "contract_review.md"

try:
    INSTRUCTION = _INSTRUCTION_PATH.read_text(encoding="utf-8")
except UnicodeDecodeError:
    INSTRUCTION = _INSTRUCTION_PATH.read_text(encoding="cp1252")

# Model calls go to GOOGLE_CLOUD_LOCATION, which is a separate axis from the
# reasoning engine's own deploy region. Verified live 2026-09-21 against
# publishers/google/models: gemini-3.8-flash exists ONLY in the 'eu'
# multi-region and 'global' - it 404s in every single region including
# europe-west1/2/3/4. gemini-3.5-flash adds europe-west2/3/4; gemini-2.5-flash
# is the inverse and is NOT in 'eu'. Keep this default and
# GOOGLE_CLOUD_LOCATION in sync, or the first model call 404s.
from google.adk.models.google_llm import Gemini

_MODEL = os.environ.get("SGB_CONTRACT_AGENT_MODEL", "gemini-3.8-flash")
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
        PreloadMemoryTool(),
        LoadMemoryTool(),
        load_business_unit_checklist,
        extract_contract_text_from_pdf,
        extract_previous_report_from_docx,
        generate_contract_review_reports_local,
        validate_contract_review_data,
        build_docx_mcp_toolset_local(),
    ]
else:
    _llm = Gemini(
        model=_MODEL,
        base_url=_BASE_URL,
        client_kwargs={"credentials": DelegatedUserCredentials()},
    )
    _tools = [
        PreloadMemoryTool(),
        LoadMemoryTool(),
        load_business_unit_checklist,
        extract_contract_text_from_pdf,
        extract_previous_report_from_docx,
        GeminiEnterpriseUserAuthorizedTool(
            func=_generate_contract_review_reports_ge,
            response_for_auth_required=AUTH_REQUIRED_MESSAGE,
        ),
        validate_contract_review_data,
        build_docx_mcp_toolset(),
    ]


def get_memory_service() -> BaseMemoryService:
    """Return configured MemoryService: VertexAiMemoryBankService when deployed, else InMemoryMemoryService.

    Agent Runtime injects GOOGLE_CLOUD_AGENT_ENGINE_ID and _LOCATION into the
    deployed container; AGENT_ENGINE_ID is the manual override for local runs.
    Memory Bank lives in the engine's region, not in GOOGLE_CLOUD_LOCATION
    (which is 'eu' for model calls).
    """
    service_type = os.environ.get("SGB_CONTRACT_AGENT_MEMORY_SERVICE", "").lower()
    agent_engine_id = os.environ.get("AGENT_ENGINE_ID") or os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_ID")
    project = os.environ.get("GOOGLE_CLOUD_PROJECT")
    location = os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_LOCATION") or os.environ.get("GOOGLE_CLOUD_LOCATION")

    if service_type == "vertex" or (agent_engine_id and project):
        return VertexAiMemoryBankService(
            project=project,
            location=location,
            agent_engine_id=agent_engine_id,
        )
    return InMemoryMemoryService()


memory_service: BaseMemoryService = get_memory_service()

_HTTP_OPTIONS = genai_types.HttpOptions.model_validate(
    {
        "retry_options": {
            "initial_delay": 10.0,
            "attempts": 8,
        },
    }
)

_AGENT_SEED = int(os.environ.get("SGB_CONTRACT_AGENT_SEED", "42"))

_BASE_CONFIG = genai_types.GenerateContentConfig.model_validate(
    {
        "temperature": 0.0,   # minimize run-to-run judgment variance (verified working with gemini-3.5-flash + thinking mode)
        "seed": _AGENT_SEED,  # best-effort reproducibility across identical-input runs
        "http_options": _HTTP_OPTIONS,
        "thinking_config": {
            "thinking_budget": 10000,   # model reasons silently; output stays clean
            "include_thoughts": False,  # do not surface thinking tokens to the user
        },
    }
)

root_agent: BaseAgent = LlmAgent(
    model=_llm,  # pyright: ignore[reportCallIssue]
    name="sgb_contract_review",
    description=(
        "Multi-BU contract review agent with three stages. Stage 1: initial review of contract PDF(s) + BU/Law. "
        "Stage 2: follow-up / Nachverhandlung from the previous SGB internal report plus negotiation documents, "
        "once per round. Stage 3: final closing checklist carrying the last status forward. "
        "Produces Word reports via MCP."
    ),
    instruction=INSTRUCTION,  # pyright: ignore[reportCallIssue]
    tools=_tools,  # pyright: ignore[reportCallIssue]
    generate_content_config=_BASE_CONFIG,  # pyright: ignore[reportCallIssue]
    before_model_callback=before_model_callback,
    after_model_callback=after_model_callback,
    after_tool_callback=after_tool_callback,
    after_agent_callback=after_agent_memory_callback,
)

_contract_before_model_callback = before_model_callback

# Wire ADR-011 feedback telemetry (FSM + BigQuery pseudonymized collector)
root_agent = with_feedback(
    root_agent,
    agent_name="sgb_contract_agent",
    agent_version=os.environ.get("AGENT_VERSION", "0.1.0"),
)

_feedback_before_model_callback = root_agent.before_model_callback


def _combined_before_model_callback_ge(callback_context, llm_request):
    # Let feedback FSM intercept /feedback and ratings first
    resp = _feedback_before_model_callback(callback_context, llm_request)
    if resp is not None:
        return resp
    # Enforce user-delegated OAuth credentials before any Vertex AI LLM call (ADR-016)
    auth_resp = require_user_oauth_before_model_callback(callback_context, llm_request)
    if auth_resp is not None:
        return auth_resp
    # Otherwise continue to contract review stage and prompt handling
    return _contract_before_model_callback(callback_context, llm_request)


def _combined_before_model_callback_local(callback_context, llm_request):
    resp = _feedback_before_model_callback(callback_context, llm_request)
    if resp is not None:
        return resp
    return _contract_before_model_callback(callback_context, llm_request)


root_agent.before_model_callback = (
    _combined_before_model_callback_local
    if _ADK_LOCAL_DEV
    else _combined_before_model_callback_ge
)


# What runs: `adk web`, the deployed server (fast_api_app.py) and Agent Runtime
# all run this App, so the feedback plugin is registered everywhere.
app = App(name="sgb_contract_agent", root_agent=root_agent, plugins=[root_agent.sgb_feedback_plugin])

