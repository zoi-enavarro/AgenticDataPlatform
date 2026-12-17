"""Unit tests for multi-format document parser (.pdf, .msg, .docx, .odt) and CMap/scan detection."""

from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

import docx
import pytest

from sgb_order_confirmation_agent.tools.document_parser_tool import (
    assess_pdf_extraction_quality,
    parse_document_bytes,
    parse_docx_bytes,
    parse_odt_bytes,
    parse_ole2_msg_bytes,
)

CORPUS_DIR = Path(
    os.environ.get(
        "DT_CORPUS_DIR",
        Path(__file__).resolve().parents[4] / "Personal Notes" / "Order Confirmation Agent" / "Test Data - DT",
    )
)


def test_assess_pdf_extraction_quality_scanned_empty() -> None:
    status, needs_vision = assess_pdf_extraction_quality("   \n  ")
    assert status == "SCANNED_IMAGE_ONLY"
    assert needs_vision is True


def test_assess_pdf_extraction_quality_broken_cmap_uesa() -> None:
    broken_uesa = (
        ' !"# $ "#%&\'()*$ "#)+ ,\'*- ,*./%0)*!,)&\'1+\n'
        "0/&#\n.23456789+:\n;<=>?+@9A376B\n"
        "4A47CCD459E96F4EG%43H5DE6IAJ\n&9459KKACE &) L<MM:;"
    )
    status, needs_vision = assess_pdf_extraction_quality(broken_uesa)
    assert status == "BROKEN_CMAP_SUBSET_FONT"
    assert needs_vision is True


def test_assess_pdf_extraction_quality_valid_german_pdf() -> None:
    valid_text = (
        "Ihre Bestellung 260542 vom 09.03.2026 Sehr geehrter Herr Kochems, "
        "wir danken für Ihren Auftrag und bestätigen unsere Auftragsbestätigung über 630 kVA zum Preis von 16.920,00 EUR."
    )
    status, needs_vision = assess_pdf_extraction_quality(valid_text)
    assert status == "OK"
    assert needs_vision is False


def test_parse_docx_bytes_in_memory() -> None:
    buf = io.BytesIO()
    d = docx.Document()
    d.add_paragraph("212 073 800")
    d.add_paragraph("Stadtwerke Musterstadt")
    t = d.add_table(rows=1, cols=3)
    t.rows[0].cells[0].text = "1 Stk"
    t.rows[0].cells[1].text = "VEBFAF28"
    t.rows[0].cells[2].text = "25.KW 2026"
    d.save(buf)

    extracted = parse_docx_bytes(buf.getvalue())
    assert "212 073 800" in extracted
    assert "Stadtwerke Musterstadt" in extracted
    assert "VEBFAF28" in extracted
    assert "25.KW 2026" in extracted


def test_parse_odt_bytes_in_memory() -> None:
    buf = io.BytesIO()
    content_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
        "<office:body><office:text>"
        "<text:p>212075387</text:p>"
        "<text:p>Gritec - Waghäusel</text:p>"
        "<text:p>order.confirm@gritec.com</text:p>"
        "</office:text></office:body></office:document-content>"
    )
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("content.xml", content_xml.encode("utf-8"))

    extracted = parse_odt_bytes(buf.getvalue())
    assert "212075387" in extracted
    assert "Gritec - Waghäusel" in extracted
    assert "order.confirm@gritec.com" in extracted


def test_parse_temp_lock_file_quarantined() -> None:
    art = parse_document_bytes(b"lock-bytes", relative_path="~$ersicht.docx")
    assert art.document_role == "quarantined_temp_lock"
    assert art.is_quarantined is True
    assert art.is_in_scope is False


@pytest.mark.parametrize(
    "corrupt_path",
    [
        "01_Bestellung/corrupt.pdf",
        "01_Bestellung/corrupt.docx",
        "Übersicht.odt",
        "06_Schriftverkehr/corrupt.msg",
    ],
)
def test_parse_corrupt_document_bytes_returns_binary_unreadable(corrupt_path: str) -> None:
    art = parse_document_bytes(b"not-a-valid-binary-payload", relative_path=corrupt_path)
    assert art.extraction_status == "BINARY_UNREADABLE"
    assert art.error_message is not None
    assert art.error_message.startswith("Parser failed:")


