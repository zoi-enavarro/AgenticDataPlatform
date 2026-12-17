"""The one shared path every feedback/telemetry entry point writes through.

Generalized from templates/agent/{{name}}/tools/feedback_emitter.py: the
per-agent file hardcoded agent_name as a module constant; this shared
library takes it as a parameter instead, since one process now serves
whichever agent imports it, not a template-rendered copy per agent.
"""
from __future__ import annotations

import logging
import os
import uuid
from typing import Any

from .rules import build_feedback_payload, build_interaction_payload


# One log name for every agent (ADR-011). The platform sink routes it into one BigQuery table; the payload's
# `agent_name` tells the agents apart and BigQuery row access policies decide who reads which agent's rows.
_LOG_NAME = "sgb-agent-feedback"


def _should_emit() -> bool:
    return os.environ.get("SGB_FEEDBACK_DISABLED", "").lower() != "true"


def _write(agent_name: str, payload: dict) -> None:
    if not _should_emit():
        logging.debug("Feedback emission disabled (SGB_FEEDBACK_DISABLED); skipping.")
        return
    try:
        _client().logger(_LOG_NAME).log_struct(payload)
    except Exception:  # noqa: BLE001 - feedback must never break a user turn
        logging.warning("Failed to emit feedback event for %s", agent_name, exc_info=True)


def emit_feedback_event(
    *,
    event_type: str,
    rating: str,
    category: str,
    comment: str,
    ctx: Any,
    agent_name: str,
    agent_version: str,
    environment: str,
    salt: str,
) -> str:
    """Build and emit one feedback event. Never raises into the user's turn.

    Returns the event's `event_id`, so a reference shown to the user always
    corresponds to the actual logged entry.
    """
    try:
        payload = build_feedback_payload(
            event_type=event_type,
            rating=rating,
            category=category,
            comment=comment,
            agent_name=agent_name,
            agent_version=agent_version,
            environment=environment,
            session_id=ctx.session.id,
            user_id=ctx.user_id,
            salt=salt,
        )
    except Exception:  # noqa: BLE001 - feedback must never break a user turn
        logging.warning("Failed to build feedback payload for %s", agent_name, exc_info=True)
        return str(uuid.uuid4())

    _write(agent_name, payload)
    return payload["event_id"]


def emit_interaction_event(
    *,
    ctx: Any,
    agent_name: str,
    agent_version: str,
    environment: str,
    salt: str,
    latency_ms: int,
    model: str,
    input_tokens: int,
    output_tokens: int,
    error: bool,
    tool_calls: list[dict[str, Any]],
) -> str:
    """Build and emit one operational-telemetry event. Never raises into the user's turn."""
    try:
        payload = build_interaction_payload(
            agent_name=agent_name,
            agent_version=agent_version,
            environment=environment,
            session_id=ctx.session.id,
            user_id=ctx.user_id,
            salt=salt,
            latency_ms=latency_ms,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            error=error,
            tool_calls=tool_calls,
        )
    except Exception:  # noqa: BLE001 - telemetry must never break a user turn
        logging.warning("Failed to build interaction payload for %s", agent_name, exc_info=True)
        return str(uuid.uuid4())

    _write(agent_name, payload)
    return payload["event_id"]


_client_singleton = None


def _client():
    global _client_singleton
    if _client_singleton is None:
        from google.cloud import logging as cloud_logging

        _client_singleton = cloud_logging.Client()
    return _client_singleton
