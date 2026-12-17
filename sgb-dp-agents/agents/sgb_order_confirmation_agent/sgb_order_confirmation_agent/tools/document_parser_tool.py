"""Multi-format document parser (.pdf, .msg, .docx/.dotx, .xlsx/.xlsm, .odt) with broken-CMap & scan detection."""

from __future__ import annotations

import io
import logging
import re
import struct
import zipfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import docx
from pypdf import PdfReader

from ..rules.contamination_guard import classify_and_filter_artifacts, normalize_nfc
from ..rules.models import ExtractionQualityStatus, OrderDocumentArtifact

logger = logging.getLogger(__name__)

_GERMAN_ANCHOR_WORDS = (
    "bestellung",
    "auftrag",
    "auftragsbestätigung",
    "position",
    "preis",
    "liefer",
    "sehr",
    "geehrte",
    "herr",
    "frau",
    "gmbh",
    "kva",
    "stck",
    "stück",
    "netto",
    "eur",
    "angebot",
)

_BROKEN_CMAP_SYMBOLS = set('!"#$%&\'()*+,-./:;<=>?@[\\]^_`{|}~')


class _HTMLTextExtractor(HTMLParser):
    """Strip HTML tags while preserving line breaks from .msg HTML bodies."""

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._skip = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("style", "script", "head"):
            self._skip = True
        elif tag in ("p", "br", "div", "tr", "li"):
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("style", "script", "head"):
            self._skip = False

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._parts.append(data)

    def get_text(self) -> str:
        raw = "".join(self._parts)
        return re.sub(r"\n{3,}", "\n\n", raw).strip()


def assess_pdf_extraction_quality(text: str) -> tuple[ExtractionQualityStatus, bool]:
    """Detect scanned image-only PDFs and broken/missing ToUnicode CMap subset fonts.

    Returns `(status, needs_multimodal_vision)`:
    - `("SCANNED_IMAGE_ONLY", True)` when extracted text is empty or near-empty (< 30 chars).
    - `("BROKEN_CMAP_SUBSET_FONT", True)` when subset glyph indices are emitted as raw ASCII symbols
      (e.g. UESA purchase orders starting with `!"# $ "#%&` or high symbol density with zero German anchor words).
    - `("OK", False)` when readable UTF-8 text is present.
    """
    stripped = (text or "").strip()
    if len(stripped) < 30:
        return ("SCANNED_IMAGE_ONLY", True)

    if '!"# $' in stripped[:120] or "&9459KKACE" in stripped:
        return ("BROKEN_CMAP_SUBSET_FONT", True)

    non_ws = [c for c in stripped if not c.isspace()]
    if not non_ws:
        return ("SCANNED_IMAGE_ONLY", True)

    sym_count = sum(1 for c in non_ws if c in _BROKEN_CMAP_SYMBOLS)
    sym_ratio = sym_count / len(non_ws)
    lower = normalize_nfc(stripped).lower()
    anchor_hits = sum(1 for w in _GERMAN_ANCHOR_WORDS if w in lower)

    if sym_ratio > 0.18 and anchor_hits < 2:
        return ("BROKEN_CMAP_SUBSET_FONT", True)
    if len(stripped) > 150 and anchor_hits == 0:
        return ("BROKEN_CMAP_SUBSET_FONT", True)

    return ("OK", False)


_FORM_LABEL_MAX_DY = 8.0


