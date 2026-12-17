"""Content-level tests for the checklist ambiguity-reduction pass.

Covers checklist ambiguity reduction design.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

_CHECKLISTS = _REPO / "sgb_contract_agent" / "knowledge" / "checklists"


def _pt_reference_section() -> str:
    text = (_CHECKLISTS / "PT.md").read_text(encoding="utf-8")
    start = text.index("## RED Condition Reference")
    end = text.index("## Possible Risks")
    return text[start:end]


class TestPTReferenceCoversAmbiguousItems(unittest.TestCase):
    def test_covers_new_items(self) -> None:
        section = _pt_reference_section()
        for nr in ("1.1.3", "1.1.5", "1.1.9", "1.1.11", "1.2.12", "1.2.13"):
            self.assertIn(nr, section, f"{nr} missing from PT.md RED Condition Reference")

    def test_has_multi_question_rule(self) -> None:
        section = _pt_reference_section()
        self.assertIn("Multi-question items", section)

    def test_1_2_4_covers_milestone_date_subquestion(self) -> None:
        section = _pt_reference_section()
        self.assertIn("1.2.4", section)
        self.assertIn("latest", section.lower())

    def test_has_1_2_5_clarifying_note_and_flagged_gaps_list(self) -> None:
        # 2026 source update: 1.2.10 gained an explicit GREEN branch ("Always
        # -> Sales Person") and is no longer ambiguous, so it no longer carries
        # its own note. 1.2.5 is still flagged (no GREEN branch at all), now
        # via an inline "**Note:**" on its row plus the reference section's
        # "Flagged gaps" list.
        section = _pt_reference_section()
        self.assertIn("1.2.5", section)
        self.assertIn("Note:", section)
        self.assertIn("Flagged gaps", section)
        for nr in ("1.1.2", "1.2.5", "1.2.9", "1.2.12", "1.2.13", "1.2.14"):
            self.assertIn(nr, section, f"{nr} missing from the flagged-gaps list")

    def test_1_1_9_warns_against_generalizing_incoterms(self) -> None:
        # 2026 source update: instead of a prose warning, the checklist now
        # enforces this by making the RED trigger an exact-match condition
        # ("Incoterm = exactly \"DDP\"") so no other Incoterm can be read as
        # triggering it.
        section = _pt_reference_section()
        self.assertIn('exactly "DDP"', section)




if __name__ == "__main__":
    unittest.main()
