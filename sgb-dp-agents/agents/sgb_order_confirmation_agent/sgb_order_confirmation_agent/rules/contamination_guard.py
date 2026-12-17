"""Deterministic folder scope filtering and foreign-order contamination guard."""

from __future__ import annotations

import functools
import re
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import yaml

from .models import DocumentRole, OrderDocumentArtifact

_CLASSIFY_MAX_WORKERS = 10
# Gemini fallback calls per folder inspection; remaining files keep the rule-based result.
_MAX_LLM_FALLBACKS_PER_RUN = 40

_POLICY_PATH = Path(__file__).resolve().parent.parent / "knowledge" / "dt_reconciliation_policy.yaml"

_SAP_ORDER_RE = re.compile(r"\b(212[\s-]?\d{3}[\s-]?\d{3})\b")
_PO_NUMBER_PATTERNS = [
    re.compile(r"\b(BES\d{5,8})\b", re.IGNORECASE),
    re.compile(r"Ihre Bestellung\s+([A-Za-z0-9_./:-]+)", re.IGNORECASE),
    re.compile(r"Bestell(?:-?Nr\.?|nummer|ung)\s*[:.]?\s*([A-Za-z0-9_./-]+)", re.IGNORECASE),
]


@functools.lru_cache(maxsize=1)
def load_reconciliation_policy() -> dict[str, Any]:
    """Load the declarative DT reconciliation policy YAML."""
    with open(_POLICY_PATH, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data if isinstance(data, dict) else {}


def normalize_nfc(text: str) -> str:
    """Normalize Unicode strings to NFC so macOS NFD and OneDrive NFC paths match."""
    return unicodedata.normalize("NFC", text or "")


def extract_sap_order_ids(text: str) -> list[str]:
    """Extract normalized 9-digit SGB SAP order numbers (212xxxxxx) from text or filename."""
    norm_text = normalize_nfc(text)
    found: list[str] = []
    for match in _SAP_ORDER_RE.findall(norm_text):
        digits = re.sub(r"\D", "", match)
        if len(digits) == 9 and digits.startswith("212") and digits not in found:
            found.append(digits)
    return found


def extract_po_numbers(text: str) -> list[str]:
    """Extract candidate customer purchase order numbers from text or filename."""
    norm_text = normalize_nfc(text)
    found: list[str] = []
    for pat in _PO_NUMBER_PATTERNS:
        for match in pat.findall(norm_text):
            cleaned = match.strip(".,:;\"'()[]")
            if len(cleaned) >= 4 and cleaned.lower() not in {"vom", "herr", "frau", "nr", "sbg", "auftrag"}:
                if cleaned not in found:
                    found.append(cleaned)
    return found


def classify_and_filter_artifacts(
    target_order_id: str,
    raw_artifacts: list[OrderDocumentArtifact],
    expected_customer_po: str | None = None,
) -> list[OrderDocumentArtifact]:
    """Classify folder artifacts, enforce subfolder scope, and quarantine foreign documents.

    Uses multi-layered content fingerprinting, filename heuristics, and contamination checks.
    """
    from .document_classifier import infer_document_role

    budget = {"left": _MAX_LLM_FALLBACKS_PER_RUN}
    budget_lock = threading.Lock()

    def _llm_allowed() -> bool:
        with budget_lock:
            if budget["left"] <= 0:
                return False
            budget["left"] -= 1
            return True

    def _classify(art: OrderDocumentArtifact) -> OrderDocumentArtifact:
        # Already classified by `inspect_order_folder_documents` (kept in the session snapshot): do not repeat
        # the rules and the Gemini calls, and keep the result the user saw.
        if art.metadata.get("preclassified"):
            return art.model_copy(
                update={
                    "relative_path": normalize_nfc(art.relative_path),
                    "filename": normalize_nfc(art.filename),
                    "subfolder": normalize_nfc(art.subfolder),
                }
            )
        capped = {"hit": False}

        def _llm_allowed_for_file() -> bool:
            if _llm_allowed():
                return True
            capped["hit"] = True  # wanted a model check, budget used up: say so in the report
            return False

        result = infer_document_role(
            art,
            target_order_id=target_order_id,
            expected_customer_po=expected_customer_po,
            llm_allowed=_llm_allowed_for_file,
        )
        # The model relays `raw_artifacts` between tools and may drop `extracted_text`. Re-classifying such
        # an artifact from its filename alone must never lift a quarantine that the inspection already set.
        keep_quarantine = (
            art.is_quarantined
            and art.document_role == "quarantined_foreign"
            and not art.extracted_text.strip()
            and not result.is_quarantined
        )
        if keep_quarantine:
            result = result.model_copy(
                update={
                    "role": "quarantined_foreign",
                    "is_in_scope": False,
                    "is_quarantined": True,
                    "quarantine_reason": art.quarantine_reason or "Fremdbeleg isoliert (Vorbefund der Ordnerprüfung).",
                    "detected_sap_order_ids": result.detected_sap_order_ids or art.sap_order_ids_found,
                    "detected_customer_pos": result.detected_customer_pos or art.customer_po_numbers_found,
                }
            )
        metadata = {**art.metadata, "classification_capped": True} if capped["hit"] else art.metadata
        return art.model_copy(
            update={
                "metadata": metadata,
                "relative_path": normalize_nfc(art.relative_path),
                "filename": normalize_nfc(art.filename),
                "subfolder": normalize_nfc(art.subfolder),
                "document_role": result.role,
                "sub_category": result.sub_category,
                "confidence": result.confidence,
                "inference_method": result.inference_method,
                "classification_rationale": result.rationale,
                "detected_issuer": result.detected_issuer,
                "detected_doc_type_raw": result.detected_doc_type_raw,
                "sap_order_ids_found": result.detected_sap_order_ids,
                "customer_po_numbers_found": result.detected_customer_pos,
                "is_in_scope": result.is_in_scope,
                "is_quarantined": result.is_quarantined,
                "quarantine_reason": result.quarantine_reason,
            }
        )

    # Low-confidence files may each trigger a Gemini call (several seconds). Run them concurrently,
    # keeping the input order, so a folder with dozens of files does not stall the agent turn.
    if len(raw_artifacts) <= 1:
        processed = [_classify(a) for a in raw_artifacts]
    else:
        with ThreadPoolExecutor(max_workers=_CLASSIFY_MAX_WORKERS) as pool:
            processed = list(pool.map(_classify, raw_artifacts))

    return processed
