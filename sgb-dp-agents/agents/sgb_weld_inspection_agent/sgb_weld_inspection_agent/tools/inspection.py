"""Tools: evaluate_findings, build_inspection_pdf, save_to_onedrive."""

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any

from google.genai import types

from ..rules import verdict as rules
from .images import STATE_KEY as IMAGES_KEY
from .pdf import build_pdf, fit_under

logger = logging.getLogger(__name__)

RESULTS_KEY = "weld_results"
PDF_KEY = "weld_pdf"
PDF_ARTIFACT = "weld_report_pdf"

_DEFAULT_PROJECT_NUMBER = os.environ.get("GE_APPS_PROJECT_NUMBER", "111908506219")
_DEFAULT_LOCATION = os.environ.get("GE_LOCATION", "eu")
_ONEDRIVE_MCP_CONNECTOR_ID = os.environ.get("ONEDRIVE_MCP_CONNECTOR_ID", "onedrive-mcp_1793789167497")


def _resolve_image_id(photo: dict, registry: dict, done: list[dict]) -> str:
    """The photo's image_id; if the model left it empty, the one image that can only be meant.

    Safe cases only: a single stored image, or a file_label equal to exactly one stored file name.
    A non-empty id that is not stored stays as given, so evaluate_findings rejects it.
    """
    image_id = str(photo.get("image_id") or "").strip()
    if not registry or image_id:
        return image_id
    if len(registry) == 1:
        return next(iter(registry))
    label = str(photo.get("file_label") or "").strip().lower()
    taken = {r["image_id"] for r in done}
    hits = [i for i, meta in registry.items() if label and str(meta.get("name", "")).lower() == label and i not in taken]
    return hits[0] if len(hits) == 1 else image_id


def evaluate_findings(
    photos: list[dict],
    datasheet_values: list[dict] | None = None,
    user_material_number: str = "",
    tool_context: Any = None,
) -> dict:
    """Turn the findings you saw on each weld photo into the final verdicts. Call once, with all photos.

    The verdict, title, rating words and ISO block are computed here, not by you. Do not write your own.

    Args:
        photos: One entry per weld seam photo (never for datasheets or documents), in upload order. Keys:
            image_id (from the "[Hochgeladene Datei: image_id=...]" note), file_label (the file name shown),
            surface ("painted" if a matt even coating covers seam and sheet, else "bare"),
            openings (list of {"kind": "hole"|"gap"|"crack"|"burn_through", "location": str, "size": str};
              hole = opening in part, corner or seam, also seen via mirror; gap = dark line or strip along the
              seam edge where the seam does not sit; empty list if you actively searched and saw none),
            quality_blocks_check (true only if the photo is so blurry, dark or covered that openings cannot be ruled out),
            quality_reason (concrete reason, only if quality_blocks_check),
            features (list of {"feature": str, "einordnung": str} for other things you see, in German),
            intro (2-4 German sentences, no norm numbers, no "Prüfbild" sentence), fazit (2-3 German sentences),
            improvement_hint (only for acceptable photos, 1-2 concrete German recommendations, no praise, else "").
        datasheet_values: Labelled values read from datasheet images: [{"label": "Materialnummer", "value": "...", "source": "<file>"}].
        user_material_number: Material number the user typed, if any.

    Returns:
        Per photo: verdict, verdict_text, title, rows, iso_lines, email_needed; plus material_number and date.
    """
    if not photos:
        return {"status": "ERROR", "error": "no weld seam photos given"}
    state = getattr(tool_context, "state", {}) if tool_context is not None else {}
    registry = state.get(IMAGES_KEY) or {}
    material = rules.material_number(datasheet_values, user_material_number)
    date = rules.today_berlin()
    results: list[dict] = []
    for p in photos:
        image_id = _resolve_image_id(p, registry, results)
        if registry and image_id not in registry:
            return {"status": "ERROR", "error": f"unknown image_id {image_id!r}; known: {sorted(registry)}"}
        openings = p.get("openings") or []
        blocks = bool(p.get("quality_blocks_check"))
        key = rules.decide(openings, blocks)
        label = p.get("file_label") or (registry.get(image_id) or {}).get("name") or image_id
        rows = [
            {"feature": rules.RULES["blocking_kinds"][o["kind"].strip().lower()],
             "einordnung": f"{o.get('location', '')} {o.get('size', '')}".strip() or "im Bild sichtbar",
             "rating": rules.feature_rating(o["kind"].strip().lower())}
            for o in openings
        ]
        if key == "human_review":
            rows.append({"feature": "Bildqualität", "einordnung": p.get("quality_reason") or "Bild nicht auswertbar",
                         "rating": rules.feature_rating(None, assessable=False)})
        rows += [{"feature": f.get("feature", ""), "einordnung": f.get("einordnung", ""),
                  "rating": rules.feature_rating(None)} for f in (p.get("features") or [])]
        results.append({
            "image_id": image_id,
            "file_label": label,
            "verdict_key": key,
            "verdict_text": rules.RULES["verdicts"][key],
            "title": rules.title(p.get("surface", ""), label),
            "material_number": material,
            "intro": f"{(p.get('intro') or '').strip()} Prüfbild: {label}.".strip(),
            "rows": rows,
            "fazit": p.get("fazit", ""),
            "improvement_hint": p.get("improvement_hint", "") if key == "acceptable" else "",
            "iso_lines": rules.iso_block(openings) if key == "not_acceptable" else [],
            "email_needed": key == "not_acceptable",
        })
    if tool_context is not None:
        tool_context.state[RESULTS_KEY] = results
        tool_context.state[PDF_KEY] = None
    return {"status": "OK", "material_number": material, "date": date, "results": results}