@pytest.mark.skipif(not CORPUS_DIR.exists(), reason="Local DT corpus not mounted")
def test_parse_real_ole2_msg_and_pdfs_from_corpus() -> None:
    msg_file = CORPUS_DIR / "212073561" / "06_Schriftverkehr" / "Interne Stornierungsbestätigung.msg"
    if not msg_file.exists():
        # Handle NFD normalization on macOS
        matches = list((CORPUS_DIR / "212073561").rglob("*.msg"))
        msg_file = [m for m in matches if "Stornierung" in m.name or "stornier" in m.name.lower()][0]

    parsed_msg = parse_ole2_msg_bytes(msg_file.read_bytes())
    assert "Auftrag wurde storniert" in parsed_msg["body"]
    assert "Mothes" in parsed_msg["sender_name"] or "Mothes" in parsed_msg["body"]

    # Broken CMap UESA PO
    uesa_pdf = next((CORPUS_DIR / "212073561").rglob("*BES385510.pdf"))
    for p in (CORPUS_DIR / "212073561").rglob("*.pdf"):
        if p.name.startswith("Bestellung - UESA"):
            uesa_pdf = p
            break
    art_uesa = parse_document_bytes(uesa_pdf.read_bytes(), relative_path="01_Bestellung/Bestellung - UESA - BES385510.pdf")
    assert art_uesa.extraction_status == "BROKEN_CMAP_SUBSET_FONT"
    assert art_uesa.needs_multimodal_vision is True

    # Scanned empty Maßbild PDF in 212074268
    massbild_pdfs = [p for p in (CORPUS_DIR / "212074268").rglob("*.pdf") if "AKAG97" in p.name and "Spezifikation" not in p.name]
    assert massbild_pdfs
    art_scan = parse_document_bytes(massbild_pdfs[0].read_bytes(), relative_path=f"03_Auftragsbestätigung/{massbild_pdfs[0].name}")
    assert art_scan.extraction_status == "SCANNED_IMAGE_ONLY"
    assert art_scan.needs_multimodal_vision is True


def _xlsx_bytes() -> bytes:
    import io
    import zipfile

    ct = '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'
    wb = (
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Kalk" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    rels = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>'
    )
    shared = '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>Preis</t></si></sst>'
    sheet = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        '<row r="1"><c r="A1" t="s"><v>0</v></c></row>'
        '<row r="2"><c r="A2"><v>1069000</v></c><c r="B2" t="inlineStr"><is><t>EUR</t></is></c></row>'
        "</sheetData></worksheet>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", rels)
        z.writestr("xl/sharedStrings.xml", shared)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


def test_xlsx_and_xlsm_are_read_instead_of_marked_unreadable() -> None:
    from sgb_order_confirmation_agent.tools.document_parser_tool import parse_document_bytes

    for name in ("Kalk.xlsx", "Kalk.xlsm"):
        art = parse_document_bytes(_xlsx_bytes(), relative_path=f"020/{name}")
        assert art.extraction_status == "OK", name
        assert "Preis" in art.extracted_text and "1069000 | EUR" in art.extracted_text


def test_dotx_template_is_read_and_unknown_format_has_a_reason() -> None:
    import io
    import zipfile

    import docx

    from sgb_order_confirmation_agent.tools.document_parser_tool import parse_document_bytes

    doc = docx.Document()
    doc.add_paragraph("Vertragscheckliste Reutlingen")
    buf = io.BytesIO()
    doc.save(buf)
    src = zipfile.ZipFile(io.BytesIO(buf.getvalue()))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for n in src.namelist():
            data = src.read(n)
            if n == "[Content_Types].xml":
                data = data.replace(b"wordprocessingml.document.main+xml", b"wordprocessingml.template.main+xml")
            z.writestr(n, data)
    art = parse_document_bytes(out.getvalue(), relative_path="Vorlage.dotx")
    assert art.extraction_status == "OK" and "Vertragscheckliste" in art.extracted_text

    other = parse_document_bytes(b"x", relative_path="Datei.xyz")
    assert other.extraction_status == "BINARY_UNREADABLE"
    assert ".xyz" in (other.error_message or "")
