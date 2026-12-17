"""Tests for checklist Nr. coverage verification."""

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

from sgb_contract_agent.validation.checklist_coverage import verify_checklist_coverage  # noqa: E402
from sgb_contract_agent.validation.checklist_parser import (  # noqa: E402
    expected_checklist_nrs,
    parse_checklist_nrs,
    parse_checklist_stages,
)

_CHECKLISTS = _REPO / "sgb_contract_agent" / "knowledge" / "checklists"
from sgb_contract_agent.tools.verify_checklist_tool import (  # noqa: E402
    verify_checklist_coverage_tool,
)


class TestChecklistParser(unittest.TestCase):
    def test_lpt_has_expected_rows(self) -> None:
        nrs, err = expected_checklist_nrs("LPT")
        self.assertIsNone(err)
        self.assertGreaterEqual(len(nrs), 50)
        self.assertIn("1.2.4", nrs)
        self.assertIn("2.13", nrs)

    def test_dt_has_expected_rows(self) -> None:
        nrs, err = expected_checklist_nrs("DT")
        self.assertIsNone(err)
        expected_nrs = [
            "1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.8", "1.9", "1.10", "1.11",
            "2.1", "2.2", "2.3", "2.4", "2.5", "2.6", "2.7", "2.8", "2.9", "2.10", "2.11", "2.13",
        ]
        self.assertEqual(nrs, expected_nrs)
        self.assertEqual(len(nrs), 22)

        # Backward compatibility alias test: DT_DIST must resolve identically
        nrs_alias, err_alias = expected_checklist_nrs("DT_DIST")
        self.assertIsNone(err_alias)
        self.assertEqual(nrs_alias, expected_nrs)

    def test_parse_unique_from_markdown(self) -> None:
        md = "| Nr. | Q |\n|-----|---|\n| 1.1 | a |\n| 1.2.1 | b |\n| 1.2.1 | dup |\n"
        self.assertEqual(parse_checklist_nrs(md), ["1.1", "1.2.1"])

    def test_parse_hierarchical_nrs(self) -> None:
        md = """
| Nr. | Frage |
| :--- | :--- |
| **1.1.6** | Gewährleistung |
| **1.1.6.1** | Gewährleistungsdauer |
| **1.1.6.2** | Klares Start- und Enddatum |
| **1.2.2** | Technische Komplexität |
| **1.2.2.1** | Technisch hochkomplexes Produkt |
| **1.2.2.2** | Kurzschlussprüfung benötigt |
"""
        nrs = parse_checklist_nrs(md)
        self.assertIn("1.1.6", nrs)
        self.assertIn("1.1.6.1", nrs)
        self.assertIn("1.1.6.2", nrs)
        self.assertIn("1.2.2", nrs)
        self.assertIn("1.2.2.1", nrs)
        self.assertIn("1.2.2.2", nrs)

    def test_pt_checklist_contains_walter_sub_items(self) -> None:
        nrs, err = expected_checklist_nrs("PT")
        self.assertIsNone(err)
        self.assertIsNotNone(nrs)
        # Walter's sub-questions: 1.1.6.1-8, 1.2.2.1-4, 1.2.9.1-2
        for sub in [f"1.1.6.{i}" for i in range(1, 9)]:
            self.assertIn(sub, nrs, f"Expected {sub} in PT checklist")
        for sub in [f"1.2.2.{i}" for i in range(1, 5)]:
            self.assertIn(sub, nrs, f"Expected {sub} in PT checklist")
        for sub in ["1.2.9.1", "1.2.9.2"]:
            self.assertIn(sub, nrs, f"Expected {sub} in PT checklist")

    def test_clean_nr_edge_cases(self) -> None:
        from sgb_contract_agent.validation.checklist_parser import clean_nr
        self.assertEqual(clean_nr("**1.1.6**"), "1.1.6")
        self.assertEqual(clean_nr("🟧 1.1.6"), "1.1.6")
        self.assertEqual(clean_nr("**🟧 1.1.6**"), "1.1.6")
        self.assertEqual(clean_nr("🟧 **1.1.6**"), "1.1.6")

    def test_get_parent_nr(self) -> None:
        from sgb_contract_agent.validation.checklist_parser import get_parent_nr
        self.assertEqual(get_parent_nr("1.1.6.1"), "1.1.6")
        self.assertEqual(get_parent_nr("1.2.2.4"), "1.2.2")
        self.assertEqual(get_parent_nr("1.2.9.2"), "1.2.9")
        self.assertIsNone(get_parent_nr("1.1.6"))
        self.assertIsNone(get_parent_nr("1.1"))
        # Test with known_nrs
        known = {"2.1", "2.1.1", "1.1.6", "1.1.6.1"}
        self.assertEqual(get_parent_nr("2.1.1", known_nrs=known), "2.1")
        self.assertEqual(get_parent_nr("1.1.6.1", known_nrs=known), "1.1.6")

    def test_parse_hierarchical_checklist(self) -> None:
        from sgb_contract_agent.validation.checklist_parser import parse_hierarchical_checklist
        md = """
| Nr. | Frage |
| :--- | :--- |
| 1.1.1 | Item 1 |
| **1.1.6** | Gewährleistung |
| **1.1.6.1** | Gewährleistungsdauer |
| **1.1.6.2** | Klares Start- und Enddatum |
"""
        h = parse_hierarchical_checklist(md)
        self.assertEqual(h.get("1.1.1"), [])
        self.assertEqual(h.get("1.1.6"), ["1.1.6.1", "1.1.6.2"])


