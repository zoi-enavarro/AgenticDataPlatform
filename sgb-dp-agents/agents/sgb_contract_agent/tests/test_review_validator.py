"""Tests for review row validation (anti-hallucination rules)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.agent_bootstrap import register_agent_package  # noqa: E402

register_agent_package()

from sgb_contract_agent.validation.review_validator import (  # noqa: E402
    ReviewRow,
    validate_review_rows,
    validate_section_a_roles,
)
from sgb_contract_agent.tools.validate_review_tool import (  # noqa: E402
    validate_review_rows_tool,
)

_NOT_FOUND = "contract.pdf, searched: serial defect -- not found"


class TestReviewValidator(unittest.TestCase):
    def test_green_rows_require_responsible_role(self) -> None:
        sample_table = """
| Nr. | Checklistenpunkt | Fundstelle (Dok. + Ziff.) | Status | Grundlage | Norm | Zuständigkeit / Freigabe |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1.1.1 | Consequential damages | Contract §12.1 | 🟢 | Contract | BGB §280 | Sales Person |
| 1.1.2 | Limitation of liability | Contract §12.2 | 🟢 | Contract | BGB §307 | — |
"""
        errors = validate_section_a_roles(sample_table)
        self.assertEqual(len(errors), 1)
        self.assertIn("1.1.2", errors[0])
        self.assertIn("missing responsible role for green row", errors[0].lower())

    def test_type_a_not_found_must_be_green(self) -> None:

        row = ReviewRow(
            nr="1.5.1",
            status="red",
            fundstelle=_NOT_FOUND,
            grundlage="Checkliste",
            condition_type="A",
        )
        result = validate_review_rows([row])
        self.assertFalse(result.ok)
        self.assertTrue(any(i.code == "TYPE_A_NOT_FOUND_RED" for i in result.issues))

    def test_type_a_not_found_green_ok(self) -> None:
        row = ReviewRow(
            nr="1.5.1",
            status="green",
            fundstelle=_NOT_FOUND,
            grundlage="Checkliste",
            condition_type="A",
            freigabe="Sales Person",
        )
        self.assertTrue(validate_review_rows([row]).ok)

    def test_type_b_not_found_must_be_red(self) -> None:
        row = ReviewRow(
            nr="1.3.4",
            status="green",
            fundstelle="contract.pdf, searched: sole remedy -- not found",
            grundlage="Checkliste",
            condition_type="B",
            freigabe="Sales Person",
        )
        result = validate_review_rows([row])
        self.assertFalse(result.ok)
        self.assertTrue(any(i.code == "TYPE_B_NOT_FOUND_GREEN" for i in result.issues))

    def test_red_row_requires_freigabe(self) -> None:
        row = ReviewRow(
            nr="2.1.3",
            status="red",
            fundstelle="contract.pdf, Clause 8.2",
            grundlage="Checkliste",
            condition_type="A",
        )
        result = validate_review_rows([row])
        self.assertFalse(result.ok)
        self.assertTrue(any(i.code == "APPROVAL_MISSING" for i in result.issues))

    def test_not_found_with_recht_forbidden(self) -> None:
        row = ReviewRow(
            nr="1.1.1",
            status="red",
            fundstelle="contract.pdf, searched: consequential damages -- not found",
            grundlage="Checkliste + Recht",
            norm="UCTA 1977 s.3",
            condition_type="B",
            freigabe="BU Leiter und Geschaeftsfuehrer",
        )
        result = validate_review_rows([row])
        self.assertFalse(result.ok)
        codes = {i.code for i in result.issues}
        self.assertIn("RECHT_WITHOUT_CLAUSE", codes)
        self.assertIn("NORM_WITHOUT_CLAUSE", codes)

    def test_clause_with_recht_and_norm_ok(self) -> None:
        row = ReviewRow(
            nr="1.4.1",
            status="red",
            fundstelle="contract.pdf, Clause 11.1",
            grundlage="Checkliste + Recht",
            norm="UCTA 1977 s.3",
            condition_type="B",
            quote="indemnify ... in full against any liability whatsoever",
            freigabe="Geschaeftsfuehrer",
        )
        self.assertTrue(validate_review_rows([row]).ok)

    def test_missing_status(self) -> None:
        row = ReviewRow(
            nr="2.5.1",
            status="",
            fundstelle="Interne Pruefung (kein Vertragsklauselbezug)",
        )
        result = validate_review_rows([row])
        self.assertFalse(result.ok)
        self.assertTrue(any(i.code == "STATUS_MISSING" for i in result.issues))

    def test_esb_improved_batch(self) -> None:
        good_rows = [
            ReviewRow(
                nr="1.5.1",
                status="green",
                fundstelle="CONDITIONS.pdf, searched: serial defect -- not found",
                grundlage="Checkliste",
                condition_type="A",
                freigabe="Sales Person",
            ),
            ReviewRow(
                nr="1.12.1",
                status="green",
                fundstelle="CONDITIONS.pdf, searched: embargo -- not found",
                grundlage="Checkliste",
                condition_type="A",
                freigabe="Sales Person",
            ),
            ReviewRow(
                nr="1.3.4",
                status="red",
                fundstelle="CONDITIONS.pdf, Clause 6.6",
                grundlage="Checkliste",
                condition_type="B",
                freigabe="Geschaeftsfuehrer",
            ),
        ]
        self.assertTrue(validate_review_rows(good_rows).ok)

    def test_tool_json_interface(self) -> None:
        payload = json.dumps(
            [
                {
                    "nr": "1.16.1",
                    "status": "red",
                    "fundstelle": "x.pdf, searched: consortium -- not found",
                    "grundlage": "Checkliste",
                    "condition_type": "A",
                }
            ]
        )
        out = validate_review_rows_tool(payload)
        self.assertIn("TYPE_A_NOT_FOUND_RED", out)


if __name__ == "__main__":
    unittest.main()
