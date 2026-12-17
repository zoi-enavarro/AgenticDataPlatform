"""Hand the folder inspection from `inspect_order_folder_documents` to `reconcile_order_confirmation` in code.

Without this, the model has to copy up to dozens of documents (with their full text) from one tool result into the
next call. It truncates them: the report then rests on a handful of files and says "1 out of scope" for a folder
of 41. The compact snapshot (classification result per file, no text) is kept in the session state instead, and the
reconciliation uses it as the authoritative document list.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from ..rules.header_hints import extract_header_hints, payment_days_in_documents
from ..rules.models import OrderDocumentArtifact

logger = logging.getLogger(__name__)

_STATE_PREFIX = "order_inspection:"


def _key(order_id: str) -> str:
    return f"{_STATE_PREFIX}{order_id.strip()}"


def remember_inspection(tool_context: Any, order_id: str, inspection_json: str) -> None:
    """Store a compact snapshot (no extracted text) of an inspection result in the session state."""
    if tool_context is None or not hasattr(tool_context, "state"):
        return
    try:
        data = json.loads(inspection_json)
        artifacts = data.get("artifacts")
        if not isinstance(artifacts, list):
            return
        compact = []
        for art in artifacts:
            if not isinstance(art, dict):
                continue
            slim = {k: v for k, v in art.items() if k != "extracted_text"}
            slim["metadata"] = {**(art.get("metadata") or {}), "preclassified": True}
            compact.append(slim)
        # Header values read from the full text now, because the snapshot keeps no text.
        full = [OrderDocumentArtifact.model_validate(a) for a in artifacts if isinstance(a, dict)]
        hints = extract_header_hints(full)
        tool_context.state[_key(order_id)] = {
            "artifacts": compact,
            "detected_price_escalation": data.get("detected_price_escalation") or {},
            "header_hints": hints,
            "payment_days": payment_days_in_documents(full),
        }
    except Exception as exc:  # the snapshot is an optimisation; never fail the inspection because of it
        logger.warning("Could not remember inspection of %s: %s", order_id, exc)


def recall_inspection(tool_context: Any, order_id: str) -> dict[str, Any] | None:
    """Return the snapshot stored by `remember_inspection`, or None."""
    if tool_context is None or not hasattr(tool_context, "state"):
        return None
    try:
        snap = tool_context.state.get(_key(order_id))
    except Exception:
        return None
    return snap if isinstance(snap, dict) and isinstance(snap.get("artifacts"), list) else None


def merge_with_snapshot(
    relayed: list[dict[str, Any]], snapshot: dict[str, Any] | None
) -> list[dict[str, Any]]:
    """Snapshot artifacts win (classification is not repeated); relayed text is kept; unknown relayed files are added."""
    if not snapshot:
        return relayed
    relayed_by_path = {str(a.get("relative_path")): a for a in relayed if isinstance(a, dict)}
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for snap_art in snapshot["artifacts"]:
        path = str(snap_art.get("relative_path"))
        seen.add(path)
        text = (relayed_by_path.get(path) or {}).get("extracted_text") or ""
        merged.append({**snap_art, "extracted_text": text} if text else dict(snap_art))
    merged.extend(a for path, a in relayed_by_path.items() if path not in seen)
    return merged
