import copy
import json
import os
import re
import tempfile
from datetime import datetime

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor


# Column proportions for the customer report (must sum to 1.0)
_COL_RATIOS = [0.05, 0.10, 0.20, 0.65]  # Pos., N°., Verweis, Kommentar

_INTERNAL_LABELS = {
    "de": {
        "created_at": "Erstellt am:",
        "section_a_title": "Section A — Checklisten-Übersicht",
        "section_b_title": "Section B — Abweichungen und Empfehlungen",
        "default_topic": "SGB - Interner Prüfbericht",
        "default_footer": "SGB-SMIT - interner Pruefbericht (vertraulich)",
        "customer_default_topic": "SGB - Verhandlungsvorschlaege",
        "customer_default_footer": "SGB-SMIT - Verhandlungsvorschläge (vertraulich)",
        "sec_a_headers": [
            "Nr.", "Checklistenpunkt", "Fundstelle (Dok. + Ziff.)", "Status",
            "Grundlage", "Norm", "Zuständigkeit / Freigabe",
        ],
        "sec_b_headers": [
            "Nr.", "Grundlage", "Dokument", "Ort", "Problem (kurz)",
            "Aktueller Text (kurz)", "Empfohlene Formulierung", "Norm",
        ],
        "section_a_title_v2": "Section A — Aktualisierte Checkliste (Nachverhandlung)",
        "section_b_title_v2": "Section B — Abweichungen der ursprünglichen Prüfung",
        "section_c_title": "Section C — Bisherige Checkliste",
        "iteration_label": "Durchlauf:",
        "sec_a_headers_v2": [
            "Nr.", "Checklistenpunkt", "Fundstelle (Dok. + Ziff.)", "Status (vorher)",
            "Status", "Grundlage", "Abweichung (Sek. B)", "Zuständigkeit / Freigabe",
            "Änderungsbeleg (bei Statuswechsel)",
        ],
        "link_to_section_b": "→ Sek. B, Nr. {nr}",
        "document_group": "Zu Dokument:",
        "source_documents_title": "Verwendete Dokumente:",
        "customer_headers": ["Pos.", "N°.", "Verweis auf:", "Kommentar / Vorschlag:"],
        "intro_heading": "Einleitung und Argumentation",
        "subject_label": "Bezug",
        "customer_label": "Kunde",
    },
    "en": {
        "created_at": "Created:",
        "section_a_title": "Section A — Checklist Overview",
        "section_b_title": "Section B — Deviations and Recommendations",
        "default_topic": "SGB - Internal Review Report",
        "default_footer": "SGB-SMIT - internal review report (confidential)",
        "customer_default_topic": "SGB - Negotiation Proposals",
        "customer_default_footer": "SGB-SMIT - negotiation proposals (confidential)",
        "sec_a_headers": [
            "No.", "Checklist item", "Reference (doc + clause)", "Status",
            "Basis", "Statute", "Responsible / Approval",
        ],
        "sec_b_headers": [
            "No.", "Basis", "Document", "Location", "Issue (short)",
            "Current text (short)", "Recommended wording", "Statute",
        ],
        "section_a_title_v2": "Section A — Updated Checklist (Follow-up Review)",
        "section_b_title_v2": "Section B — Deviations from Initial Review",
        "section_c_title": "Section C — Previous Checklist",
        "iteration_label": "Iteration:",
        "sec_a_headers_v2": [
            "No.", "Checklist item", "Reference (doc + clause)", "Status (previous)",
            "Status", "Basis", "Deviation (Sec. B)", "Responsible / Approval",
            "Change evidence (on status change)",
        ],
        "link_to_section_b": "→ Sec. B, No. {nr}",
        "document_group": "Document:",
        "source_documents_title": "Source documents:",
        "customer_headers": ["Pos.", "N°.", "Reference:", "Comment / Proposed Change:"],
        "intro_heading": "Introduction and Reasoning",
        "subject_label": "Subject",
        "customer_label": "Customer",
    },
}


# Static text baked into the customer template is German. Map the German source
# string (as it appears in the .docx) to the label key that holds the localized
# replacement, so English output does not mix languages.
_STATIC_TEMPLATE_LABELS = (
    ("Einleitung und Argumentation", "intro_heading"),
    ("Bezug", "subject_label"),
)


# Prefixes the model may still emit at the start of a comment; the "proposal"
# meaning now lives in the column header, so strip any leading occurrence.
_PROPOSAL_PREFIXES = (
    "unser vorschlag:",
    "our proposal:",
    "unser vorschlag",
    "our proposal",
    "vorschlag:",
    "proposal:",
)


def _strip_proposal_prefix(text: str) -> str:
    """Remove a leading 'Unser Vorschlag:' / 'Our proposal:' prefix from a comment."""
    stripped = str(text or "").lstrip()
    lowered = stripped.lower()
    for prefix in _PROPOSAL_PREFIXES:
        if lowered.startswith(prefix):
            return stripped[len(prefix):].lstrip(" :-\t").strip()
    return str(text or "").strip()


def _resolve_output_language(data: dict) -> str:
    """Return 'en' or 'de' from payload fields. Default: English."""
    raw = (
        data.get("output_language")
        or data.get("project_info", {}).get("language")
        or "en"
    )
    return "en" if str(raw).lower().strip().startswith("en") else "de"


def _internal_labels(data: dict) -> dict:
    return _INTERNAL_LABELS[_resolve_output_language(data)]


