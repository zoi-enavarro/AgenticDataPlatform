"""Decisions with deterministic outcomes: label extraction, stage tagging, and review rules."""
from ..report_labels import (
    determine_stage,
    extract_report_labels,
    generate_report_filename,
    validate_stage_labels,
)
from .escalation_engine import evaluate_walter_escalation
from .guarantee_rules import evaluate_guarantee, evaluate_guarantee_policy
from .insurance_rules import evaluate_insurance, evaluate_insurance_policy

__all__ = [
    "determine_stage",
    "extract_report_labels",
    "generate_report_filename",
    "validate_stage_labels",
    "evaluate_walter_escalation",
    "evaluate_guarantee",
    "evaluate_guarantee_policy",
    "evaluate_insurance",
    "evaluate_insurance_policy",
]

