# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "python-docx>=1.1.0",
#     "pyyaml>=6.0.1",
#     "pydantic>=2.6.0"
# ]
# ///

"""
SGB Agent Fact Sheet Generator
Compiles an executive 2-page Microsoft Word (.docx) Fact Sheet per agent.
Follows SGB-SMIT corporate standards:
- Primary Navy: #004772, Secondary Teal: #00A4B3, Charcoal: #2C3E50
- Soft backgrounds: #F4F6F8 (grey tint) or #F0F7F9 (teal tint)
- Left-accent borders on KPI cards and Human-in-the-Loop callouts
- Strict 2-page print layout with zero trailing page overflow
- Zero emojis in output
- Supports English ("en") and German ("de") localization
"""

import argparse
import re
import sys
import warnings
from pathlib import Path

import docx
import yaml
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Mm, Pt, RGBColor
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

# Corporate Color Palette
HEX_NAVY = "004772"
HEX_TEAL = "00A4B3"
HEX_CHARCOAL = "2C3E50"
HEX_GREY_BG = "F4F6F8"
HEX_TEAL_BG = "F0F7F9"
HEX_BORDER = "D1D5DB"
HEX_WHITE = "FFFFFF"

COLOR_NAVY = RGBColor(0x00, 0x47, 0x72)
COLOR_TEAL = RGBColor(0x00, 0xA4, 0xB3)
COLOR_CHARCOAL = RGBColor(0x2C, 0x3E, 0x50)
COLOR_WHITE = RGBColor(0xFF, 0xFF, 0xFF)

# UI String Localization Mapping
LABELS: dict[str, dict[str, str | list[str]]] = {
    "en": {
        "header_status_banner": "STATUS: {status} | GOVERNANCE: HUMAN-IN-THE-LOOP CO-PILOT | ACCESS: ENTRA ID SSO",
        "header_meta": "Version: {version} | Date: {date}",
        "sec1_title": "1. Business Challenge & Value Proposition",
        "sec1_problem_label": "Problem Statement: ",
        "sec1_solution_label": "Business Solution: ",
        "sec2_title": "2. Core Capabilities & Scenarios",
        "sec2_personas_label": "Target Personas: ",
        "sec2_table_headers": ["Stage", "Trigger / Input", "Outcome / Deliverable"],
        "sec3_title": "3. Business User Workflow",
        "sec3_table_headers": ["Step", "Execution Workflow & Role Responsibilities"],
        "sec3_step_prefix": "Step {step}",
        "sec3_hitl_title": "HUMAN-IN-THE-LOOP GUARANTEE",
        "sec4_title": "4. Enterprise Guardrails",
        "sec5_title": "5. Ownership, Access & Governance",
        "sec5_table_headers": ["Governance Role / Channel", "Designated Contact / Resource Details"],
        "sec5_label_owner": "Business Owner",
        "sec5_label_custodian": "Platform Custodian",
        "sec5_label_access": "Direct Access URL",
        "sec5_label_support": "IT Support Channel",
        "sec5_label_listing_users": "Authorized Users",
    },
    "de": {
        "header_status_banner": "STATUS: {status} | GOVERNANCE: HUMAN-IN-THE-LOOP CO-PILOT | ZUGANG: ENTRA ID SSO",
        "header_meta": "Version: {version} | Datum: {date}",
        "sec1_title": "1. Geschäftliche Herausforderung & Wertschöpfung",
        "sec1_problem_label": "Problemstellung: ",
        "sec1_solution_label": "Lösung: ",
        "sec2_title": "2. Kernfunktionalitäten & Szenarien",
        "sec2_personas_label": "Zielgruppen: ",
        "sec2_table_headers": ["Phase", "Auslöser / Input", "Ergebnis / Output"],
        "sec3_title": "3. Workflow der Fachanwender",
        "sec3_table_headers": ["Schritt", "Prozessschritt & Beschreibung"],
        "sec3_step_prefix": "Schritt {step}",
        "sec3_hitl_title": "HUMAN-IN-THE-LOOP-GARANTIE",
        "sec4_title": "4. Enterprise-Leitplanken & Sicherheit",
        "sec5_title": "5. Verantwortlichkeiten, Zugriff & Governance",
        "sec5_table_headers": ["Rolle", "Zuständigkeit & Kontakt"],
        "sec5_label_owner": "Business Owner",
        "sec5_label_custodian": "Platform Custodian",
        "sec5_label_access": "Direkter Zugangslink",
        "sec5_label_support": "IT-Support-Kanal",
        "sec5_label_listing_users": "Benannte Zugriffsnutzer",
    },
}

