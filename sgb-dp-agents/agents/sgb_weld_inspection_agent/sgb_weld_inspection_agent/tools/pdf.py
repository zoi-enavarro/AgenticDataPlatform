"""Build the German inspection PDF with the photo embedded (ReportLab, Pillow for resizing)."""

from __future__ import annotations

import io
import re
from typing import Any
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from PIL import ImageOps
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..rules.verdict import RULES

_NAVY = colors.HexColor("#002D62")
_BORDER = colors.HexColor("#E2E8F0")
_VERDICT_COLORS = {
    "acceptable": colors.HexColor("#0A5C36"),
    "not_acceptable": colors.HexColor("#B91C1C"),
    "human_review": colors.HexColor("#B45309"),
}
# Built-in PDF fonts cannot draw emoji; the verdict word carries the meaning.
_EMOJI_RE = re.compile(r"[^\x00-\xff–—•€]")


def _clean(text: Any) -> str:
    return _EMOJI_RE.sub("", str(text or "")).strip()


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(_clean(text)), style)


def shrink_image(data: bytes, max_edge: int, quality: int = 82) -> bytes:
    """Return a JPEG of the photo with its longest edge at most `max_edge` (EXIF rotation applied)."""
    img = ImageOps.exif_transpose(PILImage.open(io.BytesIO(data))).convert("RGB")
    img.thumbnail((max_edge, max_edge))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=quality, optimize=True)
    return out.getvalue()


def fit_under(data: bytes, max_bytes: int, edges: list[int]) -> bytes:
    """Original bytes if small enough, else the largest re-encoded JPEG that fits `max_bytes`."""
    if len(data) <= max_bytes:
        return data
    last = data
    for edge in edges:
        for q in (85, 70, 55):
            last = shrink_image(data, edge, q)
            if len(last) <= max_bytes:
                return last
    if len(last) > max_bytes:
        raise ValueError(f"photo cannot be reduced below {max_bytes} bytes")
    return last


def build_pdf(reports: list[dict], *, date: str, batch: bool, summary_rows: list[list[str]] | None = None,
              image_edge: int | None = None) -> bytes:
    """One PDF: batch summary first (if batch), then one report per photo.

    Each report: title, verdict_key, verdict_text, material_number, intro, rows[{feature, einordnung, rating}],
    fazit, improvement_hint, image_bytes (the uploaded photo, embedded).
    """
    ss = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=ss["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13)
    cell = ParagraphStyle("cell", parent=body, fontSize=8.5, leading=11)
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=15, textColor=_NAVY, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=11.5, textColor=_NAVY, spaceBefore=8)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title="Prüfbericht Schweißnaht", author="SGB-SMIT")
    width = A4[0] - 36 * mm
    story: list[Any] = []

    def table(data: list[list[Any]], col_widths: list[float], header: bool = True) -> Table:
        t = Table(data, colWidths=col_widths, repeatRows=1 if header else 0)
        style = [("GRID", (0, 0), (-1, -1), 0.4, _BORDER), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                 ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
        if header:
            style += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2F7"))]
        t.setStyle(TableStyle(style))
        return t

    if batch:
        story.append(_p("Prüfbericht Schweißnaht-Sichtprüfung (Sammelbericht)", h1))
        rows = [[_p("Bild", cell), _p("Bewertung", cell), _p("Materialnummer", cell)]]
        for r in summary_rows or []:
            rows.append([_p(c, cell) for c in r])
        story.append(table(rows, [width * 0.45, width * 0.30, width * 0.25]))
        story.append(PageBreak())

    for i, rep in enumerate(reports):
        if i:
            story.append(PageBreak())
        story.append(_p(rep["title"], h1))
        story.append(table([[_p("Feld", cell), _p("Wert", cell)],
                            [_p("Materialnummer", cell), _p(rep["material_number"], cell)],
                            [_p("Datum", cell), _p(date, cell)]], [width * 0.3, width * 0.7]))
        story.append(Spacer(1, 6))
        if rep.get("image_bytes"):
            img_bytes = shrink_image(rep["image_bytes"], image_edge or RULES["onedrive"]["pdf_image_edge"])
            w, h = PILImage.open(io.BytesIO(img_bytes)).size
            scale = min(width / w, 95 * mm / h)
            story.append(Image(io.BytesIO(img_bytes), width=w * scale, height=h * scale))
            story.append(Spacer(1, 6))
        story.append(_p(rep["intro"], body))
        feats = [[_p("Beobachtetes Merkmal", cell), _p("Technische Einordnung", cell), _p("Bewertung", cell)]]
        for r in rep["rows"]:
            feats.append([_p(r["feature"], cell), _p(r["einordnung"], cell), _p(r["rating"], cell)])
        story.append(Spacer(1, 6))
        story.append(table(feats, [width * 0.28, width * 0.5, width * 0.22]))
        story.append(_p("Fazit", h2))
        story.append(_p(rep["fazit"], body))
        if rep.get("improvement_hint"):
            story.append(_p("Verbesserungshinweis", h2))
            story.append(_p(rep["improvement_hint"], body))
        vcolor = _VERDICT_COLORS[rep["verdict_key"]]
        vs = ParagraphStyle("v", parent=body, fontName="Helvetica-Bold", fontSize=12, textColor=vcolor)
        story.append(Spacer(1, 8))
        story.append(KeepTogether([_p(rep["verdict_text"], vs)]))
        for line in rep.get("iso_lines") or []:
            story.append(_p(line, body))

    doc.build(story)
    return buf.getvalue()
