"""ADR-011 Aligned Telemetry Sink for SGB MCP Services.

Emits structured "mcp_tool_invocation" events to Google Cloud Logging.
Uses per-entity log names (matching sgb_agent_feedback's scheme):
- sgb-agent-feedback-<agent_name> when the caller is a known pro-code agent
- sgb-agent-feedback-mcp-<mcp_service> when the caller is unknown or a Gemini Enterprise user
"""

from __future__ import annotations

import json
import logging
import os
import sys
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

logger = logging.getLogger("sgb_mcp_core.telemetry")

__all__ = [
    "_log_name",
    "build_mcp_tool_invocation_payload",
    "emit_mcp_tool_invocation",
]


def _log_name(*, agent_name: str, mcp_service: str) -> str:
    """One-line rule duplicated deliberately from sgb-dp-agents'
    libs/sgb_agent_feedback/src/sgb_agent_feedback/emitter.py:_log_name() -
    the two repos cannot share a Python import, so keep this in sync by hand
    if the convention ever changes there.
    """
    if agent_name and agent_name != "unknown_caller":
        return f"sgb-agent-feedback-{agent_name}"
    return f"sgb-agent-feedback-mcp-{mcp_service}"


def build_mcp_tool_invocation_payload(
    *,
    mcp_service: str,
    tool_name: str,
    tool_version: str,
    latency_ms: int,
    success: bool,
    risk_tier: str,
    leanix_app_id: str | None = None,
    error_code: str | None = None,
    source_system: str | None = None,
    user_hash: str | None = None,
    session_hash: str | None = None,
    agent_name: str = "unknown_caller",
    environment: str = "dev",
) -> dict[str, Any]:
    """Construct a valid ADR-011 schema version 1 mcp_tool_invocation event payload."""
    now_utc = datetime.now(timezone.utc).isoformat()
    event_id = str(uuid.uuid4())

    return {
        "schema_version": 1,
        "event_type": "mcp_tool_invocation",
        "event_id": event_id,
        "event_time": now_utc,
        "agent_name": agent_name,
        "environment": environment,
        "session_hash": session_hash,
        "user_hash": user_hash,
        "mcp_invocation": {
            "mcp_service": mcp_service,
            "tool_name": tool_name,
            "tool_version": tool_version,
            "latency_ms": latency_ms,
            "success": success,
            "error_code": error_code,
            "source_system": source_system,
            "risk_tier": risk_tier,
            "leanix_app_id": leanix_app_id,
        },
    }


def emit_mcp_tool_invocation(
    *,
    mcp_service: str,
    tool_name: str,
    tool_version: str,
    latency_ms: int,
    success: bool,
    risk_tier: str,
    leanix_app_id: str | None = None,
    error_code: str | None = None,
    source_system: str | None = None,
    user_hash: str | None = None,
    session_hash: str | None = None,
    agent_name: str = "unknown_caller",
    environment: str | None = None,
    client: Any | None = None,
    sink_fn: Callable[[str, dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Emit an mcp_tool_invocation telemetry event fire-and-forget.

    Logs to per-entity log name computed by _log_name(agent_name=..., mcp_service=...).
    Never raises an exception on logging failure (preserves primary tool invocation flow).
    """
    env = environment or os.environ.get("SGB_ENVIRONMENT", "dev")
    payload = build_mcp_tool_invocation_payload(
        mcp_service=mcp_service,
        tool_name=tool_name,
        tool_version=tool_version,
        latency_ms=latency_ms,
        success=success,
        risk_tier=risk_tier,
        leanix_app_id=leanix_app_id,
        error_code=error_code,
        source_system=source_system,
        user_hash=user_hash,
        session_hash=session_hash,
        agent_name=agent_name,
        environment=env,
    )

    log_target = _log_name(agent_name=agent_name, mcp_service=mcp_service)

    try:
        if sink_fn is not None:
            sink_fn(log_target, payload)
        elif client is not None:
            severity = "INFO" if success else "ERROR"
            client.logger(log_target).log_struct(payload, severity=severity)
        else:
            # Fallback to structured stdout/logger in Cloud Run container
            structured_log = {
                "severity": "INFO" if success else "ERROR",
                "log_name": log_target,
                **payload,
            }
            logger.info(json.dumps(structured_log))
    except Exception as exc:
        # Fire-and-forget safety: never break caller execution
        logger.warning("Failed to emit MCP telemetry to %s: %s", log_target, exc)

    return payload