STATUS_MAP: dict[str, dict[str, str]] = {
    "en": {
        "production": "PRODUCTION",
        "pilot": "PILOT",
        "in development": "IN DEVELOPMENT",
    },
    "de": {
        "production": "PRODUKTION",
        "pilot": "PILOT",
        "in development": "IN ENTWICKLUNG",
    },
}

# Emoji detection pattern for validation
EMOJI_PATTERN = re.compile(
    r"[\U00010000-\U0010ffff"
    r"\u2600-\u26ff"
    r"\u2700-\u27bf"
    r"\U0001f300-\U0001f9ff"
    r"\U0001fa00-\U0001faff"
    r"]",
    flags=re.UNICODE,
)


def validate_no_emojis(data_dict: dict):
    """Ensures no emojis exist in the fact sheet data structure."""

    def _scan(val, path=""):
        if isinstance(val, str):
            match = EMOJI_PATTERN.search(val)
            if match:
                raise ValueError(f"Prohibited emoji '{match.group(0)}' found in {path}: {val}")
        elif isinstance(val, dict):
            for k, v in val.items():
                _scan(v, f"{path}.{k}" if path else k)
        elif isinstance(val, list):
            for i, v in enumerate(val):
                _scan(v, f"{path}[{i}]")

    _scan(data_dict)


# --- Schema Definition ---


class ValueKPI(BaseModel):
    metric: str = Field(..., max_length=50)
    label: str = Field(..., max_length=100)
    description: str = Field(..., max_length=200)


class Section1(BaseModel):
    problem_statement: str = Field(..., max_length=700)
    business_solution: str = Field(..., max_length=700)
    value_kpis: list[ValueKPI] = Field(..., max_length=3)


class Scenario(BaseModel):
    stage: str = Field(..., max_length=120)
    trigger: str = Field(..., max_length=250)
    outcome: str = Field(..., max_length=250)


class Section2(BaseModel):
    target_personas: list[str]
    scenarios: list[Scenario]
    input_artifacts: list[str]
    output_deliverables: list[str]


class WorkflowStep(BaseModel):
    step: int
    title: str = Field(..., max_length=120)
    actor: str = Field(..., max_length=80)
    action: str = Field(..., max_length=350)


class Section3(BaseModel):
    linear_steps: list[WorkflowStep] = Field(..., max_length=4)
    human_in_the_loop_guarantee: str = Field(..., max_length=600)


class Guardrail(BaseModel):
    title: str = Field(..., max_length=120)
    detail: str = Field(..., max_length=350)


class Section4(BaseModel):
    residency: Guardrail
    zero_training: Guardrail
    access_control: Guardrail
    audit_trail: Guardrail


class Header(BaseModel):
    subtitle: str = Field(..., max_length=150)
    version: str
    last_updated: str
    classification: str


class BusinessOwner(BaseModel):
    name: str
    title: str | None = ""
    email: str | None = ""


class PlatformCustodian(BaseModel):
    name: str
    lead: str | None = ""
    email: str | None = ""


class Section5(BaseModel):
    business_owner: BusinessOwner
    platform_custodian: PlatformCustodian
    gemini_enterprise_link: str
    support_channel: str


_SGB_USER_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@sgb-smit\.group$")


