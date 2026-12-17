"""
Zoi DOCX helpers — reusable building blocks for Zoi-branded Word documents.

Full specs: reference/ (brand-guide.md, helpers.md, layer-stack-spec.md, …)
Dispatch: SKILL.md
"""

import os
import tempfile

from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


# ── Zoi brand colors ──────────────────────────────────────────────────
PRIMARY     = RGBColor(0x0A, 0x32, 0x4E)  # dark blue — body + headings
SECONDARY   = RGBColor(0x00, 0xA4, 0xB3)  # turquoise — accents, links, H3, bullets
BRIGHT      = RGBColor(0x26, 0xB2, 0xBE)  # bright turquoise — title-page accent
DARK_ACCENT = RGBColor(0x00, 0x47, 0x72)  # notes + code borders
LIME        = RGBColor(0xC7, 0xD4, 0x2E)  # footer separator only
WHITE       = RGBColor(0xFF, 0xFF, 0xFF)

# A4 content width: page 11906 DXA − left 1843 − right 1278 ≈ 8775 DXA ≈ 15.5 cm
CONTENT_WIDTH_CM = Cm(15.5)


# ══════════════════════════════════════════════════════════════════════
# LOW-LEVEL XML HELPERS
# ══════════════════════════════════════════════════════════════════════

def set_cell_shading(cell, color_hex):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), color_hex)
    shd.set(qn("w:val"), "clear")
    cell._tc.get_or_add_tcPr().append(shd)


def set_cell_borders(cell, top=None, bottom=None, left=None, right=None):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_borders = OxmlElement("w:tcBorders")
    for edge, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        if not val:
            continue
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), val.get("style", "single"))
        el.set(qn("w:sz"), str(val.get("size", 8)))
        el.set(qn("w:color"), val.get("color", "0A324E"))
        el.set(qn("w:space"), "0")
        tc_borders.append(el)
    tc_pr.append(tc_borders)


def set_cell_margins(cell, top=57, bottom=57, left=57, right=57):
    tc_pr = cell._tc.get_or_add_tcPr()
    margins = OxmlElement("w:tcMar")
    for edge, val in [("top", top), ("bottom", bottom), ("start", left), ("end", right)]:
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        margins.append(el)
    tc_pr.append(margins)


# ══════════════════════════════════════════════════════════════════════
# TEMPLATE SETUP
# ══════════════════════════════════════════════════════════════════════

def normalize_section_margins(doc):
    """The Zoi template stores some margin values as fractional twips
    (e.g. "1842.51968503937"). python-docx chokes when it later tries to parse
    those as ints (for table width calculation). This rounds them to ints in-place.

    Runs over every <w:pgMar> attribute in every section's <w:sectPr> — safe to
    call repeatedly."""
    for sect in doc.element.body.iter(qn("w:sectPr")):
        pgMar = sect.find(qn("w:pgMar"))
        if pgMar is None:
            continue
        for attr in list(pgMar.attrib):
            val = pgMar.attrib[attr]
            try:
                pgMar.attrib[attr] = str(int(round(float(val))))
            except (TypeError, ValueError):
                pass


def clear_template_body(doc):
    """Strip the template's sample content while preserving headers, footers,
    and the section properties (so logo/footer survive). Also normalises any
    fractional margin values in the section properties.

    Removes <w:p> paragraphs, <w:tbl> tables, and <w:sdt> structured-document-tag
    blocks (the latter wrap things like the template's sample table-of-contents
    field, which would otherwise leak through with stale page numbers)."""
    normalize_section_margins(doc)
    body = doc.element.body
    for child in list(body):
        local = child.tag.split("}")[-1]
        if local not in ("p", "tbl", "sdt"):
            continue
        # Preserve the final paragraph that holds <w:sectPr> for the last section
        if local == "p":
            pPr = child.find(qn("w:pPr"))
            if pPr is not None and pPr.find(qn("w:sectPr")) is not None:
                continue
        body.remove(child)