def _pdf_form_field_lines(page: Any, page_number: int) -> list[str]:
    """Read the state of checkboxes and filled form fields on one PDF page.

    Plain text extraction drops them, so a returned questionnaire ("Ja" / "Nein" boxes) looks unanswered.
    Each checkbox is reported as `[x]` (ticked) or `[ ]` with the label printed next to it, in reading order.
    """
    widgets: list[dict[str, Any]] = []
    for ref in page.get("/Annots") or []:
        try:
            annot = ref.get_object()
            if annot.get("/Subtype") != "/Widget":
                continue
            field_type = annot.get("/FT") or (annot.get("/Parent").get_object().get("/FT") if annot.get("/Parent") else None)
            rect = [float(v) for v in annot.get("/Rect", [])]
            if len(rect) != 4:
                continue
            name = str(annot.get("/T") or "")
            if field_type == "/Btn":
                state = str(annot.get("/AS") or annot.get("/V") or "/Off")
                widgets.append({"kind": "checkbox", "ticked": state not in ("/Off", "Off", ""), "rect": rect, "name": name})
            elif field_type == "/Tx" and annot.get("/V"):
                widgets.append({"kind": "text", "value": str(annot.get("/V")), "rect": rect, "name": name})
        except Exception:  # a broken annotation must never break text extraction
            continue
    if not widgets:
        return []

    chunks: list[tuple[float, float, str]] = []

    def _visit(text: str, cm: Any, tm: Any, font_dict: Any, font_size: Any) -> None:
        if text.strip():
            chunks.append((float(tm[4]), float(tm[5]), text.strip()))

    try:
        page.extract_text(visitor_text=_visit)
    except Exception:
        chunks = []

    entries: list[tuple[float, float, str]] = []
    for w in widgets:
        x0, y0, x1, y1 = w["rect"]
        cy = (y0 + y1) / 2
        near = [c for c in chunks if abs(c[1] - cy) <= _FORM_LABEL_MAX_DY and c[0] >= x1 - 2]
        label = min(near, key=lambda c: c[0] - x1)[2] if near else (w["name"] or "Feld")
        if w["kind"] == "checkbox":
            entries.append((-cy, x0, f"[{'x' if w['ticked'] else ' '}] {label}"))
        else:
            entries.append((-cy, x0, f"{w['name'] or 'Feld'}: {w['value']}"))
    entries.sort()
    return [f"Seite {page_number} Formularfelder: " + " | ".join(e[2] for e in entries)]


def parse_pdf_bytes(data: bytes, filename: str = "") -> dict[str, Any]:
    """Extract text per page from PDF bytes and assess CMap/scan extraction quality."""
    reader = PdfReader(io.BytesIO(data))
    pages_text: list[str] = []
    form_lines: list[str] = []
    for number, page in enumerate(reader.pages, start=1):
        pages_text.append(page.extract_text() or "")
        form_lines.extend(_pdf_form_field_lines(page, number))
    combined = "\n\n".join(pages_text).strip()
    if form_lines:
        combined += "\n\n[Formularfelder: [x] = angekreuzt, [ ] = nicht angekreuzt]\n" + "\n".join(form_lines)
    status, needs_vision = assess_pdf_extraction_quality(combined)
    return {
        "filename": filename,
        "page_count": len(reader.pages),
        "text": combined,
        "extraction_status": status,
        "needs_multimodal_vision": needs_vision,
    }


