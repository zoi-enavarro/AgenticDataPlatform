#!/usr/bin/env python3
"""Build Sprint 1-2 Handover Deliverables in Zoi DOCX and Vector PDF Formats.

Processes all 6 grounded markdown documents:
  - 00_Sprint_1_2_Audit_and_Handover_Index.md
  - 01_GCP_5_Project_Topology_and_Infrastructure.md
  - 02_CI_CD_and_Pipeline_Architecture.md
  - 03_BigQuery_Governance_and_Access_Control.md
  - 04_Agent_and_MCP_Delivery_Platform.md
  - 05_Data_Platform_Architecture_Medallion_and_Cortex_Foundation.md

Compiles:
  1. Zoi-branded Word documents (.docx) in docs/handover/sprint-1-2/docx/
  2. Professional vector PDFs (.pdf) with stamped headers and footers in docs/handover/sprint-1-2/pdf/
"""

from __future__ import annotations

import argparse
import html
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import fitz


def find_workspace_root() -> Path:
    """Dynamically locate the workspace root containing docs/handover or sgb-dp-* repos."""
    cwd = Path.cwd().resolve()
    for candidate in [cwd, *cwd.parents]:
        if (candidate / "docs" / "handover").is_dir() or (
            (candidate / "sgb-dp-platform").is_dir() and (candidate / "sgb-dp-agents").is_dir()
        ):
            return candidate
    return cwd


def resolve_zoi_docx() -> Tuple[Path, Path]:
    """Dynamically locate zoi-docx library scripts and document template."""
    scripts_dir = None
    template_path = None

    env_scripts = os.environ.get("ZOI_DOCX_SCRIPTS")
    if env_scripts and Path(env_scripts).is_dir():
        scripts_dir = Path(env_scripts)

    env_template = os.environ.get("ZOI_DOCX_TEMPLATE")
    if env_template and Path(env_template).is_file():
        template_path = Path(env_template)

    if not scripts_dir:
        candidates = [
            Path(__file__).resolve().parent.parent / "scripts" / "zoi-docx" / "scripts",
            Path.home() / ".gemini" / "config" / "skills" / "zoi-docx" / "scripts",
        ]
        for c in candidates:
            if c.is_dir():
                scripts_dir = c
                break

    if not template_path:
        candidates = [
            Path(__file__).resolve().parent.parent / "assets" / "Zoi Documentation Template.docx",
            Path.home() / ".gemini" / "config" / "skills" / "zoi-docx" / "assets" / "Zoi Documentation Template.docx",
        ]
        for c in candidates:
            if c.is_file():
                template_path = c
                break

    if not scripts_dir or not scripts_dir.is_dir():
        raise FileNotFoundError(
            "Could not locate zoi-docx library scripts. Set ZOI_DOCX_SCRIPTS environment variable or ensure zoi-docx is installed."
        )
    if not template_path or not template_path.is_file():
        raise FileNotFoundError(
            "Could not locate Zoi Documentation Template.docx. Set ZOI_DOCX_TEMPLATE environment variable or ensure it exists in skill assets."
        )

    return scripts_dir, template_path


ZOI_DOCX_SCRIPTS, TEMPLATE_PATH = resolve_zoi_docx()
if str(ZOI_DOCX_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(ZOI_DOCX_SCRIPTS))

import docx
from docx import Document
import zoi_docx
from zoi_docx import (
    add_body,
    add_bullet,
    add_code_box,
    add_diagram,
    add_heading,
    add_layer_stack,
    add_note_box,
    add_numbered_item,
    add_section_break,
    add_takeaway_box,
    add_title_page,
    add_zoi_table,
    clear_template_body,
    setup_zoi_styles,
)


def add_c4_diagram(
    doc: Any,
    image_path: str,
    title: str = "",
    level: str = "Container",
    description: str = "",
    landscape: bool = False,
) -> None:
    """Helper to render C4 diagrams within the handover document."""
    caption = f"{level}: {title}" if title else level
    if description:
        add_body(doc, description)
    add_diagram(doc, image_path=image_path, caption=caption)