def fix_footer_green_line(doc):
    """Remove the lime separator line from the footer (kept name for compatibility)."""
    def _remove_drawings(root):
        for node in list(root.iter()):
            local = node.tag.split("}")[-1] if "}" in node.tag else node.tag
            if local in ("drawing", "AlternateContent", "pict"):
                parent = node.getparent()
                if parent is not None:
                    parent.remove(node)

    for section in doc.sections:
        for footer in (section.footer, section.first_page_footer, section.even_page_footer):
            if footer is None:
                continue
            ftr = footer._element
            _remove_drawings(ftr)
            for pBdr in list(ftr.iter(qn("w:pBdr"))):
                pBdr.getparent().remove(pBdr)


def setup_zoi_styles(doc):
    """Apply Zoi fonts, sizes, colors to Normal + Heading 1..4."""
    fix_footer_green_line(doc)
    normal = doc.styles["Normal"]
    normal.font.name = "Montserrat"
    normal.font.size = Pt(11)
    normal.font.color.rgb = PRIMARY
    pf = normal.paragraph_format
    pf.space_before = Pt(4)
    pf.space_after = Pt(4)
    pf.line_spacing = 1.15

    # (name, size_pt, color, bold, montserrat_variant, space_before, space_after)
    configs = [
        ("Heading 1", 20, PRIMARY,   True,  "Montserrat ExtraBold", 4, 4),
        ("Heading 2", 14, PRIMARY,   True,  "Montserrat ExtraBold", 4, 4),
        ("Heading 3", 12, SECONDARY, False, "Montserrat",           6, 6),
        ("Heading 4", 11, PRIMARY,   True,  "Montserrat ExtraBold", 10, 10),
    ]
    for name, size, color, bold, font, before, after in configs:
        s = doc.styles[name]
        s.font.name = font
        s.font.size = Pt(size)
        s.font.color.rgb = color
        s.font.bold = bold
        s.paragraph_format.space_before = Pt(before)
        s.paragraph_format.space_after = Pt(after)


def ensure_bullet_style(doc):
    """Register a 'ZoiBullet' paragraph style if not already present."""
    try:
        return doc.styles["ZoiBullet"]
    except KeyError:
        style = doc.styles.add_style("ZoiBullet", WD_STYLE_TYPE.PARAGRAPH)
        style.font.name = "Montserrat"
        style.font.size = Pt(11)
        style.font.color.rgb = PRIMARY
        pf = style.paragraph_format
        pf.left_indent = Cm(0.63)
        pf.first_line_indent = Cm(-0.63)
        pf.space_before = Pt(2)
        pf.space_after = Pt(2)
        pf.line_spacing = 1.15
        return style


# ══════════════════════════════════════════════════════════════════════
# TITLE PAGE
# ══════════════════════════════════════════════════════════════════════

def add_title_page(doc, accent_words, primary_words, subtitle=None,
                   meta=None, vertical_spaces=4, page_break=True):
    """Render a Zoi-style two-color title page.

    `accent_words` renders in bright turquoise (#26B2BE), `primary_words` in dark blue.
    Pass each as a string (rendered as one line) or a list of strings (one line per entry,
    allowing multi-line titles like "COMPREHENSIVE\\nDOCUMENTATION")."""
    for _ in range(vertical_spaces):
        doc.add_paragraph("")

    accent_lines = [accent_words] if isinstance(accent_words, str) else list(accent_words)
    primary_lines = [primary_words] if isinstance(primary_words, str) else list(primary_words)
    lines = max(len(accent_lines), len(primary_lines))

    for i in range(lines):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        acc = accent_lines[i] if i < len(accent_lines) else ""
        pri = primary_lines[i] if i < len(primary_lines) else ""
        if acc:
            r = p.add_run(acc + (" " if pri else ""))
            r.font.size = Pt(30); r.font.color.rgb = BRIGHT
            r.font.name = "Montserrat ExtraBold"; r.font.bold = True
        if pri:
            r = p.add_run(pri)
            r.font.size = Pt(30); r.font.color.rgb = PRIMARY
            r.font.name = "Montserrat ExtraBold"; r.font.bold = True

    if subtitle:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(subtitle)
        r.font.size = Pt(14); r.font.color.rgb = SECONDARY
        r.font.name = "Montserrat"

    if meta:
        doc.add_paragraph("")
        p = doc.add_paragraph()
        r = p.add_run(meta)
        r.font.size = Pt(11); r.font.color.rgb = PRIMARY
        r.font.name = "Montserrat"

    if page_break:
        doc.add_page_break()


