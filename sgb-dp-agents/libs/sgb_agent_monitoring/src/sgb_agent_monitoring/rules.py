"""Feedback/telemetry event payload builders (ADR-011). Pure logic; no I/O.

build_feedback_payload is ported verbatim from
templates/agent/{{name}}/rules/feedback.py (Omar Safi, 2026-10-01, factory
backlog). build_interaction_payload is new: the operational-telemetry
half ADR-011 names that the interim per-agent code never built.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import uuid
from datetime import datetime, timezone
from typing import Any

SCHEMA_VERSION = 1

RATINGS = ("positive", "negative", "neutral")
CATEGORIES = ("wrong_answer", "missing_info", "formatting", "slow", "other")

DEFAULT_RATING = "neutral"
DEFAULT_CATEGORY = "other"

_MAX_COMMENT_LENGTH = 1000
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_DIGIT_RUN_RE = re.compile(r"\d[\d\s().-]{6,}\d")


def scrub_pii(text: str) -> str:
    """Strip emails and long digit runs (phone-like), then truncate."""
    scrubbed = _EMAIL_RE.sub("[redacted]", text or "")
    scrubbed = _DIGIT_RUN_RE.sub("[redacted]", scrubbed)
    return scrubbed[:_MAX_COMMENT_LENGTH]


def _hash(salt: str, value: str) -> str:
    return hmac.new(salt.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def build_feedback_payload(
    *,
    event_type: str,
    rating: str,
    category: str,
    comment: str,
    agent_name: str,
    agent_version: str,
    environment: str,
    session_id: str,
    user_id: str,
    salt: str,
) -> dict:
    """Assemble one ADR-011-shaped feedback event. Never raises on bad input."""
    safe_rating = rating if rating in RATINGS else DEFAULT_RATING
    safe_category = category if category in CATEGORIES else DEFAULT_CATEGORY
    return {
        "schema_version": SCHEMA_VERSION,
        "event_type": event_type,
        "event_id": str(uuid.uuid4()),
        "event_time": datetime.now(timezone.utc).isoformat(),
        "agent_name": agent_name,
        "agent_version": agent_version,
        "environment": environment,
        "session_hash": _hash(salt, session_id),
        "user_hash": _hash(salt, user_id),
        "feedback": {
            "rating": safe_rating,
            "category": safe_category,
            "comment": scrub_pii(comment),
        },
    }


def build_interaction_payload(
    *,
    agent_name: str,
    agent_version: str,
    environment: str,
    session_id: str,
    user_id: str,
    salt: str,
    latency_ms: int,
    model: str,
    input_tokens: int,
    output_tokens: int,
    error: bool,
    tool_calls: list[dict[str, Any]],
) -> dict:
    """Assemble one ADR-011-shaped operational-telemetry event.

    Sibling to build_feedback_payload, same schema_version/hashing scheme,
    carrying `interaction` instead of `feedback`.
    """
    return {
        "schema_version": SCHEMA_VERSION,
        "event_type": "agent_interaction",
        "event_id": str(uuid.uuid4()),
        "event_time": datetime.now(timezone.utc).isoformat(),
        "agent_name": agent_name,
        "agent_version": agent_version,
        "environment": environment,
        "session_hash": _hash(salt, session_id),
        "user_hash": _hash(salt, user_id),
        "interaction": {
            "latency_ms": latency_ms,
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "error": error,
            "tool_calls": tool_calls,
        },
    }
