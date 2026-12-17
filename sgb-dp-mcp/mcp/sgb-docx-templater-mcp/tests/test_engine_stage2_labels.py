"""Tests for Stage-2 Section A v2 header wording and the iteration marker."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from docx import Document  # noqa: E402
from docx.shared import Cm  # noqa: E402
from docx_templater_mcp.engine import DocxEngine, _INTERNAL_LABELS  # noqa: E402


def _make_dummy_template(tmp_dir: Path) -> str:
    template_path = tmp_dir / "dummy_template.docx"
    Document().save(str(template_path))
    return str(template_path)


def _all_paragraph_texts(doc) -> list[str]:
    return [p.text for p in doc.paragraphs]


# python-docx stores page/section dimensions as whole twips (1/20 pt) under the
# hood, so a value round-tripped through Cm(...) assignment is off from the
# original EMU value by at most half a twip (~317 EMU). This tolerance absorbs
# that unit-conversion rounding while still catching a real regression (e.g.
# falling back to Letter size or portrait orientation, which differ by many
# thousands of EMU).
_DIM_TOLERANCE_EMU = 500

# Column widths written by _update_tbl_grid/_set_row_col_widths_custom are
# whole twips written directly into the XML (no EMU round-trip), but the
# usable-width computation itself floors to whole twips, so allow a little
# slack for that floor division.
_WIDTH_TOLERANCE_EMU = 700


def _usable_width_emu(doc) -> int:
    sec = doc.sections[0]
    return int(sec.page_width - sec.left_margin - sec.right_margin)


def _assert_a4_landscape(test: unittest.TestCase, doc) -> None:
    sec = doc.sections[0]
    test.assertAlmostEqual(sec.page_width, Cm(29.7), delta=_DIM_TOLERANCE_EMU)
    test.assertAlmostEqual(sec.page_height, Cm(21.0), delta=_DIM_TOLERANCE_EMU)


def _assert_columns_fill_page(test: unittest.TestCase, doc, table, expected_cols: int) -> None:
    test.assertEqual(len(table.columns), expected_cols)
    total_width = sum(col.width for col in table.columns)
    test.assertAlmostEqual(total_width, _usable_width_emu(doc), delta=_WIDTH_TOLERANCE_EMU)


class TestSectionAV2Labels(unittest.TestCase):
    def test_de_headers_use_short_previous_current_wording(self) -> None:
        headers = _INTERNAL_LABELS["de"]["sec_a_headers_v2"]
        self.assertEqual(headers[3], "Status (vorher)")
        self.assertEqual(headers[4], "Status")
        self.assertNotIn("Status Initial", headers)
        self.assertNotIn("Status (vorherige Prüfung)", headers)

    def test_en_headers_use_short_previous_current_wording(self) -> None:
        headers = _INTERNAL_LABELS["en"]["sec_a_headers_v2"]
        self.assertEqual(headers[3], "Status (previous)")
        self.assertEqual(headers[4], "Status")
        self.assertNotIn("Status Initial", headers)
        self.assertNotIn("Status (previous review)", headers)

    def test_iteration_marker_written_when_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            engine = DocxEngine(_make_dummy_template(tmp_path))
            output_path = str(tmp_path / "draft.docx")
            data = {
                "output_language": "en",
                "project_info": {"topic": "Test", "introduction": "Test intro"},
                "section_a": [],
                "iteration": 3,
            }
            engine.generate_internal_report_section_a_v2(data, output_path)
            doc = Document(output_path)
            texts = _all_paragraph_texts(doc)
        self.assertTrue(any("Iteration: 3" in t for t in texts))

    def test_no_iteration_marker_when_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            engine = DocxEngine(_make_dummy_template(tmp_path))
            output_path = str(tmp_path / "draft.docx")
            data = {
                "output_language": "en",
                "project_info": {"topic": "Test", "introduction": "Test intro"},
                "section_a": [],
            }
            engine.generate_internal_report_section_a_v2(data, output_path)
            doc = Document(output_path)
            texts = _all_paragraph_texts(doc)
        self.assertFalse(any("Iteration:" in t for t in texts))

    def test_de_headers_include_change_evidence_column(self) -> None:
        headers = _INTERNAL_LABELS["de"]["sec_a_headers_v2"]
        self.assertEqual(headers[-1], "Änderungsbeleg (bei Statuswechsel)")

    def test_en_headers_include_change_evidence_column(self) -> None:
        headers = _INTERNAL_LABELS["en"]["sec_a_headers_v2"]
        self.assertEqual(headers[-1], "Change evidence (on status change)")

    def test_change_evidence_rendered_only_for_flipped_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            engine = DocxEngine(_make_dummy_template(tmp_path))
            output_path = str(tmp_path / "draft.docx")
            data = {
                "output_language": "en",
                "project_info": {"topic": "Test", "introduction": "Test intro"},
                "section_a": [
                    {
                        "nr": "1.1", "checklistenpunkt": "x", "fundstelle": "New clause text",
                        "status_initial": "🔴", "status": "🟢", "grundlage": "g", "freigabe": "",
                        "change_evidence": "Clause 3 now caps liability at 100%.",
                    },
                    {
                        "nr": "1.2", "checklistenpunkt": "y", "fundstelle": "Unchanged clause",
                        "status_initial": "🔴", "status": "🔴", "grundlage": "g", "freigabe": "CEO",
                    },
                ],
            }
            engine.generate_internal_report_section_a_v2(data, output_path)
            doc = Document(output_path)
            table = doc.tables[0]
            row1_texts = [c.text for c in table.rows[1].cells]
            row2_texts = [c.text for c in table.rows[2].cells]
        self.assertEqual(row1_texts[-1], "Clause 3 now caps liability at 100%.")
        self.assertEqual(row2_texts[-1], "")


class TestInternalReportWidthAndOrientation(unittest.TestCase):
    """Coverage for the width/orientation refactor from commit 60ba350:
    _fit_widths_to_page() plus the true-A4-landscape page setup, as wired
    into the four internal-report methods that had no prior test coverage.
    (generate_internal_report_section_a_v2 already has coverage above.)
    """

    def _engine(self, tmp_path: Path) -> DocxEngine:
        return DocxEngine(_make_dummy_template(tmp_path))

    def test_section_a_is_a4_landscape_with_filled_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            engine = self._engine(tmp_path)
            draft_path = str(tmp_path / "draft.docx")
            data = {
                "output_language": "en",
                "project_info": {"topic": "Test", "introduction": "Test intro"},
                "section_a": [
                    {
                        "nr": "1.1", "checklistenpunkt": "x", "fundstelle": "y",
                        "status": "🟢", "grundlage": "g", "norm": "n", "freigabe": "",
                    }
                ],
            }
            engine.generate_internal_report_section_a(data, draft_path)
            doc = Document(draft_path)

        _assert_a4_landscape(self, doc)
        self.assertEqual(len(doc.tables), 1)
        headers = _INTERNAL_LABELS["en"]["sec_a_headers"]
        _assert_columns_fill_page(self, doc, doc.tables[0], len(headers))

    def test_section_b_appends_a4_landscape_table_filling_page(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            engine = self._engine(tmp_path)
            draft_path = str(tmp_path / "draft.docx")
            data_a = {
                "output_language": "en",
                "project_info": {"topic": "Test", "introduction": "Test intro"},
                "section_a": [
                    {
                        "nr": "1.1", "checklistenpunkt": "x", "fundstelle": "y",
                        "status": "🟢", "grundlage": "g", "norm": "n", "freigabe": "",
                    }
                ],
            }
            engine.generate_internal_report_section_a(data_a, draft_path)

            data_b = {
                "output_language": "en",
                "section_b": [
                    {
                        "nr": "1.1", "grundlage": "g", "dokument": "d", "ort": "o",
                        "problem": "p", "aktueller_text": "a", "empfehlung": "e", "norm": "n",
                    }
                ],
            }
            engine.generate_internal_report_section_b(draft_path, data_b)
            doc = Document(draft_path)

        _assert_a4_landscape(self, doc)
        # Section A (from setup) + newly appended Section B table.
        self.assertEqual(len(doc.tables), 2)
        headers = _INTERNAL_LABELS["en"]["sec_b_headers"]
        _assert_columns_fill_page(self, doc, doc.tables[-1], len(headers))

    def test_section_b_v2_appends_a4_landscape_table_filling_page(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            engine = self._engine(tmp_path)
            draft_path = str(tmp_path / "draft.docx")
            # Matches the real server chain for negotiation follow-up drafts:
            # section_a_v2 creates the draft that section_b_v2/section_c append to.
            data = {
                "output_language": "en",
                "project_info": {"topic": "Test", "introduction": "Test intro"},
                "section_a": [
                    {
                        "nr": "1.1", "checklistenpunkt": "x", "fundstelle": "y",
                        "status_initial": "🔴", "status": "🟢", "grundlage": "g", "freigabe": "",
                    }
                ],
                "section_b": [
                    {
                        "nr": "1.1", "grundlage": "g", "dokument": "d", "ort": "o",
                        "problem": "p", "aktueller_text": "a", "empfehlung": "e", "norm": "n",
                    }
                ],
            }
            engine.generate_internal_report_section_a_v2(data, draft_path)
            engine.generate_internal_report_section_b_v2(draft_path, data)
            doc = Document(draft_path)

        _assert_a4_landscape(self, doc)
        self.assertEqual(len(doc.tables), 2)
        headers = _INTERNAL_LABELS["en"]["sec_b_headers"]
        _assert_columns_fill_page(self, doc, doc.tables[-1], len(headers))

    def test_section_c_appends_a4_landscape_table_filling_page(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            engine = self._engine(tmp_path)
            draft_path = str(tmp_path / "draft.docx")
            data_a_v2 = {
                "output_language": "en",
                "project_info": {"topic": "Test", "introduction": "Test intro"},
                "section_a": [
                    {
                        "nr": "1.1", "checklistenpunkt": "x", "fundstelle": "y",
                        "status_initial": "🔴", "status": "🟢", "grundlage": "g", "freigabe": "",
                    }
                ],
            }
            engine.generate_internal_report_section_a_v2(data_a_v2, draft_path)

            data_c = {
                "output_language": "en",
                "section_c": [
                    {
                        "nr": "1.1", "checklistenpunkt": "x", "fundstelle": "y",
                        "status": "🟢", "grundlage": "g", "norm": "n", "freigabe": "",
                    }
                ],
            }
            engine.generate_internal_report_section_c(draft_path, data_c)
            doc = Document(draft_path)

        _assert_a4_landscape(self, doc)
        # Section A v2 (from setup) + newly appended Section C table.
        self.assertEqual(len(doc.tables), 2)
        headers = _INTERNAL_LABELS["en"]["sec_a_headers"]
        _assert_columns_fill_page(self, doc, doc.tables[-1], len(headers))


if __name__ == "__main__":
    unittest.main()
