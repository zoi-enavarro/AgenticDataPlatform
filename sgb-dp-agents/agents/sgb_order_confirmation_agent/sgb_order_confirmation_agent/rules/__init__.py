"""Deterministic rules package for SGB Order Confirmation Agent (DT, Neumark).

All deterministic reconciliation decisions — folder scope filtering, foreign
document quarantine, document precedence resolution, STORNO position handling,
bipartite position matching, tolerance evaluation, and SGB baseline clause
classification — live here and are unit-tested independently of the LLM.
"""

from .contamination_guard import classify_and_filter_artifacts, load_reconciliation_policy
from .document_classifier import (
    classify_document_llm_fallback,
    infer_document_role,
    score_content_fingerprint,
    score_filename_heuristics,
)
from .models import (
    ClassificationResult,
    DocumentRole,
    DocumentSubCategory,
    EscalationCategory,
    ExtractedOrderHeader,
    ExtractedOrderPosition,
    ExtractionQualityStatus,
    InferenceMethod,
    OrderDocumentArtifact,
    ReconciliationFinding,
    ReconciliationReport,
    TrafficLightStatus,
)
from .precedence_resolver import ResolvedOrderPackage, resolve_document_precedence
from .reconciliation_engine import format_pruefbericht_markdown, reconcile_order_package
from .report_renderer import format_pruefbericht_html

__all__ = [
    "ClassificationResult",
    "DocumentRole",
    "DocumentSubCategory",
    "EscalationCategory",
    "ExtractedOrderHeader",
    "ExtractedOrderPosition",
    "ExtractionQualityStatus",
    "InferenceMethod",
    "OrderDocumentArtifact",
    "ReconciliationFinding",
    "ReconciliationReport",
    "ResolvedOrderPackage",
    "TrafficLightStatus",
    "classify_and_filter_artifacts",
    "classify_document_llm_fallback",
    "format_pruefbericht_html",
    "format_pruefbericht_markdown",
    "infer_document_role",
    "load_reconciliation_policy",
    "reconcile_order_package",
    "resolve_document_precedence",
    "score_content_fingerprint",
    "score_filename_heuristics",
]