# ══════════════════════════════════════════════════════════════════════
# TEXT HELPERS
# ══════════════════════════════════════════════════════════════════════

def add_heading(doc, text, level=2):
    """Add a heading. Levels 1, 2, 4 are ALL-CAPS automatically; level 3 keeps case as-given."""
    if level in (1, 2, 4):
        text = text.upper()
    return doc.add_heading(text, level=level)


def add_body(doc, text, color=None, size=11):
    """Add a body paragraph in Montserrat at the given size. Default color is PRIMARY."""
    p = doc.add_paragraph(text)
    for run in p.runs:
        run.font.color.rgb = color or PRIMARY
        run.font.name = "Montserrat"
        run.font.size = Pt(size)
    return p


def add_bullet(doc, text, bold_prefix=None):
    """Add a level-0 bullet point with the Zoi teal square marker.

    `bold_prefix` is for short *labels* — "Brand: …", "Cost: …" — that introduce a
    bullet's body. The helper appends ": " automatically. Do NOT pass a number
    ("1.", "2.") as bold_prefix — that produces ugly "■  1.: text". For ordered
    lists use `add_numbered_item` instead.
    """
    if bold_prefix and bold_prefix.rstrip().endswith((".", ":", "—", "-", "?", "!")):
        raise ValueError(
            f"add_bullet bold_prefix={bold_prefix!r} ends with punctuation; "
            "the helper would append ': ' producing ugly output. "
            "For numbered lists call add_numbered_item(doc, n, text); "
            "for labels drop the trailing punctuation."
        )
    ensure_bullet_style(doc)
    p = doc.add_paragraph(style="ZoiBullet")
    marker = p.add_run("■  ")  # teal filled square
    marker.font.color.rgb = SECONDARY
    marker.font.size = Pt(9)
    marker.font.name = "Montserrat"
    if bold_prefix:
        r = p.add_run(bold_prefix + ": ")
        r.bold = True; r.font.color.rgb = SECONDARY
        r.font.name = "Montserrat ExtraBold"; r.font.size = Pt(11)
        r2 = p.add_run(text)
        r2.font.color.rgb = PRIMARY
        r2.font.name = "Montserrat"; r2.font.size = Pt(11)
    else:
        r = p.add_run(text)
        r.font.color.rgb = PRIMARY
        r.font.name = "Montserrat"; r.font.size = Pt(11)
    return p


def ensure_numbered_style(doc):
    """Register a 'ZoiNumbered' paragraph style if not already present."""
    try:
        return doc.styles["ZoiNumbered"]
    except KeyError:
        style = doc.styles.add_style("ZoiNumbered", WD_STYLE_TYPE.PARAGRAPH)
        style.font.name = "Montserrat"
        style.font.size = Pt(11)
        style.font.color.rgb = PRIMARY
        pf = style.paragraph_format
        pf.left_indent = Cm(0.95)
        pf.first_line_indent = Cm(-0.95)
        pf.space_before = Pt(2)
        pf.space_after = Pt(2)
        pf.line_spacing = 1.15
        return style


def add_numbered_item(doc, number, text, bold_prefix=None):
    """Add a numbered (ordered) list item: e.g. "1.  Approve the ADR."

    The number renders bold turquoise, then the body text in primary blue.
    No teal-square bullet marker, no ": " separator after the number.

    Use this for any ordered/sequential list (next steps, procedure steps).
    Do NOT call `add_bullet(..., bold_prefix="1.")` — that produces "■  1.: text".

    Optional `bold_prefix` adds a short label between the number and body, joined
    with an em-dash: "1.  Owner — body text." (no colon to collide with the period).
    """
    ensure_numbered_style(doc)
    p = doc.add_paragraph(style="ZoiNumbered")
    num = p.add_run(f"{number}.  ")
    num.font.color.rgb = SECONDARY
    num.font.bold = True
    num.font.name = "Montserrat ExtraBold"
    num.font.size = Pt(11)
    if bold_prefix:
        r = p.add_run(bold_prefix + " — ")
        r.bold = True
        r.font.color.rgb = SECONDARY
        r.font.name = "Montserrat ExtraBold"
        r.font.size = Pt(11)
    body = p.add_run(text)
    body.font.color.rgb = PRIMARY
    body.font.name = "Montserrat"
    body.font.size = Pt(11)
    return p


