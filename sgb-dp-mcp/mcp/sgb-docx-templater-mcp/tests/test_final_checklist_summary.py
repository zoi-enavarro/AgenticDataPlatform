"""Tests for _final_checklist_summary's green/red/pending count line.

Stage 1's checklist Stage column can defer items to Stage 2 (status '⚪'
rows — see agents/sgb_contract_agent's contract_review.md, Stage 1 step 3).
If a Stage 3 closing checklist somehow still carries a '⚪' row, the count
line must call it out explicitly rather than silently omitting it from the
green/red split (which would make the numbers not add up to the stated
total, e.g. '8 green / 15 red (30 items)' when 8+15 != 30).
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from docx_templater_mcp.server import _final_checklist_summary  # noqa: E402


def _section_a(*statuses: str) -> list[dict]:
    return [
        {"nr": str(i + 1), "status": status, "freigabe": "CEO" if status == "🔴" else "—"}
        for i, status in enumerate(statuses)
    ]


def test_english_summary_omits_pending_clause_when_no_pending_rows() -> None:
    summary = _final_checklist_summary(_section_a("🟢", "🔴"), lang="en")
    assert "1 green / 1 red (2 items)" in summary
    assert "not yet evaluated" not in summary


def test_english_summary_states_pending_count_when_present() -> None:
    summary = _final_checklist_summary(_section_a("🟢", "🔴", "⚪"), lang="en")
    assert "1 green / 1 red / 1 not yet evaluated (3 items)" in summary


def test_german_summary_states_pending_count_when_present() -> None:
    summary = _final_checklist_summary(_section_a("🟢", "🔴", "⚪", "⚪"), lang="de")
    assert "1 grün / 1 rot / 2 noch nicht bewertet (4 Punkte)" in summary


def test_pending_rows_excluded_from_approval_breakdown() -> None:
    # '⚪' rows (nr "2" here) have no meaningful freigabe yet — only the
    # red row (nr "1") may be grouped under an approver.
    summary = _final_checklist_summary(_section_a("🔴", "⚪"), lang="en")
    approver_lines = [line for line in summary.splitlines() if line.strip().startswith("- ")]
    assert approver_lines, f"expected an approver breakdown line in: {summary!r}"
    assert any("1" in line for line in approver_lines)
    assert not any("2" in line for line in approver_lines)