def parse_ole2_msg_bytes(data: bytes) -> dict[str, str]:
    """Pure-Python OLE2 Compound File Binary Format (.msg) parser extracting headers and body."""
    if len(data) < 512 or data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ValueError("Invalid OLE2 Compound File (.msg) header")

    sector_shift = struct.unpack_from("<H", data, 30)[0]
    mini_sector_shift = struct.unpack_from("<H", data, 32)[0]
    sector_size = 1 << sector_shift
    mini_sector_size = 1 << mini_sector_shift

    num_fat_sectors = struct.unpack_from("<I", data, 44)[0]
    first_dir_sector = struct.unpack_from("<I", data, 48)[0]
    mini_stream_cutoff = struct.unpack_from("<I", data, 56)[0]
    first_minifat_sector = struct.unpack_from("<I", data, 60)[0]
    num_minifat_sectors = struct.unpack_from("<I", data, 64)[0]
    first_difat_sector = struct.unpack_from("<I", data, 68)[0]
    num_difat_sectors = struct.unpack_from("<I", data, 72)[0]

    end_of_chain = 0xFFFFFFFE
    free_sect = 0xFFFFFFFF

    def sector_bytes(sec_id: int) -> bytes:
        offset = (sec_id + 1) * sector_size
        return data[offset : offset + sector_size]

    difat: list[int] = list(struct.unpack_from("<109I", data, 76))
    curr_difat = first_difat_sector
    entries_per_sector = (sector_size // 4) - 1
    for _ in range(num_difat_sectors):
        if curr_difat in (end_of_chain, free_sect):
            break
        sec = sector_bytes(curr_difat)
        vals = struct.unpack_from(f"<{sector_size // 4}I", sec, 0)
        difat.extend(vals[:entries_per_sector])
        curr_difat = vals[entries_per_sector]

    fat_sectors = [s for s in difat if s not in (end_of_chain, free_sect)][:num_fat_sectors]
    fat: list[int] = []
    for s in fat_sectors:
        sec = sector_bytes(s)
        fat.extend(struct.unpack_from(f"<{sector_size // 4}I", sec, 0))

    def read_chain(start_sec: int, max_size: int | None = None) -> bytes:
        chunks: list[bytes] = []
        curr = start_sec
        seen: set[int] = set()
        while curr not in (end_of_chain, free_sect) and curr < len(fat) and curr not in seen:
            seen.add(curr)
            chunks.append(sector_bytes(curr))
            curr = fat[curr]
        raw = b"".join(chunks)
        return raw[:max_size] if max_size is not None else raw

    dir_bytes = read_chain(first_dir_sector)
    minifat_bytes = read_chain(first_minifat_sector) if num_minifat_sectors > 0 else b""
    minifat = list(struct.unpack_from(f"<{len(minifat_bytes) // 4}I", minifat_bytes, 0)) if minifat_bytes else []

    root_start, root_size = struct.unpack_from("<II", dir_bytes, 116)
    mini_stream = read_chain(root_start, root_size) if root_size > 0 else b""

    def read_mini_chain(start_mini: int, size: int) -> bytes:
        chunks: list[bytes] = []
        curr = start_mini
        seen: set[int] = set()
        while curr not in (end_of_chain, free_sect) and curr < len(minifat) and curr not in seen:
            seen.add(curr)
            offset = curr * mini_sector_size
            chunks.append(mini_stream[offset : offset + mini_sector_size])
            curr = minifat[curr]
        return b"".join(chunks)[:size]

    streams: dict[str, bytes] = {}
    num_dirs = len(dir_bytes) // 128
    for idx in range(num_dirs):
        entry = dir_bytes[idx * 128 : (idx + 1) * 128]
        name_len = struct.unpack_from("<H", entry, 64)[0]
        obj_type = entry[66]
        if obj_type != 2 or name_len <= 2:
            continue
        name = entry[: name_len - 2].decode("utf-16le", errors="ignore")
        start_sec, stream_size = struct.unpack_from("<II", entry, 116)
        if not name.startswith("__substg1.0_") or name in streams:
            continue
        if stream_size < mini_stream_cutoff:
            streams[name] = read_mini_chain(start_sec, stream_size)
        else:
            streams[name] = read_chain(start_sec, stream_size)

    def get_str(prop_id: str) -> str:
        key_u16 = f"__substg1.0_{prop_id}001F"
        if key_u16 in streams:
            return streams[key_u16].decode("utf-16le", errors="ignore").rstrip("\x00").strip()
        key_ansi = f"__substg1.0_{prop_id}001E"
        if key_ansi in streams:
            return streams[key_ansi].decode("cp1252", errors="ignore").rstrip("\x00").strip()
        return ""

    subject = get_str("0037")
    sender_name = get_str("0C1A")
    sender_email = get_str("5D01") or get_str("0C1F")
    display_to = get_str("0E04")
    display_cc = get_str("0E03")
    headers = get_str("007D")
    body = get_str("1000")
    if not body and "__substg1.0_10130102" in streams:
        html_raw = streams["__substg1.0_10130102"].decode("utf-8", errors="ignore")
        parser = _HTMLTextExtractor()
        parser.feed(html_raw)
        body = parser.get_text()
    elif not body and "__substg1.0_1013001F" in streams:
        html_raw = streams["__substg1.0_1013001F"].decode("utf-16le", errors="ignore")
        parser = _HTMLTextExtractor()
        parser.feed(html_raw)
        body = parser.get_text()

    date_str = ""
    if headers:
        m = re.search(r"^Date:\s*(.+)$", headers, re.MULTILINE | re.IGNORECASE)
        if m:
            date_str = m.group(1).strip()

    formatted_text = (
        f"Subject: {subject}\n"
        f"From: {sender_name} <{sender_email}>\n"
        f"To: {display_to}\n"
        f"CC: {display_cc}\n"
        f"Date: {date_str}\n\n"
        f"{body}"
    ).strip()

    return {
        "subject": subject,
        "sender_name": sender_name,
        "sender_email": sender_email,
        "to": display_to,
        "cc": display_cc,
        "date": date_str,
        "body": body,
        "text": formatted_text,
    }


_DOCX_TEMPLATE_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml"
_DOCX_DOCUMENT_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
_DOCX_MACRO_CT = "application/vnd.ms-word.document.macroEnabled.main+xml"
_DOCX_MACRO_TEMPLATE_CT = "application/vnd.ms-word.template.macroEnabledTemplate.main+xml"


def _as_plain_docx(data: bytes) -> bytes:
    """python-docx only opens `.docx` content types: rewrite `.dotx`/`.docm`/`.dotm` packages to plain `.docx`."""
    with zipfile.ZipFile(io.BytesIO(data)) as src:
        names = src.namelist()
        if "[Content_Types].xml" not in names:
            return data
        content_types = src.read("[Content_Types].xml").decode("utf-8")
        if not any(ct in content_types for ct in (_DOCX_TEMPLATE_CT, _DOCX_MACRO_CT, _DOCX_MACRO_TEMPLATE_CT)):
            return data
        fixed = content_types
        for ct in (_DOCX_TEMPLATE_CT, _DOCX_MACRO_CT, _DOCX_MACRO_TEMPLATE_CT):
            fixed = fixed.replace(ct, _DOCX_DOCUMENT_CT)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as dst:
            for name in names:
                dst.writestr(name, fixed.encode("utf-8") if name == "[Content_Types].xml" else src.read(name))
        return buf.getvalue()


def parse_docx_bytes(data: bytes) -> str:
    """Extract paragraphs and table rows from a .docx (also .dotx/.docm/.dotm) file."""
    doc = docx.Document(io.BytesIO(_as_plain_docx(data)))
    lines: list[str] = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip().replace("\n", " ") for c in row.cells]
            if any(cells):
                lines.append(" | ".join(cells))
    return "\n".join(lines).strip()