def add_highlighted_text(doc, text):
    """Add an ALL-CAPS Montserrat ExtraBold paragraph with a bright turquoise
    background highlight — used for short emphatic callouts inline with body text."""
    p = doc.add_paragraph()
    r = p.add_run(text.upper())
    r.font.name = "Montserrat ExtraBold"
    r.font.size = Pt(11)
    r.font.color.rgb = PRIMARY
    # Apply shading via XML (python-docx has no TextRun.shading property)
    rPr = r._r.get_or_add_rPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), "26B2BE")
    rPr.append(shd)
    return p


# ══════════════════════════════════════════════════════════════════════
# TABLES AND BOXES
# ══════════════════════════════════════════════════════════════════════

def add_zoi_table(doc, headers, rows, col_widths=None):
    """Add a Zoi-styled data table.

    - Header row: dark blue `#0A324E` fill, white Montserrat ExtraBold, ALL-CAPS.
    - Body rows: transparent, horizontal dark-blue borders, invisible white vertical borders.
    - First column of 2/3-column tables is rendered in Montserrat ExtraBold for readability.
    """
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    border_dark = {"color": "0A324E", "size": 8, "style": "single"}
    border_white = {"color": "FFFFFF", "size": 8, "style": "single"}

    # Header row
    for i, header in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = ""
        set_cell_shading(cell, "0A324E")
        set_cell_borders(cell, top=border_dark, bottom=border_dark,
                         left=border_dark, right=border_dark)
        set_cell_margins(cell, top=57, bottom=57, left=85, right=85)
        p = cell.paragraphs[0]
        r = p.add_run(header.upper())
        r.font.color.rgb = WHITE; r.font.bold = True
        r.font.size = Pt(10); r.font.name = "Montserrat ExtraBold"

    # Data rows
    for r_idx, row_data in enumerate(rows):
        for c, val in enumerate(row_data):
            cell = table.rows[r_idx + 1].cells[c]
            cell.text = ""
            set_cell_borders(cell, top=border_dark, bottom=border_dark,
                             left=border_white, right=border_white)
            set_cell_margins(cell, top=57, bottom=57, left=85, right=85)
            p = cell.paragraphs[0]
            if c == 0 and len(headers) <= 3:
                r = p.add_run(val)
                r.font.bold = True
                r.font.color.rgb = PRIMARY
                r.font.size = Pt(10); r.font.name = "Montserrat ExtraBold"
            else:
                r = p.add_run(val)
                r.font.color.rgb = PRIMARY
                r.font.size = Pt(10); r.font.name = "Montserrat"

    if col_widths:
        for i, w in enumerate(col_widths):
            for row in table.rows:
                row.cells[i].width = w

    doc.add_paragraph()
    return table


def add_note_box(doc, text, border_color="004772"):
    """Single-cell full-width table used as a side note / informational callout."""
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.rows[0].cells[0]
    cell.text = ""
    border = {"color": border_color, "size": 12, "style": "single"}
    set_cell_borders(cell, top=border, bottom=border, left=border, right=border)
    set_cell_margins(cell, top=142, bottom=142, left=170, right=170)
    p = cell.paragraphs[0]
    p.paragraph_format.line_spacing = 1.15
    for line in text.split("\n"):
        if p.text == "" and len(p.runs) == 0:
            r = p.add_run(line)
        else:
            p.add_run("\n")
            r = p.add_run(line)
        r.font.color.rgb = PRIMARY
        r.font.size = Pt(11); r.font.name = "Montserrat"
    doc.add_paragraph()
    return table


