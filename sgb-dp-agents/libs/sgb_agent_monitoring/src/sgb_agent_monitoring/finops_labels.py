"""FinOps billing attribution labels helper for Vertex AI inference calls."""

from __future__ import annotations

import logging
import os
import re
from typing import Any

logger = logging.getLogger(__name__)

GCP_LABEL_MAX_LENGTH: int = 63
DEFAULT_TEAM: str = "agent-engineering"
DEFAULT_COST_CENTER: str = "sgb-dp"


def sanitize_gcp_label_key(value: str, max_length: int = GCP_LABEL_MAX_LENGTH) -> str:
    """Sanitize a string to conform to GCP label key requirements (starts with [a-z])."""
    if not value:
        return ""
    normalized = re.sub(r"[^a-z0-9_-]", "_", str(value).lower().strip())
    normalized = re.sub(r"^[^a-z]+", "", normalized)
    normalized = normalized[:max_length]
    return re.sub(r"[^a-z0-9]+$", "", normalized)


def sanitize_gcp_label_value(value: str, max_length: int = GCP_LABEL_MAX_LENGTH) -> str:
    """Sanitize a string to conform to GCP label value requirements ([a-z0-9_-], max 63 chars)."""
    if not value:
        return ""
    normalized = re.sub(r"[^a-z0-9_-]", "_", str(value).lower().strip())
    normalized = re.sub(r"^[^a-z0-9]+", "", normalized)
    normalized = normalized[:max_length]
    return re.sub(r"[^a-z0-9]+$", "", normalized)


def resolve_environment() -> str:
    """Resolve active environment from SGB_ENV, ENVIRONMENT, or GOOGLE_CLOUD_PROJECT."""
    env = os.environ.get("SGB_ENV", "").strip().lower() or os.environ.get("ENVIRONMENT", "").strip().lower()
    if env in ("prod", "production"):
        return "prod"
    if env in ("dev", "development"):
        return "dev"
    project = os.environ.get("GOOGLE_CLOUD_PROJECT", "")
    return "prod" if project.endswith("-prod") else "dev"


def resolve_workload(environment: str | None = None) -> str:
    """Resolve current workload category (evaluation, development, production)."""
    env_workload = os.environ.get("SGB_WORKLOAD", "").strip().lower()
    if env_workload in ("evaluation", "development", "production"):
        return env_workload
    if os.environ.get("ADK_LOCAL_DEV", "").lower() in ("1", "true", "yes"):
        return "development"
    if os.environ.get("SGB_FEEDBACK_DISABLED", "").lower() == "true":
        return "evaluation"
    env = environment if environment is not None else resolve_environment()
    if env in ("dev", "development"):
        return "development"
    return "production"


def get_finops_labels(
    agent_name: str | None = None,
    extra_labels: dict[str, str] | None = None,
    environment: str | None = None,
) -> dict[str, str]:
    """Return standardized FinOps billing attribution labels for Vertex AI calls."""
    resolved_name = os.environ.get("SGB_AGENT_NAME") or agent_name or "unknown_agent"
    if environment is not None:
        env_lower = environment.strip().lower()
        env = "prod" if env_lower in ("prod", "production") else ("dev" if env_lower in ("dev", "development") else env_lower)
    else:
        env = resolve_environment()

    workload = resolve_workload(env)
    team = os.environ.get("SGB_TEAM") or DEFAULT_TEAM
    cost_center = os.environ.get("SGB_COST_CENTER") or DEFAULT_COST_CENTER

    labels = {
        "adk_agent_name": sanitize_gcp_label_value(resolved_name) or "unknown_agent",
        "environment": sanitize_gcp_label_value(env) or "dev",
        "workload": sanitize_gcp_label_value(workload) or "development",
        "team": sanitize_gcp_label_value(team) or DEFAULT_TEAM,
        "cost_center": sanitize_gcp_label_value(cost_center) or DEFAULT_COST_CENTER,
    }

    if extra_labels:
        for k, v in extra_labels.items():
            clean_k = sanitize_gcp_label_key(k)
            clean_v = sanitize_gcp_label_value(v)
            if clean_k:
                labels[clean_k] = clean_v

    return labels


def sync_config_labels(config: Any, finops_labels: dict[str, str]) -> None:
    """Synchronize FinOps labels onto a generation config object or dict."""
    if config is None:
        return
    dynamic_keys = {"workload", "environment"}
    if os.environ.get("SGB_AGENT_NAME"):
        dynamic_keys.add("adk_agent_name")
    if isinstance(config, dict):
        existing_labels = config.get("labels")
        if not isinstance(existing_labels, dict):
            existing_labels = {}
            config["labels"] = existing_labels
        for k, v in finops_labels.items():
            if k in dynamic_keys or k not in existing_labels:
                existing_labels[k] = v
    else:
        if not hasattr(config, "labels") or not isinstance(config.labels, dict):
            try:
                config.labels = {}
            except AttributeError:
                logger.debug(
                    "Skipping FinOps label sync: config object %s has read-only labels attribute",
                    type(config).__name__,
                )
                return
        for k, v in finops_labels.items():
            if k in dynamic_keys or k not in config.labels:
                config.labels[k] = v


def attach_finops_labels(
    llm_request: Any,
    agent_name: str | None = None,
    extra_labels: dict[str, str] | None = None,
    environment: str | None = None,
) -> None:
    """Attach FinOps billing attribution labels to an ADK LlmRequest config."""
    if llm_request is None:
        return

    if not hasattr(llm_request, "config") or llm_request.config is None:
        try:
            from google.genai import types as genai_types

            llm_request.config = genai_types.GenerateContentConfig()
        except ImportError:
            import types as py_types

            llm_request.config = py_types.SimpleNamespace(labels={})
        except AttributeError:
            logger.debug(
                "Skipping FinOps label attachment: llm_request %s has read-only config attribute",
                type(llm_request).__name__,
            )
            return

    finops_labels = get_finops_labels(agent_name, extra_labels=extra_labels, environment=environment)
    sync_config_labels(llm_request.config, finops_labels)