_XLSX_NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}
_XLSX_MAX_ROWS_PER_SHEET = 300
_XLSX_MAX_CHARS = 30_000


def _xlsx_col_index(cell_ref: str) -> int:
    letters = re.match(r"[A-Za-z]+", cell_ref or "")
    idx = 0
    for ch in (letters.group(0).upper() if letters else ""):
        idx = idx * 26 + (ord(ch) - 64)
    return max(idx - 1, 0)


def parse_xlsx_bytes(data: bytes) -> str:
    """Extract sheet names and cell values from .xlsx/.xlsm/.xltx (pure Python, formulas show cached values)."""
    ns = _XLSX_NS
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t")))

        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {r.get("Id"): r.get("Target", "") for r in rels.findall("rel:Relationship", ns)}

        lines: list[str] = []
        for sheet in workbook.findall("m:sheets/m:sheet", ns):
            name = sheet.get("name", "Sheet")
            target = targets.get(sheet.get(f"{{{ns['r']}}}id"), "")
            if not target:
                continue
            path = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
            if path not in archive.namelist():
                continue
            lines.append(f"## Tabellenblatt: {name}")
            sheet_root = ET.fromstring(archive.read(path))
            rows = sheet_root.findall("m:sheetData/m:row", ns)
            for row in rows[:_XLSX_MAX_ROWS_PER_SHEET]:
                cells: dict[int, str] = {}
                for c in row.findall("m:c", ns):
                    kind = c.get("t")
                    if kind == "inlineStr":
                        value = "".join(t.text or "" for t in c.iter(f"{{{ns['m']}}}t"))
                    else:
                        v = c.find("m:v", ns)
                        value = (v.text or "") if v is not None else ""
                        if kind == "s" and value.isdigit() and int(value) < len(shared):
                            value = shared[int(value)]
                    value = value.strip().replace("\n", " ")
                    if value:
                        cells[_xlsx_col_index(c.get("r", ""))] = value
                if cells:
                    lines.append(" | ".join(cells[i] for i in sorted(cells)))
            if len(rows) > _XLSX_MAX_ROWS_PER_SHEET:
                lines.append(f"[… {len(rows) - _XLSX_MAX_ROWS_PER_SHEET} weitere Zeilen nicht gelesen]")
    text = "\n".join(lines).strip()
    if len(text) > _XLSX_MAX_CHARS:
        text = text[:_XLSX_MAX_CHARS] + "\n[… gekürzt]"
    return text


