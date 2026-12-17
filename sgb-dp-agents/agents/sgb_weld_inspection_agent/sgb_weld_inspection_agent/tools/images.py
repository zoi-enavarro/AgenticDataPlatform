"""Before-model callback: keep uploaded photos as session artifacts so tools can embed and upload them."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from google.genai import types

logger = logging.getLogger(__name__)

STATE_KEY = "weld_images"  # {image_id: {"name", "sha1", "mime"}}


def _ext(mime: str) -> str:
    return {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}.get(mime, "bin")


async def store_uploaded_images(callback_context: Any, llm_request: Any) -> None:
    """Save each new image part as artifact `weld_img_N` and tell the model its id (the image stays visible).

    Returns None so the model call proceeds. Already-seen images (same sha1) are not saved again.
    """
    registry: dict = dict(callback_context.state.get(STATE_KEY) or {})
    by_sha = {meta["sha1"]: image_id for image_id, meta in registry.items()}
    changed = False
    for content in llm_request.contents or []:
        if getattr(content, "role", None) != "user":
            continue
        new_parts: list[types.Part] = []
        for part in content.parts or []:
            new_parts.append(part)
            blob = getattr(part, "inline_data", None)
            if not blob or not blob.data or not str(blob.mime_type or "").startswith("image/"):
                continue
            sha1 = hashlib.sha1(blob.data).hexdigest()
            image_id = by_sha.get(sha1)
            if image_id is None:
                n = len(registry) + 1
                image_id = f"weld_img_{n}"
                name = (getattr(blob, "display_name", None) or f"Bild_{n}.{_ext(blob.mime_type)}")
                try:
                    await callback_context.save_artifact(
                        image_id, types.Part.from_bytes(data=blob.data, mime_type=blob.mime_type)
                    )
                except Exception as exc:  # artifact service missing: tools will report it
                    logger.warning("could not store uploaded image: %s", exc)
                    continue
                registry[image_id] = {"name": name, "sha1": sha1, "mime": blob.mime_type}
                by_sha[sha1] = image_id
                changed = True
            meta = registry[image_id]
            new_parts.append(types.Part(text=f"[Hochgeladene Datei: image_id={image_id}, Dateiname={meta['name']}]"))
        content.parts = new_parts
    if changed:
        callback_context.state[STATE_KEY] = registry