class FactSheetSchema(BaseModel):
    schema_version: str
    agent_name: str
    corporate_id: str
    display_name: str
    readiness_status: str
    sso_access_group: str | None = Field(
        default=None,
        deprecated="Deprecated per ADR-014; use listing_users with named @sgb-smit.group emails instead.",
    )
    listing_users: list[str] | None = None
    header: Header
    section_1_executive_summary: Section1
    section_2_capabilities: Section2
    section_3_workflow: Section3
    section_4_enterprise_guardrails: Section4
    section_5_governance: Section5

    @field_validator("listing_users")
    @classmethod
    def _validate_listing_users(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("listing_users must not be empty when specified (ADR-014)")
        seen: set[str] = set()
        for entry in value:
            if not isinstance(entry, str) or not _SGB_USER_EMAIL_RE.fullmatch(entry):
                raise ValueError(
                    f"listing_users entry {entry!r} must be a named @sgb-smit.group email (ADR-014)"
                )
            lowered = entry.lower()
            if lowered.startswith("grp-"):
                raise ValueError(
                    f"listing_users entry {entry!r} must be a named user, not a group (ADR-014)"
                )
            if lowered in seen:
                raise ValueError(f"listing_users contains duplicate email {entry!r}")
            seen.add(lowered)
        return value

    @model_validator(mode="after")
    def _warn_deprecated_sso_access_group(self) -> "FactSheetSchema":
        if "sso_access_group" in self.model_fields_set and self.__dict__.get("sso_access_group") is not None:
            warnings.warn(
                "sso_access_group is deprecated per ADR-014; use listing_users with named @sgb-smit.group emails instead.",
                DeprecationWarning,
                stacklevel=2,
            )
        return self


# --- Document Formatting Helpers ---


def set_cell_background(cell, hex_color: str):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top=60, bottom=60, left=100, right=100):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'  <w:top w:w="{top}" w:type="dxa"/>'
        f'  <w:left w:w="{left}" w:type="dxa"/>'
        f'  <w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'  <w:right w:w="{right}" w:type="dxa"/>'
        f"</w:tcMar>"
    )
    tcPr.append(tcMar)


def prevent_row_split(table):
    for row in table.rows:
        trPr = row._tr.get_or_add_trPr()
        trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))


def set_table_borders(table, color="D1D5DB", sz=4, val="single"):
    tblPr = table._tbl.tblPr
    tblBorders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(tblBorders)


def set_left_accent_border(cell, hex_color="00A4B3", sz=24):
    """Sets a prominent left accent border with no top, bottom, or right border."""
    tcPr = cell._tc.get_or_add_tcPr()
    for child in list(tcPr):
        if child.tag.endswith("tcBorders"):
            tcPr.remove(child)
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'  <w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{hex_color}"/>'
        f'  <w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f"</w:tcBorders>"
    )
    tcPr.append(tcBorders)


def add_paragraph_bottom_border(p, hex_color="00A4B3", sz=6):
    """Adds a subtle colored accent rule beneath a paragraph."""
    pPr = p._p.get_or_add_pPr()
    for child in list(pPr):
        if child.tag.endswith("pBdr"):
            pPr.remove(child)
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'  <w:bottom w:val="single" w:sz="{sz}" w:space="2" w:color="{hex_color}"/>'
        f"</w:pBdr>"
    )
    pPr.append(pBdr)


def add_paragraph(
    cell,
    text,
    bold=False,
    color=None,
    pt_size=10,
    align=None,
    font_name="Calibri",
    space_before=0,
    space_after=2,
    line_spacing=1.05,
):
    p = cell.add_paragraph()
    if align is not None:
        p.alignment = align

    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line_spacing

    run = p.add_run(text)
    run.font.name = font_name
    run.font.size = Pt(pt_size)
    run.bold = bold
    if color:
        run.font.color.rgb = color
    return p


# --- Fact Sheet Builder ---