def add_c4_element_table(doc: Any, headers: List[str], rows: List[List[str]]) -> None:
    """Helper to render C4 element catalog table."""
    add_zoi_table(doc, headers=headers, rows=rows)


def add_c4_legend(doc: Any) -> None:
    """Helper to render C4 legend."""
    pass


WORKSPACE_ROOT = find_workspace_root()
BASE_DIR = Path(os.environ.get("SGB_HANDOVER_DIR", WORKSPACE_ROOT / "docs" / "handover" / "sprint-1-2"))
MD_DIR = BASE_DIR / "md"
DOCX_DIR = BASE_DIR / "docx"
PDF_DIR = BASE_DIR / "pdf"
DIAGRAMS_DIR = BASE_DIR / "diagrams"


def clean_markdown_inline(text: str) -> str:
    """Removes backticks, bolding, and converts markdown links to plain text."""
    out = text.strip()
    out = re.sub(r"`([^`]+)`", r"\1", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"\1", out)
    out = re.sub(r"\*([^*]+)\*", r"\1", out)
    out = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", out)
    return out


def parse_markdown_table(lines: List[str]) -> Tuple[List[str], List[List[str]]]:
    """Parses a markdown table into header and body rows."""
    if len(lines) < 2:
        return [], []

    def parse_row(row_str: str) -> List[str]:
        cells = [c.strip() for c in row_str.strip().strip("|").split("|")]
        return [clean_markdown_inline(c) for c in cells]

    headers = parse_row(lines[0])
    body_rows: List[List[str]] = []

    for r in lines[1:]:
        stripped = r.strip()
        # Skip divider row |:---|:---|
        if re.match(r"^\|?\s*[-:]+[-| :]*$", stripped):
            continue
        cells = parse_row(stripped)
        if cells:
            body_rows.append(cells)

    return headers, body_rows


def extract_metadata_table(content: str) -> Dict[str, str]:
    """Extracts document control metadata key-value pairs."""
    meta: Dict[str, str] = {}
    m = re.search(r"## Document Control & Metadata\s*\n\n(.*?)\n\n---", content, re.DOTALL)
    if not m:
        return meta

    table_block = m.group(1)
    for line in table_block.splitlines():
        if "|" in line:
            parts = [p.strip() for p in line.strip().strip("|").split("|")]
            if len(parts) >= 2:
                key = clean_markdown_inline(parts[0]).rstrip(":")
                val = parts[1].strip()
                meta[key] = val
    return meta