async def build_inspection_pdf(tool_context: Any) -> dict:
    """Create the PDF report with the uploaded photos embedded. Call once after evaluate_findings.

    One PDF per request: a single photo gives its report, several photos give one combined PDF
    (summary first). Returns the file name and size; the PDF is kept for save_to_onedrive.
    """
    results = tool_context.state.get(RESULTS_KEY)
    if not results:
        return {"status": "ERROR", "error": "call evaluate_findings first"}
    reports = []
    for r in results:
        part = await tool_context.load_artifact(r["image_id"])
        data = part.inline_data.data if part is not None and part.inline_data else None
        if not data:
            return {"status": "ERROR", "error": f"photo {r['image_id']} is not available; cannot embed it"}
        reports.append({**r, "image_bytes": data})
    batch = len(reports) > 1
    summary = [[r["file_label"], r["verdict_text"], r["material_number"]] for r in results] if batch else None
    cfg = rules.RULES["onedrive"]
    try:
        # Keep the PDF under the OneDrive upload limit: shrink the embedded photos step by step.
        for edge in cfg["pdf_image_edges"]:
            pdf = build_pdf(reports, date=rules.today_berlin(), batch=batch, summary_rows=summary, image_edge=edge)
            if len(pdf) <= cfg["max_upload_bytes"]:
                break
        else:
            return {"status": "ERROR", "error": f"PDF is {len(pdf)} bytes, more than the {cfg['max_upload_bytes']} byte OneDrive limit "
                    "even with the smallest photos; split the photos into several requests"}
    except Exception as exc:
        logger.exception("pdf build failed")
        return {"status": "ERROR", "error": f"PDF could not be built: {exc}"}
    name = rules.pdf_name([r["file_label"] for r in results])
    await tool_context.save_artifact(PDF_ARTIFACT, types.Part.from_bytes(data=pdf, mime_type="application/pdf"))
    tool_context.state[PDF_KEY] = {"name": name, "bytes": len(pdf), "images_embedded": len(reports)}
    return {"status": "OK", "file_name": name, "bytes": len(pdf), "images_embedded": len(reports)}


# ---- OneDrive (per-user OAuth through the Gemini Enterprise OneDrive connector, same route as the order agent) ----


def _resolve_ge_token(tool_context: Any) -> str | None:
    """Delegated user OAuth token in Gemini Enterprise / Agent Engine."""
    from sgb_agent_auth import get_active_user_access_token, get_delegated_access_token

    try:
        state = getattr(tool_context, "state", tool_context)
        session = getattr(tool_context, "session", None)
        sid = str(session.id) if session is not None and getattr(session, "id", None) else None
        return get_delegated_access_token(state, session_id=sid) or get_active_user_access_token()
    except Exception as exc:
        logger.warning("no delegated token: %s", exc)
        return None


def _resolve_local_token(tool_context: Any = None) -> str | None:
    """Developer token for local `adk web`."""
    from sgb_agent_auth import get_local_bearer_token

    try:
        return get_local_bearer_token()
    except Exception as exc:
        logger.warning("no local token: %s", exc)
        return None


