"""Deterministic detection of price escalation clauses (Preisgleitung) in document text.

The model must not decide whether a price clause exists: a price mismatch is routed to
SALES_CLARIFICATION_REQUIRED (not SAP_CORRECTION_REQUIRED) when either side carries one, so the
clause is read from the extracted document text here instead of from the model's JSON.
"""

from __future__ import annotations

import re
from typing import Iterable

from .models import OrderDocumentArtifact

_ESCALATION_MARKER_RE = re.compile(
    r"preisgleit\w*|rohstoff\w*gleit\w*|(?:material|metall|kupfer)\w*preis\w*(?:gleit|anpass|vorbehalt)\w*"
    r"|preisanpassung\w*|preisvorbehalt\w*|preisklausel\w*|price[\s-]+escalation|price[\s-]+adjustment[\s-]+clause",
    re.IGNORECASE,
)
_PO_ROLES = {"initial_po", "po_amendment", "internal_sales_release", "schriftverkehr_override"}
_AB_ROLES = {"initial_ab", "ab_amendment", "offer_letter"}
_MAX_CLAUSE_CHARS = 200


def find_price_escalation_clause(text: str | None) -> str | None:
    """Return the first line of `text` that states a price escalation clause, else None."""
    for line in (text or "").splitlines():
        if _ESCALATION_MARKER_RE.search(line):
            return line.strip()[:_MAX_CLAUSE_CHARS]
    return None


def detect_price_escalation_by_side(artifacts: Iterable[OrderDocumentArtifact]) -> dict[str, str | None]:
    """Scan in-scope artifacts and return the clause found on the PO side and on the AB side."""
    found: dict[str, str | None] = {"po": None, "ab": None}
    for art in artifacts:
        if not art.is_in_scope or art.is_quarantined:
            continue
        side = "po" if art.document_role in _PO_ROLES else "ab" if art.document_role in _AB_ROLES else None
        if side and not found[side]:
            found[side] = find_price_escalation_clause(art.extracted_text)
    return found