class FactSheetBuilder:
    def __init__(self, agent_dir: Path, lang: str = "en"):
        self.agent_dir = agent_dir
        self.lang = lang if lang in LABELS else "en"
        self.labels = LABELS[self.lang]
        self.doc = docx.Document()
        self._setup_page()

    def _setup_page(self):
        section = self.doc.sections[0]
        section.page_width = Mm(210)
        section.page_height = Mm(297)
        section.top_margin = Mm(15)
        section.bottom_margin = Mm(15)
        section.left_margin = Mm(20)
        section.right_margin = Mm(20)

        # Clear default paragraphs
        for p in self.doc.paragraphs:
            p._element.getparent().remove(p._element)

    def render_header(self, data: FactSheetSchema):
        table = self.doc.add_table(rows=2, cols=2)
        table.autofit = False
        prevent_row_split(table)
        set_table_borders(table, color="FFFFFF")

        # Column widths: 6000 + 3638 = 9638 dxa (170mm)
        tblGrid = parse_xml(
            f'<w:tblGrid {nsdecls("w")}>'
            f'<w:gridCol w:w="6000"/>'
            f'<w:gridCol w:w="3638"/>'
            f"</w:tblGrid>"
        )
        table._tbl.insert(1, tblGrid)

        cell_title = table.cell(0, 0)
        set_cell_background(cell_title, HEX_NAVY)
        set_cell_margins(cell_title, top=70, bottom=70, left=100, right=100)

        cell_title.text = ""
        p = cell_title.paragraphs[0]
        p.paragraph_format.space_after = Pt(1)
        run = p.add_run(data.display_name.upper())
        run.font.name = "Montserrat"
        run.font.size = Pt(13)
        run.font.bold = True
        run.font.color.rgb = COLOR_WHITE

        p2 = cell_title.add_paragraph()
        p2.paragraph_format.space_after = Pt(0)
        run2 = p2.add_run(f"{data.header.subtitle}")
        run2.font.name = "Calibri"
        run2.font.size = Pt(9.5)
        run2.font.color.rgb = COLOR_WHITE

        cell_meta = table.cell(0, 1)
        set_cell_background(cell_meta, HEX_TEAL)
        set_cell_margins(cell_meta, top=70, bottom=70, left=100, right=100)
        cell_meta.text = ""
        p_m = cell_meta.paragraphs[0]
        p_m.paragraph_format.space_after = Pt(0)
        p_m.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r_m = p_m.add_run(f"ID: {data.corporate_id}")
        r_m.font.name = "Montserrat"
        r_m.font.size = Pt(9)
        r_m.font.bold = True
        r_m.font.color.rgb = COLOR_WHITE

        row1 = table.rows[1]
        for idx in range(2):
            set_cell_background(row1.cells[idx], HEX_GREY_BG)
            set_cell_margins(row1.cells[idx], top=40, bottom=40, left=100, right=100)

        status_map = STATUS_MAP.get(self.lang, STATUS_MAP["en"])
        status_text = status_map.get(data.readiness_status.lower(), data.readiness_status.upper())
        gov_text = self.labels["header_status_banner"].format(status=status_text)

        row1.cells[0].text = ""
        p_g = row1.cells[0].paragraphs[0]
        p_g.paragraph_format.space_after = Pt(0)
        r_g = p_g.add_run(gov_text)
        r_g.font.name = "Calibri"
        r_g.font.size = Pt(8)
        r_g.font.bold = True
        r_g.font.color.rgb = COLOR_CHARCOAL

        meta_text = self.labels["header_meta"].format(
            version=data.header.version, date=data.header.last_updated
        )
        row1.cells[1].text = ""
        p_g2 = row1.cells[1].paragraphs[0]
        p_g2.paragraph_format.space_after = Pt(0)
        p_g2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r_g2 = p_g2.add_run(meta_text)
        r_g2.font.name = "Calibri"
        r_g2.font.size = Pt(8)
        r_g2.font.color.rgb = COLOR_CHARCOAL

    def _add_section_title(self, title: str):
        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(title.upper())
        run.font.name = "Montserrat"
        run.font.size = Pt(10.5)
        run.font.bold = True
        run.font.color.rgb = COLOR_NAVY
        add_paragraph_bottom_border(p, hex_color=HEX_TEAL, sz=6)

    def render_section_1_summary(self, data: FactSheetSchema):
        self._add_section_title(str(self.labels["sec1_title"]))

        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.05
        run1 = p.add_run(str(self.labels["sec1_problem_label"]))
        run1.font.bold = True
        run1.font.color.rgb = COLOR_CHARCOAL
        run1.font.name = "Calibri"
        run1.font.size = Pt(9.5)

        run2 = p.add_run(data.section_1_executive_summary.problem_statement)
        run2.font.color.rgb = COLOR_CHARCOAL
        run2.font.name = "Calibri"
        run2.font.size = Pt(9.5)

        p2 = self.doc.add_paragraph()
        p2.paragraph_format.space_before = Pt(1)
        p2.paragraph_format.space_after = Pt(4)
        p2.paragraph_format.line_spacing = 1.05
        run3 = p2.add_run(str(self.labels["sec1_solution_label"]))
        run3.font.bold = True
        run3.font.color.rgb = COLOR_CHARCOAL
        run3.font.name = "Calibri"
        run3.font.size = Pt(9.5)

        run4 = p2.add_run(data.section_1_executive_summary.business_solution)
        run4.font.color.rgb = COLOR_CHARCOAL
        run4.font.name = "Calibri"
        run4.font.size = Pt(9.5)

        # KPIs
        table = self.doc.add_table(rows=1, cols=3)
        prevent_row_split(table)
        set_table_borders(table, color="FFFFFF")

        tblGrid = parse_xml(
            f'<w:tblGrid {nsdecls("w")}>'
            f'<w:gridCol w:w="3212"/>'
            f'<w:gridCol w:w="3212"/>'
            f'<w:gridCol w:w="3214"/>'
            f"</w:tblGrid>"
        )
        table._tbl.insert(1, tblGrid)

        for idx, kpi in enumerate(data.section_1_executive_summary.value_kpis):
            cell = table.cell(0, idx)
            set_cell_background(cell, HEX_TEAL_BG)
            set_cell_margins(cell, top=80, bottom=80, left=120, right=100)
            set_left_accent_border(cell, hex_color=HEX_TEAL, sz=24)

            cell.text = ""
            add_paragraph(
                cell,
                kpi.metric,
                bold=True,
                color=COLOR_NAVY,
                pt_size=15,
                align=WD_ALIGN_PARAGRAPH.CENTER,
                font_name="Montserrat",
                space_after=1,
            )
            add_paragraph(
                cell,
                kpi.label,
                bold=True,
                color=COLOR_CHARCOAL,
                pt_size=8.5,
                align=WD_ALIGN_PARAGRAPH.CENTER,
                font_name="Montserrat",
                space_after=2,
            )
            add_paragraph(
                cell,
                kpi.description,
                color=COLOR_CHARCOAL,
                pt_size=8,
                align=WD_ALIGN_PARAGRAPH.CENTER,
                space_after=0,
            )

    def render_section_2_capabilities(self, data: FactSheetSchema):
        self._add_section_title(str(self.labels["sec2_title"]))

        # Target personas compact badge line
        p_personas = self.doc.add_paragraph()
        p_personas.paragraph_format.space_before = Pt(2)
        p_personas.paragraph_format.space_after = Pt(3)
        r_lbl = p_personas.add_run(str(self.labels["sec2_personas_label"]))
        r_lbl.font.name = "Calibri"
        r_lbl.font.size = Pt(9)
        r_lbl.font.bold = True
        r_lbl.font.color.rgb = COLOR_NAVY

        r_val = p_personas.add_run(" • ".join(data.section_2_capabilities.target_personas))
        r_val.font.name = "Calibri"
        r_val.font.size = Pt(9)
        r_val.font.color.rgb = COLOR_CHARCOAL

        # Scenarios Table
        table = self.doc.add_table(rows=len(data.section_2_capabilities.scenarios) + 1, cols=3)
        prevent_row_split(table)
        set_table_borders(table, color=HEX_BORDER)

        tblGrid = parse_xml(
            f'<w:tblGrid {nsdecls("w")}>'
            f'<w:gridCol w:w="2500"/>'
            f'<w:gridCol w:w="3569"/>'
            f'<w:gridCol w:w="3569"/>'
            f"</w:tblGrid>"
        )
        table._tbl.insert(1, tblGrid)

        # Header
        hdr_cells = table.rows[0].cells
        headers = self.labels["sec2_table_headers"]
        for i, text in enumerate(headers):
            set_cell_background(hdr_cells[i], HEX_NAVY)
            set_cell_margins(hdr_cells[i], top=35, bottom=35, left=80, right=80)
            hdr_cells[i].text = ""
            add_paragraph(
                hdr_cells[i],
                text,
                bold=True,
                color=COLOR_WHITE,
                pt_size=8.5,
                font_name="Montserrat",
                space_after=0,
            )

        for r_idx, scenario in enumerate(data.section_2_capabilities.scenarios):
            row_cells = table.rows[r_idx + 1].cells
            bg_color = HEX_WHITE if r_idx % 2 == 0 else HEX_GREY_BG
            for c in row_cells:
                set_cell_background(c, bg_color)
                set_cell_margins(c, top=35, bottom=35, left=80, right=80)

            row_cells[0].text = ""
            add_paragraph(
                row_cells[0],
                scenario.stage,
                bold=True,
                color=COLOR_CHARCOAL,
                pt_size=8.5,
                space_after=0,
            )
            row_cells[1].text = ""
            add_paragraph(
                row_cells[1],
                scenario.trigger,
                color=COLOR_CHARCOAL,
                pt_size=8.5,
                space_after=0,
            )
            row_cells[2].text = ""
            add_paragraph(
                row_cells[2],
                scenario.outcome,
                color=COLOR_CHARCOAL,
                pt_size=8.5,
                space_after=0,
            )

    def render_page_break(self):
        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 0.5
        p.add_run().add_break(docx.enum.text.WD_BREAK.PAGE)

    def render_section_3_workflow(self, data: FactSheetSchema):
        self._add_section_title(str(self.labels["sec3_title"]))

        table = self.doc.add_table(rows=len(data.section_3_workflow.linear_steps) + 1, cols=2)
        prevent_row_split(table)
        set_table_borders(table, color=HEX_BORDER)

        tblGrid = parse_xml(
            f'<w:tblGrid {nsdecls("w")}>'
            f'<w:gridCol w:w="1500"/>'
            f'<w:gridCol w:w="8138"/>'
            f"</w:tblGrid>"
        )
        table._tbl.insert(1, tblGrid)

        # Header row
        hdr_cells = table.rows[0].cells
        hdr_headers = self.labels["sec3_table_headers"]
        for i, text in enumerate(hdr_headers):
            set_cell_background(hdr_cells[i], HEX_NAVY)
            set_cell_margins(hdr_cells[i], top=35, bottom=35, left=80, right=80)
            hdr_cells[i].text = ""
            add_paragraph(
                hdr_cells[i],
                text,
                bold=True,
                color=COLOR_WHITE,
                pt_size=8.5,
                font_name="Montserrat",
                space_after=0,
            )

        step_prefix_fmt = str(self.labels["sec3_step_prefix"])
        for r_idx, step in enumerate(data.section_3_workflow.linear_steps):
            row_cells = table.rows[r_idx + 1].cells
            bg_color = HEX_WHITE if r_idx % 2 == 0 else HEX_GREY_BG
            for c in row_cells:
                set_cell_background(c, bg_color)
                set_cell_margins(c, top=40, bottom=40, left=80, right=80)

            row_cells[0].text = ""
            add_paragraph(
                row_cells[0],
                step_prefix_fmt.format(step=step.step),
                bold=True,
                color=COLOR_NAVY,
                pt_size=9,
                font_name="Montserrat",
                space_after=0,
            )

            row_cells[1].text = ""
            add_paragraph(
                row_cells[1],
                f"{step.title} ({step.actor})",
                bold=True,
                color=COLOR_CHARCOAL,
                pt_size=8.5,
                font_name="Montserrat",
                space_after=1,
            )
            add_paragraph(
                row_cells[1],
                step.action,
                color=COLOR_CHARCOAL,
                pt_size=8.5,
                space_after=0,
            )

        p_space = self.doc.add_paragraph()
        p_space.paragraph_format.space_before = Pt(0)
        p_space.paragraph_format.space_after = Pt(2)
        p_space.paragraph_format.line_spacing = 0.5

        # Human in the loop callout
        callout = self.doc.add_table(rows=1, cols=1)
        prevent_row_split(callout)
        set_table_borders(callout, color="FFFFFF")
        cell = callout.cell(0, 0)
        set_cell_background(cell, HEX_TEAL_BG)
        set_cell_margins(cell, top=70, bottom=70, left=160, right=120)
        set_left_accent_border(cell, hex_color=HEX_TEAL, sz=24)

        cell.text = ""
        add_paragraph(
            cell,
            str(self.labels["sec3_hitl_title"]),
            bold=True,
            color=COLOR_NAVY,
            pt_size=9.5,
            font_name="Montserrat",
            space_after=2,
        )
        add_paragraph(
            cell,
            data.section_3_workflow.human_in_the_loop_guarantee.strip(),
            color=COLOR_CHARCOAL,
            pt_size=8.5,
            space_after=0,
        )

    def render_section_4_guardrails(self, data: FactSheetSchema):
        self._add_section_title(str(self.labels["sec4_title"]))

        table = self.doc.add_table(rows=2, cols=2)
        prevent_row_split(table)
        set_table_borders(table, color="FFFFFF", sz=8)

        tblGrid = parse_xml(
            f'<w:tblGrid {nsdecls("w")}>'
            f'<w:gridCol w:w="4819"/>'
            f'<w:gridCol w:w="4819"/>'
            f"</w:tblGrid>"
        )
        table._tbl.insert(1, tblGrid)

        guardrails = [
            data.section_4_enterprise_guardrails.residency,
            data.section_4_enterprise_guardrails.zero_training,
            data.section_4_enterprise_guardrails.access_control,
            data.section_4_enterprise_guardrails.audit_trail,
        ]

        for i, guardrail in enumerate(guardrails):
            row = i // 2
            col = i % 2
            cell = table.cell(row, col)
            set_cell_background(cell, HEX_GREY_BG)
            set_cell_margins(cell, top=60, bottom=60, left=100, right=100)

            cell.text = ""
            add_paragraph(
                cell,
                guardrail.title,
                bold=True,
                color=COLOR_NAVY,
                pt_size=9,
                font_name="Montserrat",
                space_after=1,
            )
            add_paragraph(
                cell,
                guardrail.detail,
                color=COLOR_CHARCOAL,
                pt_size=8,
                space_after=0,
            )

    def render_section_5_governance(self, data: FactSheetSchema):
        self._add_section_title(str(self.labels["sec5_title"]))

        bo = data.section_5_governance.business_owner
        if bo.title and bo.email:
            bo_val = f"{bo.name} ({bo.title}) — {bo.email}"
        elif bo.title:
            bo_val = f"{bo.name} ({bo.title})"
        elif bo.email:
            bo_val = f"{bo.name} — {bo.email}"
        else:
            bo_val = bo.name

        pc = data.section_5_governance.platform_custodian
        if pc.lead and pc.email:
            pc_val = f"{pc.name} ({pc.lead}) — {pc.email}"
        elif pc.lead:
            pc_val = f"{pc.name} ({pc.lead})"
        elif pc.email:
            pc_val = f"{pc.name} — {pc.email}"
        else:
            pc_val = pc.name

        rows_data = [
            (str(self.labels["sec5_label_owner"]), bo_val),
            (str(self.labels["sec5_label_custodian"]), pc_val),
            (str(self.labels["sec5_label_access"]), data.section_5_governance.gemini_enterprise_link),
            (str(self.labels["sec5_label_support"]), data.section_5_governance.support_channel),
        ]
        if data.listing_users:
            rows_data.append(
                (str(self.labels["sec5_label_listing_users"]), ", ".join(data.listing_users))
            )

        table = self.doc.add_table(rows=len(rows_data) + 1, cols=2)
        prevent_row_split(table)
        set_table_borders(table, color=HEX_BORDER)

        tblGrid = parse_xml(
            f'<w:tblGrid {nsdecls("w")}>'
            f'<w:gridCol w:w="2600"/>'
            f'<w:gridCol w:w="7038"/>'
            f"</w:tblGrid>"
        )
        table._tbl.insert(1, tblGrid)

        # Header row
        hdr_cells = table.rows[0].cells
        hdr_headers = self.labels["sec5_table_headers"]
        for i, text in enumerate(hdr_headers):
            set_cell_background(hdr_cells[i], HEX_NAVY)
            set_cell_margins(hdr_cells[i], top=35, bottom=35, left=80, right=80)
            hdr_cells[i].text = ""
            add_paragraph(
                hdr_cells[i],
                text,
                bold=True,
                color=COLOR_WHITE,
                pt_size=8.5,
                font_name="Montserrat",
                space_after=0,
            )

        for r_idx, (label, val) in enumerate(rows_data):
            row_cells = table.rows[r_idx + 1].cells
            set_cell_background(row_cells[0], HEX_GREY_BG)
            set_cell_margins(row_cells[0], top=35, bottom=35, left=80, right=80)
            row_cells[0].text = ""
            add_paragraph(
                row_cells[0],
                label,
                bold=True,
                color=COLOR_CHARCOAL,
                pt_size=8.5,
                space_after=0,
            )

            set_cell_background(row_cells[1], HEX_WHITE)
            set_cell_margins(row_cells[1], top=35, bottom=35, left=80, right=80)
            row_cells[1].text = ""
            add_paragraph(
                row_cells[1],
                val,
                color=COLOR_CHARCOAL,
                pt_size=8.5,
                space_after=0,
            )

        # Strictly no trailing blank paragraphs appended here to prevent 3rd page overflow.

    def save(self, output_path: Path):
        self.doc.save(str(output_path))


