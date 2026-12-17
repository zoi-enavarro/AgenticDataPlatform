"""Root agent wiring for SGB Order Confirmation Agent (`sgb_order_confirmation_agent`).

Keep this file thin: load the prompt, wire the tools and the deterministic
reconciliation rules (`rules/`). Business logic belongs in `rules/` and `tools/`.
"""

from __future__ import annotations

import inspect
import logging
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.models.google_llm import Gemini
from google.adk.tools.load_memory_tool import LoadMemoryTool
from google.adk.tools.preload_memory_tool import PreloadMemoryTool
from sgb_agent_auth import (
    DelegatedUserCredentials,
    GeminiEnterpriseUserAuthorizedTool,
    create_agent_cache_config,
    is_adk_local_dev,
    require_user_oauth_before_model_callback,
)
from sgb_agent_monitoring import with_feedback

from .tools import (
    inspect_order_folder_documents,
    inspect_order_folder_documents_local,
    inspect_uploaded_documents,
    list_onedrive_order_folders,
    list_onedrive_order_folders_local,
    reconcile_order_confirmation,
    search_order_emails,
    search_order_emails_local,
    stage_order_clarification_draft,
    stage_order_clarification_draft_local,
    stage_order_report_pdf_to_onedrive,
    stage_order_report_pdf_to_onedrive_local,
)
from .workflow.model_errors import GEMINI_RETRY_OPTIONS, reply_when_model_busy
from .workflow.upload_callbacks import save_inline_uploads_before_model_callback

logger = logging.getLogger(__name__)

_AGENT_DIR = Path(__file__).resolve().parent
for _env_candidate in (_AGENT_DIR.parent / ".env", _AGENT_DIR.parent / ".env.example"):
    if _env_candidate.is_file():
        load_dotenv(_env_candidate)
        break

os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "eu")

_MODEL = os.environ.get("AGENT_MODEL", "gemini-3.8-flash")
MODEL = _MODEL
INSTRUCTION = (_AGENT_DIR / "instructions" / "agent.md").read_text(encoding="utf-8")
_BASE_URL = os.environ.get(
    "GOOGLE_GENAI_BASE_URL",
    "https://aiplatform.eu.rep.googleapis.com"
    if os.environ.get("GOOGLE_CLOUD_LOCATION", "eu") == "eu"
    else None,
)


class _StatefulUserAuthorizedTool(GeminiEnterpriseUserAuthorizedTool):
    """User-authorized tool that also hands `tool_context` to the function.

    The shared wrapper calls `func(**args)` with the model's arguments only, so a tool that keeps session state
    (the folder inspection snapshot read by `reconcile_order_confirmation`) got `tool_context=None` in the live runtime.
    """

    async def run_async(self, *, args: dict[str, Any], tool_context: Any) -> Any:
        if "tool_context" in inspect.signature(self.func).parameters:
            args = {**args, "tool_context": tool_context}
        return await super().run_async(args=args, tool_context=tool_context)


_ADK_LOCAL_DEV = is_adk_local_dev()

if _ADK_LOCAL_DEV:
    _llm = Gemini(
        model=_MODEL,
        base_url=_BASE_URL,
        retry_options=GEMINI_RETRY_OPTIONS,
    )
    _tools = [
        inspect_uploaded_documents,
        list_onedrive_order_folders_local,
        inspect_order_folder_documents_local,
        reconcile_order_confirmation,
        search_order_emails_local,
        stage_order_clarification_draft_local,
        stage_order_report_pdf_to_onedrive_local,
        PreloadMemoryTool(),
        LoadMemoryTool(),
    ]
else:
    _llm = Gemini(
        model=_MODEL,
        base_url=_BASE_URL,
        retry_options=GEMINI_RETRY_OPTIONS,
        client_kwargs={
            "credentials": DelegatedUserCredentials(
                quota_project_id=os.environ.get("GOOGLE_CLOUD_PROJECT")
            )
        },
    )
    _tools = [
        inspect_uploaded_documents,
        GeminiEnterpriseUserAuthorizedTool(func=list_onedrive_order_folders),
        _StatefulUserAuthorizedTool(func=inspect_order_folder_documents),
        reconcile_order_confirmation,
        GeminiEnterpriseUserAuthorizedTool(func=search_order_emails),
        GeminiEnterpriseUserAuthorizedTool(func=stage_order_clarification_draft),
        GeminiEnterpriseUserAuthorizedTool(func=stage_order_report_pdf_to_onedrive),
        PreloadMemoryTool(),
        LoadMemoryTool(),
    ]


