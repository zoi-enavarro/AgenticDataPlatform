"""check_stage1_reports blocks a Stage 1 export that is incomplete or has red rows without an approver."""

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

from sgb_contract_agent.validation.checklist_parser import expected_checklist_nrs  # noqa: E402
from sgb_contract_agent.validation.export_gate import check_stage1_reports  # noqa: E402


def _payload(rows):
    return json.dumps({"output_language": "en", "project_info": {}, "section_a": rows, "section_b": []})


def _green(nr):
    return {"nr": nr, "checklistenpunkt": "x", "fundstelle": "§ 3", "status": "🟢",
            "grundlage": "Checkliste", "norm": "", "freigabe": "Sales Person"}


class TestExportGate(unittest.TestCase):
    def setUp(self):
        nrs, err = expected_checklist_nrs("DT")
        self.assertIsNone(err)
        self.dt_rows = [_green(nr) for nr in nrs]

    def test_complete_valid_payload_passes(self):
        self.assertIsNone(check_stage1_reports(_payload(self.dt_rows), "DT"))

    def test_missing_checklist_item_blocks(self):
        out = check_stage1_reports(_payload(self.dt_rows[1:]), "DT")
        self.assertTrue(out.startswith("Error: export blocked"))
        self.assertIn(f"Missing Nr.: {self.dt_rows[0]['nr']}", out)

    def test_red_row_without_approver_blocks(self):
        rows = list(self.dt_rows)
        rows[0] = dict(rows[0], status="🔴", freigabe="")
        out = check_stage1_reports(_payload(rows), "DT")
        self.assertIn("APPROVAL_MISSING", out)

    def test_unknown_bu_skips_coverage_but_still_checks_rows(self):
        rows = [dict(_green("1.1"), status="🔴", freigabe="-")]
        out = check_stage1_reports(_payload(rows), None)
        self.assertIn("APPROVAL_MISSING", out)
        self.assertNotIn("coverage", out)

    def test_unparsable_or_empty_payload_is_left_to_the_server(self):
        self.assertIsNone(check_stage1_reports("{not json", "DT"))
        self.assertIsNone(check_stage1_reports("{}", "DT"))
        self.assertIsNone(check_stage1_reports('{"section_a": []}', "DT"))

    def test_extra_row_keys_are_ignored(self):
        rows = [dict(r, dokument="a.pdf") for r in self.dt_rows]
        self.assertIsNone(check_stage1_reports(_payload(rows), "DT"))


if __name__ == "__main__":
    unittest.main()
