"""Shared monitoring library for sgb-dp-agents: user feedback, agent health telemetry and FinOps labels (ADR-011)."""
from .completions import CompletionsOffloader
from .finops_labels import (
    DEFAULT_COST_CENTER,
    DEFAULT_TEAM,
    GCP_LABEL_MAX_LENGTH,
    attach_finops_labels,
    get_finops_labels,
    resolve_environment,
    resolve_workload,
    sanitize_gcp_label_key,
    sanitize_gcp_label_value,
    sync_config_labels,
)
from .plugin import FeedbackPlugin
from .tool import FEEDBACK_INSTRUCTION, make_submit_feedback
from .wrapper import with_feedback

__all__ = [
    "CompletionsOffloader",
    "DEFAULT_COST_CENTER",
    "DEFAULT_TEAM",
    "FEEDBACK_INSTRUCTION",
    "FeedbackPlugin",
    "GCP_LABEL_MAX_LENGTH",
    "attach_finops_labels",
    "get_finops_labels",
    "make_submit_feedback",
    "resolve_environment",
    "resolve_workload",
    "sanitize_gcp_label_key",
    "sanitize_gcp_label_value",
    "sync_config_labels",
    "with_feedback",
]
