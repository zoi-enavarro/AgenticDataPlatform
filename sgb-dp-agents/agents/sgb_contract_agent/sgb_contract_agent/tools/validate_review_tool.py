"""Tool: validate_review_rows_tool — anti-hallucination checks for Section A/B rows."""
from __future__ import annotations

import json

from ..validation.review_validator import ReviewRow, validate_review_rows


def validate_review_rows_tool(rows_json: str) -> str:
    """Validate review rows against the anti-hallucination rules before export.

    Args:
        rows_json: JSON array of row objects (nr, status, fundstelle,
            grundlage, norm, condition_type, freigabe, quote).

    Returns:
        A human-readable report. Contains issue codes (e.g.
        "TYPE_A_NOT_FOUND_RED") when validation fails.
    """
    raw_rows = json.loads(rows_json)
    rows = [ReviewRow(**r) for r in raw_rows]
    result = validate_review_rows(rows)
    return result.format_report()