def _get_source_documents(project_info: dict) -> list[str]:
    """Return normalized source document filenames from project_info."""
    raw = project_info.get("source_documents")
    if isinstance(raw, str) and raw.strip():
        return [s.strip() for s in raw.split(",") if s.strip()]
    if isinstance(raw, list):
        return [str(s).strip() for s in raw if str(s).strip()]
    return []


def _format_source_documents(project_info: dict, data: dict) -> str:
    """Format source documents as a bullet list for Word output."""
    docs = _get_source_documents(project_info)
    if not docs:
        return ""
    labels = _internal_labels(data)
    lines = [f"{labels['source_documents_title']}"]
    lines.extend(f"• {name}" for name in docs)
    return "\n".join(lines)


def _compute_col_widths(doc) -> list[int]:
    """Return column widths in twips based on the template's actual usable page width.

    python-docx Length values are in EMUs (914400 per inch).
    Word XML expects twips (1440 per inch). Conversion: 1 twip = 635 EMUs.
    """
    sec = doc.sections[0]
    usable_emu = int(sec.page_width - sec.left_margin - sec.right_margin)
    usable_twips = usable_emu // 635
    return [int(usable_twips * r) for r in _COL_RATIOS]


def _bookmark_name(nr: str) -> str:
    """Sanitize checklist nr into a valid Word bookmark anchor name."""
    safe = re.sub(r"[^A-Za-z0-9]", "_", str(nr or "").strip())
    safe = re.sub(r"_+", "_", safe).strip("_")
    return f"bm_secB_{safe or 'row'}"


