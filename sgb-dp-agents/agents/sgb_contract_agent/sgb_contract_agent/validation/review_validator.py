"""Anti-hallucination checks for Section A/B review rows.

Encodes the invariants from `instructions/contract_review.md`: Type A rows
must be GREEN when the clause is not found, Type B rows must be RED when the
required clause is missing, RED rows need an approver, and `Recht`/`Norm`
may only be cited when a clause was actually found (never for missing
clauses).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ReviewRow:
    nr: str
    status: str
    fundstelle: str = ""
    grundlage: str = "Checkliste"
    norm: str = ""
    condition_type: str = ""
    freigabe: str = ""
    quote: str = ""


@dataclass
class ValidationIssue:
    code: str
    message: str
    nr: str = ""


@dataclass
class ValidationResult:
    ok: bool
    issues: list[ValidationIssue] = field(default_factory=list)

    def format_report(self) -> str:
        if self.ok:
            return "Validation OK: no issues found."
        lines = ["FAILED: review validation issues found."]
        for issue in self.issues:
            prefix = f"[{issue.nr}] " if issue.nr else ""
            lines.append(f"{prefix}{issue.code}: {issue.message}")
        return "\n".join(lines)


import re


def _is_missing_clause(fundstelle: str) -> bool:
    return "not found" in fundstelle.lower()


def validate_section_a_roles(markdown_table: str) -> list[str]:
    """Validate that green rows in a Section A markdown table have a responsible role.

    Args:
        markdown_table: Markdown table string representing Section A.

    Returns:
        List of error message strings for any green row missing a responsible role.
    """
    errors: list[str] = []
    lines = [line.strip() for line in markdown_table.strip().splitlines() if line.strip()]
    table_lines = [line for line in lines if line.startswith("|")]
    if not table_lines:
        return errors

    header_cells = [c.strip() for c in table_lines[0].strip("|").split("|")]
    nr_idx = 0
    status_idx = 3
    role_idx = len(header_cells) - 1

    for idx, cell in enumerate(header_cells):
        cell_lower = cell.lower()
        if "nr" in cell_lower or "no." in cell_lower:
            nr_idx = idx
        elif "status" in cell_lower:
            status_idx = idx
        elif "zuständigkeit" in cell_lower or "freigabe" in cell_lower or "responsible" in cell_lower or "approval" in cell_lower:
            role_idx = idx

    for line in table_lines[1:]:
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not cells or re.match(r"^[-:\s]+$", cells[0]):
            continue

        nr = cells[nr_idx] if nr_idx < len(cells) else ""
        status = cells[status_idx] if status_idx < len(cells) else ""
        role = cells[role_idx] if role_idx < len(cells) else ""

        is_green = "🟢" in status or status.lower() == "green"
        if is_green and (not role or role in ("—", "-", "none", "n/a", "N/A")):
            errors.append(f"Item {nr}: Missing responsible role for GREEN row.")

    return errors


def validate_review_rows(rows: list[ReviewRow]) -> ValidationResult:
    """Validate a list of review rows against the anti-hallucination rules.

    Args:
        rows: Section A/B rows to check.

    Returns:
        ValidationResult with ok=True only if no row violates a rule.
    """
    issues: list[ValidationIssue] = []
    for row in rows:
        if not row.status:
            issues.append(
                ValidationIssue("STATUS_MISSING", "Status is required (green/red).", row.nr)
            )
            continue

        missing_clause = _is_missing_clause(row.fundstelle)

        if row.condition_type == "A" and missing_clause and row.status == "red":
            issues.append(
                ValidationIssue(
                    "TYPE_A_NOT_FOUND_RED",
                    "Type A: clause not found must be GREEN, not RED.",
                    row.nr,
                )
            )
        if row.condition_type == "B" and missing_clause and row.status == "green":
            issues.append(
                ValidationIssue(
                    "TYPE_B_NOT_FOUND_GREEN",
                    "Type B: missing required clause must be RED, not GREEN.",
                    row.nr,
                )
            )
        if row.status.lower() in ("red", "🔴") and (not row.freigabe.strip() or row.freigabe.strip() in ("—", "-", "none", "n/a", "N/A")):
            issues.append(
                ValidationIssue(
                    "APPROVAL_MISSING", "Red row requires an approver in Freigabe.", row.nr
                )
            )
        if row.status.lower() in ("green", "🟢") and (not row.freigabe.strip() or row.freigabe.strip() in ("—", "-", "none", "n/a", "N/A")):
            issues.append(
                ValidationIssue(
                    "RESPONSIBLE_ROLE_MISSING",
                    "Missing responsible role for GREEN row.",
                    row.nr,
                )
            )
        if missing_clause and "Recht" in row.grundlage:
            issues.append(
                ValidationIssue(
                    "RECHT_WITHOUT_CLAUSE",
                    "Grundlage 'Recht' requires a found clause; missing clauses use Checkliste only.",
                    row.nr,
                )
            )
        if missing_clause and row.norm.strip():
            issues.append(
                ValidationIssue(
                    "NORM_WITHOUT_CLAUSE",
                    "Norm citation requires a found clause; leave blank for missing clauses.",
                    row.nr,
                )
            )

    return ValidationResult(ok=not issues, issues=issues)

