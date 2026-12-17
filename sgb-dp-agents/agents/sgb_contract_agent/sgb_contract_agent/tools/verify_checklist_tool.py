"""Tool: verify_checklist_coverage_tool — confirms Section A covers every Nr."""
from __future__ import annotations

import json

from ..validation.checklist_coverage import verify_checklist_coverage


def verify_checklist_coverage_tool(bu_code: str, rows_json: str) -> str:
    """Verify that reviewed rows cover every checklist Nr. for the given BU.

    Call after building Section A, before exporting reports.

    Args:
        bu_code: BU registry code (e.g. "LPT").
        rows_json: JSON array of row objects, each with at least an "nr" key.

    Returns:
        A human-readable report. Contains "FAILED" and lists any missing
        Nr. if coverage is incomplete.
    """
    rows = json.loads(rows_json)
    result = verify_checklist_coverage(bu_code, rows)
    return result.format_report(bu_code=bu_code)