def build_docx_for_document(md_path: Path, output_docx: Path) -> None:
    """Builds a single Zoi-styled DOCX deliverable from markdown."""
    content = md_path.read_text(encoding="utf-8")
    lines = content.splitlines()
    meta = extract_metadata_table(content)

    doc_id = meta.get("Document ID", "SGB-SMIT")
    doc_title = meta.get("Document Title", "Platform Architecture & Handover")
    doc_version = meta.get("Document Version", "1.0")
    classification = meta.get("Classification", "SGB-SMIT Internal / Confidential")
    pub_date = meta.get("Publication Date", "2026-10-29")
    author_str = clean_markdown_inline(meta.get("Primary Author", meta.get("Primary Authors", "Platform Architecture Team")))
    sign_off = clean_markdown_inline(meta.get("Sign-Off Authority", "Dr. René Külheim"))

    meta_footer_str = f"Document ID: {doc_id} | Version: {doc_version} | Date: {pub_date} | {classification}"

    doc = Document(str(TEMPLATE_PATH))
    clear_template_body(doc)
    setup_zoi_styles(doc)

    # Accent and primary title words
    title_parts = doc_title.split(":", 1)
    if len(title_parts) > 1:
        accent_part = title_parts[0].strip()
        primary_part = title_parts[1].strip()
    else:
        accent_part = doc_id
        primary_part = doc_title

    add_title_page(
        doc,
        accent_words=[accent_part],
        primary_words=[primary_part],
        subtitle=f"SOW Sprint 1-2 Handover Deliverable · SGB-SMIT Group\nSign-Off Authority: {sign_off}",
        meta=meta_footer_str,
    )

    in_code = False
    code_lines: List[str] = []
    i = 0
    seen_first_h2 = False

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Handle Code Fences
        if stripped.startswith("```"):
            if not in_code:
                in_code = True
                code_lines = []
            else:
                in_code = False
                code_text = "\n".join(code_lines).rstrip()
                if code_text:
                    add_code_box(doc, code_text)
                code_lines = []
            i += 1
            continue

        if in_code:
            code_lines.append(line)
            i += 1
            continue

        # Handle Horizontal Rules
        if re.match(r"^-{3,}$", stripped):
            i += 1
            continue

        # Handle Images (Diagrams)
        img_match = re.match(r"^!\[(.*?)\]\((.*?)\)$", stripped)
        if img_match:
            caption = img_match.group(1).strip()
            rel_path = img_match.group(2).strip()
            # Resolve relative image path
            img_file = (md_path.parent / rel_path).resolve()
            if img_file.exists():
                c4_level = "Container"
                lower_name = img_file.name.lower()
                if "context" in lower_name:
                    c4_level = "System Context"
                elif "component" in lower_name:
                    c4_level = "Component"
                elif "erd" in lower_name:
                    c4_level = "Data Model"
                elif "sequence" in lower_name:
                    c4_level = "Sequence"

                add_c4_diagram(
                    doc,
                    image_path=str(img_file),
                    title=caption,
                    level=c4_level,
                    description=f"{c4_level} architecture specification for {doc_title}.",
                    landscape=False,
                )
            i += 1
            continue

        # Handle Markdown Tables
        if stripped.startswith("|"):
            table_lines: List[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1

            if len(table_lines) >= 2:
                headers, rows = parse_markdown_table(table_lines)
                if headers and rows:
                    add_zoi_table(doc, headers=headers, rows=rows)
            continue

        # Handle Headings
        h_match = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if h_match:
            level = len(h_match.group(1))
            heading_text = clean_markdown_inline(h_match.group(2))

            if level == 1:
                # Top document title handled by title page
                i += 1
                continue
            elif level == 2:
                if seen_first_h2:
                    add_section_break(doc)
                seen_first_h2 = True
                add_heading(doc, heading_text, level=1)
            elif level == 3:
                add_heading(doc, heading_text, level=2)
            elif level == 4:
                add_heading(doc, heading_text, level=3)
            i += 1
            continue

        # Handle Blockquotes and Callout Notes
        if stripped.startswith(">"):
            quote_text = clean_markdown_inline(stripped.lstrip(">").strip())
            if "UNIVERSAL IDENTITY" in quote_text.upper() or "NON-NEGOTIABLE" in quote_text.upper():
                add_takeaway_box(doc, title="SECURITY ARCHITECTURE MANDATE", text=quote_text)
            else:
                add_note_box(doc, quote_text)
            i += 1
            continue

        # Handle Unordered Lists & Checklists
        bullet_match = re.match(r"^[-*+]\s+(.+)$", stripped)
        if bullet_match:
            b_text = clean_markdown_inline(bullet_match.group(1))
            if b_text.startswith("[ ] "):
                b_text = "☐ " + b_text[4:]
            elif b_text.startswith("[x] ") or b_text.startswith("[X] "):
                b_text = "☑ " + b_text[4:]
            add_bullet(doc, b_text)
            i += 1
            continue

        # Handle Numbered Lists
        num_match = re.match(r"^(\d+)\.\s+(.+)$", stripped)
        if num_match:
            num = int(num_match.group(1))
            num_text = clean_markdown_inline(num_match.group(2))
            add_numbered_item(doc, number=num, text=num_text)
            i += 1
            continue

        # Handle Empty Lines
        if not stripped:
            i += 1
            continue

        # Body Paragraph
        para_lines: List[str] = [stripped]
        i += 1
        while i < len(lines):
            next_line = lines[i].strip()
            if (
                not next_line
                or next_line.startswith("#")
                or next_line.startswith("|")
                or next_line.startswith("```")
                or next_line.startswith(">")
                or next_line.startswith("- ")
                or next_line.startswith("* ")
                or re.match(r"^\d+\.\s+", next_line)
                or next_line.startswith("![")
            ):
                break
            para_lines.append(next_line)
            i += 1

        body_paragraph = clean_markdown_inline(" ".join(para_lines))
        if body_paragraph:
            add_body(doc, body_paragraph)

    output_docx.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_docx))