class TestChecklistCoverage(unittest.TestCase):
    def test_get_approver_rank_multi_role(self) -> None:
        from sgb_contract_agent.validation.checklist_coverage import get_approver_rank
        self.assertEqual(get_approver_rank("Sales Person"), 0)
        self.assertEqual(get_approver_rank("Sales Person / Sales Manager"), 2)
        self.assertEqual(get_approver_rank("Ja (Sales Person) / Nein (CEO Group)"), 5)

    def test_rollup_child_statuses(self) -> None:
        from sgb_contract_agent.validation.checklist_coverage import rollup_parent_rows
        rows = [
            {"nr": "1.1.6.1", "status": "green", "freigabe": "Sales Person"},
            {"nr": "1.1.6.2", "status": "red", "freigabe": "Sales Manager"},
            {"nr": "1.1.6.3", "status": "red", "freigabe": "CEO Group"},
        ]
        rolled = rollup_parent_rows(rows)
        parent_row = next((r for r in rolled if r["nr"] == "1.1.6"), None)
        self.assertIsNotNone(parent_row)
        self.assertEqual(parent_row["status"], "red")
        self.assertEqual(parent_row["freigabe"], "CEO Group")



    def test_full_lpt_subset_ok(self) -> None:
        expected, _ = expected_checklist_nrs("LPT")
        rows = [
            {
                "nr": nr,
                "status": "green",
                "fundstelle": "Interne Pruefung (kein Vertragsklauselbezug)",
                "grundlage": "Checkliste",
                "norm": "",
                "condition_type": "D",
            }
            for nr in expected
        ]
        result = verify_checklist_coverage("LPT", rows)
        self.assertTrue(result.ok, result.format_report(bu_code="LPT"))

    def test_full_dt_subset_ok(self) -> None:
        expected, err = expected_checklist_nrs("DT")
        self.assertIsNone(err)
        self.assertIsNotNone(expected)
        rows = [
            {
                "nr": nr,
                "status": "green",
                "fundstelle": "Interne Pruefung (kein Vertragsklauselbezug)",
                "grundlage": "Checkliste",
                "norm": "",
                "condition_type": "D",
            }
            for nr in expected
        ]
        result = verify_checklist_coverage("DT", rows)
        self.assertTrue(result.ok, result.format_report(bu_code="DT"))

    def test_missing_nr_fails(self) -> None:
        rows = [
            {
                "nr": "1.1",
                "status": "green",
                "fundstelle": "x.pdf, Clause 1",
                "grundlage": "Checkliste",
                "condition_type": "A",
            }
        ]
        result = verify_checklist_coverage("LPT", rows)
        self.assertFalse(result.ok)
        self.assertTrue(result.missing)

    def test_tool_interface(self) -> None:
        expected, _ = expected_checklist_nrs("LPT")
        payload = json.dumps([{"nr": expected[0], "status": "green"}])
        out = verify_checklist_coverage_tool("LPT", payload)
        self.assertIn("FAILED", out)
        self.assertIn("Missing", out)


class TestParseChecklistStages(unittest.TestCase):
    """PT.md carries a real Stage column (Stage 1 + Stage 2 / Stage 2 only /
    ask user at Stage 2); LPT.md and DT_DIST.md carry none. Both shapes must
    be handled without raising."""

    def test_pt_has_a_mix_of_all_three_stage_values(self) -> None:
        markdown = (_CHECKLISTS / "PT.md").read_text(encoding="utf-8")
        stages = parse_checklist_stages(markdown)
        self.assertTrue(stages, "expected PT.md to carry a Stage column")
        values = set(stages.values())
        self.assertIn("Stage 1 + Stage 2", values)
        self.assertTrue(
            any("Stage 2 only" in v for v in values)
            or any("ask user at Stage 2" in v for v in values),
            f"expected at least one deferred-to-Stage-2 value among {values}",
        )

    def test_lpt_and_dt_have_no_stage_column(self) -> None:
        for bu in ("LPT", "DT"):
            markdown = (_CHECKLISTS / f"{bu}.md").read_text(encoding="utf-8")
            self.assertEqual(
                parse_checklist_stages(markdown),
                {},
                f"{bu}.md unexpectedly has a Stage column — update the "
                "Stage-1-required-flow instruction if this checklist now "
                "distinguishes Stage 1 vs Stage 2 items",
            )

    def test_every_pt_nr_with_a_stage_value_is_a_real_checklist_nr(self) -> None:
        markdown = (_CHECKLISTS / "PT.md").read_text(encoding="utf-8")
        nrs = set(parse_checklist_nrs(markdown))
        stages = parse_checklist_stages(markdown)
        for nr in stages:
            self.assertIn(nr, nrs, f"Stage column referenced unknown Nr. {nr!r}")


if __name__ == "__main__":
    unittest.main()
