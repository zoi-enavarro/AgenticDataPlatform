"""Inspect files uploaded in the Gemini Enterprise chat.

Gemini Enterprise hands chat uploads to the runtime as session artifacts. They go through the same parse, classify and
precedence steps as the OneDrive/SharePoint folder, and the result is kept in the session for
`reconcile_order_confirmation`.
"""

from __future__ import annotations

import json
import logging
import mimetypes
from pathlib import Path
from typing import Any

from sgb_agent_auth import ToolContext

from ..rules.contamination_guard import classify_and_filter_artifacts, normalize_nfc
from ..rules.escalation import detect_price_escalation_by_side
from ..rules.models import OrderDocumentArtifact
from ..rules.precedence_resolver import resolve_document_precedence
from ..rules.readability import readability_summary
from .document_parser_tool import PARSEABLE_SUFFIXES, parse_document_bytes
from .inspection_cache import remember_inspection
from .m365_order_tool import _MAX_BINARY_DOWNLOAD_BYTES, _dump_artifact, _validate_sap_order_id

logger = logging.getLogger(__name__)

_MAX_UPLOAD_BYTES = _MAX_BINARY_DOWNLOAD_BYTES

_SUFFIX_BY_MIME = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.oasis.opendocument.text": ".odt",
    "application/vnd.ms-outlook": ".msg",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.ms-excel.sheet.macroEnabled.12": ".xlsm",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.template": ".xltx",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.template": ".dotx",
    "application/vnd.ms-word.document.macroEnabled.12": ".docm",
    "application/vnd.ms-word.template.macroEnabled.12": ".dotm",
    "text/plain": ".txt",
    "text/csv": ".csv",
    "text/markdown": ".md",
    "application/json": ".json",
}

DOCUMENT_SUFFIXES = PARSEABLE_SUFFIXES


def safe_filename(name: str | None) -> str:
    """Plain file name of a client-supplied name: no directories, no `..`, no control characters ('' when nothing is left)."""
    plain = "".join(ch for ch in (name or "") if ch.isprintable()).replace("\\", "/").rsplit("/", 1)[-1].strip()
    return "" if plain in {"", ".", ".."} else plain


def suffix_for(filename: str, mime_type: str | None) -> str:
    """File suffix from the name, else from the MIME type ('' when neither tells)."""
    suffix = Path(filename).suffix.lower()
    if suffix:
        return suffix
    mime = (mime_type or "").split(";")[0].strip().lower()
    return _SUFFIX_BY_MIME.get(mime) or mimetypes.guess_extension(mime) or ""


def _unreadable(name: str, reason: str, metadata: dict[str, Any] | None = None) -> OrderDocumentArtifact:
    return OrderDocumentArtifact(
        relative_path=name,
        filename=name,
        subfolder="",
        extraction_status="BINARY_UNREADABLE",
        error_message=reason,
        metadata=metadata or {},
    )


def _parse_upload(name: str, part: Any) -> OrderDocumentArtifact:
    blob = getattr(part, "inline_data", None) if part is not None else None
    data = getattr(blob, "data", None) if blob is not None else None
    if not data:
        return _unreadable(name, "Hochgeladene Datei ohne Inhalt oder nicht ladbar")

    size = len(data)
    if size > _MAX_UPLOAD_BYTES:
        is_pdf = suffix_for(name, blob.mime_type) == ".pdf"
        return OrderDocumentArtifact(
            relative_path=name,
            filename=name,
            subfolder="",
            extraction_status="SCANNED_IMAGE_ONLY" if is_pdf else "BINARY_UNREADABLE",
            needs_multimodal_vision=is_pdf,
            error_message=(
                f"Datei zu groß für die Auswertung ({size / 1_000_000:.0f} MB, "
                f"Limit {_MAX_UPLOAD_BYTES // 1_000_000} MB)"
            ),
            metadata={"size": size, "skipped_large_binary": True},
        )

    parse_name = name if Path(name).suffix else f"{name}{suffix_for(name, blob.mime_type)}"
    art = parse_document_bytes(data, relative_path=parse_name)
    if parse_name != name:
        art = art.model_copy(update={"relative_path": name, "filename": name})
    return art


async def _list_uploads(tool_context: Any) -> list[str]:
    if tool_context is None or not hasattr(tool_context, "list_artifacts"):
        return []
    try:
        return list(await tool_context.list_artifacts())
    except ValueError:
        return []


async def inspect_uploaded_documents(sap_order_id: str, tool_context: ToolContext | None = None) -> str:
    """Read, parse (.pdf, .msg, .docx/.dotx/.docm/.dotm, .xlsx/.xlsm/.xltx/.xltm, .odt, .txt/.md/.csv/.json) and classify the files the user uploaded in this chat for SAP order `sap_order_id`.

    Use this first whenever the user attached files in the chat. Returns the same structure as
    `inspect_order_folder_documents` (`artifacts`, `active_po_source`, `active_ab_source`, `readability`, ...) with
    `source` = `chat_upload`; `status` is `NO_UPLOADS` when the chat holds no files. The document list is kept in the
    session for `reconcile_order_confirmation`.

    CRITICAL: Never use this tool if the user named an order folder or asked for connector documents and attached no
    files in this chat; use `inspect_order_folder_documents` for those.
    """
    clean_order_id = _validate_sap_order_id(sap_order_id)
    names = await _list_uploads(tool_context)

    if not names:
        return json.dumps(
            {
                "sap_order_id": clean_order_id,
                "source": "chat_upload",
                "status": "NO_UPLOADS",
                "folder_path": None,
                "uploaded_files": [],
                "active_po_source": None,
                "active_ab_source": None,
                "superseded_sources": [],
                "quarantined_files": [],
                "multimodal_vision_files": [],
                "artifacts": [],
                "readability": readability_summary([]),
                "note": "Im Chat wurden keine Dateien hochgeladen.",
            },
            ensure_ascii=False,
            indent=2,
        )

    raw_artifacts: list[OrderDocumentArtifact] = []
    for name in names:
        clean_name = safe_filename(normalize_nfc(name)) or "upload"
        try:
            part = await tool_context.load_artifact(name)
            raw_artifacts.append(_parse_upload(clean_name, part))
        except Exception as exc:
            logger.warning("Could not read uploaded file %s: %s", clean_name, exc)
            raw_artifacts.append(_unreadable(clean_name, f"Hochgeladene Datei nicht lesbar: {exc}"))

    classified = classify_and_filter_artifacts(target_order_id=clean_order_id, raw_artifacts=raw_artifacts)
    resolved = resolve_document_precedence(classified)
    result = json.dumps(
        {
            "sap_order_id": clean_order_id,
            "source": "chat_upload",
            "status": "OK",
            "folder_path": None,
            "uploaded_files": [a.relative_path for a in raw_artifacts],
            "active_po_source": resolved.active_po_source,
            "active_ab_source": resolved.active_ab_source,
            "superseded_sources": resolved.superseded_sources,
            "quarantined_files": resolved.quarantined_files,
            "multimodal_vision_files": resolved.multimodal_vision_files,
            "artifacts": [_dump_artifact(a) for a in classified],
            "readability": readability_summary(classified),
            "detected_price_escalation": detect_price_escalation_by_side(classified),
        },
        ensure_ascii=False,
        indent=2,
    )
    remember_inspection(tool_context, clean_order_id, result)
    return result