def convert_markdown_to_pdf_html(md_path: Path) -> str:
    """Converts a markdown document into executive, print-ready HTML for PyMuPDF Story."""
    content = md_path.read_text(encoding="utf-8")
    meta = extract_metadata_table(content)

    doc_id = meta.get("Document ID", "SGB-SMIT")
    doc_title = meta.get("Document Title", "Architecture Specification")
    doc_version = meta.get("Document Version", "1.0")
    classification = meta.get("Classification", "SGB-SMIT Internal / Confidential")
    pub_date = meta.get("Publication Date", "2026-10-29")
    author_str = clean_markdown_inline(meta.get("Primary Author", meta.get("Primary Authors", "Platform Architecture Team")))
    reviewer_str = clean_markdown_inline(meta.get("Peer Reviewer", meta.get("Peer Reviewers", "Platform Review Team")))
    sign_off = clean_markdown_inline(meta.get("Sign-Off Authority", "Dr. René Külheim"))
    deliverables = clean_markdown_inline(meta.get("Aligned SOW Deliverables", "D1.1 - D5.4"))
    adrs = clean_markdown_inline(meta.get("Governing ADRs", "ADR-001 - ADR-016"))

    lines = content.splitlines()

    html_parts: List[str] = []
    html_parts.append("""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  @page {
    size: A4;
    margin: 18mm 16mm 18mm 16mm;
  }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    color: #2C3E50;
    line-height: 1.45;
    font-size: 9.5pt;
  }
  .cover-banner {
    background-color: #0A324E;
    color: #FFFFFF;
    padding: 24px 28px;
    border-radius: 6px;
    margin-bottom: 22px;
  }
  .cover-badge {
    color: #00A4B3;
    font-weight: 800;
    font-size: 10pt;
    text-transform: uppercase;
    letter-spacing: 1.5px;
  }
  .cover-title {
    color: #FFFFFF;
    font-size: 20pt;
    font-weight: 700;
    margin: 8px 0 12px 0;
    line-height: 1.25;
  }
  .cover-subtitle {
    color: #CBD5E1;
    font-size: 10pt;
    margin-bottom: 14px;
  }
  .cover-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    font-size: 8.5pt;
    border-top: 1px solid rgba(255, 255, 255, 0.2);
    padding-top: 10px;
    color: #94A3B8;
  }
  h1 {
    color: #0A324E;
    font-size: 15pt;
    font-weight: 700;
    border-bottom: 2px solid #00A4B3;
    padding-bottom: 4px;
    margin-top: 24px;
    margin-bottom: 12px;
  }
  h2 {
    color: #0A324E;
    font-size: 12.5pt;
    font-weight: 700;
    border-bottom: 1.5px solid #E2E8F0;
    padding-bottom: 4px;
    margin-top: 20px;
    margin-bottom: 10px;
  }
  h3 {
    color: #004772;
    font-size: 10.5pt;
    font-weight: 700;
    margin-top: 14px;
    margin-bottom: 6px;
  }
  h4 {
    color: #00A4B3;
    font-size: 9.5pt;
    font-weight: 700;
    margin-top: 10px;
    margin-bottom: 4px;
  }
  p {
    margin-top: 0;
    margin-bottom: 8px;
    text-align: justify;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    margin: 12px 0 16px 0;
    font-size: 8.5pt;
  }
  th {
    background-color: #0A324E;
    color: #FFFFFF;
    font-weight: 600;
    text-align: left;
    padding: 6px 8px;
    border: 1px solid #0A324E;
  }
  td {
    padding: 5px 8px;
    border: 1px solid #CBD5E1;
    vertical-align: top;
  }
  tr:nth-child(even) td {
    background-color: #F8FAFC;
  }
  pre, code {
    font-family: "SFMono-Regular", Consolas, "Liberation Mono", Menlo, Courier, monospace;
    font-size: 8pt;
  }
  pre {
    background-color: #0F172A;
    color: #E2E8F0;
    padding: 10px 12px;
    border-radius: 4px;
    overflow-x: hidden;
    white-space: pre-wrap;
    word-break: break-all;
    margin: 10px 0;
  }
  code {
    background-color: #F1F5F9;
    color: #0F172A;
    padding: 1px 3px;
    border-radius: 3px;
  }
  pre code {
    background-color: transparent;
    color: inherit;
    padding: 0;
  }
  .callout {
    background-color: #F0F9FF;
    border-left: 4px solid #00A4B3;
    padding: 10px 14px;
    margin: 12px 0;
    border-radius: 0 4px 4px 0;
    font-size: 9pt;
  }
  .callout-title {
    font-weight: 700;
    color: #0A324E;
    margin-bottom: 4px;
  }
  .diagram-container {
    text-align: center;
    margin: 16px 0;
    page-break-inside: avoid;
  }
  .diagram-container img {
    max-width: 95%;
    max-height: 480px;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
  }
  .diagram-caption {
    font-size: 8.5pt;
    color: #64748B;
    font-style: italic;
    margin-top: 6px;
  }
  ul, ol {
    margin-top: 0;
    margin-bottom: 10px;
    padding-left: 20px;
  }
  li {
    margin-bottom: 4px;
  }
</style>
</head>
<body>
""")

    # Cover Banner
    html_parts.append(f"""
<div class="cover-banner">
  <div class="cover-badge">{html.escape(doc_id)} · SOW SPRINT 1–2 HANDOVER</div>
  <div class="cover-title">{html.escape(doc_title)}</div>
  <div class="cover-subtitle">SGB-SMIT Agentic Data and AI Platform · Formal Engineering & Architecture Specification</div>
  <div class="cover-meta">
    <span><strong>Version:</strong> {html.escape(doc_version)}</span>
    <span><strong>Date:</strong> {html.escape(pub_date)}</span>
    <span><strong>Classification:</strong> {html.escape(classification)}</span>
    <span><strong>Authority:</strong> {html.escape(sign_off)}</span>
  </div>
</div>
""")

    i = 0
    in_code = False
    code_lines: List[str] = []

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Code fences
        if stripped.startswith("```"):
            if not in_code:
                in_code = True
                code_lines = []
            else:
                in_code = False
                code_str = "\n".join(code_lines)
                html_parts.append(f"<pre><code>{html.escape(code_str)}</code></pre>")
                code_lines = []
            i += 1
            continue

        if in_code:
            code_lines.append(line)
            i += 1
            continue

        # Skip document title (handled by cover banner)
        if stripped.startswith("# ") and doc_id in stripped:
            i += 1
            continue

        # Headings
        if stripped.startswith("## "):
            h_text = clean_markdown_inline(stripped[3:])
            html_parts.append(f"<h2>{html.escape(h_text)}</h2>")
            i += 1
            continue
        elif stripped.startswith("### "):
            h_text = clean_markdown_inline(stripped[4:])
            html_parts.append(f"<h3>{html.escape(h_text)}</h3>")
            i += 1
            continue
        elif stripped.startswith("#### "):
            h_text = clean_markdown_inline(stripped[5:])
            html_parts.append(f"<h4>{html.escape(h_text)}</h4>")
            i += 1
            continue

        # Images
        img_match = re.match(r"^!\[(.*?)\]\((.*?)\)$", stripped)
        if img_match:
            caption = img_match.group(1).strip()
            rel_path = img_match.group(2).strip()
            img_file = (md_path.parent / rel_path).resolve()
            if img_file.exists():
                html_parts.append(f"""
<div class="diagram-container">
  <img src="{img_file.as_posix()}" alt="{html.escape(caption)}" />
  <div class="diagram-caption">Architecture View: {html.escape(caption)}</div>
</div>
""")
            i += 1
            continue

        # Tables
        if stripped.startswith("|"):
            tbl_lines: List[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i].strip())
                i += 1
            headers, rows = parse_markdown_table(tbl_lines)
            if headers and rows:
                html_parts.append("<table><thead><tr>")
                for h in headers:
                    html_parts.append(f"<th>{html.escape(h)}</th>")
                html_parts.append("</tr></thead><tbody>")
                for r in rows:
                    html_parts.append("<tr>")
                    for c in r:
                        html_parts.append(f"<td>{html.escape(c)}</td>")
                    html_parts.append("</tr>")
                html_parts.append("</tbody></table>")
            continue

        # Blockquotes
        if stripped.startswith(">"):
            q_text = clean_markdown_inline(stripped.lstrip(">").strip())
            html_parts.append(f"""
<div class="callout">
  <div class="callout-title">Architecture Notice</div>
  <div>{html.escape(q_text)}</div>
</div>
""")
            i += 1
            continue

        # Lists
        if stripped.startswith("- ") or stripped.startswith("* "):
            list_items: List[str] = []
            while i < len(lines) and (lines[i].strip().startswith("- ") or lines[i].strip().startswith("* ")):
                item_text = clean_markdown_inline(lines[i].strip()[2:])
                if item_text.startswith("[ ] "):
                    item_text = "☐ " + item_text[4:]
                elif item_text.startswith("[x] ") or item_text.startswith("[X] "):
                    item_text = "☑ " + item_text[4:]
                list_items.append(item_text)
                i += 1
            html_parts.append("<ul>")
            for item in list_items:
                html_parts.append(f"<li>{html.escape(item)}</li>")
            html_parts.append("</ul>")
            continue

        if re.match(r"^\d+\.\s+", stripped):
            num_items: List[str] = []
            while i < len(lines) and re.match(r"^\d+\.\s+", lines[i].strip()):
                m = re.match(r"^\d+\.\s+(.+)$", lines[i].strip())
                if m:
                    num_items.append(clean_markdown_inline(m.group(1)))
                i += 1
            html_parts.append("<ol>")
            for item in num_items:
                html_parts.append(f"<li>{html.escape(item)}</li>")
            html_parts.append("</ol>")
            continue

        # Horizontal rules
        if re.match(r"^-{3,}$", stripped):
            i += 1
            continue

        # Empty lines
        if not stripped:
            i += 1
            continue

        # Paragraph
        para_lines: List[str] = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith("#")
                or nxt.startswith("|")
                or nxt.startswith("```")
                or nxt.startswith(">")
                or nxt.startswith("- ")
                or nxt.startswith("* ")
                or re.match(r"^\d+\.\s+", nxt)
                or nxt.startswith("![")
                or re.match(r"^-{3,}$", nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1
        body_p = clean_markdown_inline(" ".join(para_lines))
        if body_p:
            html_parts.append(f"<p>{html.escape(body_p)}</p>")

    html_parts.append("</body></html>")
    return "\n".join(html_parts)


def build_pdf_for_document(md_path: Path, output_pdf: Path) -> None:
    """Builds a vector PDF from markdown using PyMuPDF Story and stamps running headers/footers."""
    content = md_path.read_text(encoding="utf-8")
    meta = extract_metadata_table(content)
    doc_id = meta.get("Document ID", "SGB-SMIT")
    sign_off = clean_markdown_inline(meta.get("Sign-Off Authority", "Dr. René Külheim"))

    html_source = convert_markdown_to_pdf_html(md_path)
    story = fitz.Story(html_source)

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    temp_pdf = output_pdf.with_suffix(".tmp.pdf")
    writer = fitz.DocumentWriter(str(temp_pdf))

    def rectfn(rect_num, filled):
        mediabox = fitz.Rect(0, 0, 595, 842)  # A4 (pt)
        rect = fitz.Rect(45, 48, 595 - 45, 842 - 48)  # Printable content area with margins
        return mediabox, rect, fitz.Matrix(1, 1)

    story.write(writer, rectfn)
    writer.close()

    # Open the generated PDF and stamp professional running headers and footers
    pdf_doc = fitz.open(str(temp_pdf))
    total_pages = len(pdf_doc)

    for page_idx, page in enumerate(pdf_doc):
        # Header (Top)
        page.insert_text(
            fitz.Point(45, 30),
            f"SGB-SMIT Agentic Data & AI Platform · {doc_id}",
            fontsize=8,
            color=(10 / 255, 50 / 255, 78 / 255),
        )
        page.draw_line(
            fitz.Point(45, 34),
            fitz.Point(595 - 45, 34),
            color=(0 / 255, 164 / 255, 179 / 255),
            width=0.75,
        )

        # Footer (Bottom)
        page.draw_line(
            fitz.Point(45, 842 - 34),
            fitz.Point(595 - 45, 842 - 34),
            color=(203 / 255, 213 / 255, 225 / 255),
            width=0.75,
        )
        page.insert_text(
            fitz.Point(45, 842 - 20),
            f"Classification: SGB-SMIT Internal / Confidential | Sign-Off: {sign_off}",
            fontsize=7.5,
            color=(100 / 255, 116 / 255, 139 / 255),
        )
        page.insert_text(
            fitz.Point(595 - 95, 842 - 20),
            f"Page {page_idx + 1} of {total_pages}",
            fontsize=7.5,
            color=(100 / 255, 116 / 255, 139 / 255),
        )

    pdf_doc.save(str(output_pdf))
    pdf_doc.close()
    if temp_pdf.exists():
        temp_pdf.unlink()


def main():
    parser = argparse.ArgumentParser(description="Build SGB-SMIT Handover Deliverables in Zoi DOCX and Vector PDF Formats")
    parser.add_argument("targets", nargs="*", help="Optional package numbers ('00'-'05') or document names to build. Default: all.")
    parser.add_argument("--handover-dir", type=str, default=None, help="Path to handover directory (defaults to docs/handover/sprint-1-2)")
    args = parser.parse_args()

    global MD_DIR, DOCX_DIR, PDF_DIR, DIAGRAMS_DIR
    if args.handover_dir:
        base = Path(args.handover_dir).resolve()
        MD_DIR = base / "md"
        DOCX_DIR = base / "docx"
        PDF_DIR = base / "pdf"
        DIAGRAMS_DIR = base / "diagrams"

    print("=== SGB-SMIT Sprint 1-2 Handover Package Builder ===")
    print(f"Template: {TEMPLATE_PATH}")
    print(f"Input MD: {MD_DIR}")
    print(f"Output DOCX: {DOCX_DIR}")
    print(f"Output PDF:  {PDF_DIR}")

    DOCX_DIR.mkdir(parents=True, exist_ok=True)
    PDF_DIR.mkdir(parents=True, exist_ok=True)

    all_md_files = sorted(MD_DIR.glob("*.md"))
    if not all_md_files:
        print(f"Error: No markdown files found in {MD_DIR}")
        sys.exit(1)

    if args.targets and "all" not in [t.lower() for t in args.targets]:
        selected = []
        for target in args.targets:
            t = target.strip()
            matched = [f for f in all_md_files if f.stem.startswith(t) or t in f.name]
            if matched:
                selected.extend(matched)
            else:
                print(f"Warning: No markdown matching target '{target}'")
        md_files = list(dict.fromkeys(selected))
        if not md_files:
            print("No matching markdown files to process.")
            sys.exit(1)
    else:
        md_files = all_md_files

    print(f"Building {len(md_files)} document(s)...")

    for md_file in md_files:
        base_name = md_file.stem
        docx_file = DOCX_DIR / f"{base_name}.docx"
        pdf_file = PDF_DIR / f"{base_name}.pdf"

        print(f"\nProcessing {base_name}...")
        print(f"  -> Building DOCX: {docx_file}")
        build_docx_for_document(md_file, docx_file)
        print(f"     Size: {docx_file.stat().st_size:,} bytes")

        print(f"  -> Building PDF:  {pdf_file}")
        build_pdf_for_document(md_file, pdf_file)
        print(f"     Size: {pdf_file.stat().st_size:,} bytes")

    print(f"\nSuccessfully compiled {len(md_files)} Handover deliverable(s)!")


if __name__ == "__main__":
    main()
