"""Regression tests for docx_report_tool parsing — the Section C / Section A
header-collision bug that corrupted multi-iteration Stage-2 re-parsing, and
the new iteration-number extraction."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.agent_bootstrap import register_agent_package  # noqa: E402

register_agent_package()

from docx import Document  # noqa: E402
from sgb_contract_agent.report_labels import _INTERNAL_LABELS  # noqa: E402
from sgb_contract_agent.tools.docx_report_tool import (  # noqa: E402
    format_parsed_report_markdown,
    parse_internal_report_docx,
)


_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_STAGE2_FIXTURES = {
    "Test Contract, BU: LPT, Contract Review": "default",
    "Test Contract, BU: LPT, Contract Review, Contract value: ~€1-5M, Quantity: 2 units": "value_and_quantity",
    "Test Contract, BU: LPT, Contract Review, Quantity: 5 units": "quantity_only",
    "Test Contract, BU: LPT, Contract Review, Contract value: ~€1-5M": "value_only",
}


def _build_stage2_report(
    tmp_dir: Path,
    introduction: str = "Test Contract, BU: LPT, Contract Review",
) -> Path:
    """A real 3-section (Section A v2 + B + C) Stage-2 internal report,
    rendered by sgb-dp-mcp's DocxEngine and checked in under fixtures/
    (Liability cap 1.1: status_initial 🔴 -> status 🟢, iteration 2)."""
    target = tmp_dir / "SGB_Internal_Test_draft.docx"
    shutil.copy(_FIXTURES / f"stage2_internal_report_{_STAGE2_FIXTURES[introduction]}.docx", target)
    return target


def _build_header_only_fallback_report(tmp_dir: Path) -> Path:
    """Build a document with recognizable v1 Section A column headers but with
    NO recognizable preceding section-heading paragraph (just unrelated,
    garbled text), so heading-based identification
    (`_identify_section_by_heading`) must fail and parsing must fall back to
    the old header-only matching (`_identify_table`)."""
    doc = Document()
    doc.add_paragraph("SGB - Internal Review Report")
    doc.add_paragraph("Test Contract, BU: LPT, Contract Review")
    doc.add_paragraph("xk4931 qzrt // not a recognized section heading")

    headers = _INTERNAL_LABELS["en"]["sec_a_headers"]
    table = doc.add_table(rows=2, cols=len(headers))
    for idx, text in enumerate(headers):
        table.rows[0].cells[idx].text = text
    row_values = [
        "1.1",
        "Liability cap",
        "Contract.pdf, Clause 11",
        "🟢",
        "Checkliste",
        "",
        "—",
    ]
    for idx, text in enumerate(row_values):
        table.rows[1].cells[idx].text = text

    report_path = tmp_dir / "legacy_no_heading_report.docx"
    doc.save(str(report_path))
    return report_path


class TestHeaderOnlyFallbackIdentification(unittest.TestCase):
    def test_table_with_v1_headers_but_no_matching_heading_uses_header_fallback(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_path = _build_header_only_fallback_report(Path(tmp))
            parsed = parse_internal_report_docx(report_path)

        self.assertTrue(parsed["matched"])
        self.assertEqual(parsed["output_language"], "en")
        self.assertEqual(len(parsed["section_a"]), 1)
        self.assertEqual(parsed["section_a"][0]["nr"], "1.1")
        self.assertEqual(parsed["section_a"][0]["checklistenpunkt"], "Liability cap")
        self.assertEqual(
            parsed["section_a"][0]["fundstelle"], "Contract.pdf, Clause 11"
        )
        self.assertEqual(parsed["section_a"][0]["status"], "🟢")


class TestSectionCHeaderCollisionFix(unittest.TestCase):
    def test_reparsing_stage2_report_keeps_current_status_not_stale_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_path = _build_stage2_report(Path(tmp))
            parsed = parse_internal_report_docx(report_path)

        self.assertTrue(parsed["matched"])
        self.assertEqual(len(parsed["section_a"]), 1)
        # Pre-fix bug: section_a would be silently overwritten by Section C's
        # stale snapshot (status "🔴", fundstelle "OldContract.pdf, Clause 9").
        self.assertEqual(parsed["section_a"][0]["status"], "🟢")
        self.assertEqual(parsed["section_a"][0]["fundstelle"], "Contract.pdf, Clause 11")
        self.assertEqual(parsed["section_a"][0]["status_initial"], "🔴")

        self.assertEqual(len(parsed["section_c"]), 1)
        self.assertEqual(parsed["section_c"][0]["status"], "🔴")
        self.assertEqual(parsed["section_c"][0]["fundstelle"], "OldContract.pdf, Clause 9")

    def test_iteration_marker_is_extracted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_path = _build_stage2_report(Path(tmp))
            parsed = parse_internal_report_docx(report_path)
        self.assertEqual(parsed["iteration"], 2)

    def test_missing_file_returns_consistent_shape(self) -> None:
        parsed = parse_internal_report_docx("/nonexistent/path.docx")
        self.assertFalse(parsed["matched"])
        self.assertEqual(parsed["section_c"], [])
        self.assertIsNone(parsed["iteration"])

    def test_markdown_includes_iteration_and_section_c(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_path = _build_stage2_report(Path(tmp))
            parsed = parse_internal_report_docx(report_path)
        markdown = format_parsed_report_markdown(parsed, source_name="test.docx")
        self.assertIn("Iteration: 2", markdown)
        self.assertIn("Section C", markdown)
        self.assertIn("OldContract.pdf, Clause 9", markdown)


class TestContractValueQuantityDetection(unittest.TestCase):
    def test_both_fields_present_are_detected_and_surfaced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_path = _build_stage2_report(
                Path(tmp),
                introduction=(
                    "Test Contract, BU: LPT, Contract Review, "
                    "Contract value: ~€1-5M, Quantity: 2 units"
                ),
            )
            parsed = parse_internal_report_docx(report_path)

        self.assertEqual(parsed["contract_value"], "~€1-5M")
        self.assertEqual(parsed["quantity"], "2 units")

        markdown = format_parsed_report_markdown(parsed, source_name="test.docx")
        self.assertIn("Detected Contract value: ~€1-5M", markdown)
        self.assertIn("Detected Quantity: 2 units", markdown)

    def test_missing_fields_fall_back_to_ask_user_placeholder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Default introduction has neither field.
            report_path = _build_stage2_report(Path(tmp))
            parsed = parse_internal_report_docx(report_path)

        self.assertEqual(parsed["contract_value"], "")
        self.assertEqual(parsed["quantity"], "")

        markdown = format_parsed_report_markdown(parsed, source_name="test.docx")
        self.assertIn("Detected Contract value: (not found — ask user)", markdown)
        self.assertIn("Detected Quantity: (not found — ask user)", markdown)

    def test_only_quantity_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_path = _build_stage2_report(
                Path(tmp),
                introduction="Test Contract, BU: LPT, Contract Review, Quantity: 5 units",
            )
            parsed = parse_internal_report_docx(report_path)

        self.assertEqual(parsed["contract_value"], "")
        self.assertEqual(parsed["quantity"], "5 units")

    def test_only_contract_value_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_path = _build_stage2_report(
                Path(tmp),
                introduction="Test Contract, BU: LPT, Contract Review, Contract value: ~€1-5M",
            )
            parsed = parse_internal_report_docx(report_path)

        self.assertEqual(parsed["contract_value"], "~€1-5M")
        self.assertEqual(parsed["quantity"], "")


class TestHierarchicalSubItemParsing(unittest.TestCase):
    def test_parse_report_with_hierarchical_sub_items(self) -> None:
        doc = Document()
        doc.add_paragraph("Section A — Checklisten-Übersicht")
        headers = _INTERNAL_LABELS["de"]["sec_a_headers"]
        table = doc.add_table(rows=3, cols=len(headers))
        for idx, text in enumerate(headers):
            table.rows[0].cells[idx].text = text
        parent_row = ["1.1.6", "Gewährleistung", "§8", "🔴", "Vertrag", "BGB", "General Manager"]
        sub_row = ["1.1.6.1", "Gewährleistungsdauer", "§8.1", "🟢", "Vertrag", "BGB", "Sales Person"]
        for idx, text in enumerate(parent_row):
            table.rows[1].cells[idx].text = text
        for idx, text in enumerate(sub_row):
            table.rows[2].cells[idx].text = text

        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "sub_item_report.docx"
            doc.save(str(report_path))
            parsed = parse_internal_report_docx(report_path)

        self.assertTrue(parsed["matched"])
        self.assertEqual(len(parsed["section_a"]), 2)
        self.assertEqual(parsed["section_a"][0]["nr"], "1.1.6")
        self.assertEqual(parsed["section_a"][0]["freigabe"], "General Manager")
        self.assertEqual(parsed["section_a"][1]["nr"], "1.1.6.1")
        self.assertEqual(parsed["section_a"][1]["freigabe"], "Sales Person")


if __name__ == "__main__":
    unittest.main()

