"""Filename stage token is stamped by tools, not left to the model."""

from __future__ import annotations

import unittest

from docx_templater_mcp.server import (
    _apply_filename_stage,
    _normalize_stage_token,
    _report_filename,
)


class ReportFilenameStageTests(unittest.TestCase):
    def test_normalize_stage_token(self) -> None:
        self.assertEqual(_normalize_stage_token("1"), "1")
        self.assertEqual(_normalize_stage_token(2), "2")
        self.assertEqual(_normalize_stage_token("Stage3"), "3")
        self.assertEqual(_normalize_stage_token("stage 1"), "1")
        self.assertEqual(_normalize_stage_token(""), "")
        self.assertEqual(_normalize_stage_token(None), "")

    def test_apply_filename_stage_overrides_missing(self) -> None:
        pi = _apply_filename_stage({"customer": "e-netz"}, "1")
        self.assertEqual(pi["stage"], "1")
        self.assertEqual(pi["customer"], "e-netz")

    def test_report_filename_includes_stage_and_customer(self) -> None:
        name = _report_filename(
            "SGB_Report",
            {"customer": "e-netz", "stage": "1"},
        )
        self.assertTrue(name.startswith("SGB_Report_Stage1_e-netz_"))
        self.assertTrue(name.endswith(".docx"))

    def test_extract_docx_path_windows_and_unix(self) -> None:
        from docx_templater_mcp.server import _extract_docx_path

        win = _extract_docx_path(
            r"Local file saved at:\nC:\Users\omar\MISC\SGB_Report_Stage1_e-netz_20260820.docx"
        )
        self.assertTrue(win.endswith("SGB_Report_Stage1_e-netz_20260820.docx"))
        unix = _extract_docx_path(
            "Local file saved at:\n/tmp/MISC/SGB_Internal_Stage2_e-netz_20260820.docx"
        )
        self.assertEqual(unix, "/tmp/MISC/SGB_Internal_Stage2_e-netz_20260820.docx")

    def test_report_filename_omits_stage_when_absent(self) -> None:
        name = _report_filename("SGB_Report", {"customer": "e-netz"})
        self.assertTrue(name.startswith("SGB_Report_e-netz_"))
        self.assertNotIn("Stage", name)

    def test_final_prefix_still_gets_stage3(self) -> None:
        pi = _apply_filename_stage({"customer": "e-netz"}, "3")
        name = _report_filename("SGB_Internal_Final", pi)
        self.assertTrue(name.startswith("SGB_Internal_Final_Stage3_e-netz_"))


if __name__ == "__main__":
    unittest.main()
