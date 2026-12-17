"""Code-level /feedback intercept: a deterministic entry point into the same
feedback event schema tool.py's model-invoked path uses.

Ported from templates/agent/{{name}}/workflow/feedback.py: runs in
before_model_callback, before the model ever sees the turn, so feedback is
captured exactly as typed and can never be skipped or reworded by model
judgment. Adapted to a factory bound to one agent's identity instead of a
per-agent hardcoded emitter import.
"""
from __future__ import annotations

from typing import Callable

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types as genai_types

from .emitter import emit_feedback_event
from .rules import DEFAULT_CATEGORY, DEFAULT_RATING

_FEEDBACK_FSM_KEY = "feedback_fsm"
_AWAITING_COMMENT = "awaiting_comment"

_QUESTION = (
    "What went wrong? Your account is pseudonymized before storage, not anonymous — platform "
    "administrators can technically link it back to you. Your next message is recorded as your "
    "feedback as typed — type /cancel to stop instead."
)
_CANCELLED = "Feedback cancelled."


def _latest_user_chat_text(llm_request: LlmRequest) -> str:
    """Extract text typed by the user in their LATEST turn."""
    user_contents = [
        c for c in (llm_request.contents or [])
        if str(getattr(c, "role", "") or "").lower() in ("user", "")
    ]
    if not user_contents:
        return ""
    parts = [part.text.strip() for part in (user_contents[-1].parts or []) if part.text]
    return "\n".join(parts)


def _reply(text: str) -> LlmResponse:
    return LlmResponse(content=genai_types.Content(role="model", parts=[genai_types.Part.from_text(text=text)]))


def make_feedback_before_model_callback(
    *, agent_name: str, agent_version: str, environment: str, salt: str
) -> Callable[[CallbackContext, LlmRequest], LlmResponse | None]:
    """Build a `before_model_callback` bound to one agent's identity."""

    def feedback_before_model_callback(
        callback_context: CallbackContext, llm_request: LlmRequest
    ) -> LlmResponse | None:
        """Intercept /feedback and the comment that follows it. Returns None to let
        the normal model call proceed for anything else."""
        chat_text = _latest_user_chat_text(llm_request).strip()

        if callback_context.state.get(_FEEDBACK_FSM_KEY) == _AWAITING_COMMENT:
            callback_context.state[_FEEDBACK_FSM_KEY] = None
            if chat_text.lower() == "/cancel":
                return _reply(_CANCELLED)
            # Anything else, including text that happens to start with "/feedback",
            # is the comment itself — the FSM state takes priority over the trigger
            # check below, so a stray "/feedback" mid-flow is not re-triggered.
            event_id = emit_feedback_event(
                event_type="agent_feedback",
                rating=DEFAULT_RATING,
                category=DEFAULT_CATEGORY,
                comment=chat_text,
                ctx=callback_context,
                agent_name=agent_name,
                agent_version=agent_version,
                environment=environment,
                salt=salt,
            )
            ref = event_id.replace("-", "")[:8].upper()
            return _reply(f"Thanks, your feedback was recorded (ref FB-{ref}).")

        if chat_text.lower().startswith("/feedback"):
            callback_context.state[_FEEDBACK_FSM_KEY] = _AWAITING_COMMENT
            return _reply(_QUESTION)

        return None

    return feedback_before_model_callback
