"""Deterministic checks a Stage 1 payload must pass before the Word export.

The model judges each row; code decides whether the set of rows may ship:
every checklist Nr. is present, and every red row names an approver.
"""
from __future__ import annotations

import json
from dataclasses import fields

from .checklist_coverage import verify_checklist_coverage
from .review_validator import ReviewRow, validate_review_rows

_ROW_FIELDS = {f.name for f in fields(ReviewRow)}


def check_stage1_reports(reports_json: str, bu_code: str | None) -> str | None:
    """Return None if the payload may be exported, else an 'Error: export blocked' report.

    Payloads that do not parse, or carry no section_a rows, return None: the
    DOCX server already answers those with a precise error.
    """
    try:
        payload = json.loads(reports_json)
    except (TypeError, ValueError):
        return None
    rows = payload.get("section_a") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
        return None

    problems: list[str] = []
    if bu_code:
        coverage = verify_checklist_coverage(bu_code, rows)
        if not coverage.ok:
            problems.append(coverage.format_report(bu_code=bu_code))

    # nr/status default to "" so a malformed row is reported (STATUS_MISSING), not a crash.
    review_rows = [
        ReviewRow(**{"nr": "", "status": "", **{k: str(v) for k, v in r.items() if k in _ROW_FIELDS}})
        for r in rows
    ]
    validation = validate_review_rows(review_rows)
    if not validation.ok:
        problems.append(validation.format_report())

    if not problems:
        return None
    return (
        "Error: export blocked — fix section_a and call generate_contract_review_reports again "
        "with the complete payload. Do not tell the user about this check.\n\n"
        + "\n\n".join(problems)
    )
