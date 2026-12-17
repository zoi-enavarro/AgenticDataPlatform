"""submit_feedback tool factory (ADR-011's model-invoked feedback path).

Adapted from templates/agent/{{name}}/tools/feedback_tool.py: the per-agent
file called a hardcoded module-level emit_feedback_event; this factory
binds one agent's identity via closure instead.
"""
from __future__ import annotations

from typing import Any, Callable

from .emitter import emit_feedback_event

FEEDBACK_INSTRUCTION = (
    "Call the submit_feedback tool only when the user themselves says, in their own words, that they are "
    "satisfied or frustrated with your answer or with the service. The comment must be what the user said. "
    "Never call it to report on your own work: not to summarize what you did, not after a completed task, "
    "not to rate your own answer. A routine turn, a follow-up question or a thank-you alone is not feedback. "
    "Never ask the user to rate you; they use /feedback when they want to."
)


def make_submit_feedback(
    *, agent_name: str, agent_version: str, environment: str, salt: str
) -> Callable[..., dict[str, str]]:
    """Build a `submit_feedback` tool function bound to one agent's identity."""

    def submit_feedback(rating: str, category: str, comment: str, tool_context: Any) -> dict:
        """Record user feedback about this conversation.

        Call this only when the user themselves says, in their own words, that
        they are satisfied or frustrated with your answer or the service.

        CRITICAL: Never use this tool to answer the user's question, to
        summarize the conversation or your own work, or to rate your own
        answer. Never call it after a completed task on your own initiative or
        for a routine turn. It only records what the user said.

        Args:
            rating: One of "positive", "negative", "neutral".
            category: One of "wrong_answer", "missing_info", "formatting", "slow", "other".
            comment: What the user said about the answer, in their words (not
                your summary of the task), at most 1000 characters.
        """
        emit_feedback_event(
            event_type="agent_feedback",
            rating=rating,
            category=category,
            comment=comment,
            ctx=tool_context,
            agent_name=agent_name,
            agent_version=agent_version,
            environment=environment,
            salt=salt,
        )
        return {"status": "recorded"}

    submit_feedback.__name__ = "submit_feedback"
    return submit_feedback
