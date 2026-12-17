"""Render the German/English Prüfbericht Markdown as an SGB-SMIT branded PDF (pure Python, no system fonts)."""

from __future__ import annotations

import io
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..assets import LOGO_ASPECT, LOGO_PNG

# Official SGB-SMIT Corporate Identity Colors (from Intro Letter Template & Slide Library)
_SGB_NAVY = colors.HexColor("#002D62")    # Primary Deep Blue
_SGB_BLUE = colors.HexColor("#004899")    # Accent / Royal Blue
_SGB_ORANGE = colors.HexColor("#EB6209")  # Energy Accent Orange
_SGB_TEXT = colors.HexColor("#0F172A")    # Primary dark neutral
_SGB_MUTED = colors.HexColor("#64748B")   # Muted slate neutral
_SGB_BORDER = colors.HexColor("#E2E8F0")  # Card & grid border
_SGB_BG_ZEBRA = colors.HexColor("#F8F9FA")# Subtle alternating row fill

# Status Badge Colors (Soft pastel background with contrast text)
_STATUS_GREEN_BG = colors.HexColor("#E2F6EA")
_STATUS_GREEN_TXT = colors.HexColor("#0A5C36")
_STATUS_YELLOW_BG = colors.HexColor("#FEF3D6")
_STATUS_YELLOW_TXT = colors.HexColor("#B45309")
_STATUS_RED_BG = colors.HexColor("#FEE2E2")
_STATUS_RED_TXT = colors.HexColor("#B91C1C")

# The built-in PDF fonts cannot draw emoji; replace the traffic-light glyphs by stylized labels.
_STATUS_GLYPHS = {"🟢": "[GRÜN]", "🟡": "[GELB]", "🔴": "[ROT]"}
_INLINE_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_INLINE_CODE_RE = re.compile(r"`(.+?)`")
_TABLE_SEPARATOR_RE = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$")


def _clean(text: str) -> str:
    for glyph, label in _STATUS_GLYPHS.items():
        text = text.replace(glyph, label)
    # Drop remaining characters outside Latin-1 + common punctuation (emoji, variation selectors).
    return "".join(ch for ch in text if ord(ch) < 0x2200 and ch != "️")


def _inline(text: str) -> str:
    text = escape(_clean(text))
    text = _INLINE_BOLD_RE.sub(r"<b>\1</b>", text)
    # Highlight status tags with corporate badge colors
    text = text.replace("[GRÜN]", '<font color="#0A5C36"><b>[GRÜN]</b></font>')
    text = text.replace("[GREEN]", '<font color="#0A5C36"><b>[GREEN]</b></font>')
    text = text.replace("[GELB]", '<font color="#B45309"><b>[GELB]</b></font>')
    text = text.replace("[YELLOW]", '<font color="#B45309"><b>[YELLOW]</b></font>')
    text = text.replace("[ROT]", '<font color="#B91C1C"><b>[ROT]</b></font>')
    text = text.replace("[RED]", '<font color="#B91C1C"><b>[RED]</b></font>')
    return _INLINE_CODE_RE.sub(r"<font face='Courier'>\1</font>", text)


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _draw_header_and_footer(cv: pdf_canvas.Canvas, doc: SimpleDocTemplate) -> None:
    """Draw official SGB-SMIT Group header bar and running footer on each page."""
    page_w, page_h = A4
    cv.saveState()

    # --- SGB-SMIT CORPORATE HEADER (DIN / Slide Library Brand Layout) ---
    header_top = page_h - 12 * mm
    logo_x = 15 * mm

    logo_w = 38 * mm
    logo_h = logo_w / LOGO_ASPECT
    cv.drawImage(str(LOGO_PNG), logo_x, header_top - logo_h, width=logo_w, height=logo_h, mask="auto")

    cv.setFont("Helvetica", 7.5)
    cv.setFillColor(_SGB_MUTED)
    cv.drawString(logo_x + logo_w + 4 * mm, header_top - 7.5 * mm, "Standort Neumark · Bereich Verteilungstransformatoren (DT)")

    # Right-aligned header metadata
    cv.setFont("Helvetica-Bold", 8)
    cv.setFillColor(_SGB_NAVY)
    cv.drawRightString(page_w - 15 * mm, header_top - 3.5 * mm, "VERTRIEBS-PRÜFBERICHT")
    cv.setFont("Helvetica", 7.5)
    cv.setFillColor(_SGB_MUTED)
    cv.drawRightString(
        page_w - 15 * mm,
        header_top - 7.5 * mm,
        getattr(doc, "sgb_subtitle", None) or "Auftragsbestätigungsabgleich (4-Augen-Prinzip)",
    )

    # Dual-color divider bar: Deep Blue (70%) + Energy Orange (30%)
    line_y = header_top - 10.5 * mm
    split_x = page_w * 0.72
    cv.setLineWidth(1.5)
    cv.setStrokeColor(_SGB_NAVY)
    cv.line(15 * mm, line_y, split_x, line_y)
    cv.setStrokeColor(_SGB_ORANGE)
    cv.line(split_x, line_y, page_w - 15 * mm, line_y)

    # --- SGB-SMIT RUNNING FOOTER ---
    footer_y = 13 * mm
    cv.setLineWidth(0.5)
    cv.setStrokeColor(_SGB_BORDER)
    cv.line(15 * mm, footer_y + 4 * mm, page_w - 15 * mm, footer_y + 4 * mm)

    cv.setFont("Helvetica", 7.5)
    cv.setFillColor(_SGB_MUTED)
    cv.drawString(
        15 * mm,
        footer_y,
        "© 2026 – SGB-SMIT Group · Sächsisch-Bayerische Starkstrom-Gerätebau GmbH · Vertraulicher Prüfbericht",
    )

    page_num = cv.getPageNumber()
    cv.setFont("Helvetica-Bold", 8)
    cv.setFillColor(_SGB_NAVY)
    cv.drawRightString(page_w - 15 * mm, footer_y, f"Seite {page_num}")

    cv.restoreState()


