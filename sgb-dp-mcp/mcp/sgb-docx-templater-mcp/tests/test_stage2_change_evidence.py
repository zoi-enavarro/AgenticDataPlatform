"""Unit tests for Stage 2's change_evidence anti-fabrication validation
in fill_internal_report_json (docx-templater-mcp)."""

from __future__ import annotations

import json
import os
import re
import sys
import unittest
import zipfile
from pathlib import Path

from docx_templater_mcp.server import (  # noqa: E402
    _extract_docx_path,
    fill_internal_report_json,
)


def _payload(section_a: list) -> dict:
    return {
        "output_language": "en",
        "project_info": {
            "topic": "SGB - Internal Review Report",
            "introduction": "Test Contract, BU: PT, Follow-up Review",
            "footer": "SGB-SMIT - internal review report (confidential)",
            "customer": "TestNego",
            "source_documents": ["Test_Contract_v2.pdf"],
        },
        "iteration": 2,
        "section_a": section_a,
        "section_b": [],
        "section_c": [
            {
                "nr": "1.1", "checklistenpunkt": "Test item", "fundstelle": "Old fundstelle",
                "status": "🔴", "grundlage": "Checkliste", "norm": "", "freigabe": "CEO",
            }
        ],
    }


def _cleanup(result: str) -> None:
    path = _extract_docx_path(result)
    if path and os.path.exists(path):
        os.remove(path)


class TestChangeEvidenceValidation(unittest.TestCase):
    def test_rejects_flip_with_missing_change_evidence(self) -> None:
        result = fill_internal_report_json(json.dumps(_payload([
            {
                "nr": "1.1", "checklistenpunkt": "Test item",
                "fundstelle": "Test_Contract_v2.pdf, Clause 3",
                "status_initial": "🔴", "status": "🟢",
                "grundlage": "Checkliste", "freigabe": "—",
            }
        ])))
        self.assertIn("Error", result)
        self.assertIn("change_evidence", result)
        self.assertIn("1.1", result)
        _cleanup(result)

    def test_rejects_flip_with_change_evidence_repeating_fundstelle(self) -> None:
        result = fill_internal_report_json(json.dumps(_payload([
            {
                "nr": "1.1", "checklistenpunkt": "Test item",
                "fundstelle": "Test_Contract_v2.pdf, Clause 3",
                "status_initial": "🔴", "status": "🟢",
                "grundlage": "Checkliste", "freigabe": "—",
                "change_evidence": "Test_Contract_v2.pdf, Clause 3",
            }
        ])))
        self.assertIn("Error", result)
        self.assertIn("change_evidence", result)
        _cleanup(result)

    def test_accepts_flip_with_distinct_change_evidence(self) -> None:
        result = fill_internal_report_json(json.dumps(_payload([
            {
                "nr": "1.1", "checklistenpunkt": "Test item",
                "fundstelle": "Test_Contract_v2.pdf, Clause 3",
                "status_initial": "🔴", "status": "🟢",
                "grundlage": "Checkliste", "freigabe": "—",
                "change_evidence": "Clause 3 now caps liability at 100% of unit price.",
            }
        ])))
        self.assertNotIn("Error", result)
        path = _extract_docx_path(result)
        self.assertTrue(path, f"Could not find a .docx path in: {result}")
        self.assertIn("Stage2", os.path.basename(path))
        try:
            with zipfile.ZipFile(path) as zf:
                self.assertIsNone(zf.testzip())
        finally:
            if os.path.exists(path):
                os.remove(path)

    def test_no_flip_does_not_require_change_evidence(self) -> None:
        result = fill_internal_report_json(json.dumps(_payload([
            {
                "nr": "1.1", "checklistenpunkt": "Test item", "fundstelle": "Old fundstelle",
                "status_initial": "🔴", "status": "🔴",
                "grundlage": "Checkliste", "freigabe": "CEO",
            }
        ])))
        self.assertNotIn("Error", result)
        _cleanup(result)


if __name__ == "__main__":
    unittest.main()