def add_takeaway_box(doc, title, text):
    """Single-cell turquoise-bordered box with a bold turquoise title then body text."""
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.rows[0].cells[0]
    cell.text = ""
    border = {"color": "00A4B3", "size": 12, "style": "single"}
    set_cell_borders(cell, top=border, bottom=border, left=border, right=border)
    set_cell_margins(cell, top=85, bottom=85, left=142, right=142)
    p = cell.paragraphs[0]
    p.paragraph_format.line_spacing = 1.15
    r_title = p.add_run(title + "\n")
    r_title.font.bold = True; r_title.font.color.rgb = SECONDARY
    r_title.font.size = Pt(11); r_title.font.name = "Montserrat ExtraBold"
    r_body = p.add_run(text)
    r_body.font.color.rgb = PRIMARY
    r_body.font.size = Pt(11); r_body.font.name = "Montserrat"
    doc.add_paragraph()
    return table


def add_code_box(doc, code):
    """Dark-filled single-cell table for code/CLI snippets (white text on dark blue)."""
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.rows[0].cells[0]
    cell.text = ""
    set_cell_shading(cell, "0A324E")
    border = {"color": "004772", "size": 8, "style": "single"}
    set_cell_borders(cell, top=border, bottom=border, left=border, right=border)
    set_cell_margins(cell, top=283, bottom=283, left=283, right=283)
    lines = code.split("\n")
    for i, line in enumerate(lines):
        if i == 0:
            p = cell.paragraphs[0]
        else:
            p = cell.add_paragraph()
        p.paragraph_format.line_spacing = 1.0
        r = p.add_run(line)
        r.font.color.rgb = WHITE
        r.font.size = Pt(10); r.font.name = "Consolas"
    doc.add_paragraph()
    return table


# ══════════════════════════════════════════════════════════════════════
# LAYER STACKS (native Word — preferred for medallion / pipeline architecture)
# ══════════════════════════════════════════════════════════════════════