def generate_fact_sheet(agent_dir: Path, out_path: Path, lang: str = "en") -> bool:
    if lang != "en":
        lang_yaml = agent_dir / f"fact_sheet.{lang}.yaml"
        if lang_yaml.exists():
            yaml_path = lang_yaml
        else:
            print(
                f"Warning: {lang_yaml.name} not found for {agent_dir.name}; "
                f"falling back to English fact_sheet.yaml with '{lang}' UI labels."
            )
            yaml_path = agent_dir / "fact_sheet.yaml"
    else:
        yaml_path = agent_dir / "fact_sheet.yaml"

    if not yaml_path.exists():
        print(f"Skipping {agent_dir.name}: no fact_sheet.yaml found.")
        return False

    with open(yaml_path, "r", encoding="utf-8") as f:
        data_dict = yaml.safe_load(f)

    validate_no_emojis(data_dict)

    try:
        data = FactSheetSchema(**data_dict)
    except ValidationError as e:
        print(f"Validation error in {yaml_path}:\n{e}")
        return False

    builder = FactSheetBuilder(agent_dir, lang=lang)
    builder.render_header(data)
    builder.render_section_1_summary(data)
    builder.render_section_2_capabilities(data)
    builder.render_page_break()
    builder.render_section_3_workflow(data)
    builder.render_section_4_guardrails(data)
    builder.render_section_5_governance(data)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    builder.save(out_path)
    print(f"Generated {out_path}")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate Agent Fact Sheet")
    parser.add_argument("agent_dir", help="Path to agent directory")
    parser.add_argument("out_path", help="Path to save the .docx")
    parser.add_argument(
        "--lang",
        choices=["en", "de"],
        default="en",
        help="Language for the fact sheet (default: en)",
    )
    args = parser.parse_args()

    success = generate_fact_sheet(
        Path(args.agent_dir), Path(args.out_path), lang=args.lang
    )
    if not success:
        sys.exit(1)
