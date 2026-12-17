"""Move documents attached inline to the user message into session artifacts.

Chat uploads normally arrive as session artifacts. When a client sends a document as an inline part instead, it is
saved as an artifact here, so `inspect_uploaded_documents` reads both the same way, and the raw bytes are replaced by
a short note in the model request.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from google.genai import types

from ..rules.contamination_guard import normalize_nfc
from ..tools.upload_inspection_tool import DOCUMENT_SUFFIXES, safe_filename, suffix_for

logger = logging.getLogger(__name__)

_SAVED_DIGESTS_KEY = "chat_upload_saved_digests"


def _upload_name(blob: types.Blob) -> str:
    name = safe_filename(normalize_nfc(blob.display_name)) if blob.display_name else ""
    if name:
        return name
    digest = hashlib.sha256(blob.data or b"").hexdigest()[:12]
    return f"upload_{digest}{suffix_for('', blob.mime_type)}"


def _placeholder(name: str) -> types.Part:
    return types.Part.from_text(
        text=f"[Hochgeladene Datei „{name}“ – Inhalt mit inspect_uploaded_documents lesen]"
    )


async def save_inline_uploads_before_model_callback(callback_context: Any, llm_request: Any) -> None:
    """Save inline document parts of user messages as artifacts and drop their bytes from the request."""
    try:
        await callback_context.list_artifacts()
    except ValueError:
        return None
    saved = set(callback_context.state.get(_SAVED_DIGESTS_KEY) or [])

    for content in llm_request.contents or []:
        if content.role != "user" or not content.parts:
            continue
        new_parts: list[types.Part] = []
        for part in content.parts:
            blob = part.inline_data
            if blob is None or not blob.data:
                new_parts.append(part)
                continue
            name = _upload_name(blob)
            if suffix_for(name, blob.mime_type) not in DOCUMENT_SUFFIXES:
                new_parts.append(part)
                continue
            key = f"{hashlib.sha256(blob.data).hexdigest()}:{name}"
            if key not in saved:
                try:
                    await callback_context.save_artifact(name, types.Part(inline_data=blob))
                    saved.add(key)
                    callback_context.state[_SAVED_DIGESTS_KEY] = sorted(saved)
                except Exception as exc:
                    logger.warning("Could not save inline upload %s as artifact: %s", name, exc)
                    new_parts.append(part)
                    continue
            new_parts.append(_placeholder(name))
        content.parts = new_parts
    return None
