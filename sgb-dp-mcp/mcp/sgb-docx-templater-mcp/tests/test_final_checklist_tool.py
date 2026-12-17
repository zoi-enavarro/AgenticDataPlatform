"""Unit tests for the Stage-3 fill_final_checklist_json MCP tool."""

from __future__ import annotations

import json
import os
import re
import sys
import unittest
import zipfile
from pathlib import Path

from docx import Document  # noqa: E402
from docx_templater_mcp import server  # noqa: E402
from docx_templater_mcp.server import _extract_docx_path, fill_final_checklist_json  # noqa: E402


def _payload() -> dict:
    return {
        "output_language": "de",
        "project_info": {
            "topic": "SGB - Interner Prüfbericht",
            "introduction": "Test Contract, BU: PT, Vertragsprüfung",
            "footer": "SGB-SMIT - interner Prüfbericht (vertraulich)",
            "customer": "TestFinal",
            "source_documents": ["Test_Contract.pdf"],
        },
        "section_a": [
            {
                "nr": "1.1",
                "checklistenpunkt": "Test item 1",
                "fundstelle": "Test_Contract.pdf, Clause 1",
                "status": "🟢",
                "grundlage": "Checkliste",
                "norm": "",
                "freigabe": "—",
            },
            {
                "nr": "1.2",
                "checklistenpunkt": "Test item 2",
                "fundstelle": "Test_Contract.pdf, Clause 2",
                "status": "🔴",
                "grundlage": "Checkliste",
                "norm": "",
                "freigabe": "CEO oder CFO",
            },
        ],
    }


class TestFillFinalChecklistJson(unittest.TestCase):
    def test_produces_valid_terminal_docx_with_single_status_column(self) -> None:
        result = fill_final_checklist_json(json.dumps(_payload()))

        self.assertNotIn("Error", result)
        self.assertNotIn("fill_internal_report_section_b_json", result)
        self.assertNotIn("Next:", result)

        # Anchoring to end-of-string broke once the 2026-07-28 negotiation-outcome
        # summary started appending green/red counts after the path line -- search
        # anywhere in the result instead (same pattern used in
        # tests/test_stage2_change_evidence.py).
        final_path = _extract_docx_path(result)
        self.assertTrue(final_path, f"Could not find a .docx path in: {result}")

        try:
            with zipfile.ZipFile(final_path) as zf:
                self.assertIsNone(zf.testzip())

            doc = Document(final_path)
            self.assertEqual(len(doc.tables), 1)
            table = doc.tables[0]
            header_texts = [cell.text.strip() for cell in table.rows[0].cells]
            self.assertEqual(len(header_texts), 7)
            self.assertNotIn("Status (vorher)", header_texts)
            self.assertIn("Status", header_texts)

            row1_texts = [cell.text.strip() for cell in table.rows[1].cells]
            self.assertIn("🟢", row1_texts)
            row2_texts = [cell.text.strip() for cell in table.rows[2].cells]
            self.assertIn("🔴", row2_texts)
        finally:
            if os.path.exists(final_path):
                os.remove(final_path)

    def test_bucket_mode_returns_markdown_link_not_a_bare_url(self) -> None:
        class FakeStorage:
            def __init__(self, bucket_name):
                self.bucket_name = bucket_name

            def upload_file(self, local_path, blob_name):
                pass

            def get_authenticated_url(self, blob_name: str) -> str:
                return f"https://storage.googleapis.com/bucket/{blob_name}?X-Goog-Signature=abc"

        import docx_templater_mcp.storage as storage_mod
        import unittest.mock as mock

        with mock.patch.object(server, "BUCKET_NAME", "test-bucket"), \
                mock.patch.object(storage_mod, "delegated_storage", lambda b, h: FakeStorage(b)):
            result = fill_final_checklist_json(json.dumps(_payload()))

        self.assertNotIn("Error", result)
        self.assertIn("[📥 Finale Checkliste herunterladen (SGB_Internal_Final_", result)
        m = re.search(r"\(https://storage\.googleapis\.com/\S+\)", result)
        self.assertTrue(m, f"Expected a markdown link url in: {result}")
        # The raw URL must only ever appear inside the markdown link parens,
        # never standing alone as plain text (regression: it used to be
        # printed as "Signed Link (expires in 60m):\n<url>").
        self.assertNotIn("Signed Link", result)
        bare_url_count = result.count("https://storage.googleapis.com")
        self.assertEqual(bare_url_count, 1, f"Expected exactly one URL occurrence in: {result}")


if __name__ == "__main__":
    unittest.main()
