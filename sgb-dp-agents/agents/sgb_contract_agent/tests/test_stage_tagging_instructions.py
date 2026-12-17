"""Content-level test: contract_review.md states the generic Stage-column
rule (BU-agnostic), Stage 3's leftover-pending-row resolution rule, the
anti-rumination-loop safeguard, and the DT_DIST-consolidated BU table.
"""

from __future__ import annotations

import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_INSTRUCTIONS = _REPO / "sgb_contract_agent" / "instructions" / "contract_review.md"


class TestStageTaggingInstructions(unittest.TestCase):
    def setUp(self) -> None:
        self.text = _INSTRUCTIONS.read_text(encoding="utf-8")

    def test_states_three_stage_categories(self) -> None:
        self.assertIn("Stage 1 + Stage 2", self.text)
        self.assertIn("Stage 2 only", self.text)
        self.assertIn("ask user at Stage 2", self.text)

    def test_defines_pending_status_marker(self) -> None:
        self.assertIn("⚪", self.text)

    def test_status_rule_permits_pending_marker(self) -> None:
        idx = self.text.index("Status: emoji only")
        rule_line = self.text[idx : idx + 250]
        self.assertIn("⚪", rule_line)

    def test_rule_is_keyed_off_the_checklist_stage_column_generically(self) -> None:
        self.assertIn("Stage column", self.text)
        self.assertNotIn("this rule is PT-only", self.text)
        self.assertNotIn("PT only — apply Stage tagging", self.text)

    def test_rule_handles_checklists_with_no_stage_column(self) -> None:
        # LPT.md / DT_DIST.md have no Stage column at all (unlike PT.md) —
        # the instruction must degrade to the Stage 1 + Stage 2 default
        # instead of assuming every checklist has the column.
        idx = self.text.index("Apply the loaded checklist's Stage column")
        section = self.text[idx : idx + 1500]
        self.assertIn("if present", section.lower())
        self.assertIn("column at all", section)

    def test_pt_still_referenced_as_the_concrete_example(self) -> None:
        self.assertIn("PT.md", self.text)

    def test_stage3_resolves_leftover_pending_rows(self) -> None:
        idx = self.text.index("Stage 3 — Finale Checkliste")
        stage3_section = self.text[idx : idx + 6000]
        self.assertIn("⚪", stage3_section)
        self.assertIn("Requires user input", stage3_section)

    def test_greeting_uses_consolidated_dt(self) -> None:
        idx = self.text.index("Opening Greeting")
        greeting_section = self.text[idx : idx + 4000]
        self.assertIn("DT", greeting_section)
        self.assertNotIn("DT-DRY", greeting_section)
        self.assertNotIn("DT_OIL", greeting_section)
        self.assertNotIn("DT_CS", greeting_section)

    def test_greeting_has_a_german_version(self) -> None:
        idx = self.text.index("Opening Greeting")
        greeting_section = self.text[idx : idx + 4000]
        self.assertIn("German version", greeting_section)
        self.assertIn("Willkommen beim SGB Contract Review Agent", greeting_section)
        self.assertIn("Geschäftsbereich", greeting_section)

    def test_approver_ladder_table_uses_consolidated_dt(self) -> None:
        idx = self.text.index('| BU | First tier (GREEN)')
        table = self.text[idx : idx + 700]
        self.assertIn("DT", table)
        self.assertNotIn("DT-OIL", table)
        self.assertNotIn("DT-DRY", table)
        self.assertNotIn("DT-CS", table)


class TestAntiLoopSafeguards(unittest.TestCase):
    def setUp(self) -> None:
        self.text = _INSTRUCTIONS.read_text(encoding="utf-8")

    def test_general_anti_rumination_rule_exists(self) -> None:
        idx = self.text.index("## Stage Detection")
        section = self.text[idx : idx + 2000]
        self.assertIn("without taking an action", section)
        self.assertIn("ask the user", section.lower())

    def test_stage2_handles_missing_previous_report(self) -> None:
        idx = self.text.index("### Required input")
        stage2_input_section = self.text[idx : idx + 3000]
        self.assertIn("no previous report can be found", stage2_input_section)
        self.assertIn("Fallback Rule", stage2_input_section)
        self.assertIn("Initialize Section A from scratch", stage2_input_section)
        self.assertIn("Stage column", stage2_input_section)
        self.assertIn("Stage 1 + Stage 2", stage2_input_section)
        self.assertIn("ask user at Stage 2", stage2_input_section)
        self.assertIn("⚪", stage2_input_section)
        self.assertIn("do NOT ask the user where Stage 1", stage2_input_section)
        self.assertIn("do NOT ask the user for the missing report", stage2_input_section)

    def test_stage2_missing_report_fallback_rejects_contract_pdf_as_substitute(self) -> None:
        idx = self.text.index("no previous report can be found")
        fallback_text = self.text[idx : idx + 1000]
        self.assertIn("not a substitute for the previous report", fallback_text)


if __name__ == "__main__":
    unittest.main()