def _upload(token: str, folder: str, name: str, data: bytes) -> dict:
    from sgb_ge_connectors.client import DiscoveryEngineConnectorClient
    from sgb_ge_connectors.policy import ConnectorPolicy

    client = DiscoveryEngineConnectorClient(
        token_provider=lambda: token,
        policy=ConnectorPolicy(connector_name="onedrive", capabilities=["stage_files"]),
        project_number=_DEFAULT_PROJECT_NUMBER,
        location=_DEFAULT_LOCATION,
        timeout=45.0,
    )
    url = f"{client.base_url}/{client.parent_path}/collections/{_ONEDRIVE_MCP_CONNECTOR_ID}/dataConnector:invokeConnectorMcp"
    payload = {"method": "tools/call", "params": {"name": "upload_file", "arguments": {
        "folder_path": folder, "name": name, "content_base64": base64.b64encode(data).decode("ascii")}}}
    resp = client._send_request("POST", url, json=payload)
    return resp if isinstance(resp, dict) else {}


def _find_web_url(resp: Any) -> str | None:
    if isinstance(resp, dict):
        if resp.get("web_url"):
            return str(resp["web_url"])
        for v in resp.values():
            found = _find_web_url(v)
            if found:
                return found
    elif isinstance(resp, list):
        for v in resp:
            found = _find_web_url(v)
            if found:
                return found
    elif isinstance(resp, str) and resp.startswith("{"):
        try:
            return _find_web_url(json.loads(resp))
        except ValueError:
            return None
    return None


async def save_to_onedrive(tool_context: Any) -> dict:
    """Save the PDF and the original photo(s) in the signed-in user's OneDrive folder. Call after build_inspection_pdf.

    Uploads never replace an existing file. The folder must already exist; it is never created.
    Report the returned status honestly: only say "saved" for files listed under "saved".
    """
    return await _save(tool_context, _resolve_ge_token(tool_context))


async def save_to_onedrive_local(tool_context: Any) -> dict:
    """Save the PDF and the original photo(s) in OneDrive (local dev token). Call after build_inspection_pdf.

    Uploads never replace an existing file. The folder must already exist; it is never created.
    Report the returned status honestly: only say "saved" for files listed under "saved".
    """
    return await _save(tool_context, _resolve_local_token(tool_context))


async def _save(tool_context: Any, token: str | None) -> dict:
    meta = tool_context.state.get(PDF_KEY)
    results = tool_context.state.get(RESULTS_KEY) or []
    if not meta:
        return {"status": "ERROR", "error": "no PDF yet; call build_inspection_pdf first"}
    if not token:
        return {"status": "AUTH_REQUIRED", "error": "Missing delegated user OAuth token for OneDrive."}
    cfg = rules.RULES["onedrive"]
    folder = cfg["folder"]
    pdf_part = await tool_context.load_artifact(PDF_ARTIFACT)
    pdf = pdf_part.inline_data.data if pdf_part is not None and pdf_part.inline_data else None
    if not pdf:
        return {"status": "ERROR", "error": "PDF not available"}
    items: list[tuple[str, bytes, bool]] = [(meta["name"], pdf, False)]
    for r in results:
        part = await tool_context.load_artifact(r["image_id"])
        if part is not None and part.inline_data and part.inline_data.data:
            ext = "jpg" if "jpeg" in (part.inline_data.mime_type or "") else (part.inline_data.mime_type or "image/bin").split("/")[-1]
            stem = r["file_label"].rsplit(".", 1)[0]
            items.append((f"{stem}.{ext}", part.inline_data.data, True))
    saved: list[dict] = []
    failed: list[dict] = []
    for name, data, is_image in items:
        try:
            if is_image and len(data) > cfg["max_upload_bytes"]:
                data = fit_under(data, cfg["max_upload_bytes"], cfg["image_edges"])
            elif len(data) > cfg["max_upload_bytes"]:
                raise ValueError(f"{name} is {len(data)} bytes, over the OneDrive upload limit")
            resp = _upload(token, folder, name, data)
            saved.append({"name": name, "bytes": len(data), "web_url": _find_web_url(resp)})
        except Exception as exc:
            logger.warning("OneDrive upload failed for %s: %s", name, exc)
            failed.append({"name": name, "error": str(exc)})
    status = "SAVED" if saved and not failed else ("PARTIAL" if saved else "ERROR")
    return {"status": status, "folder": f"/{folder}", "saved": saved, "failed": failed}