def parse_odt_bytes(data: bytes) -> str:
    """Extract text nodes from an OpenDocument Text (.odt) XML archive."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        xml_bytes = archive.read("content.xml")
    root = ET.fromstring(xml_bytes)
    parts = [t.strip() for t in root.itertext() if t and t.strip()]
    return " | ".join(parts)


PARSEABLE_SUFFIXES = frozenset(
    {
        ".pdf", ".msg", ".odt",
        ".docx", ".dotx", ".docm", ".dotm",
        ".xlsx", ".xlsm", ".xltx", ".xltm",
        ".md", ".txt", ".csv", ".json",
    }
)


def parse_document_bytes(
    data: bytes,
    relative_path: str,
) -> OrderDocumentArtifact:
    """Parse raw file bytes (.pdf, .msg, .docx, .odt, .md, .txt) into an OrderDocumentArtifact."""
    rel_nfc = normalize_nfc(relative_path).replace("\\", "/")
    parts = [p for p in rel_nfc.split("/") if p]
    filename = parts[-1] if parts else rel_nfc
    subfolder = parts[0] if len(parts) > 1 else ""

    if filename.startswith(("~$", ".~lock.")):
        return OrderDocumentArtifact(
            relative_path=rel_nfc,
            filename=filename,
            subfolder=subfolder,
            document_role="quarantined_temp_lock",
            is_in_scope=False,
            is_quarantined=True,
            quarantine_reason=f"Temporäre Office-Sperrdatei ({filename}) ignoriert.",
            extraction_status="BINARY_UNREADABLE",
        )

    suffix = Path(filename).suffix.lower()
    text = ""
    status: ExtractionQualityStatus = "OK"
    needs_vision = False
    meta: dict[str, Any] = {}
    unsupported_reason: str | None = None

    try:
        if suffix == ".pdf":
            pdf_res = parse_pdf_bytes(data, filename=filename)
            text = pdf_res["text"]
            status = pdf_res["extraction_status"]
            needs_vision = pdf_res["needs_multimodal_vision"]
            meta["page_count"] = pdf_res["page_count"]
        elif suffix == ".msg":
            msg_res = parse_ole2_msg_bytes(data)
            text = msg_res["text"]
            meta = {
                "subject": msg_res["subject"],
                "sender_name": msg_res["sender_name"],
                "sender_email": msg_res["sender_email"],
                "to": msg_res["to"],
                "cc": msg_res["cc"],
                "date": msg_res["date"],
            }
        elif suffix in (".docx", ".dotx", ".docm", ".dotm"):
            text = parse_docx_bytes(data)
        elif suffix in (".xlsx", ".xlsm", ".xltx", ".xltm"):
            text = parse_xlsx_bytes(data)
            if not text.strip():
                status = "BINARY_UNREADABLE"
        elif suffix == ".odt":
            text = parse_odt_bytes(data)
        elif suffix in (".md", ".txt", ".csv", ".json"):
            text = data.decode("utf-8", errors="replace")
        else:
            status = "BINARY_UNREADABLE"
            unsupported_reason = f"Dateiformat '{suffix or 'ohne Endung'}' wird nicht ausgelesen"
    except Exception as exc:
        logger.warning("Failed to parse document bytes for %s: %s", rel_nfc, exc)
        return OrderDocumentArtifact(
            relative_path=rel_nfc,
            filename=filename,
            subfolder=subfolder,
            extraction_status="BINARY_UNREADABLE",
            error_message=f"Parser failed: {exc}",
            metadata={"parse_error": str(exc)},
        )

    return OrderDocumentArtifact(
        relative_path=rel_nfc,
        filename=filename,
        subfolder=subfolder,
        extraction_status=status,
        needs_multimodal_vision=needs_vision,
        extracted_text=text,
        error_message=unsupported_reason or ("Keine Textinhalte gefunden" if status == "BINARY_UNREADABLE" else None),
        metadata=meta,
        raw_pdf_bytes=data if (suffix == ".pdf" and needs_vision) else None,
    )


def parse_local_order_folder(
    folder_path: str | Path,
    target_order_id: str | None = None,
) -> list[OrderDocumentArtifact]:
    """Parse and classify all files inside a local DT order directory."""
    root = Path(folder_path)
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Order folder not found: {folder_path}")

    order_id = target_order_id or root.name
    raw_artifacts: list[OrderDocumentArtifact] = []
    for file_path in sorted(root.rglob("*")):
        if file_path.is_dir():
            continue
        rel = normalize_nfc(str(file_path.relative_to(root)))
        if rel.startswith(("~$", ".~lock.")) or file_path.name.startswith(("~$", ".~lock.")):
            raw_artifacts.append(
                OrderDocumentArtifact(
                    relative_path=rel,
                    filename=normalize_nfc(file_path.name),
                    subfolder=normalize_nfc(rel.split("/")[0]) if "/" in rel else "",
                    document_role="quarantined_temp_lock",
                    is_in_scope=False,
                    is_quarantined=True,
                    quarantine_reason=f"Temporäre Office-Sperrdatei ({file_path.name}) ignoriert.",
                    extraction_status="BINARY_UNREADABLE",
                )
            )
            continue

        top_sub = normalize_nfc(rel.split("/")[0]) if "/" in rel else ""
        suffix = file_path.suffix.lower()
        if suffix in {".dwg", ".dxf", ".step", ".stp", ".igs", ".zip", ".exe", ".tar", ".gz", ".7z", ".rar", ".iso", ".bin"}:
            raw_artifacts.append(
                OrderDocumentArtifact(
                    relative_path=rel,
                    filename=normalize_nfc(file_path.name),
                    subfolder=top_sub,
                    document_role="ignored_out_of_scope",
                    sub_category="technical_drawing" if suffix in (".dwg", ".dxf", ".step", ".stp", ".igs") else "generic_document",
                    confidence=0.99,
                    inference_method="rule_filename_heuristic",
                    is_in_scope=False,
                    classification_rationale=f"Heavy/binary format ({suffix}) pruned before parsing.",
                    extraction_status="BINARY_UNREADABLE",
                )
            )
            continue

        art = parse_document_bytes(file_path.read_bytes(), relative_path=rel)
        raw_artifacts.append(art)

    return classify_and_filter_artifacts(target_order_id=order_id, raw_artifacts=raw_artifacts)
