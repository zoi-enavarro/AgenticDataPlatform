"""Tests for customer name display in headers and headings for both reports."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from docx import Document  # noqa: E402
from docx.shared import RGBColor  # noqa: E402
from docx_templater_mcp.engine import DocxEngine, render_internal_report_docx  # noqa: E402


def _make_dummy_template(tmp_dir: Path) -> str:
    template_path = tmp_dir / "dummy_template.docx"
    Document().save(str(template_path))
    return str(template_path)


def _all_paragraph_texts(doc) -> list[str]:
    return [p.text for p in doc.paragraphs]


class TestCustomerHeaderDisplay(unittest.TestCase):
    def test_customer_header_internal_report_section_a(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            engine = DocxEngine(_make_dummy_template(tmp_path))
            output_path = str(tmp_path / "internal_report_sec_a.docx")
            data = {
                "output_language": "en",
                "project_info": {
                    "topic": "SGB Review",
                    "introduction": "Intro",
                    "customer": "SMA",
                },
                "section_a": [],
            }
            engine.generate_internal_report_section_a(data, output_path)
            doc = Document(output_path)
            
            # Assert page header has customer name
            header_text = doc.sections[0].header.paragraphs[0].text
            self.assertEqual(header_text, "SGB-SMIT | Customer: SMA")
            
            # Assert document body heading has customer name
            texts = _all_paragraph_texts(doc)
            self.assertTrue(any("Customer: SMA" in t for t in texts))

    def test_customer_header_internal_report_section_a_v2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            engine = DocxEngine(_make_dummy_template(tmp_path))
            output_path = str(tmp_path / "internal_report_sec_a_v2.docx")
            data = {
                "output_language": "de",
                "project_info": {
                    "topic": "SGB Review DE",
                    "introduction": "Intro DE",
                    "customer": "EON",
                },
                "section_a": [],
            }
            engine.generate_internal_report_section_a_v2(data, output_path)
            doc = Document(output_path)
            
            # Assert page header has customer name
            header_text = doc.sections[0].header.paragraphs[0].text
            self.assertEqual(header_text, "SGB-SMIT | Kunde: EON")
            
            # Assert document body heading has customer name
            texts = _all_paragraph_texts(doc)
            self.assertTrue(any("Kunde: EON" in t for t in texts))

    def test_customer_header_customer_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            
            # Create a dummy template containing {{customer}}
            template_path = tmp_path / "template.docx"
            doc_tpl = Document()
            doc_tpl.add_paragraph("Customer placeholder: {{customer}}")
            doc_tpl.save(str(template_path))
            
            engine = DocxEngine(str(template_path))
            output_path = str(tmp_path / "customer_report.docx")
            data = {
                "output_language": "en",
                "project_info": {
                    "topic": "Negotiation",
                    "customer": "SMA",
                },
                "document_comments": [],
            }
            engine.generate_report(data, output_path)
            doc = Document(output_path)
            
            # Assert page header has customer name
            header_text = doc.sections[0].header.paragraphs[0].text
            self.assertEqual(header_text, "SGB-SMIT | Customer: SMA")
            
            # Assert placeholder {{customer}} is replaced
            texts = _all_paragraph_texts(doc)
            self.assertTrue(any("Customer placeholder: SMA" in t for t in texts))


def test_hierarchical_sub_item_indentation_and_badges(tmp_path):
    payload = {
        "topic": "Prüfbericht Test",
        "created_at": "2026-10-12",
        "section_a": [
            {
                "nr": "1.1.6",
                "checklistenpunkt": "Gewährleistung (Parent)",
                "fundstelle": "§8",
                "status": "🔴",
                "grundlage": "Vertrag",
                "norm": "BGB",
                "freigabe": "General Manager"
            },
            {
                "nr": "1.1.6.1",
                "checklistenpunkt": "Gewährleistungsdauer",
                "fundstelle": "§8.1",
                "status": "🟢",
                "grundlage": "Vertrag",
                "norm": "BGB",
                "freigabe": "Sales Person"
            }
        ]
    }
    output_docx = tmp_path / "test_report.docx"
    render_internal_report_docx(payload, str(output_docx))
    assert output_docx.exists()

    doc = Document(str(output_docx))
    table = doc.tables[0]
    # Verify sub-item row has indent or visual distinction
    sub_row_cell = table.rows[2].cells[0].text
    assert "1.1.6.1" in sub_row_cell

    # Verify left paragraph indent for sub-item row
    sub_para = table.rows[2].cells[0].paragraphs[0]
    assert sub_para.paragraph_format.left_indent is not None
    assert sub_para.paragraph_format.left_indent.pt > 0

    # Verify green role formatting in freigabe column
    freigabe_cell_run = table.rows[2].cells[6].paragraphs[0].runs[0]
    assert freigabe_cell_run.font.color.rgb in (RGBColor(0, 128, 0), RGBColor(34, 139, 34))


if __name__ == "__main__":
    unittest.main()

