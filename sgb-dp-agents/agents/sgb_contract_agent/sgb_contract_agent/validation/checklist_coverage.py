"""Verify that reviewed Section A rows cover every Nr. in a BU checklist."""
from __future__ import annotations

from dataclasses import dataclass, field

from .checklist_parser import expected_checklist_nrs


@dataclass
class CoverageResult:
    ok: bool
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)

    def format_report(self, *, bu_code: str = "") -> str:
        suffix = f" for {bu_code}" if bu_code else ""
        if self.ok:
            return f"Checklist coverage OK{suffix}."
        lines = [f"FAILED: checklist coverage incomplete{suffix}."]
        if self.missing:
            lines.append(f"Missing Nr.: {', '.join(self.missing)}")
        if self.extra:
            lines.append(f"Unexpected Nr. (not in checklist): {', '.join(self.extra)}")
        return "\n".join(lines)


APPROVER_TIER_RANK: dict[str, int] = {
    "sales person": 0,
    "team lead": 1,
    "sales manager": 2,
    "bu manager": 3,
    "general manager": 4,
    "ceo group": 5,
    "legal check": 6,
    "technische leitung der gruppe": 6,
}


def get_approver_rank(freigabe: str) -> int:
    """Return numeric rank for an approver role string (higher rank = higher escalation)."""
    f = freigabe.lower().strip()
    ranks = [rank for role, rank in APPROVER_TIER_RANK.items() if role in f]
    return max(ranks) if ranks else 0



def rollup_parent_rows(rows: list[dict]) -> list[dict]:
    """Roll up child row statuses to parent rows for hierarchical checklist sub-items.

    If any child row is RED, parent status is RED with the highest tier among children.
    If all child rows are GREEN, parent status is GREEN.
    Returns updated list of rows with parent rows updated or created if missing.
    """
    from .checklist_parser import get_parent_nr

    parent_to_children: dict[str, list[dict]] = {}
    row_map: dict[str, dict] = {}
    known_nrs = {str(r.get("nr", "")).strip() for r in rows if r.get("nr")}

    for r in rows:
        nr = str(r.get("nr", "")).strip()
        if not nr:
            continue
        row_map[nr] = dict(r)
        parent = get_parent_nr(nr, known_nrs=known_nrs)
        if parent:
            parent_to_children.setdefault(parent, []).append(r)


    for parent_nr, children in parent_to_children.items():
        if not children:
            continue

        red_children = []
        for c in children:
            st = str(c.get("status", "")).strip().lower()
            if "red" in st or "rot" in st or "🔴" in st:
                red_children.append(c)

        if red_children:
            best_child = max(
                red_children,
                key=lambda c: get_approver_rank(
                    str(c.get("freigabe") or c.get("approver") or "")
                ),
            )
            status = "red"
            freigabe = best_child.get("freigabe") or best_child.get("approver") or ""
        else:
            status = "green"
            freigabe = "Sales Person"

        if parent_nr in row_map:
            row_map[parent_nr]["status"] = status
            if freigabe:
                row_map[parent_nr]["freigabe"] = freigabe
        else:
            row_map[parent_nr] = {
                "nr": parent_nr,
                "status": status,
                "freigabe": freigabe,
                "fundstelle": children[0].get("fundstelle", ""),
                "grundlage": children[0].get("grundlage", "Checkliste"),
                "condition_type": children[0].get("condition_type", "D"),
            }

    return list(row_map.values())


def verify_checklist_coverage(bu_code: str, rows: list[dict]) -> CoverageResult:
    """Check that `rows` (Section A entries) cover every Nr. in the BU checklist.

    Args:
        bu_code: BU registry code (e.g. "LPT").
        rows: list of dicts, each with at least an "nr" key.

    Returns:
        CoverageResult with ok=True only if every expected Nr. is present
        among the rows; missing/extra list any gaps or unexpected values.
    """
    expected, err = expected_checklist_nrs(bu_code)
    if err or expected is None:
        return CoverageResult(ok=False, missing=[], extra=[])
    rolled_rows = rollup_parent_rows(rows)
    present = {str(r.get("nr", "")).strip() for r in rolled_rows}
    missing = [nr for nr in expected if nr not in present]
    extra = sorted(present - set(expected))
    return CoverageResult(ok=not missing, missing=missing, extra=extra)