def get_memory_service():
    """Return VertexAiMemoryBankService when deployed on Agent Engine, else InMemoryMemoryService."""
    engine_id = os.environ.get("AGENT_ENGINE_ID") or os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_ID")
    project = os.environ.get("GOOGLE_CLOUD_PROJECT")
    location = (
        os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_LOCATION")
        or os.environ.get("AGENT_ENGINE_LOCATION")
        or "europe-west1"
    )
    if engine_id and project:
        from google.adk.memory import VertexAiMemoryBankService

        return VertexAiMemoryBankService(
            project=project,
            location=location,
            agent_engine_id=engine_id,
        )
    from google.adk.memory import InMemoryMemoryService

    return InMemoryMemoryService()


async def after_agent_memory_callback(callback_context: Any) -> None:
    """Persist completed session turns to the configured Memory Bank."""
    try:
        if hasattr(callback_context, "add_session_to_memory"):
            await callback_context.add_session_to_memory()
    except Exception as exc:
        logger.warning("Failed to persist session to Memory Bank: %s", exc)


root_agent = LlmAgent(
    name="sgb_order_confirmation_agent",
    model=_llm,
    description=(
        "Prüft und gleicht Kundenbestellungen (PO), Auftragsbestätigungen (AB), "
        "Kontrollblätter und Schriftverkehr für SGB-Verteilungstransformatoren (DT) ab."
    ),
    instruction=INSTRUCTION,
    tools=_tools,
    after_agent_callback=after_agent_memory_callback,
    on_model_error_callback=reply_when_model_busy,
)


def configure_eval_finops_env(agent_name: str, argv: list[str] | None = None) -> None:
    """Tag `adk eval` CLI invocations as evaluation workload for FinOps billing attribution."""
    args = sys.argv if argv is None else argv
    if len(args) >= 2 and Path(args[0]).stem.lower() == "adk" and args[1] == "eval":
        os.environ["SGB_WORKLOAD"] = "evaluation"
        if not os.environ.get("SGB_AGENT_NAME"):
            os.environ["SGB_AGENT_NAME"] = f"{agent_name}_eval"


configure_eval_finops_env("sgb_order_confirmation_agent")

root_agent = with_feedback(
    root_agent,
    agent_name="sgb_order_confirmation_agent",
    agent_version=os.environ.get("AGENT_VERSION", "0.1.0"),
)

_feedback_before_model_callback = root_agent.before_model_callback


def _combined_before_model_callback_ge(callback_context: Any, llm_request: Any) -> Any:
    if _feedback_before_model_callback is not None:
        resp = _feedback_before_model_callback(callback_context, llm_request)
        if resp is not None:
            return resp
    return require_user_oauth_before_model_callback(callback_context, llm_request)


def _combined_before_model_callback_local(callback_context: Any, llm_request: Any) -> Any:
    if _feedback_before_model_callback is not None:
        return _feedback_before_model_callback(callback_context, llm_request)
    return None


_guard_before_model_callback = (
    _combined_before_model_callback_local if _ADK_LOCAL_DEV else _combined_before_model_callback_ge
)


async def _before_model_callback(callback_context: Any, llm_request: Any) -> Any:
    resp = _guard_before_model_callback(callback_context, llm_request)
    if resp is not None:
        return resp
    return await save_inline_uploads_before_model_callback(callback_context, llm_request)


root_agent.before_model_callback = _before_model_callback

CACHE_CONFIG = create_agent_cache_config(
    agent_name="sgb_order_confirmation_agent",
    tool_count=len(root_agent.tools),
    estimated_prompt_tokens=len(INSTRUCTION) // 4,
)

app = App(
    name="sgb_order_confirmation_agent",
    root_agent=root_agent,
    plugins=[root_agent.sgb_feedback_plugin],
    context_cache_config=CACHE_CONFIG,
)