def markdown_to_pdf_bytes(markdown: str, title: str, subtitle: str | None = None) -> bytes:
    """Convert the Prüfbericht Markdown (headings, tables, bullets, paragraphs) to SGB-SMIT branded PDF bytes."""
    base = getSampleStyleSheet()
    body = ParagraphStyle(
        "body",
        parent=base["BodyText"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11.5,
        textColor=_SGB_TEXT,
    )
    cell = ParagraphStyle(
        "cell",
        parent=body,
        fontSize=7.5,
        leading=9.5,
        textColor=_SGB_TEXT,
    )
    cell_head = ParagraphStyle(
        "cellhead",
        parent=cell,
        textColor=colors.white,
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
    )

    # Headings styled after SGB-SMIT Slide Library & Letterhead
    kicker = ParagraphStyle(
        "kicker",
        parent=base["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=10,
        textColor=_SGB_ORANGE,
        spaceAfter=2,
    )
    h1 = ParagraphStyle(
        "h1",
        parent=base["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=18,
        textColor=_SGB_NAVY,
        spaceAfter=8,
    )
    h2 = ParagraphStyle(
        "h2",
        parent=base["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=_SGB_NAVY,
        spaceBefore=10,
        spaceAfter=4,
    )
    h3 = ParagraphStyle(
        "h3",
        parent=base["Heading3"],
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=12,
        textColor=_SGB_ORANGE,
        spaceBefore=7,
        spaceAfter=3,
    )
    bullet = ParagraphStyle(
        "bullet",
        parent=body,
        leftIndent=12,
        bulletIndent=2,
        spaceAfter=2,
    )

    story: list = []
    table_rows: list[list[str]] = []

    def flush_table() -> None:
        if not table_rows:
            return
        cols = max(len(r) for r in table_rows)
        data = []
        for idx, row in enumerate(table_rows):
            row = row + [""] * (cols - len(row))
            style = cell_head if idx == 0 else cell
            data.append([Paragraph(_inline(c), style) for c in row])
        width = (A4[0] - 30 * mm) / cols
        tbl = Table(data, colWidths=[width] * cols, repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _SGB_NAVY),
                    ("GRID", (0, 0), (-1, -1), 0.4, _SGB_BORDER),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _SGB_BG_ZEBRA]),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.extend([tbl, Spacer(1, 6)])
        table_rows.clear()

    first_h1 = True
    for raw in markdown.splitlines():
        line = raw.rstrip()
        if line.startswith("|"):
            if not _TABLE_SEPARATOR_RE.match(line.strip()):
                table_rows.append(_split_row(line))
            continue
        flush_table()
        if not line.strip():
            story.append(Spacer(1, 4))
        elif line.startswith("# "):
            if first_h1:
                story.append(Paragraph("SGB-SMIT PRÜFBERICHT — VERTEILUNGSTRANSFORMATOREN", kicker))
                first_h1 = False
            story.append(Paragraph(_inline(line[2:]), h1))
        elif line.startswith("## "):
            story.append(Paragraph(_inline(line[3:]), h2))
        elif line.startswith("### "):
            story.append(Paragraph(_inline(line[4:]), h3))
        elif re.match(r"^\s*[-*]\s+", line):
            story.append(Paragraph(_inline(re.sub(r"^\s*[-*]\s+", "", line)), bullet, bulletText="•"))
        else:
            story.append(Paragraph(_inline(line), body))
    flush_table()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=26 * mm,   # Room for SGB-SMIT Header
        bottomMargin=22 * mm,# Room for SGB-SMIT Running Footer
        title=_clean(title),
        author="SGB-SMIT Order Confirmation Agent",
    )
    doc.sgb_subtitle = subtitle
    doc.build(story, onFirstPage=_draw_header_and_footer, onLaterPages=_draw_header_and_footer)
    return buf.getvalue()