class DocxEngine:
    def __init__(self, template_path):
        self.template_path = template_path
        self._bookmark_id_counter = 0
        if not os.path.exists(template_path):
            raise FileNotFoundError(f"Template not found at {template_path}")

    def _next_bookmark_id(self) -> int:
        self._bookmark_id_counter += 1
        return self._bookmark_id_counter

    def _mark_header_row_repeat(self, row):
        """Repeat table header row on each page when the table spans pages."""
        trPr = row._tr.get_or_add_trPr()
        tbl_header = OxmlElement("w:tblHeader")
        tbl_header.set(qn("w:val"), "true")
        trPr.append(tbl_header)

    def _add_bookmark(self, paragraph, text: str, name: str, bookmark_id: int):
        """Wrap paragraph text in a named bookmark."""
        paragraph.clear()
        p = paragraph._p
        bm_start = OxmlElement("w:bookmarkStart")
        bm_start.set(qn("w:id"), str(bookmark_id))
        bm_start.set(qn("w:name"), name)
        p.append(bm_start)
        run = paragraph.add_run(str(text))
        run.font.size = Pt(8)
        bm_end = OxmlElement("w:bookmarkEnd")
        bm_end.set(qn("w:id"), str(bookmark_id))
        p.append(bm_end)

    def _add_internal_hyperlink(self, paragraph, text: str, anchor_name: str):
        """Insert an internal hyperlink to a bookmark anchor."""
        paragraph.clear()
        hyperlink = OxmlElement("w:hyperlink")
        hyperlink.set(qn("w:anchor"), anchor_name)
        run = OxmlElement("w:r")
        rpr = OxmlElement("w:rPr")
        color = OxmlElement("w:color")
        color.set(qn("w:val"), "0563C1")
        rpr.append(color)
        underline = OxmlElement("w:u")
        underline.set(qn("w:val"), "single")
        rpr.append(underline)
        sz = OxmlElement("w:sz")
        sz.set(qn("w:val"), "16")
        rpr.append(sz)
        run.append(rpr)
        t = OxmlElement("w:t")
        t.text = text
        run.append(t)
        hyperlink.append(run)
        paragraph._p.append(hyperlink)

    def generate_report(self, data, output_path):
        """Generates a branded report from JSON data and saves it to output_path."""
        doc = Document(self.template_path)
        SGB_BLUE = RGBColor(0, 74, 153)

        # 0. Translate the German static text baked into the template so the
        #    output never mixes languages (heading + "Bezug" label).
        self._localize_static_template_text(doc, _internal_labels(data))

        # 1. Replace global placeholders
        project_info = data.get("project_info", {})
        replacements = {
            "{{topic}}": project_info.get("topic", ""),
            "{{introduction}}": project_info.get("introduction", ""),
            "{{footer}}": project_info.get("footer", ""),
        }
        labels = _internal_labels(data)
        customer = project_info.get("customer")
        if customer:
            header_p = doc.sections[0].header.paragraphs[0] if doc.sections[0].header.paragraphs else doc.sections[0].header.add_paragraph()
            header_p.text = f"SGB-SMIT | {labels['customer_label']}: {customer}"
            replacements["{{customer}}"] = customer
        self._apply_replacements(doc, replacements)
        for section in doc.sections:
            self._apply_replacements(section.footer, replacements)

        source_text = _format_source_documents(project_info, data)
        if source_text and doc.tables:
            self._insert_paragraph_before_table(doc, doc.tables[0], source_text)

        # 2. Fill the comment table
        if not doc.tables:
            doc.save(output_path)
            return output_path

        table = doc.tables[0]

        # Compute column widths from the template's actual usable page width
        col_widths = _compute_col_widths(doc)

        # Lock table layout to fixed and rebuild tblGrid for 4 columns
        self._set_table_fixed(table, col_widths)
        self._update_tbl_grid(table, col_widths)

        # Insert "Pos." as a new first column in the header row and set widths.
        # Header labels follow the output language (DE/EN); the last column now
        # carries the "proposal" meaning so it is no longer repeated per row.
        labels = _internal_labels(data)
        headers = labels["customer_headers"]
        if table.rows:
            self._prepend_cell(table.rows[0], headers[0], bold=True, font_size=9, color=SGB_BLUE)
            self._set_header_labels(table.rows[0], headers)
            self._set_row_col_widths(table.rows[0], col_widths)
            self._mark_header_row_repeat(table.rows[0])

        # Sequential counter across ALL comment rows
        seq = 0

        for group in data.get("document_comments", []):
            # Section header row — add_row() already creates 4 cells (from tblGrid)
            row = table.add_row()
            num_cols = len(row.cells)
            if num_cols >= 2:
                merged = row.cells[0].merge(row.cells[num_cols - 1])
                p = merged.paragraphs[0]
            else:
                p = row.cells[0].paragraphs[0]
            doc_label = _INTERNAL_LABELS[_resolve_output_language(data)]["document_group"]
            run = p.add_run(f"{doc_label} {group.get('reference_document', 'N/A')}")
            run.bold = True
            run.font.color.rgb = SGB_BLUE
            run.font.size = Pt(10)

            # Comment rows — add_row() creates 4 cells; write seq into cells[0] directly
            for c in group.get("comments", []):
                seq += 1
                row = table.add_row()
                self._set_row_col_widths(row, col_widths)

                cells = row.cells
                # Cell 0: sequential position number
                r0 = cells[0].paragraphs[0].add_run(str(seq))
                r0.font.size = Pt(9)
                # Cells 1–3: checklist id, reference, content
                for col_idx, key in ((1, "id"), (2, "reference"), (3, "content")):
                    if col_idx < len(cells):
                        value = str(c.get(key, ""))
                        if key == "content":
                            value = _strip_proposal_prefix(value)
                        run_cell = cells[col_idx].paragraphs[0].add_run(value)
                        run_cell.font.size = Pt(9)

        doc.save(output_path)
        return output_path

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _set_table_fixed(self, table, col_widths: list | None = None):
        """Force fixed column layout so our explicit widths are respected."""
        if col_widths is None:
            col_widths = [int(w) for w in _COL_RATIOS]  # fallback (shouldn't happen)
        tbl = table._tbl
        tblPr = tbl.find(qn("w:tblPr"))
        if tblPr is None:
            tblPr = OxmlElement("w:tblPr")
            tbl.insert(0, tblPr)
        # Set total table width to sum of column widths
        total = sum(col_widths)
        tblW = OxmlElement("w:tblW")
        tblW.set(qn("w:w"), str(total))
        tblW.set(qn("w:type"), "dxa")
        existing = tblPr.find(qn("w:tblW"))
        if existing is not None:
            tblPr.remove(existing)
        tblPr.append(tblW)
        # Fixed layout
        tblLayout = OxmlElement("w:tblLayout")
        tblLayout.set(qn("w:type"), "fixed")
        existing = tblPr.find(qn("w:tblLayout"))
        if existing is not None:
            tblPr.remove(existing)
        tblPr.append(tblLayout)

    def _update_tbl_grid(self, table, col_widths: list):
        """Replace tblGrid so Word knows the correct number of columns and their widths."""
        tbl = table._tbl
        existing = tbl.find(qn("w:tblGrid"))
        if existing is not None:
            tbl.remove(existing)
        new_grid = OxmlElement("w:tblGrid")
        for w in col_widths:
            gc = OxmlElement("w:gridCol")
            gc.set(qn("w:w"), str(w))
            new_grid.append(gc)
        tblPr = tbl.find(qn("w:tblPr"))
        if tblPr is not None:
            tblPr.addnext(new_grid)
        else:
            tbl.insert(0, new_grid)

    def _set_row_col_widths(self, row, col_widths: list | None = None):
        """Apply col_widths to each cell in a row (after Pos. has been prepended)."""
        if col_widths is None:
            col_widths = []
        cells = row.cells
        for i, width_twips in enumerate(col_widths):
            if i >= len(cells):
                break
            tc = cells[i]._tc
            tcPr = tc.find(qn("w:tcPr"))
            if tcPr is None:
                tcPr = OxmlElement("w:tcPr")
                tc.insert(0, tcPr)
            tcW = OxmlElement("w:tcW")
            tcW.set(qn("w:w"), str(width_twips))
            tcW.set(qn("w:type"), "dxa")
            existing = tcPr.find(qn("w:tcW"))
            if existing is not None:
                tcPr.remove(existing)
            tcPr.append(tcW)

    def _set_header_labels(self, row, headers: list):
        """Overwrite header-row cell text with localized labels, keeping cell formatting."""
        cells = row.cells
        for i, text in enumerate(headers):
            if i >= len(cells):
                break
            paragraphs = cells[i].paragraphs
            p = paragraphs[0] if paragraphs else cells[i].add_paragraph()
            if p.runs:
                # Preserve the first run's formatting (bold/white/blue fill) and
                # blank any trailing runs so only the new label remains.
                p.runs[0].text = text
                for extra in p.runs[1:]:
                    extra.text = ""
            else:
                p.add_run(text)

    def _prepend_cell(self, row, text, *, bold=False, font_size=9, color=None):
        """Insert a new cell at position 0 in a table row."""
        existing_cells = row._tr.findall(qn("w:tc"))
        if not existing_cells:
            return

        # Deep-copy the first cell for its XML structure, then clear its text
        new_tc = copy.deepcopy(existing_cells[0])
        for p_el in new_tc.findall(qn("w:p")):
            for r_el in p_el.findall(qn("w:r")):
                p_el.remove(r_el)
            # Add a fresh run with the desired text
            r_new = OxmlElement("w:r")
            rpr = OxmlElement("w:rPr")
            if bold:
                b_el = OxmlElement("w:b")
                rpr.append(b_el)
            sz_el = OxmlElement("w:sz")
            sz_el.set(qn("w:val"), str(font_size * 2))
            rpr.append(sz_el)
            r_new.append(rpr)
            t_el = OxmlElement("w:t")
            t_el.text = text
            r_new.append(t_el)
            p_el.append(r_new)

        # Insert before the first existing cell
        tr = row._tr
        first_tc = existing_cells[0]
        tr.insert(list(tr).index(first_tc), new_tc)

    # ------------------------------------------------------------------
    # Internal report (Section A + Section B, landscape, timestamped)
    # ------------------------------------------------------------------

    def generate_internal_report_section_a(self, data: dict, output_path: str) -> str:
        """
        Step 1: Create the internal report document with header + Section A table.
        Returns output_path. Call generate_internal_report_section_b next.

        data shape: { "output_language": "en|de", "project_info": {...}, "section_a": [...] }
        """
        from docx.enum.section import WD_ORIENT
        from docx.shared import Cm

        doc = Document()
        SGB_BLUE = RGBColor(0, 74, 153)
        DARK = RGBColor(30, 30, 30)

        # Landscape A4 (true A4: 29.7 x 21.0 cm, not the default-Letter swap)
        sec = doc.sections[0]
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
        sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Cm(1.5)

        pi = data.get("project_info", {})
        labels = _internal_labels(data)
        generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Header block
        def _heading(text, size=12, bold=True, color=SGB_BLUE):
            p = doc.add_paragraph()
            run = p.add_run(text)
            run.bold = bold
            run.font.size = Pt(size)
            run.font.color.rgb = color
            p.paragraph_format.space_after = Pt(2)
            return p

        _heading(pi.get("topic") or labels["default_topic"], 14)
        customer = pi.get("customer")
        if customer:
            _heading(f"{labels['customer_label']}: {customer}", 11, bold=True, color=SGB_BLUE)
            header_p = doc.sections[0].header.paragraphs[0] if doc.sections[0].header.paragraphs else doc.sections[0].header.add_paragraph()
            header_p.text = f"SGB-SMIT | {labels['customer_label']}: {customer}"
        _heading(pi.get("introduction", ""), 10, bold=False, color=DARK)

        source_text = _format_source_documents(pi, data)
        if source_text:
            p_src = doc.add_paragraph()
            for i, line in enumerate(source_text.split("\n")):
                run = p_src.add_run(line if i == 0 else f"\n{line}")
                run.font.size = Pt(9)
                if i == 0:
                    run.bold = True
                    run.font.color.rgb = SGB_BLUE
                else:
                    run.font.color.rgb = DARK
            p_src.paragraph_format.space_after = Pt(4)

        p_ts = doc.add_paragraph()
        r = p_ts.add_run(f"{labels['created_at']} {generated_at}")
        r.font.size = Pt(9)
        r.font.italic = True
        r.font.color.rgb = RGBColor(100, 100, 100)
        p_ts.paragraph_format.space_after = Pt(8)

        # Scaled to the document's actual usable width so the table spans the
        # full page (and lines up with Section B/C, which scale the same way).
        _SEC_A_WIDTHS = self._fit_widths_to_page(
            doc, [900, 3000, 2470, 750, 950, 1100, 1734]
        )

        _heading(labels["section_a_title"], 11)
        self._build_table(doc, labels["sec_a_headers"], data.get("section_a", []),
                          ["nr", "checklistenpunkt", "fundstelle", "status",
                           "grundlage", "norm", "freigabe"],
                          _SEC_A_WIDTHS, SGB_BLUE)

        # Footer
        footer_text = pi.get("footer") or labels["default_footer"]
        self._set_doc_footer(doc, footer_text)

        doc.save(output_path)
        return output_path

    def generate_internal_report_section_b(self, draft_path: str, data: dict, *, append: bool | None = None) -> str:
        """
        Step 2: Append Section B table to the draft document created by step 1.
        Returns draft_path (same file, now complete).

        data shape: { "section_b": [...] }
        When Section B already exists, rows are appended to the existing table.
        """
        SGB_BLUE = RGBColor(0, 74, 153)
        labels = _internal_labels(data)
        rows = data.get("section_b", [])
        row_keys = ["nr", "grundlage", "dokument", "ort", "problem",
                    "aktueller_text", "empfehlung", "norm"]

        doc = Document(draft_path)
        _SEC_B_WIDTHS = self._fit_widths_to_page(
            doc, [900, 900, 1500, 1500, 1900, 2200, 2700, 800]
        )
        if append is None:
            append = len(doc.tables) >= 2

        if append and doc.tables:
            table = doc.tables[-1]
            self._append_table_rows(table, rows, row_keys, _SEC_B_WIDTHS)
        else:
            p_gap = doc.add_paragraph()
            p_gap.paragraph_format.space_after = Pt(10)

            p_hd = doc.add_paragraph()
            run = p_hd.add_run(labels["section_b_title"])
            run.bold = True
            run.font.size = Pt(11)
            run.font.color.rgb = SGB_BLUE
            p_hd.paragraph_format.space_after = Pt(2)

            self._build_table(doc, labels["sec_b_headers"], rows, row_keys,
                              _SEC_B_WIDTHS, SGB_BLUE)

        doc.save(draft_path)
        return draft_path

    # Keep old method as alias for backwards compat
    def generate_internal_report(self, data: dict, output_path: str) -> str:
        """Legacy single-call method (kept for direct engine tests)."""
        self.generate_internal_report_section_a(data, output_path)
        self.generate_internal_report_section_b(output_path, data)
        return output_path

    def generate_internal_report_section_a_v2(self, data: dict, output_path: str) -> str:
        """Create negotiation follow-up report with Section A v2 (dual status + link column)."""
        from docx.enum.section import WD_ORIENT
        from docx.shared import Cm

        doc = Document()
        SGB_BLUE = RGBColor(0, 74, 153)
        DARK = RGBColor(30, 30, 30)

        sec = doc.sections[0]
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
        sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Cm(1.5)

        pi = data.get("project_info", {})
        labels = _internal_labels(data)
        generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        def _heading(text, size=12, bold=True, color=SGB_BLUE):
            p = doc.add_paragraph()
            run = p.add_run(text)
            run.bold = bold
            run.font.size = Pt(size)
            run.font.color.rgb = color
            p.paragraph_format.space_after = Pt(2)
            return p

        _heading(pi.get("topic") or labels["default_topic"], 14)
        customer = pi.get("customer")
        if customer:
            _heading(f"{labels['customer_label']}: {customer}", 11, bold=True, color=SGB_BLUE)
            header_p = doc.sections[0].header.paragraphs[0] if doc.sections[0].header.paragraphs else doc.sections[0].header.add_paragraph()
            header_p.text = f"SGB-SMIT | {labels['customer_label']}: {customer}"
        _heading(pi.get("introduction", ""), 10, bold=False, color=DARK)

        source_text = _format_source_documents(pi, data)
        if source_text:
            p_src = doc.add_paragraph()
            for i, line in enumerate(source_text.split("\n")):
                run = p_src.add_run(line if i == 0 else f"\n{line}")
                run.font.size = Pt(9)
                if i == 0:
                    run.bold = True
                    run.font.color.rgb = SGB_BLUE
                else:
                    run.font.color.rgb = DARK
            p_src.paragraph_format.space_after = Pt(4)

        p_ts = doc.add_paragraph()
        r = p_ts.add_run(f"{labels['created_at']} {generated_at}")
        r.font.size = Pt(9)
        r.font.italic = True
        r.font.color.rgb = RGBColor(100, 100, 100)
        p_ts.paragraph_format.space_after = Pt(8)

        iteration = data.get("iteration")
        if iteration:
            p_it = doc.add_paragraph()
            r_it = p_it.add_run(f"{labels['iteration_label']} {iteration}")
            r_it.font.size = Pt(9)
            r_it.font.italic = True
            r_it.font.color.rgb = RGBColor(100, 100, 100)
            p_it.paragraph_format.space_after = Pt(8)

        _SEC_A_V2_WIDTHS = self._fit_widths_to_page(
            doc, [900, 2200, 1800, 1100, 700, 950, 1500, 1300, 1800]
        )
        section_b_rows = data.get("section_b", [])
        section_b_nrs = {
            str(r.get("nr", "")).strip(): _bookmark_name(str(r.get("nr", "")).strip())
            for r in section_b_rows
            if str(r.get("nr", "")).strip()
        }

        _heading(labels["section_a_title_v2"], 11)
        self._build_table_v2(
            doc,
            labels["sec_a_headers_v2"],
            data.get("section_a", []),
            ["nr", "checklistenpunkt", "fundstelle", "status_initial", "status",
             "grundlage", "freigabe"],
            _SEC_A_V2_WIDTHS,
            SGB_BLUE,
            section_b_nrs,
            labels,
        )

        footer_text = pi.get("footer") or labels["default_footer"]
        self._set_doc_footer(doc, footer_text)
        doc.save(output_path)
        return output_path

    def generate_internal_report_section_b_v2(
        self, draft_path: str, data: dict, *, append: bool | None = None
    ) -> str:
        """Append Section B (original deviations) with bookmarks on nr cells."""
        SGB_BLUE = RGBColor(0, 74, 153)
        labels = _internal_labels(data)
        rows = data.get("section_b", [])
        row_keys = ["nr", "grundlage", "dokument", "ort", "problem",
                    "aktueller_text", "empfehlung", "norm"]

        doc = Document(draft_path)
        _SEC_B_WIDTHS = self._fit_widths_to_page(
            doc, [900, 900, 1500, 1500, 1900, 2200, 2700, 800]
        )
        if append is None:
            append = len(doc.tables) >= 2

        if append and doc.tables:
            table = doc.tables[-1]
            self._append_table_rows_with_bookmarks(table, rows, row_keys, _SEC_B_WIDTHS)
        else:
            p_gap = doc.add_paragraph()
            p_gap.paragraph_format.space_after = Pt(10)

            p_hd = doc.add_paragraph()
            run = p_hd.add_run(labels["section_b_title_v2"])
            run.bold = True
            run.font.size = Pt(11)
            run.font.color.rgb = SGB_BLUE
            p_hd.paragraph_format.space_after = Pt(2)

            self._build_table_with_bookmarks(
                doc, labels["sec_b_headers"], rows, row_keys, _SEC_B_WIDTHS, SGB_BLUE
            )

        doc.save(draft_path)
        return draft_path

    def generate_internal_report_section_c(
        self, draft_path: str, data: dict, *, append: bool | None = None
    ) -> str:
        """Append Section C (previous full checklist) as a third table."""
        SGB_BLUE = RGBColor(0, 74, 153)
        labels = _internal_labels(data)
        rows = data.get("section_c", [])
        row_keys = ["nr", "checklistenpunkt", "fundstelle", "status",
                    "grundlage", "norm", "freigabe"]

        doc = Document(draft_path)
        _SEC_A_WIDTHS = self._fit_widths_to_page(
            doc, [900, 3000, 2470, 750, 950, 1100, 1734]
        )
        if append is None:
            append = len(doc.tables) >= 3

        if append and len(doc.tables) >= 3:
            table = doc.tables[-1]
            self._append_table_rows(table, rows, row_keys, _SEC_A_WIDTHS)
        else:
            p_gap = doc.add_paragraph()
            p_gap.paragraph_format.space_after = Pt(10)

            p_hd = doc.add_paragraph()
            run = p_hd.add_run(labels["section_c_title"])
            run.bold = True
            run.font.size = Pt(11)
            run.font.color.rgb = SGB_BLUE
            p_hd.paragraph_format.space_after = Pt(2)

            self._build_table(doc, labels["sec_a_headers"], rows, row_keys,
                              _SEC_A_WIDTHS, SGB_BLUE)

        doc.save(draft_path)
        return draft_path

    def _build_table_v2(
        self,
        doc,
        headers: list,
        rows: list,
        keys: list,
        col_widths: list,
        header_color: RGBColor,
        section_b_nrs: dict[str, str],
        labels: dict,
    ):
        """Section A v2 table with computed hyperlink column to Section B."""
        n_cols = len(headers)
        link_col_idx = 6  # Abweichung (Sek. B) column
        table = doc.add_table(rows=1, cols=n_cols)
        table.style = "Table Grid"
        self._set_table_fixed(table, col_widths)
        self._update_tbl_grid(table, col_widths)

        hdr_cells = table.rows[0].cells
        for i, hdr in enumerate(headers):
            cell = hdr_cells[i]
            cell.paragraphs[0].clear()
            run = cell.paragraphs[0].add_run(hdr)
            run.bold = True
            run.font.size = Pt(8)
            run.font.color.rgb = RGBColor(255, 255, 255)
            tc = cell._tc
            tcPr = tc.get_or_add_tcPr()
            shd = OxmlElement("w:shd")
            shd.set(qn("w:val"), "clear")
            shd.set(qn("w:color"), "auto")
            shd.set(qn("w:fill"), "004A99")
            tcPr.append(shd)
        self._set_row_col_widths_custom(table.rows[0], col_widths)
        self._mark_header_row_repeat(table.rows[0])

        for row_data in rows:
            row = table.add_row()
            nr = str(row_data.get("nr", "")).strip()
            parts = [p for p in nr.split(".") if p]
            depth = len(parts)
            is_sub_item = depth > 3

            key_values = list(keys)
            for i, key in enumerate(key_values):
                if i >= link_col_idx:
                    break
                val = str(row_data.get(key, ""))
                p_cell = row.cells[i].paragraphs[0]
                if is_sub_item:
                    p_cell.paragraph_format.left_indent = Pt(12 * (depth - 3))
                r = p_cell.add_run(val)
                r.font.size = Pt(8)
                if is_sub_item and key in ("nr", "checklistenpunkt"):
                    r.font.color.rgb = RGBColor(100, 100, 100)
                if row_data.get("status", "") in ("🔴", "RED", "red"):
                    self._shade_cell(row.cells[i], "FFF0F0")

            # Computed link column
            p_link = row.cells[link_col_idx].paragraphs[0]
            if is_sub_item:
                p_link.paragraph_format.left_indent = Pt(12 * (depth - 3))
            if nr in section_b_nrs:
                link_text = labels.get("link_to_section_b", "→ {nr}").format(nr=nr)
                self._add_internal_hyperlink(p_link, link_text, section_b_nrs[nr])
                if row_data.get("status", "") in ("🔴", "RED", "red"):
                    self._shade_cell(row.cells[link_col_idx], "FFF0F0")
            else:
                r = p_link.add_run("—")
                r.font.size = Pt(8)
                if row_data.get("status", "") in ("🔴", "RED", "red"):
                    self._shade_cell(row.cells[link_col_idx], "FFF0F0")

            # Freigabe column
            freigabe_idx = link_col_idx + 1
            if freigabe_idx < len(row.cells):
                val = str(row_data.get("freigabe", ""))
                p_cell = row.cells[freigabe_idx].paragraphs[0]
                if is_sub_item:
                    p_cell.paragraph_format.left_indent = Pt(12 * (depth - 3))
                r = p_cell.add_run(val)
                r.font.size = Pt(8)
                if val.strip() and val.strip() not in ("—", "-", "none", "n/a", "N/A"):
                    r.font.color.rgb = RGBColor(0, 128, 0)
                    r.bold = True
                if row_data.get("status", "") in ("🔴", "RED", "red"):
                    self._shade_cell(row.cells[freigabe_idx], "FFF0F0")

            # Change evidence column (last) -- only meaningful for flipped rows
            evidence_idx = freigabe_idx + 1
            if evidence_idx < len(row.cells):
                val = str(row_data.get("change_evidence", ""))
                p_cell = row.cells[evidence_idx].paragraphs[0]
                if is_sub_item:
                    p_cell.paragraph_format.left_indent = Pt(12 * (depth - 3))
                r = p_cell.add_run(val)
                r.font.size = Pt(8)
                if row_data.get("status", "") in ("🔴", "RED", "red"):
                    self._shade_cell(row.cells[evidence_idx], "FFF0F0")

            self._set_row_col_widths_custom(row, col_widths)

    def _build_table_with_bookmarks(
        self, doc, headers: list, rows: list, keys: list, col_widths: list, header_color: RGBColor
    ):
        """Section B table with bookmarks on the nr column."""
        n_cols = len(headers)
        table = doc.add_table(rows=1, cols=n_cols)
        table.style = "Table Grid"
        self._set_table_fixed(table, col_widths)
        self._update_tbl_grid(table, col_widths)

        hdr_cells = table.rows[0].cells
        for i, hdr in enumerate(headers):
            cell = hdr_cells[i]
            cell.paragraphs[0].clear()
            run = cell.paragraphs[0].add_run(hdr)
            run.bold = True
            run.font.size = Pt(8)
            run.font.color.rgb = RGBColor(255, 255, 255)
            tc = cell._tc
            tcPr = tc.get_or_add_tcPr()
            shd = OxmlElement("w:shd")
            shd.set(qn("w:val"), "clear")
            shd.set(qn("w:color"), "auto")
            shd.set(qn("w:fill"), "004A99")
            tcPr.append(shd)
        self._set_row_col_widths_custom(table.rows[0], col_widths)
        self._mark_header_row_repeat(table.rows[0])

        for row_data in rows:
            row = table.add_row()
            for i, key in enumerate(keys):
                if i >= n_cols:
                    break
                val = str(row_data.get(key, ""))
                p_cell = row.cells[i].paragraphs[0]
                if key == "nr" and val.strip():
                    bm_name = _bookmark_name(val.strip())
                    self._add_bookmark(p_cell, val, bm_name, self._next_bookmark_id())
                else:
                    r = p_cell.add_run(val)
                    r.font.size = Pt(8)
            self._set_row_col_widths_custom(row, col_widths)

    def _append_table_rows_with_bookmarks(
        self, table, rows: list, keys: list, col_widths: list
    ):
        """Append Section B rows with bookmarks on nr cells."""
        n_cols = len(keys)
        for row_data in rows:
            row = table.add_row()
            for i, key in enumerate(keys):
                if i >= n_cols:
                    break
                val = str(row_data.get(key, ""))
                p_cell = row.cells[i].paragraphs[0]
                if key == "nr" and val.strip():
                    bm_name = _bookmark_name(val.strip())
                    self._add_bookmark(p_cell, val, bm_name, self._next_bookmark_id())
                else:
                    r = p_cell.add_run(val)
                    r.font.size = Pt(8)
            self._set_row_col_widths_custom(row, col_widths)

    def _shade_cell(self, cell, fill_hex: str):
        tc = cell._tc
        tcPr = tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), fill_hex)
        tcPr.append(shd)

    def _build_table(self, doc, headers: list, rows: list, keys: list,
                     col_widths: list, header_color: RGBColor):
        """Add a styled table with a header row and data rows."""
        n_cols = len(headers)
        table = doc.add_table(rows=1, cols=n_cols)
        table.style = "Table Grid"
        self._set_table_fixed(table, col_widths)
        self._update_tbl_grid(table, col_widths)

        # Header row
        hdr_cells = table.rows[0].cells
        for i, hdr in enumerate(headers):
            cell = hdr_cells[i]
            cell.paragraphs[0].clear()
            run = cell.paragraphs[0].add_run(hdr)
            run.bold = True
            run.font.size = Pt(8)
            run.font.color.rgb = RGBColor(255, 255, 255)
            # Blue background
            tc = cell._tc
            tcPr = tc.get_or_add_tcPr()
            shd = OxmlElement("w:shd")
            shd.set(qn("w:val"), "clear")
            shd.set(qn("w:color"), "auto")
            shd.set(qn("w:fill"), "004A99")
            tcPr.append(shd)
        self._set_row_col_widths_custom(table.rows[0], col_widths)
        self._mark_header_row_repeat(table.rows[0])

        # Data rows
        for row_data in rows:
            row = table.add_row()
            nr = str(row_data.get("nr", "")).strip()
            parts = [p for p in nr.split(".") if p]
            depth = len(parts)
            is_sub_item = depth > 3

            for i, key in enumerate(keys):
                if i >= n_cols:
                    break
                val = str(row_data.get(key, ""))
                p_cell = row.cells[i].paragraphs[0]
                if is_sub_item:
                    p_cell.paragraph_format.left_indent = Pt(12 * (depth - 3))
                r = p_cell.add_run(val)
                r.font.size = Pt(8)
                if is_sub_item and key in ("nr", "checklistenpunkt"):
                    r.font.color.rgb = RGBColor(100, 100, 100)
                if key in ("freigabe", "zuständigkeit") and val.strip() and val.strip() not in ("—", "-", "none", "n/a", "N/A"):
                    r.font.color.rgb = RGBColor(0, 128, 0)
                    r.bold = True
                # Light red background for RED status rows
                if row_data.get("status", "") in ("🔴", "RED", "red"):
                    tc = row.cells[i]._tc
                    tcPr = tc.get_or_add_tcPr()
                    shd = OxmlElement("w:shd")
                    shd.set(qn("w:val"), "clear")
                    shd.set(qn("w:color"), "auto")
                    shd.set(qn("w:fill"), "FFF0F0")
                    tcPr.append(shd)
            self._set_row_col_widths_custom(row, col_widths)

    def _append_table_rows(self, table, rows: list, keys: list, col_widths: list):
        """Append data rows to an existing styled table."""
        n_cols = len(keys)
        for row_data in rows:
            row = table.add_row()
            nr = str(row_data.get("nr", "")).strip()
            parts = [p for p in nr.split(".") if p]
            depth = len(parts)
            is_sub_item = depth > 3

            for i, key in enumerate(keys):
                if i >= n_cols:
                    break
                val = str(row_data.get(key, ""))
                p_cell = row.cells[i].paragraphs[0]
                if is_sub_item:
                    p_cell.paragraph_format.left_indent = Pt(12 * (depth - 3))
                r = p_cell.add_run(val)
                r.font.size = Pt(8)
                if is_sub_item and key in ("nr", "checklistenpunkt"):
                    r.font.color.rgb = RGBColor(100, 100, 100)
                if key in ("freigabe", "zuständigkeit") and val.strip() and val.strip() not in ("—", "-", "none", "n/a", "N/A"):
                    r.font.color.rgb = RGBColor(0, 128, 0)
                    r.bold = True
                if row_data.get("status", "") in ("🔴", "RED", "red"):
                    tc = row.cells[i]._tc
                    tcPr = tc.get_or_add_tcPr()
                    shd = OxmlElement("w:shd")
                    shd.set(qn("w:val"), "clear")
                    shd.set(qn("w:color"), "auto")
                    shd.set(qn("w:fill"), "FFF0F0")
                    tcPr.append(shd)
            self._set_row_col_widths_custom(row, col_widths)

    def _fit_widths_to_page(self, doc, widths: list[int]) -> list[int]:
        """Scale a column-width template (twips) to exactly fill the doc's usable
        page width, keeping the first column's width (e.g. "Nr.") fixed and
        distributing the remaining usable width across the other columns in
        proportion to their template widths.
        """
        sec = doc.sections[0]
        usable_emu = int(sec.page_width - sec.left_margin - sec.right_margin)
        usable_twips = usable_emu // 635
        if not widths:
            return widths
        if len(widths) == 1:
            return [usable_twips]
        first, rest = widths[0], widths[1:]
        rest_target = usable_twips - first
        rest_sum = sum(rest)
        scaled_rest = [round(w * rest_target / rest_sum) for w in rest]
        scaled_rest[-1] += rest_target - sum(scaled_rest)
        return [first] + scaled_rest

    def _set_doc_footer(self, doc, text: str):
        for section in doc.sections:
            footer = section.footer
            fp = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
            fp.clear()
            r = fp.add_run(text)
            r.font.size = Pt(8)
            r.font.color.rgb = RGBColor(120, 120, 120)

    def _set_row_col_widths_custom(self, row, widths: list):
        """Apply explicit cell widths (twips) to a row."""
        cells = row.cells
        for i, w in enumerate(widths):
            if i >= len(cells):
                break
            tc = cells[i]._tc
            tcPr = tc.find(qn("w:tcPr"))
            if tcPr is None:
                tcPr = OxmlElement("w:tcPr")
                tc.insert(0, tcPr)
            tcW = OxmlElement("w:tcW")
            tcW.set(qn("w:w"), str(w))
            tcW.set(qn("w:type"), "dxa")
            existing = tcPr.find(qn("w:tcW"))
            if existing is not None:
                tcPr.remove(existing)
            tcPr.append(tcW)

    def _insert_paragraph_before_table(self, doc, table, text: str):
        """Insert a paragraph immediately before the given table."""
        body = doc.element.body
        tbl = table._tbl
        idx = body.index(tbl)
        p = doc.add_paragraph()
        body.remove(p._element)
        body.insert(idx, p._element)
        SGB_BLUE = RGBColor(0, 74, 153)
        DARK = RGBColor(30, 30, 30)
        for i, line in enumerate(text.split("\n")):
            run = p.add_run(line if i == 0 else f"\n{line}")
            run.font.size = Pt(9)
            if i == 0:
                run.bold = True
                run.font.color.rgb = SGB_BLUE
            else:
                run.font.color.rgb = DARK
        p.paragraph_format.space_after = Pt(6)

    def _localize_static_template_text(self, doc, labels: dict):
        """Replace the template's German static strings with the localized label.

        Done at run level so the heading's formatting (color/bold) is preserved.
        For German output this is a no-op (source == target).
        """
        for source, label_key in _STATIC_TEMPLATE_LABELS:
            target = labels.get(label_key, source)
            if target == source:
                continue
            for p in doc.paragraphs:
                for run in p.runs:
                    if source in run.text:
                        run.text = run.text.replace(source, target)

    def _apply_replacements(self, container, replacements):
        for p in container.paragraphs:
            for placeholder, value in replacements.items():
                if placeholder in p.text:
                    p.text = p.text.replace(placeholder, value)


def render_internal_report_docx(data: dict, output_path: str, template_path: str | None = None) -> str:
    """Standalone convenience wrapper to render an internal report DOCX."""
    if not template_path or not os.path.exists(template_path):
        try:
            from .server import DEFAULT_TEMPLATE
            if os.path.exists(DEFAULT_TEMPLATE):
                template_path = DEFAULT_TEMPLATE
        except Exception:
            pass

    if not template_path or not os.path.exists(template_path):
        dummy_dir = os.path.join(tempfile.gettempdir(), "sgb_docx_templates")
        os.makedirs(dummy_dir, exist_ok=True)
        template_path = os.path.join(dummy_dir, "dummy_template.docx")
        if not os.path.exists(template_path):
            Document().save(template_path)

    engine = DocxEngine(template_path)
    engine.generate_internal_report_section_a(data, output_path)
    if data.get("section_b"):
        engine.generate_internal_report_section_b(output_path, data)
    if data.get("section_c"):
        engine.generate_internal_report_section_c(output_path, data)
    return output_path

