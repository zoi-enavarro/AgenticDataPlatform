"""Deterministic parser for our own SGB internal-report .docx files.
Supports hierarchical dot-notation checklist sub-items (e.g., 1.1.6.1) in Section A and B.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any

from ..report_labels import _INTERNAL_LABELS
from docx.oxml.ns import qn
from docx.table import Table

_REPO_ROOT = Path(__file__).resolve().parents[2]
_AGENT_FILES = _REPO_ROOT / "Agent Files"
_SEARCH_ROOTS = (_REPO_ROOT, _AGENT_FILES)

_SEC_A_KEYS = [
    "nr",
    "checklistenpunkt",
    "fundstelle",
    "status",
    "grundlage",
    "norm",
    "freigabe",
]
_SEC_B_KEYS = [
    "nr",
    "grundlage",
    "dokument",
    "ort",
    "problem",
    "aktueller_text",
    "empfehlung",
    "norm",
]
_SEC_A_V2_KEYS = [
    "nr",
    "checklistenpunkt",
    "fundstelle",
    "status_initial",
    "status",
    "grundlage",
    "abweichung",
    "freigabe",
]

_BU_RE = re.compile(r"BU:\s*([A-Za-z0-9_-]+)", re.IGNORECASE)
_ITERATION_RE = re.compile(r"(?:durchlauf|iteration)\s*:?\s*(\d+)", re.IGNORECASE)
_VALUE_RE = re.compile(r"Contract value:\s*([^,]+)", re.IGNORECASE)
_QUANTITY_RE = re.compile(r"Quantity:\s*([^,]+)", re.IGNORECASE)


def _normalize_header(text: str) -> str:
    return " ".join(str(text or "").lower().split())


def _cell_text(cell) -> str:
    return " ".join(p.text.strip() for p in cell.paragraphs if p.text.strip()).strip()


def _headers_match(row_headers: list[str], expected: list[str]) -> bool:
    if len(row_headers) != len(expected):
        return False
    return all(_normalize_header(a) == _normalize_header(b) for a, b in zip(row_headers, expected))


def _identify_table(headers: list[str]) -> tuple[str, str] | None:
    """Return (section, lang) or None."""
    for lang in ("de", "en"):
        labels = _INTERNAL_LABELS[lang]
        if _headers_match(headers, labels["sec_a_headers"]):
            return "section_a", lang
        if _headers_match(headers, labels["sec_b_headers"]):
            return "section_b", lang
        if "sec_a_headers_v2" in labels and _headers_match(headers, labels["sec_a_headers_v2"]):
            return "section_a_v2", lang
    return None


_SECTION_HEADING_KEYS: dict[str, tuple[str, ...]] = {
    "section_a": ("section_a_title",),
    "section_a_v2": ("section_a_title_v2",),
    "section_b": ("section_b_title", "section_b_title_v2"),
    "section_c": ("section_c_title",),
}


def _identify_section_by_heading(heading_text: str) -> tuple[str, str] | None:
    """Return (section, lang) by matching a preceding paragraph against known section titles.

    Needed because Section C shares identical column headers with Section A v1
    (both use ``sec_a_headers``) — the only reliable way to tell them apart is
    the section-title paragraph that immediately precedes each table.
    """
    normalized = _normalize_header(heading_text)
    if not normalized:
        return None
    for lang in ("de", "en"):
        labels = _INTERNAL_LABELS[lang]
        for section, keys in _SECTION_HEADING_KEYS.items():
            for key in keys:
                label = labels.get(key)
                if label and _normalize_header(label) == normalized:
                    return section, lang
    return None


def _iter_tables_with_preceding_heading(doc) -> list[tuple[Table, str]]:
    """Yield (table, preceding_paragraph_text) pairs in document order."""
    pairs: list[tuple[Table, str]] = []
    last_text = ""
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            text = "".join(node.text or "" for node in child.iter(qn("w:t"))).strip()
            if text:
                last_text = text
        elif child.tag == qn("w:tbl"):
            pairs.append((Table(child, doc), last_text))
    return pairs


def _detect_iteration(text: str) -> int | None:
    m = _ITERATION_RE.search(text or "")
    return int(m.group(1)) if m else None


def _rows_from_table(table, keys: list[str]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for row in table.rows[1:]:
        values = [_cell_text(cell) for cell in row.cells[: len(keys)]]
        if not any(values):
            continue
        while len(values) < len(keys):
            values.append("")
        rows.append(dict(zip(keys, values)))
    return rows


def _extract_project_info(doc) -> dict[str, str]:
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    topic = paragraphs[0] if paragraphs else ""
    introduction = paragraphs[1] if len(paragraphs) > 1 else ""
    return {"topic": topic, "introduction": introduction}


def _detect_bu(text: str) -> str:
    m = _BU_RE.search(text or "")
    return m.group(1).strip() if m else ""


def _detect_contract_value(text: str) -> str:
    m = _VALUE_RE.search(text or "")
    return m.group(1).strip() if m else ""


def _detect_quantity(text: str) -> str:
    m = _QUANTITY_RE.search(text or "")
    return m.group(1).strip() if m else ""


def _resolve_docx_path(file_path: str) -> Path | None:
    raw = (file_path or "").strip().strip('"').strip("'")
    if not raw:
        return None

    candidate = Path(raw).expanduser()
    if candidate.is_file():
        return candidate.resolve()

    cwd_candidate = (Path.cwd() / candidate).resolve()
    if cwd_candidate.is_file():
        return cwd_candidate

    name = candidate.name
    if not name.lower().endswith(".docx"):
        name = f"{name}.docx" if "." not in name else name

    for root in _SEARCH_ROOTS:
        if not root.is_dir():
            continue
        try:
            for hit in root.rglob(name):
                if hit.is_file():
                    return hit.resolve()
        except OSError:
            continue
    return None


def parse_internal_report_docx(path: str | Path) -> dict[str, Any]:
    """Parse our own internal-report .docx into structured section rows."""
    from docx import Document

    doc_path = Path(path)
    if not doc_path.is_file():
        return {
            "matched": False,
            "error": f"File not found: {path}",
            "raw_text": "",
            "section_a": [],
            "section_b": [],
            "section_c": [],
            "iteration": None,
        }

    doc = Document(str(doc_path))
    project_info = _extract_project_info(doc)
    bu = _detect_bu(project_info.get("introduction", ""))
    contract_value = _detect_contract_value(project_info.get("introduction", ""))
    quantity = _detect_quantity(project_info.get("introduction", ""))

    section_a: list[dict[str, str]] = []
    section_b: list[dict[str, str]] = []
    section_c: list[dict[str, str]] = []
    output_language = "en"
    matched = False

    for table, heading_text in _iter_tables_with_preceding_heading(doc):
        if not table.rows:
            continue
        identified = _identify_section_by_heading(heading_text)
        if not identified:
            headers = [_cell_text(cell) for cell in table.rows[0].cells]
            identified = _identify_table(headers)
        if not identified:
            continue
        section, lang = identified
        output_language = lang
        matched = True
        if section == "section_a":
            section_a = _rows_from_table(table, _SEC_A_KEYS)
        elif section == "section_a_v2":
            section_a = _rows_from_table(table, _SEC_A_V2_KEYS)
            # Normalize v2 rows to v1 keys for downstream Stage-2 logic
            for row in section_a:
                row.setdefault("status_initial", row.get("status", ""))
        elif section == "section_b":
            section_b = _rows_from_table(table, _SEC_B_KEYS)
        elif section == "section_c":
            section_c = _rows_from_table(table, _SEC_A_KEYS)

    all_text = "\n".join(p.text for p in doc.paragraphs)
    iteration = _detect_iteration(all_text)

    raw_parts: list[str] = []
    if not matched:
        for p in doc.paragraphs:
            if p.text.strip():
                raw_parts.append(p.text.strip())
        for table in doc.tables:
            for row in table.rows:
                cells = [_cell_text(c) for c in row.cells]
                if any(cells):
                    raw_parts.append(" | ".join(cells))

    return {
        "matched": matched,
        "output_language": output_language,
        "bu": bu,
        "contract_value": contract_value,
        "quantity": quantity,
        "project_info": project_info,
        "section_a": section_a,
        "section_b": section_b,
        "section_c": section_c,
        "iteration": iteration,
        "raw_text": "\n".join(raw_parts),
    }


def _markdown_table(headers: list[str], rows: list[dict[str, str]], keys: list[str]) -> str:
    if not rows:
        return "_No rows._"
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(k, "")) for k in keys) + " |")
    return "\n".join(lines)


def format_parsed_report_markdown(parsed: dict[str, Any], *, source_name: str = "") -> str:
    """Render parsed report as markdown for the LLM."""
    if not parsed.get("matched"):
        header = "[Uploaded .docx — structure not recognized as SGB internal report]"
        if source_name:
            header += f"\nSource: {source_name}"
        raw = parsed.get("raw_text") or parsed.get("error", "")
        return f"{header}\n\n{raw}".strip()

    lang = parsed.get("output_language", "en")
    labels = _INTERNAL_LABELS.get(lang, _INTERNAL_LABELS["en"])
    bu = parsed.get("bu") or "(not found — ask user)"
    contract_value = parsed.get("contract_value") or "(not found — ask user)"
    quantity = parsed.get("quantity") or "(not found — ask user)"
    intro = parsed.get("project_info", {}).get("introduction", "")
    iteration = parsed.get("iteration")

    parts = [
        "[Deterministically parsed from uploaded SGB internal report]",
    ]
    if source_name:
        parts.append(f"Source file: {source_name}")
    parts.append(f"Detected BU: {bu}")
    parts.append(f"Detected Contract value: {contract_value}")
    parts.append(f"Detected Quantity: {quantity}")
    if intro:
        parts.append(f"Introduction: {intro}")
    if iteration is not None:
        parts.append(f"Iteration: {iteration}")
    parts.append("")
    parts.append("[Section A — most recent checklist run (carry forward as previous-run status)]")
    parts.append(
        _markdown_table(labels["sec_a_headers"], parsed["section_a"], _SEC_A_KEYS)
    )
    parts.append("")
    parts.append("[Section B — previous deviations]")
    parts.append(
        _markdown_table(labels["sec_b_headers"], parsed["section_b"], _SEC_B_KEYS)
    )
    if parsed.get("section_c"):
        parts.append("")
        parts.append("[Section C — full checklist snapshot from an earlier run]")
        parts.append(
            _markdown_table(labels["sec_a_headers"], parsed["section_c"], _SEC_A_KEYS)
        )
    return "\n".join(parts)


def parse_internal_report_docx_bytes(data: bytes, *, source_name: str = "upload.docx") -> str:
    """Parse inline .docx bytes and return markdown for the model."""
    with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
        tmp.write(data)
        tmp_path = tmp.name
    try:
        parsed = parse_internal_report_docx(tmp_path)
        return format_parsed_report_markdown(parsed, source_name=source_name)
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def extract_previous_report_from_docx(file_path: str) -> str:
    """
    Read a local SGB internal-report .docx and return structured markdown.

    Use when the user provides a full disk path to a previous internal report,
    or when a .docx was uploaded but could not be parsed inline in chat.

    Args:
        file_path: Absolute path, relative path, or basename (searched under Agent Files).

    Returns:
        Deterministic markdown with Section A/B tables, or an error message.
    """
    path = _resolve_docx_path(file_path)
    if path is None:
        return (
            f"File not found: {file_path}\n"
            "Provide a full path to an SGB internal report .docx, or place it under Agent Files/."
        )
    if path.suffix.lower() != ".docx":
        return f"Expected a .docx file, got: {path.suffix or '(no extension)'}"

    parsed = parse_internal_report_docx(path)
    return format_parsed_report_markdown(parsed, source_name=path.name)


def extract_report_from_docx_path(file_path: str) -> str:
    """Alias for extract_previous_report_from_docx."""
    return extract_previous_report_from_docx(file_path)
