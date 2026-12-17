"""Honest readability accounting for order-folder files (never claim "all readable" when files were skipped)."""

from __future__ import annotations

from typing import Iterable

from .models import OrderDocumentArtifact

_UNREADABLE_STATUSES = ("BINARY_UNREADABLE", "SCANNED_IMAGE_ONLY", "BROKEN_CMAP_SUBSET_FONT")
_MAX_REASON_CHARS = 140


def unreadable_reason(art: OrderDocumentArtifact) -> str:
    """Short reason why a file's content is not part of the review."""
    reason = (art.error_message or "").strip()
    if not reason and art.metadata.get("skipped_large_binary"):
        reason = "Datei zu groß für den Inline-Download"
    if not reason and art.document_role == "ignored_out_of_scope":
        reason = art.classification_rationale.strip()
    if not reason and art.extraction_status == "SCANNED_IMAGE_ONLY":
        reason = "Scan ohne Textebene"
    if not reason and art.extraction_status == "BROKEN_CMAP_SUBSET_FONT":
        reason = "Schriftkodierung des PDF defekt, Text nicht auslesbar"
    if not reason:
        reason = "Format wird nicht ausgelesen"
    return reason[:_MAX_REASON_CHARS]


def is_unreadable(art: OrderDocumentArtifact) -> bool:
    """True when the file content could not be read (temp/lock files are noise, not unreadable documents)."""
    return art.extraction_status in _UNREADABLE_STATUSES and art.document_role != "quarantined_temp_lock"


def unreadable_entries(artifacts: Iterable[OrderDocumentArtifact]) -> list[str]:
    """`<path> (<STATUS>) – <reason>` for every unreadable file."""
    return [
        f"{a.relative_path} ({a.extraction_status}) – {unreadable_reason(a)}"
        for a in artifacts
        if is_unreadable(a)
    ]


def capped_files(artifacts: Iterable[OrderDocumentArtifact]) -> list[str]:
    """Files that were only classified by rules because the per-run limit of model checks was used up."""
    return [a.relative_path for a in artifacts if a.metadata.get("classification_capped")]


def readability_summary(artifacts: Iterable[OrderDocumentArtifact]) -> dict:
    """Counts and per-file reasons the model must pass on instead of stating "all documents readable"."""
    items = [a for a in artifacts if a.document_role != "quarantined_temp_lock"]
    unreadable = [a for a in items if is_unreadable(a)]
    return {
        "files_total": len(items),
        "files_readable": len(items) - len(unreadable),
        "files_unreadable": len(unreadable),
        "unreadable_files": [
            {"path": a.relative_path, "status": a.extraction_status, "reason": unreadable_reason(a)}
            for a in unreadable
        ],
        "all_files_readable": bool(items) and not unreadable,
        "classified_by_rules_only_after_ai_limit": capped_files(items),
    }