def add_flow_connector(doc):
    """Centered downward arrow between layer boxes."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run("▼")
    r.font.color.rgb = SECONDARY
    r.font.size = Pt(11)
    r.font.name = "Montserrat ExtraBold"
    return p


def add_layer_box(doc, title, schema, subtitle, lines, validation=None):
    """Single architecture layer — dark-blue header row + body lines in a bordered box.

    `title` is the layer name (e.g. LANDING); `schema` is the catalog/schema id.
    `lines` is a list of detail strings (table prefixes, product names, etc.).
    """
    border = {"color": "004772", "size": 12, "style": "single"}
    seam = {"color": "0A324E", "size": 8, "style": "single"}

    table = doc.add_table(rows=2, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Header row — dark blue, white ALL-CAPS title
    hcell = table.rows[0].cells[0]
    hcell.text = ""
    set_cell_shading(hcell, "0A324E")
    set_cell_borders(hcell, top=border, bottom=seam, left=border, right=border)
    set_cell_margins(hcell, top=85, bottom=85, left=170, right=170)
    hp = hcell.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    hr = hp.add_run(f"{title.upper()} ({schema})")
    hr.font.color.rgb = WHITE
    hr.font.size = Pt(11)
    hr.font.name = "Montserrat ExtraBold"

    # Body row — subtitle + detail lines + optional validation
    bcell = table.rows[1].cells[0]
    bcell.text = ""
    set_cell_borders(bcell, top=seam, bottom=border, left=border, right=border)
    set_cell_margins(bcell, top=113, bottom=113, left=170, right=170)

    sp = bcell.paragraphs[0]
    sp.paragraph_format.space_after = Pt(6)
    sp.paragraph_format.line_spacing = 1.15
    sr = sp.add_run(subtitle)
    sr.font.color.rgb = PRIMARY
    sr.font.size = Pt(11)
    sr.font.name = "Montserrat ExtraBold"

    for line in lines:
        lp = bcell.add_paragraph()
        lp.paragraph_format.space_before = Pt(2)
        lp.paragraph_format.space_after = Pt(2)
        lp.paragraph_format.line_spacing = 1.15
        lr = lp.add_run(line)
        lr.font.color.rgb = PRIMARY
        lr.font.size = Pt(10)
        lr.font.name = "Montserrat"

    if validation:
        vp = bcell.add_paragraph()
        vp.paragraph_format.space_before = Pt(6)
        vp.paragraph_format.line_spacing = 1.15
        vl = vp.add_run("Validierung: ")
        vl.font.color.rgb = SECONDARY
        vl.font.size = Pt(10)
        vl.font.name = "Montserrat ExtraBold"
        vr = vp.add_run(validation)
        vr.font.color.rgb = PRIMARY
        vr.font.size = Pt(10)
        vr.font.name = "Montserrat"

    doc.add_paragraph()
    return table


def add_layer_stack(doc, layers, source=None, footer=None):
    """Vertical stack of architecture layers with ▼ connectors.

    Use for medallion / lakehouse pipelines where each layer is a rich text box
    (LANDING → STAGING → APPLICATION). Prefer this over Mermaid when layers
    contain lists of tables, schemas, or validation rules.

    `layers` — list of dicts passed to add_layer_box:
        title, schema, subtitle, lines (list[str]), validation (optional str)
    `source` — optional label above the stack (e.g. "Quellen")
    `footer` — optional summary line below the last layer
    """
    if source:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(source)
        r.font.color.rgb = PRIMARY
        r.font.size = Pt(12)
        r.font.name = "Montserrat ExtraBold"
        add_flow_connector(doc)

    for i, layer in enumerate(layers):
        add_layer_box(doc, **layer)
        if i < len(layers) - 1:
            add_flow_connector(doc)

    if footer:
        add_flow_connector(doc)
        fp = doc.add_paragraph()
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fp.paragraph_format.space_before = Pt(4)
        fr = fp.add_run(footer)
        fr.font.color.rgb = PRIMARY
        fr.font.size = Pt(11)
        fr.font.name = "Montserrat ExtraBold"

    doc.add_paragraph()
    return doc


def add_source_panel(doc, label, items):
    """Bordered source list — Quellen panel above a layer stack."""
    border = {"color": "004772", "size": 12, "style": "single"}
    table = doc.add_table(rows=2, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    hcell = table.rows[0].cells[0]
    hcell.text = ""
    set_cell_shading(hcell, "E6F3F4")
    set_cell_borders(hcell, top=border, bottom={"color": "00A4B3", "size": 8, "style": "single"},
                     left=border, right=border)
    set_cell_margins(hcell, top=71, bottom=71, left=170, right=170)
    hp = hcell.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    hr = hp.add_run(label)
    hr.font.color.rgb = PRIMARY
    hr.font.size = Pt(11)
    hr.font.name = "Montserrat ExtraBold"

    bcell = table.rows[1].cells[0]
    bcell.text = ""
    set_cell_borders(bcell, top={"color": "00A4B3", "size": 8, "style": "single"},
                     bottom=border, left=border, right=border)
    set_cell_margins(bcell, top=99, bottom=99, left=170, right=170)
    for i, item in enumerate(items):
        p = bcell.paragraphs[0] if i == 0 else bcell.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.15
        r = p.add_run(item)
        r.font.color.rgb = PRIMARY
        r.font.size = Pt(10)
        r.font.name = "Montserrat"

    doc.add_paragraph()
    return table


def add_step_box(doc, title, lines=None):
    """Compact bordered box for a single pipeline step or phase."""
    border = {"color": "004772", "size": 12, "style": "single"}
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.rows[0].cells[0]
    cell.text = ""
    set_cell_borders(cell, top=border, bottom=border, left=border, right=border)
    set_cell_margins(cell, top=99, bottom=99, left=170, right=170)

    p = cell.paragraphs[0]
    p.paragraph_format.line_spacing = 1.15
    tr = p.add_run(title)
    tr.font.color.rgb = PRIMARY
    tr.font.size = Pt(11)
    tr.font.name = "Montserrat ExtraBold"

    for line in lines or []:
        lp = cell.add_paragraph()
        lp.paragraph_format.space_before = Pt(3)
        lp.paragraph_format.space_after = Pt(2)
        lp.paragraph_format.line_spacing = 1.15
        lr = lp.add_run(line)
        lr.font.color.rgb = PRIMARY
        lr.font.size = Pt(10)
        lr.font.name = "Montserrat"

    doc.add_paragraph()
    return table


def add_pipeline_stack(doc, steps):
    """Vertical chain of step boxes with ▼ connectors (linear flows)."""
    for i, step in enumerate(steps):
        add_step_box(doc, step["title"], step.get("lines"))
        if i < len(steps) - 1:
            add_flow_connector(doc)
    doc.add_paragraph()
    return doc


def add_destination_row(doc, destinations):
    """Side-by-side destination boxes below a layer stack."""
    border = {"color": "004772", "size": 12, "style": "single"}
    table = doc.add_table(rows=1, cols=len(destinations))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    for col, dest in enumerate(destinations):
        cell = table.rows[0].cells[col]
        cell.text = ""
        set_cell_borders(cell, top=border, bottom=border, left=border, right=border)
        set_cell_margins(cell, top=99, bottom=99, left=113, right=113)

        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing = 1.15
        tr = p.add_run(dest["title"])
        tr.font.color.rgb = PRIMARY
        tr.font.size = Pt(11)
        tr.font.name = "Montserrat ExtraBold"

        if dest.get("subtitle"):
            sp = cell.add_paragraph()
            sp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            sp.paragraph_format.space_before = Pt(4)
            sr = sp.add_run(dest["subtitle"])
            sr.font.color.rgb = SECONDARY
            sr.font.size = Pt(10)
            sr.font.name = "Montserrat"

    doc.add_paragraph()
    return table


def add_data_flow_stack(doc, sources, layers, destinations, footer=None):
    """End-to-end flow: Quellen panel → medallion layers → destination row."""
    label = sources.get("label", "Quellen")
    items = sources.get("items", [])
    if items:
        add_source_panel(doc, label, items)
        add_flow_connector(doc)

    for i, layer in enumerate(layers):
        add_layer_box(doc, **layer)
        if i < len(layers) - 1:
            add_flow_connector(doc)

    if destinations:
        add_flow_connector(doc)
        add_destination_row(doc, destinations)

    if footer:
        add_flow_connector(doc)
        fp = doc.add_paragraph()
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fp.paragraph_format.space_before = Pt(4)
        fr = fp.add_run(footer)
        fr.font.color.rgb = PRIMARY
        fr.font.size = Pt(11)
        fr.font.name = "Montserrat ExtraBold"

    doc.add_paragraph()
    return doc


# ══════════════════════════════════════════════════════════════════════
# DIAGRAMS (Mermaid PNG — simple flows only)
# ══════════════════════════════════════════════════════════════════════

def add_diagram(doc, image_path, caption=None, width=None):
    """Insert a centered diagram image (PNG recommended).

    Use after previewing with preview_mermaid.py — production docs should
    embed only human-verified PNGs, not render inline without inspection.
    """
    path = os.path.abspath(image_path)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Diagram image not found: {path}")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(path, width=width or CONTENT_WIDTH_CM)

    if caption:
        cap = doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = cap.add_run(caption)
        r.font.color.rgb = PRIMARY
        r.font.name = "Montserrat"
        r.font.size = Pt(10)

    doc.add_paragraph()
    return p

# ══════════════════════════════════════════════════════════════════════
# CONVENIENCE
# ══════════════════════════════════════════════════════════════════════

def add_section_break(doc):
    """Insert a page break to start the next section on a fresh page."""
    doc.add_page_break()


def add_closing_note(doc, contact="your Zoi contact"):
    """Add the standard Zoi closing takeaway box."""
    add_takeaway_box(
        doc,
        title="IF YOU HAVE ANY QUESTIONS, PLEASE ASK...",
        text=f"Reach out to {contact} — we're happy to walk through anything in this document.",
    )
