"""M365 OneDrive, SharePoint & Outlook tools for SGB Order Confirmation Agent (ADR-016).

Only the standard Gemini Enterprise M365 connectors are used, through `sgb_ge_connectors`:
- `onedrive-connector_1792747866053`: folder search (`list_folders`), file listing (`list_files`), downloads
  (`get_item_by_path` + `download_file(HasBytes=True)`) and the PDF upload (`upload_file`).
- `sharepoint-connector-allactions_1792747490375`: `search_sharepoint` / `download_document` as fallback.
- `outlook-connector_1792748018767`: mail search, attachments (`download_attachments`) and draft staging.
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import json
import logging
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlparse

from sgb_agent_auth import (
    ToolContext,
    get_active_user_access_token,
    get_delegated_access_token,
    get_local_bearer_token,
    is_adk_local_dev,
)
from sgb_ge_connectors.client import DiscoveryEngineConnectorClient
from sgb_ge_connectors.policy import ConnectorPolicy

from ..rules.contamination_guard import classify_and_filter_artifacts, normalize_nfc
from ..rules.corpus_fixtures import DEFAULT_MOCK_ORDER_FOLDERS, get_order_fixture
from ..rules.escalation import detect_price_escalation_by_side
from ..rules.readability import readability_summary
from ..rules.i18n import LABELS, normalize_language
from ..rules.models import OrderDocumentArtifact
from ..rules.precedence_resolver import resolve_document_precedence
from .document_parser_tool import _HTMLTextExtractor, parse_document_bytes
from .inspection_cache import remember_inspection

logger = logging.getLogger(__name__)

_DEFAULT_PROJECT_NUMBER = os.environ.get("GE_APPS_PROJECT_NUMBER", "111908506219")
_DEFAULT_LOCATION = os.environ.get("GE_LOCATION", "eu")
_VALID_ORDER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,32}$")
_MAX_BINARY_DOWNLOAD_BYTES = 10_000_000
_MAX_ONEDRIVE_UPLOAD_BYTES = 1_000_000

PRIMARY_TARGET_FOLDER = "Ablage_Angebotsordner"
PRIMARY_TARGET_SERVER_RELATIVE = "personal/grossa_sgb-trafo_de/Documents/AICircle/OC-Agent/Ablage_Angebotsordner"
PRIMARY_TARGET_WEB_URL = "https://sgbsmit-my.sharepoint.com/:f:/r/personal/grossa_sgb-trafo_de/Documents/AICircle/OC-Agent/Ablage_Angebotsordner"


def _normalize_folder_input(folder_path: str) -> str:
    """Normalize web URL, server-relative path, or folder name to a clean relative path."""
    raw = (folder_path or "").strip()
    if not raw:
        return ""
    # Strip URL scheme and domain if full web URL passed
    if "://" in raw:
        raw = raw.split("://", 1)[1]
        if "/" in raw:
            raw = raw.split("/", 1)[1]
    if "?" in raw:
        raw = raw.split("?", 1)[0]
    if "#" in raw:
        raw = raw.split("#", 1)[0]
    # Remove SharePoint route prefix tokens like :f:/r/ or :u:/r/
    raw = re.sub(r"^:[a-z]:/[rs]/", "", raw)
    raw = re.sub(r"/:[a-z]:/[rs]/", "/", raw)
    parts = [p for p in raw.replace("\\", "/").split("/") if p and p != "."]
    return "/".join(parts)


def matches_order_folder(folder_name: str, target_id: str) -> bool:
    """Check if a folder or subfolder name matches the target SAP order or quotation ID."""
    fn = (folder_name or "").strip()
    tid = (target_id or "").strip()
    if not fn or not tid:
        return False
    if fn.lower() == tid.lower():
        return True
    if fn.lower().startswith(f"{tid.lower()}-") or fn.lower().startswith(f"{tid.lower()}_"):
        return True
    if fn.lower().endswith(f"-{tid.lower()}") or fn.lower().endswith(f"_{tid.lower()}"):
        return True
    if re.search(rf"(?<![A-Za-z0-9]){re.escape(tid)}(?![A-Za-z0-9])", fn, re.IGNORECASE):
        return True
    return False


def _validate_sap_order_id(sap_order_id: str) -> str:
    """Validate `sap_order_id` and reject any path traversal or directory separator characters."""
    cleaned = (sap_order_id or "").strip()
    if (
        not cleaned
        or ".." in cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or "\x00" in cleaned
        or not _VALID_ORDER_ID_RE.match(cleaned)
    ):
        raise ValueError(f"Invalid sap_order_id '{sap_order_id}': path traversal or illegal characters rejected.")
    return cleaned


def _validate_onedrive_folder_path(folder_path: str) -> str:
    """Validate OneDrive / SharePoint relative folder path and reject `..` traversal or illegal characters."""
    raw = (folder_path or "").strip()
    if not raw:
        raise ValueError(
            f"Invalid OneDrive folder path '{folder_path}': path traversal or illegal characters rejected."
        )
    normalized = _normalize_folder_input(raw)
    parts = [p for p in normalized.split("/") if p]
    if (
        not parts
        or ".." in parts
        or any(".." in p or "\\" in p or "\x00" in p or ":" in p for p in parts)
    ):
        raise ValueError(
            f"Invalid OneDrive folder path '{folder_path}': path traversal or illegal characters rejected."
        )
    return "/".join(parts)


def _resolve_ge_token(tool_context: ToolContext | None = None) -> str | None:
    """Resolve user-delegated OAuth access token in Gemini Enterprise / Agent Engine."""
    token: str | None = None
    try:
        if tool_context is not None:
            state = getattr(tool_context, "state", tool_context)
            session = getattr(tool_context, "session", None)
            session_id = str(session.id) if (session and getattr(session, "id", None)) else None
            token = get_delegated_access_token(state, session_id=session_id)
        if not token:
            token = get_active_user_access_token()
    except Exception as exc:
        logger.warning("Could not resolve delegated user OAuth token: %s", exc)
    return token


def _resolve_local_token() -> str | None:
    """Resolve developer OAuth token for local ADK development (`adk web`)."""
    try:
        return get_local_bearer_token()
    except Exception as exc:
        logger.warning("Could not resolve local bearer token: %s", exc)
        return None


def _build_de_client(access_token: str, policy: ConnectorPolicy | None = None) -> DiscoveryEngineConnectorClient:
    return DiscoveryEngineConnectorClient(
        token_provider=lambda: access_token,
        policy=policy,
        project_number=_DEFAULT_PROJECT_NUMBER,
        location=_DEFAULT_LOCATION,
        timeout=45.0,
    )


def _unwrap_nested_response(obj: Any) -> Any:
    """Recursively unwrap DiscoveryEngine connector wrapper keys (`result`, `response`, `full_response`)."""
    curr = obj
    for _ in range(4):
        if isinstance(curr, str):
            stripped = curr.strip()
            if (stripped.startswith("{") and stripped.endswith("}")) or (
                stripped.startswith("[") and stripped.endswith("]")
            ):
                try:
                    curr = json.loads(stripped)
                    continue
                except ValueError:
                    break
            break
        if isinstance(curr, dict):
            if "result" in curr and len(curr) <= 2:
                curr = curr["result"]
                continue
            if "response" in curr and len(curr) <= 2:
                curr = curr["response"]
                continue
            if "full_response" in curr and isinstance(curr["full_response"], (dict, list, str)):
                curr = curr["full_response"]
                continue
        break
    return curr


def _extract_connector_payload(resp: dict[str, Any]) -> Any:
    """Parse nested JSON text inside native DiscoveryEngine connector response."""
    res = resp.get("result", resp)
    if isinstance(res, dict):
        for block in res.get("content", []):
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                return _unwrap_nested_response(block["text"])
        structured = res.get("structuredContent")
        if isinstance(structured, dict):
            return _unwrap_nested_response(structured)
    return _unwrap_nested_response(res)


def _resolve_drive_id(
    client: DiscoveryEngineConnectorClient,
    folder_path: str,
    top_items: list[dict[str, Any]] | None = None,
) -> str:
    """Resolve the user's OneDrive `driveId` once per folder inspection."""
    if top_items:
        for item in top_items:
            if isinstance(item, dict):
                parent_ref = item.get("parentReference") or {}
                if isinstance(parent_ref, dict) and parent_ref.get("driveId"):
                    return str(parent_ref["driveId"])
    try:
        meta_resp = client.invoke_tool(
            connector_name="onedrive",
            tool_name="get_item_by_path",
            arguments={"item_path": folder_path.strip("/")},
        )
        meta = _extract_connector_payload(meta_resp)
        if isinstance(meta, dict):
            parent_ref = meta.get("parentReference") or {}
            if isinstance(parent_ref, dict) and parent_ref.get("driveId"):
                return str(parent_ref["driveId"])
    except Exception:
        pass
    return ""


def _download_onedrive_file_bytes(
    client: DiscoveryEngineConnectorClient,
    item_path: str,
    *,
    resource_id: str | None = None,
    resource_name: str | None = None,
    drive_id: str | None = None,
) -> bytes:
    """Download raw binary bytes of a file in OneDrive via `download_file(HasBytes=True)`."""
    clean_path = item_path.strip("/")
    resolved_id = resource_id or ""
    resolved_name = resource_name or Path(clean_path).name
    resolved_drive_id = drive_id or ""

    if not resolved_id or not resolved_drive_id:
        try:
            meta_resp = client.invoke_tool(
                connector_name="onedrive",
                tool_name="get_item_by_path",
                arguments={"item_path": clean_path},
            )
            meta = _extract_connector_payload(meta_resp)
            if isinstance(meta, dict) and meta.get("id"):
                resolved_id = str(meta["id"])
                resolved_name = str(meta.get("name") or resolved_name)
                parent_ref = meta.get("parentReference") or {}
                resolved_drive_id = str(parent_ref.get("driveId") or resolved_drive_id)
        except Exception:
            pass
        if not resolved_id:
            raise RuntimeError(f"Could not resolve OneDrive driveItem metadata for '{clean_path}': missing id")

    dl_resp = client.invoke_tool(
        connector_name="onedrive",
        tool_name="download_file",
        arguments={
            "driveId": resolved_drive_id,
            "DriveName": "Documents",
            "ResourceId": resolved_id,
            "ResourceName": resolved_name,
            "HasBytes": True,
        },
    )
    dl_payload = _extract_connector_payload(dl_resp)
    if isinstance(dl_payload, list) and dl_payload and isinstance(dl_payload[0], dict):
        b64_str = dl_payload[0].get("ContentBytes") or ""
        if b64_str:
            return base64.b64decode(b64_str)
    if isinstance(dl_payload, dict) and dl_payload.get("ContentBytes"):
        return base64.b64decode(str(dl_payload["ContentBytes"]))
    raise RuntimeError(f"OneDrive download_file returned no ContentBytes for '{clean_path}'.")


def _extract_sharepoint_items(payload: Any) -> list[dict[str, Any]]:
    """Extract file/folder items from a SharePoint connector response and normalise them.

    `search_sharepoint` returns `title`, `url`, `entity_type` and `file_size` (no `name`/`type`); the rest of the
    pipeline expects `name`, `type` ("file"/"folder"), `size` and `webUrl`.
    """
    unwrapped = _unwrap_nested_response(payload)
    raw: list[dict[str, Any]] = []
    if isinstance(unwrapped, list):
        raw = [it for it in unwrapped if isinstance(it, dict)]
    elif isinstance(unwrapped, dict):
        for key in ("items", "value", "results", "documents", "files"):
            val = unwrapped.get(key)
            if isinstance(val, list):
                raw = [it for it in val if isinstance(it, dict)]
                break
    items: list[dict[str, Any]] = []
    for it in raw:
        url = str(it.get("url") or it.get("webUrl") or it.get("serverRelativeUrl") or "")
        norm = dict(it)
        if url:
            norm.setdefault("webUrl", url)
            if not norm.get("name"):
                norm["name"] = Path(unquote(urlparse(url).path)).name or str(it.get("title") or "")
        if not norm.get("type"):
            entity = str(it.get("entity_type") or "").lower()
            norm["type"] = "file" if entity == "file" or (not entity and Path(str(norm.get("name") or "")).suffix) else "folder"
        if "size" not in norm and it.get("file_size") is not None:
            norm["size"] = it.get("file_size")
        items.append(norm)
    return items


def _sharepoint_rel_path(url: str, order_id: str, fallback_name: str) -> tuple[str, str]:
    """(relative path, first subfolder) of a SharePoint hit below the folder named for the order, else the file name."""
    segments = [normalize_nfc(unquote(p)) for p in urlparse(url).path.split("/") if p]
    for idx, seg in enumerate(segments[:-1]):
        if matches_order_folder(seg, order_id):
            below = segments[idx + 1 :]
            return "/".join(below), (below[0] if len(below) > 1 else "")
    return fallback_name, ""


def _sharepoint_download_args(url: str) -> dict[str, Any]:
    """Split a SharePoint/OneDrive document URL into the `download_document` arguments.

    `https://host/sites/Team/Shared Documents/a/b.pdf` -> SiteURL `https://host/sites/Team`,
    Library `Shared Documents`, RemoteFile `a/b.pdf`; personal drives (`/personal/<user>/Documents/...`) work the same.
    """
    parsed = urlparse(url)
    parts = [unquote(p) for p in parsed.path.split("/") if p]
    if len(parts) >= 2 and parts[0].lower() in ("sites", "teams", "personal"):
        site_parts, rest = parts[:2], parts[2:]
    else:
        site_parts, rest = [], parts
    if len(rest) < 2:
        raise RuntimeError(f"SharePoint URL has no library/file path: {url}")
    site_url = f"{parsed.scheme}://{parsed.netloc}" + ("/" + "/".join(site_parts) if site_parts else "")
    return {"SiteURL": site_url, "Library": rest[0], "RemoteFile": "/".join(rest[1:]), "HasBytes": True}


def _download_sharepoint_document_bytes(
    client: DiscoveryEngineConnectorClient,
    item_dict: dict[str, Any],
) -> bytes:
    """Download binary bytes of a SharePoint document via `download_document` (capability: read_documents)."""
    doc_url = str(item_dict.get("webUrl") or item_dict.get("url") or item_dict.get("serverRelativeUrl") or "")
    if not doc_url:
        raise RuntimeError("SharePoint item has no URL.")
    dl_resp = client.invoke_tool(
        connector_name="sharepoint",
        tool_name="download_document",
        arguments=_sharepoint_download_args(doc_url),
    )
    dl_payload = _extract_connector_payload(dl_resp)
    if isinstance(dl_payload, list) and dl_payload and isinstance(dl_payload[0], dict):
        b64_str = dl_payload[0].get("ContentBytes") or dl_payload[0].get("content") or ""
        if b64_str:
            return base64.b64decode(b64_str)
    if isinstance(dl_payload, dict):
        b64_str = dl_payload.get("ContentBytes") or dl_payload.get("content") or ""
        if b64_str:
            return base64.b64decode(str(b64_str))
    raise RuntimeError(f"SharePoint download_document returned no bytes for {doc_url}.")


def _dump_artifact(a: OrderDocumentArtifact) -> dict[str, Any]:
    """Serialize an artifact and enforce context limits on extracted text."""
    d = a.model_dump()
    if a.document_role in ("ignored_out_of_scope", "quarantined_foreign", "quarantined_temp_lock"):
        d["extracted_text"] = ""
    elif len(a.extracted_text or "") > 50000:
        d["text_truncated"] = True
        d["original_text_length"] = len(a.extracted_text)
        d["extracted_text"] = a.extracted_text[:50000] + "... [TRUNCATED FOR CONTEXT]"
    return d


def _should_load_fixtures() -> bool:
    """Return True when explicit fixture loading is requested or in local dev/eval mode (ADR-016)."""
    if os.environ.get("SGB_ORDER_LOAD_FIXTURES", "").strip().lower() in ("1", "true", "yes"):
        return True
    return is_adk_local_dev()


def _list_onedrive_order_folders_impl(
    access_token: str | None,
    root_folder: str = PRIMARY_TARGET_FOLDER,
) -> str:
    clean_root = _validate_onedrive_folder_path(root_folder)
    if _should_load_fixtures():
        items = list(DEFAULT_MOCK_ORDER_FOLDERS)
        return json.dumps(
            {
                "source": "onedrive_native",
                "root_folder": clean_root,
                "count": len(items),
                "items": items,
                "status": "OK",
                "note": "Test/Eval-Modus: Standard-Fixtures für DT-Aufträge bereitgestellt.",
            },
            ensure_ascii=False,
            indent=2,
        )

    if not access_token:
        return json.dumps(
            {
                "source": "onedrive_native",
                "root_folder": clean_root,
                "count": 0,
                "items": [],
                "status": "NO_TOKEN",
                "note": "Kein M365 OAuth Token verfügbar (ADR-016).",
            },
            ensure_ascii=False,
            indent=2,
        )
    policy = ConnectorPolicy(connector_name="onedrive", capabilities=["read_files", "stage_files"])
    try:
        client = _build_de_client(access_token, policy=policy)
        items: list[dict[str, Any]] = []
        candidate_paths = [clean_root]
        if clean_root == PRIMARY_TARGET_FOLDER:
            candidate_paths.extend([
                "AICircle/OC-Agent/Ablage_Angebotsordner",
                PRIMARY_TARGET_SERVER_RELATIVE,
                "OC_Sales_Tino_DT_Data",
            ])
        last_exc: Exception | None = None
        source = "onedrive_native"
        for p in candidate_paths:
            try:
                roots = _native_find_all_folders_named(client, p)
                if not roots:
                    own = _native_find_folder_by_path(client, p)
                    roots = [own] if own else []
                extracted: list[dict[str, Any]] = []
                seen_names: set[str] = set()
                for root_meta in roots:  # own copy and folders shared from other drives
                    for child in _native_list_child_folders(client, root_meta):
                        if child["name"] not in seen_names:
                            seen_names.add(child["name"])
                            extracted.append(child)
                if extracted:
                    extracted.sort(key=lambda c: c["name"])
                    items = extracted
                    clean_root = p
                    break
            except Exception as exc:
                last_exc = exc
                logger.info("Native OneDrive listing failed for '%s': %s", p, exc)
        if not items and last_exc is not None:
            raise last_exc

        return json.dumps(
            {
                "source": source,
                "root_folder": clean_root,
                "count": len(items),
                "items": items,
            },
            ensure_ascii=False,
            indent=2,
        )
    except Exception as exc:
        logger.warning("OneDrive list_folder failed for root '%s': %s", clean_root, exc)
        return json.dumps(
            {
                "source": "onedrive_native",
                "root_folder": clean_root,
                "count": 0,
                "items": [],
                "status": "UNAVAILABLE",
                "error": str(exc),
            },
            ensure_ascii=False,
            indent=2,
        )


_NATIVE_PAGE_SIZE = 100
_NATIVE_MAX_FILES = 500


def _native_results(resp: dict[str, Any]) -> tuple[list[dict[str, Any]], int | None]:
    """Return (`results`, `total`) from a native OneDrive connector `list_files` / `list_folders` response."""
    payload = _extract_connector_payload(resp)
    if isinstance(payload, dict) and isinstance(payload.get("result"), dict):
        payload = payload["result"]
    results: list[dict[str, Any]] = []
    total: int | None = None
    if isinstance(payload, dict):
        raw = payload.get("results")
        if isinstance(raw, list):
            results = [r for r in raw if isinstance(r, dict)]
        try:
            total = int(payload["total"]) if payload.get("total") is not None else None
        except (TypeError, ValueError):
            total = None
    elif isinstance(payload, list):
        results = [r for r in payload if isinstance(r, dict)]
    return results, total


def _url_depth(url: str) -> int:
    return len([p for p in urlparse(url).path.split("/") if p])


def _native_find_order_folder(client: DiscoveryEngineConnectorClient, order_id: str) -> dict[str, Any] | None:
    """Find the order folder anywhere the user can reach (own, shared, any depth) via native `list_folders` (KQL).

    Works for any folder structure: the folder whose *name* matches the order id and that sits highest in the
    tree wins. Shared folders in other users' drives are found as well because search covers all accessible items.
    """
    resp = client.invoke_tool(
        connector_name="onedrive",
        tool_name="list_folders",
        arguments={"query": order_id, "size": _NATIVE_PAGE_SIZE},
    )
    folders, _ = _native_results(resp)
    matching = [
        f for f in folders if f.get("url") and matches_order_folder(str(f.get("title") or f.get("name") or ""), order_id)
    ]
    if not matching:
        return None
    matching.sort(key=lambda f: _url_depth(str(f["url"])))
    best = matching[0]
    same_depth = [f for f in matching if _url_depth(str(f["url"])) == _url_depth(str(best["url"]))]
    if len(same_depth) > 1:
        logger.warning(
            "Order %s: %d folders match at the same depth, using %s",
            order_id,
            len(same_depth),
            best.get("url"),
        )
    return best


_BROWSE_MAX_DEPTH = 3


def _url_key(url: str) -> str:
    return normalize_nfc(unquote(url)).rstrip("/")


def _path_query_variants(folder_url: str) -> list[str]:
    """The folder URL as returned, re-encoded and decoded; search matches only one spelling."""
    decoded = unquote(folder_url)
    variants = [folder_url, quote(decoded, safe=":/"), decoded]
    return list(dict.fromkeys(v for v in variants if v))


def _native_search_folder_files(
    client: DiscoveryEngineConnectorClient, folder: dict[str, Any], query_url: str
) -> list[tuple[dict[str, Any], str, str]]:
    folder_key = _url_key(str(folder["url"]))
    out: list[tuple[dict[str, Any], str, str]] = []
    offset = 0
    while len(out) < _NATIVE_MAX_FILES:
        resp = client.invoke_tool(
            connector_name="onedrive",
            tool_name="list_files",
            arguments={"query": f'path:"{query_url}"', "size": _NATIVE_PAGE_SIZE, "from": offset},
        )
        files, total = _native_results(resp)
        if not files:
            break
        for f in files:
            url = str(f.get("url") or "")
            name = normalize_nfc(str(f.get("title") or f.get("name") or Path(unquote(url)).name))
            url_key = _url_key(url)
            rel_path = url_key[len(folder_key) + 1 :] if url_key.startswith(folder_key + "/") else name
            parts = rel_path.split("/")
            subfolder = parts[0] if len(parts) > 1 else ""
            item = {
                "name": name,
                "size": int(f.get("file_size") or f.get("size") or 0),
                "id": str(f.get("id") or ""),
                "type": "file",
                "webUrl": url,
                "parentReference": {"driveId": str(f.get("driveId") or folder.get("driveId") or "")},
            }
            out.append((item, rel_path, subfolder))
        offset += len(files)
        if total is not None and offset >= total:
            break
        if len(files) < _NATIVE_PAGE_SIZE and total is None:
            break
    return out


def _native_browse_folder_files(
    client: DiscoveryEngineConnectorClient,
    folder_id: str,
    drive_id: str = "",
    prefix: str = "",
    depth: int = 0,
) -> list[tuple[dict[str, Any], str, str]]:
    """Walk the folder tree through `get_item_by_id("<id>/children")`; independent of the search index."""
    payload = _extract_connector_payload(
        client.invoke_tool(
            connector_name="onedrive", tool_name="get_item_by_id", arguments={"item_id": f"{folder_id}/children"}
        )
    )
    children = payload.get("value") if isinstance(payload, dict) else payload
    if isinstance(payload, dict) and payload.get("@odata.nextLink"):
        logger.warning("Folder %s has more children than one page; the rest is not listed", folder_id)
    out: list[tuple[dict[str, Any], str, str]] = []
    for child in children if isinstance(children, list) else []:
        if not isinstance(child, dict) or not child.get("id"):
            continue
        name = normalize_nfc(str(child.get("name") or ""))
        rel_path = f"{prefix}/{name}" if prefix else name
        child_drive_id = str((child.get("parentReference") or {}).get("driveId") or drive_id)
        if child.get("folder") is not None:
            if depth < _BROWSE_MAX_DEPTH:
                out.extend(_native_browse_folder_files(client, str(child["id"]), child_drive_id, rel_path, depth + 1))
            continue
        parts = rel_path.split("/")
        item = {
            "name": name,
            "size": int(child.get("size") or 0),
            "id": str(child["id"]),
            "type": "file",
            "webUrl": str(child.get("webUrl") or ""),
            "parentReference": {"driveId": child_drive_id},
        }
        out.append((item, rel_path, parts[0] if len(parts) > 1 else ""))
        if len(out) >= _NATIVE_MAX_FILES:
            break
    return out


def _native_list_folder_files(
    client: DiscoveryEngineConnectorClient, folder: dict[str, Any]
) -> list[tuple[dict[str, Any], str, str]]:
    """List every file below `folder` (any depth) and return (item, rel_path, subfolder).

    Search (`list_files` with a `path:` query) first, in every URL spelling; fresh uploads can be missing from
    the search index, so an empty result falls back to browsing the folder tree by item id.
    """
    folder_url = str(folder["url"]).rstrip("/")
    for query_url in _path_query_variants(folder_url):
        files = _native_search_folder_files(client, folder, query_url)
        logger.warning("list_files path query for %s returned %d files (query url %s)", folder_url, len(files), query_url)
        if files:
            return files
    if not folder.get("id"):
        logger.warning("Folder %s has no item id; browse fallback skipped", folder_url)
        return []
    try:
        files = _native_browse_folder_files(client, str(folder["id"]), str(folder.get("driveId") or ""))
    except Exception as exc:
        logger.warning("Browse fallback failed for %s: %s", folder_url, exc)
        return []
    logger.warning("Browse fallback for %s returned %d files", folder_url, len(files))
    return files


def _native_find_folder_by_path(client: DiscoveryEngineConnectorClient, folder_path: str) -> dict[str, Any] | None:
    """Resolve a folder (own or shared drive) with the standard OneDrive connector only.

    First the exact path in the user's own drive (`get_item_by_path`), then a name search over everything the
    user can reach (`list_folders`); among name matches the one whose URL ends with the full path wins.
    """
    clean = folder_path.strip("/")
    try:
        meta = _extract_connector_payload(
            client.invoke_tool(connector_name="onedrive", tool_name="get_item_by_path", arguments={"item_path": clean})
        )
        if isinstance(meta, dict) and meta.get("id") and (meta.get("folder") is not None or meta.get("webUrl")):
            parent_ref = meta.get("parentReference") or {}
            return {
                "id": str(meta["id"]),
                "title": str(meta.get("name") or Path(clean).name),
                "url": str(meta.get("webUrl") or ""),
                "driveId": str(parent_ref.get("driveId") or ""),
            }
    except Exception as exc:
        logger.info("get_item_by_path('%s') found nothing: %s", clean, exc)

    leaf = Path(clean).name
    resp = client.invoke_tool(
        connector_name="onedrive", tool_name="list_folders", arguments={"query": leaf, "size": _NATIVE_PAGE_SIZE}
    )
    folders, _ = _native_results(resp)
    named = [f for f in folders if f.get("url") and str(f.get("title") or f.get("name") or "") == leaf]
    if not named:
        return None
    suffix = "/" + clean.lower()
    exact = [f for f in named if unquote(str(f["url"])).rstrip("/").lower().endswith(suffix)]
    pool = exact or named
    pool.sort(key=lambda f: _url_depth(str(f["url"])))
    return pool[0]


def _native_find_all_folders_named(client: DiscoveryEngineConnectorClient, folder_path: str) -> list[dict[str, Any]]:
    """Every reachable folder (own and shared drives) whose URL ends with `folder_path`, shallowest first."""
    clean = folder_path.strip("/")
    leaf = Path(clean).name
    resp = client.invoke_tool(
        connector_name="onedrive", tool_name="list_folders", arguments={"query": leaf, "size": _NATIVE_PAGE_SIZE}
    )
    folders, _ = _native_results(resp)
    suffix = "/" + clean.lower()
    found = [
        f
        for f in folders
        if f.get("url")
        and str(f.get("title") or f.get("name") or "") == leaf
        and unquote(str(f["url"])).rstrip("/").lower().endswith(suffix)
    ]
    found.sort(key=lambda f: _url_depth(str(f["url"])))
    return found


def _native_list_child_folders(client: DiscoveryEngineConnectorClient, root: dict[str, Any]) -> list[dict[str, Any]]:
    """Immediate sub-folders of `root` via native `list_folders` (KQL path query)."""
    root_url = str(root["url"]).rstrip("/")
    resp = client.invoke_tool(
        connector_name="onedrive",
        tool_name="list_folders",
        arguments={"query": f'path:"{root_url}"', "size": _NATIVE_PAGE_SIZE, "orderBy": "name"},
    )
    folders, _ = _native_results(resp)
    depth = _url_depth(root_url) + 1
    children: list[dict[str, Any]] = []
    for f in folders:
        url = str(f.get("url") or "")
        if url.startswith(root_url + "/") and _url_depth(url) == depth:
            children.append(
                {
                    "name": normalize_nfc(str(f.get("title") or f.get("name") or Path(unquote(url)).name)),
                    "type": "folder",
                    "webUrl": url,
                }
            )
    return children


def _native_upload_file(
    client: DiscoveryEngineConnectorClient, folder_path: str, file_name: str, data: bytes
) -> dict[str, Any]:
    """Upload bytes into `folder_path` with the standard OneDrive connector (`upload_file`, binary)."""
    folder = _native_find_folder_by_path(client, folder_path)
    if not folder or not folder.get("id") or not folder.get("driveId"):
        raise RuntimeError(f"OneDrive-Ordner '{folder_path}' wurde nicht gefunden oder ist nicht beschreibbar.")
    resp = client.invoke_tool(
        connector_name="onedrive",
        tool_name="upload_file",
        arguments={
            "ParentId": folder["id"],
            "ParentName": str(folder.get("title") or Path(folder_path).name),
            "driveId": folder["driveId"],
            "DriveName": "Documents",
            "FileName": file_name,
            "ContentBytes": base64.b64encode(data).decode("ascii"),
            "HasBytes": True,
        },
    )
    payload = _extract_connector_payload(resp)
    first = payload[0] if isinstance(payload, list) and payload and isinstance(payload[0], dict) else payload
    if isinstance(first, dict) and str(first.get("Success", "true")).lower() == "false":
        raise RuntimeError(f"OneDrive upload_file meldete Fehler: {first}")
    out: dict[str, Any] = dict(first) if isinstance(first, dict) else {}
    out.setdefault("name", file_name)
    folder_url = str(folder.get("url") or "")
    out["folder_url"] = folder_url
    if folder_url and not out.get("webUrl"):
        # The connector only answers `Success`; the file URL follows from the folder URL.
        out["webUrl"] = f"{folder_url.rstrip('/')}/{quote(file_name)}"
    return out


def _inspect_onedrive_order_folder_impl(
    access_token: str | None,
    sap_order_id: str,
    onedrive_root: str = PRIMARY_TARGET_FOLDER,
) -> str:
    clean_order_id = _validate_sap_order_id(sap_order_id)
    clean_root = _validate_onedrive_folder_path(onedrive_root)
    order_rel_root = f"{clean_root}/{clean_order_id}"

    if _should_load_fixtures():
        fixture = get_order_fixture(clean_order_id)
        if fixture:
            raw_artifacts = list(fixture.get("raw_artifacts", []))
            classified = classify_and_filter_artifacts(target_order_id=clean_order_id, raw_artifacts=raw_artifacts)
            resolved = resolve_document_precedence(classified)
            return json.dumps(
                {
                    "sap_order_id": clean_order_id,
                    "source": "onedrive_m365",
                    "folder_path": order_rel_root,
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

    if not access_token:
        return json.dumps(
            {
                "sap_order_id": clean_order_id,
                "source": "onedrive_m365",
                "folder_path": order_rel_root,
                "status": "NO_TOKEN",
                "active_po_source": None,
                "active_ab_source": None,
                "superseded_sources": [],
                "quarantined_files": [],
                "multimodal_vision_files": [],
                "artifacts": [],
                "note": "Kein M365 OAuth Token verfügbar (ADR-016).",
                "readability": readability_summary([]),
            },
            ensure_ascii=False,
            indent=2,
        )

    policy = ConnectorPolicy(connector_name="onedrive", capabilities=["read_files", "stage_files"])
    client = _build_de_client(access_token, policy=policy)
    top_items: list[dict[str, Any]] = []
    is_search_result = False
    is_sharepoint_result = False
    resolved_folder_path = order_rel_root
    last_error = ""

    # 0. Native connector discovery (any folder structure, own or shared drives)
    native_files: list[tuple[dict[str, Any], str, str]] = []
    try:
        native_folder = _native_find_order_folder(client, clean_order_id)
        if not native_folder:
            logger.warning("Folder search found no folder for order %s; trying path %s", clean_order_id, order_rel_root)
            native_folder = _native_find_folder_by_path(client, order_rel_root)
        if native_folder:
            logger.warning("Order %s: folder %s", clean_order_id, native_folder.get("url"))
            native_files = _native_list_folder_files(client, native_folder)
            if native_files:
                resolved_folder_path = str(native_folder.get("url") or resolved_folder_path)
            logger.warning("Order %s: %d files listed under %s", clean_order_id, len(native_files), native_folder.get("url"))
        else:
            logger.warning("Order %s: no OneDrive folder found", clean_order_id)
    except Exception as native_exc:
        last_error = str(native_exc)
        logger.warning("Native OneDrive discovery failed for '%s': %s", clean_order_id, native_exc)

    # 1. Fallback: search via SharePoint connector (document libraries, team sites, shared libraries)
    if not top_items and not native_files:
        try:
            sp_policy = ConnectorPolicy(connector_name="sharepoint", capabilities=["read_documents"])
            sp_client = _build_de_client(access_token, policy=sp_policy)
            sp_resp = sp_client.invoke_tool(
                connector_name="sharepoint",
                tool_name="search_sharepoint",
                arguments={"query": clean_order_id},
            )
            sp_items = _extract_sharepoint_items(_extract_connector_payload(sp_resp))
            if sp_items:
                top_items = sp_items
                is_search_result = True
                is_sharepoint_result = True
            logger.warning("SharePoint search fallback for order %s returned %d items", clean_order_id, len(sp_items))
        except Exception as sp_exc:
            last_error = f"{last_error}; {sp_exc}" if last_error else str(sp_exc)
            logger.warning("SharePoint search_sharepoint failed for '%s': %s", clean_order_id, sp_exc)

    if not top_items and not native_files:
        err_msg = f"OneDrive/SharePoint-Ordner '{resolved_folder_path}' und Dateisuche nach '{clean_order_id}' lieferten keine Dokumente."
        if last_error:
            err_msg = f"{err_msg}: {last_error}"
        return json.dumps(
            {
                "sap_order_id": clean_order_id,
                "source": "onedrive_m365",
                "folder_path": resolved_folder_path,
                "status": "UNAVAILABLE",
                "error": err_msg,
                "active_po_source": None,
                "active_ab_source": None,
                "superseded_sources": [],
                "quarantined_files": [],
                "multimodal_vision_files": [],
                "artifacts": [],
                "readability": readability_summary([]),
            },
            ensure_ascii=False,
            indent=2,
        )
    order_rel_root = resolved_folder_path
    drive_id = (
        str(native_files[0][0]['parentReference']['driveId'])
        if native_files
        else _resolve_drive_id(client, order_rel_root, top_items=top_items)
    )

    def _fetch_and_parse_item(item_dict: dict[str, Any], rel_path: str, subfolder: str) -> OrderDocumentArtifact:
        fname = normalize_nfc(str(item_dict.get("name") or Path(rel_path).name))
        fsize = int(item_dict.get("size") or 0)
        fid = str(item_dict.get("id") or "")
        suffix = Path(fname).suffix.lower()

        if fsize > _MAX_BINARY_DOWNLOAD_BYTES:
            return OrderDocumentArtifact(
                relative_path=rel_path,
                filename=fname,
                subfolder=subfolder,
                extraction_status="SCANNED_IMAGE_ONLY" if suffix == ".pdf" else "BINARY_UNREADABLE",
                needs_multimodal_vision=(suffix == ".pdf"),
                error_message=f"Datei zu groß für den Inline-Download ({fsize / 1_000_000:.0f} MB, Limit {_MAX_BINARY_DOWNLOAD_BYTES // 1_000_000} MB)",
                metadata={"size": fsize, "id": fid, "skipped_large_binary": True},
            )

        if is_sharepoint_result:
            try:
                sp_policy = ConnectorPolicy(connector_name="sharepoint", capabilities=["read_documents"])
                sp_client = _build_de_client(access_token, policy=sp_policy)
                file_bytes = _download_sharepoint_document_bytes(sp_client, item_dict)
                return parse_document_bytes(file_bytes, relative_path=rel_path)
            except Exception as exc:
                return OrderDocumentArtifact(
                    relative_path=rel_path,
                    filename=fname,
                    subfolder=subfolder,
                    extraction_status="BINARY_UNREADABLE",
                    error_message=f"SharePoint download failed: {exc}",
                    metadata={"size": fsize, "id": fid},
                )

        parent_ref = item_dict.get("parentReference") or {}
        item_drive_id = str(parent_ref.get("driveId") or drive_id or "")
        item_download_path = rel_path if is_search_result else f"{order_rel_root}/{rel_path}"
        try:
            file_bytes = _download_onedrive_file_bytes(
                client,
                item_download_path,
                resource_id=fid or None,
                resource_name=fname,
                drive_id=item_drive_id or None,
            )
            return parse_document_bytes(file_bytes, relative_path=rel_path)
        except Exception as exc:
            return OrderDocumentArtifact(
                relative_path=rel_path,
                filename=fname,
                subfolder=subfolder,
                extraction_status="BINARY_UNREADABLE",
                error_message=f"OneDrive download failed: {exc}",
                metadata={"size": fsize, "id": fid},
            )

    _PRUNED_BINARY_EXTENSIONS = {
        ".dwg", ".dxf", ".step", ".stp", ".igs", ".zip", ".exe", ".tar", ".gz", ".7z", ".rar", ".iso", ".bin"
    }

    raw_artifacts: list[OrderDocumentArtifact] = []
    fetch_tasks: list[tuple[dict[str, Any], str, str]] = []

    def _process_candidate_file(f_item: dict[str, Any], rel_path: str, subfolder: str) -> None:
        fname = normalize_nfc(str(f_item.get("name") or Path(rel_path).name))
        suffix = Path(fname).suffix.lower()

        if fname.startswith(("~$", ".~lock.", "._")) or fname.endswith((".tmp", "~")):
            raw_artifacts.append(
                OrderDocumentArtifact(
                    relative_path=rel_path,
                    filename=fname,
                    subfolder=subfolder,
                    document_role="quarantined_temp_lock",
                    sub_category="generic_document",
                    confidence=1.0,
                    inference_method="rule_filename_heuristic",
                    is_in_scope=False,
                    is_quarantined=True,
                    quarantine_reason=f"Temporäre Office-Sperrdatei ({fname}) ignoriert.",
                    extraction_status="BINARY_UNREADABLE",
                )
            )
            return

        if suffix in _PRUNED_BINARY_EXTENSIONS:
            raw_artifacts.append(
                OrderDocumentArtifact(
                    relative_path=rel_path,
                    filename=fname,
                    subfolder=subfolder,
                    document_role="ignored_out_of_scope",
                    sub_category="technical_drawing" if suffix in (".dwg", ".dxf", ".step", ".stp", ".igs") else "generic_document",
                    confidence=0.99,
                    inference_method="rule_filename_heuristic",
                    is_in_scope=False,
                    classification_rationale=f"Heavy/binary format ({suffix}) pruned before download.",
                    error_message=f"Format '{suffix}' (CAD/Archiv) wird bewusst nicht heruntergeladen",
                    extraction_status="BINARY_UNREADABLE",
                )
            )
            return

        fetch_tasks.append((f_item, rel_path, subfolder))

    for n_item, n_rel, n_sub in native_files:
        _process_candidate_file(n_item, n_rel, n_sub)

    for item in top_items:
        item_name = normalize_nfc(str(item.get("name") or ""))
        item_type = str(item.get("type") or "")
        if item_type == "file":
            rel, sub = item_name, ""
            if is_sharepoint_result:
                rel, sub = _sharepoint_rel_path(str(item.get("webUrl") or ""), clean_order_id, item_name)
            _process_candidate_file(item, rel, sub)

    if fetch_tasks:
        with ThreadPoolExecutor(max_workers=5) as pool:
            fetched = list(
                pool.map(lambda t: _fetch_and_parse_item(t[0], t[1], t[2]), fetch_tasks)
            )
        raw_artifacts.extend(fetched)

    classified = classify_and_filter_artifacts(target_order_id=clean_order_id, raw_artifacts=raw_artifacts)
    resolved = resolve_document_precedence(classified)
    return json.dumps(
        {
            "sap_order_id": clean_order_id,
            "source": "onedrive_m365",
            "folder_path": order_rel_root,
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


def _extract_outlook_messages_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [m for m in payload if isinstance(m, dict)]
    if isinstance(payload, dict):
        for key in ("results", "value", "items", "messages", "response"):
            val = payload.get(key)
            if isinstance(val, list):
                return [m for m in val if isinstance(m, dict)]
        if isinstance(payload.get("full_response"), dict):
            return _extract_outlook_messages_list(payload["full_response"])
    return []

_MAIL_BODY_CHARS = 4000
_MAIL_ATTACHMENT_CHARS = 4000
_MAX_MAILS_WITH_ATTACHMENTS = 8
_MAX_ATTACHMENTS_PER_MAIL = 8
_SKIPPED_INLINE_IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg", ".ico")


def _mail_body_text(msg: dict[str, Any]) -> str:
    """Readable mail body (HTML stripped, capped) from a search/list result."""
    raw = str(msg.get("body") if isinstance(msg.get("body"), str) else "") or str(
        msg.get("description") or msg.get("bodyPreview") or ""
    )
    if "<" in raw and ">" in raw:
        extractor = _HTMLTextExtractor()
        try:
            extractor.feed(raw)
            raw = extractor.get_text()
        except Exception:  # malformed HTML: keep the raw text
            pass
    return raw.strip()[:_MAIL_BODY_CHARS]


def _read_mail_attachments(client: DiscoveryEngineConnectorClient, message_id: str) -> list[dict[str, Any]]:
    """Download and read the attachments of one mail via the standard Outlook connector.

    Every attachment is listed with its status; unreadable or skipped ones carry a reason so nothing is dropped
    silently. Inline images (signature logos) are skipped on purpose and said so.
    """
    resp = client.invoke_tool(
        connector_name="outlook",
        tool_name="download_attachments",
        arguments={"MessageId": message_id, "HasBytes": True},
    )
    payload = _extract_connector_payload(resp)
    entries = payload if isinstance(payload, list) else (payload.get("response") if isinstance(payload, dict) else [])
    out: list[dict[str, Any]] = []
    for entry in (entries or [])[:_MAX_ATTACHMENTS_PER_MAIL]:
        if not isinstance(entry, dict):
            continue
        name = normalize_nfc(str(entry.get("FileName") or "Anhang"))
        suffix = Path(name).suffix.lower()
        item: dict[str, Any] = {"file_name": name}
        if suffix in _SKIPPED_INLINE_IMAGE_SUFFIXES:
            item.update(status="SKIPPED", reason="Bild (Signatur/Inline-Grafik) wird nicht ausgelesen")
            out.append(item)
            continue
        text = ""
        try:
            raw_b64 = entry.get("ContentBytes") or ""
            if raw_b64:
                data = base64.b64decode(raw_b64)
                if len(data) > _MAX_BINARY_DOWNLOAD_BYTES:
                    item.update(status="UNREADABLE", reason=f"Anhang zu groß ({len(data) / 1_000_000:.0f} MB)")
                    out.append(item)
                    continue
                art = parse_document_bytes(data, relative_path=f"mail/{name}")
                text = art.extracted_text
                if art.extraction_status != "OK" and not text.strip():
                    item.update(status="UNREADABLE", reason=art.error_message or "kein Text auslesbar")
                    out.append(item)
                    continue
            else:
                text = str(entry.get("Content") or "")
        except Exception as exc:
            item.update(status="UNREADABLE", reason=f"Anhang konnte nicht gelesen werden: {exc}"[:200])
            out.append(item)
            continue
        if text.strip():
            item.update(status="OK", text=text.strip()[:_MAIL_ATTACHMENT_CHARS], truncated=len(text.strip()) > _MAIL_ATTACHMENT_CHARS)
        else:
            item.update(status="UNREADABLE", reason="kein Text auslesbar")
        out.append(item)
    return out



def _search_order_emails_impl(
    access_token: str | None,
    query: str = "",
    top: int = 10,
    customer_po_number: str = "",
    customer_name: str = "",
) -> str:
    if _should_load_fixtures() and query.strip():
        fixture = get_order_fixture(query.strip())
        if fixture and "emails" in fixture:
            messages = list(fixture.get("emails", []))
            return json.dumps(
                {
                    "connector": "outlook",
                    "query": query,
                    "count": len(messages),
                    "messages": messages,
                    "status": "OK",
                    "note": "Test/Eval-Modus: Fixture-E-Mails bereitgestellt.",
                },
                ensure_ascii=False,
                indent=2,
            )

    if not access_token:
        return json.dumps(
            {
                "connector": "outlook",
                "query": query,
                "count": 0,
                "messages": [],
                "status": "NO_TOKEN",
                "note": "Kein M365 OAuth Token verfügbar (ADR-016). Outlook-Suche übersprungen.",
            },
            ensure_ascii=False,
            indent=2,
        )

    policy = ConnectorPolicy(
        connector_name="outlook",
        capabilities=["read_mail", "download_attachments", "stage_draft"],
    )
    raw_items: list[dict[str, Any]] = []
    error_msg: str | None = None
    try:
        client = _build_de_client(access_token, policy=policy)
    except Exception as exc:
        logger.warning("Failed to initialize DiscoveryEngine client: %s", exc)
        return json.dumps(
            {
                "connector": "outlook",
                "query": query,
                "count": 0,
                "messages": [],
                "status": "UNAVAILABLE",
                "error": str(exc),
            },
            ensure_ascii=False,
            indent=2,
        )

    # The order number is the main key; the customer PO number and the customer name catch correspondence that
    # never mentions the SAP order number. Every hit says which term matched.
    terms: list[str] = []
    for term in (query, customer_po_number, customer_name):
        clean = (term or "").strip()
        if clean and clean.lower() not in [t.lower() for t in terms]:
            terms.append(clean)

    matched_on: dict[str, list[str]] = {}
    for term in terms:
        try:
            raw_resp = client.invoke_tool(
                connector_name="outlook",
                tool_name="search_messages",
                # The connector's parameter is `search_query`; a plain `query` is ignored and returns the newest mails.
                arguments={"search_query": term, "top": top},
            )
            found = _extract_outlook_messages_list(_extract_connector_payload(raw_resp))
        except Exception as exc:
            logger.warning("Outlook search_messages connector call failed for a search term: %s", exc)
            error_msg = error_msg or str(exc)
            continue
        for msg in found:
            key = str(msg.get("id") or id(msg))
            if key not in matched_on:
                raw_items.append(msg)
            matched_on.setdefault(key, [])
            if term not in matched_on[key]:
                matched_on[key].append(term)

    if not raw_items:
        try:
            list_resp = client.invoke_tool(
                connector_name="outlook",
                tool_name="list_my_messages",
                arguments={"top": max(top, 20)},
            )
            candidates = _extract_outlook_messages_list(_extract_connector_payload(list_resp))
            if terms:
                lows = [t.lower() for t in terms]
                raw_items = []
                for m in candidates:
                    haystack = f"{m.get('subject') or ''} {m.get('bodyPreview') or m.get('description') or ''}".lower()
                    hits = [t for t, low in zip(terms, lows) if low in haystack]
                    if hits:
                        raw_items.append(m)
                        matched_on[str(m.get("id") or id(m))] = hits
            else:
                raw_items = candidates
        except Exception as exc:
            logger.warning("Outlook list_my_messages connector call failed: %s", exc)
            if not error_msg:
                error_msg = str(exc)

    messages: list[dict[str, Any]] = []
    for msg in raw_items[:top]:
        sender_obj = (msg.get("from") or {}).get("emailAddress") if isinstance(msg.get("from"), dict) else {}
        sender_str = (
            msg.get("fromEmailAddress")
            or (sender_obj or {}).get("address")
            or (sender_obj or {}).get("name")
            or msg.get("fromName")
        )
        messages.append(
            {
                "id": msg.get("id"),
                "subject": msg.get("subject") or msg.get("title"),
                "from": sender_str,
                "receivedDateTime": msg.get("receivedDateTime") or msg.get("createdDateTime"),
                "bodyPreview": msg.get("bodyPreview") or (str(msg.get("description") or "")[:200]),
                "body_text": _mail_body_text(msg),
                "matched_on": matched_on.get(str(msg.get("id") or id(msg)), []),
                "hasAttachments": msg.get("hasAttachments"),
            }
        )

    # Attachments (customer PO, AB, correspondence) are read too, never skipped silently.
    with_attachments = [
        m for m in messages if str(m.get("hasAttachments")).lower() in ("true", "1") and m.get("id")
    ]
    def _attachments_of(m_item: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            return _read_mail_attachments(client, str(m_item["id"]))
        except Exception as exc:  # e.g. connector timeout on a large attachment: report, never drop silently
            logger.warning("Outlook download_attachments failed for a message: %s", exc)
            return [{"file_name": "(alle Anhänge)", "status": "UNREADABLE", "reason": f"Download fehlgeschlagen: {exc}"[:200]}]

    to_read = with_attachments[:_MAX_MAILS_WITH_ATTACHMENTS]
    if to_read:
        with ThreadPoolExecutor(max_workers=4) as pool:  # one slow mail must not stall the whole search
            for m_item, atts in zip(to_read, pool.map(_attachments_of, to_read)):
                m_item["attachments"] = atts
    for m_item in with_attachments[_MAX_MAILS_WITH_ATTACHMENTS:]:
        m_item["attachments"] = [
            {"file_name": "(alle Anhänge)", "status": "SKIPPED",
             "reason": f"Limit von {_MAX_MAILS_WITH_ATTACHMENTS} Mails mit Anhängen pro Suche erreicht"}
        ]

    res: dict[str, Any] = {
        "connector": "outlook",
        "query": query,
        "searched_terms": terms,
        "count": len(messages),
        "messages": messages,
    }
    if error_msg and not messages:
        res["status"] = "UNAVAILABLE"
        res["note"] = f"Outlook-Connector nicht erreichbar oder Anfrage abgewiesen: {error_msg}"
    return json.dumps(res, ensure_ascii=False, indent=2)


def _stage_order_clarification_draft_impl(
    access_token: str | None,
    sap_order_id: str,
    recipient_email: str,
    subject: str,
    body_markdown: str,
    stage_in_outlook: bool = False,
) -> str:
    draft_record: dict[str, Any] = {
        "sap_order_id": sap_order_id,
        "recipient_email": recipient_email,
        "subject": subject,
        "body_markdown": body_markdown,
        "staged_in_outlook": False,
        "safety_note": "Entwurf erstellt (kein automatischer Versand gemäß ADR-016).",
    }
    if stage_in_outlook:
        if not access_token:
            draft_record["staged_in_outlook"] = False
            draft_record["outlook_error"] = "Missing access token for staging Outlook draft."
            return json.dumps(draft_record, ensure_ascii=False, indent=2)
        policy = ConnectorPolicy(
            connector_name="outlook",
            capabilities=["read_mail", "download_attachments", "stage_draft"],
        )
        try:
            client = _build_de_client(access_token, policy=policy)
            resp = client.invoke_tool(
                connector_name="outlook",
                tool_name="create_message",
                arguments={
                    "subject": subject,
                    "body": body_markdown,
                    "to_recipients": [recipient_email] if recipient_email else [],
                },
            )
            draft_record["staged_in_outlook"] = True
            draft_record["outlook_response"] = _extract_connector_payload(resp)
        except Exception as exc:
            logger.warning("Outlook create_message failed: %s", exc)
            draft_record["staged_in_outlook"] = False
            draft_record["outlook_error"] = str(exc)
    return json.dumps(draft_record, ensure_ascii=False, indent=2)


def _stage_order_report_pdf_impl(
    token: str | None,
    sap_order_id: str,
    onedrive_folder_path: str,
    language: str = "de",
) -> str:
    """Copy the generated PDF Prüfbericht from GCS into the OneDrive folder the user chose."""
    clean_order_id = _validate_sap_order_id(sap_order_id)
    clean_folder = _validate_onedrive_folder_path(onedrive_folder_path)
    if not token:
        return json.dumps({"status": "AUTH_REQUIRED", "error_message": "Missing delegated user OAuth token."})
    bucket_name = os.environ.get("GCS_BUCKET", "").strip()
    if not bucket_name:
        return json.dumps({"status": "ERROR", "error_message": "GCS_BUCKET is not configured; no PDF to copy."})

    file_name = f"{LABELS[normalize_language(language)]['file_prefix']}{clean_order_id}.pdf"
    try:
        from google.cloud import storage

        gcs = storage.Client()
        # Reports are written once per run as orders/<id>/<timestamp>/<file>; take the newest (legacy flat name last).
        candidates = [
            b for b in gcs.list_blobs(bucket_name, prefix=f"orders/{clean_order_id}/") if b.name.endswith("/" + file_name)
        ]
        if not candidates:
            raise FileNotFoundError(f"no object orders/{clean_order_id}/**/{file_name}")
        pdf_bytes = max(candidates, key=lambda b: b.name).download_as_bytes()
    except Exception as exc:
        return json.dumps(
            {
                "status": "ERROR",
                "error_message": f"PDF Prüfbericht for {clean_order_id} not found in GCS; run reconcile_order_confirmation first: {exc}",
            },
            ensure_ascii=False,
        )

    if len(pdf_bytes) > _MAX_ONEDRIVE_UPLOAD_BYTES:
        return json.dumps(
            {"status": "ERROR", "error_message": f"PDF is {len(pdf_bytes)} bytes; the OneDrive connector accepts at most 1 MB per upload."}
        )

    rel_path = f"{clean_folder}/{file_name}"
    client = _build_de_client(token, policy=ConnectorPolicy(connector_name="onedrive", capabilities=["read_files", "stage_files"]))
    try:
        payload: Any = _native_upload_file(client, clean_folder, file_name, pdf_bytes)
    except Exception as exc:
        logger.warning("OneDrive PDF staging failed: %s", exc)
        return json.dumps({"status": "ERROR", "onedrive_path": rel_path, "error_message": str(exc)}, ensure_ascii=False)
    out: dict[str, Any] = {"status": "STAGED", "onedrive_folder": clean_folder, "file_name": file_name, "connector": "onedrive_native"}
    if isinstance(payload, dict):
        for key in ("web_url", "webUrl", "name", "renamed", "path", "folder_url"):
            if payload.get(key) is not None:
                out[key] = payload[key]
    return json.dumps(out, ensure_ascii=False, indent=2)


def stage_order_report_pdf_to_onedrive(
    sap_order_id: str,
    onedrive_folder_path: str,
    language: str = "de",
    tool_context: ToolContext | None = None,
) -> str:
    """Save the PDF Prüfbericht of an order in the OneDrive folder the user named.

    `language` must be the same `"de"`/`"en"` value that was used for `reconcile_order_confirmation`.

    CRITICAL: Never use this tool if the user has not yet named the OneDrive target folder, or if no PDF Prüfbericht exists yet.
    """
    return _stage_order_report_pdf_impl(_resolve_ge_token(tool_context), sap_order_id, onedrive_folder_path, language)


def stage_order_report_pdf_to_onedrive_local(sap_order_id: str, onedrive_folder_path: str, language: str = "de") -> str:
    """Save the PDF Prüfbericht of an order in the OneDrive folder the user named (local dev token).

    `language` must be the same `"de"`/`"en"` value that was used for `reconcile_order_confirmation`.

    CRITICAL: Never use this tool if the user has not yet named the OneDrive target folder, or if no PDF Prüfbericht exists yet.
    """
    return _stage_order_report_pdf_impl(_resolve_local_token(), sap_order_id, onedrive_folder_path, language)


# ---------------------------------------------------------------------------
# Separate Gemini Enterprise (default) vs. local-dev tool functions (ADR-016)
# ---------------------------------------------------------------------------


def list_onedrive_order_folders(
    root_folder: str = PRIMARY_TARGET_FOLDER,
    tool_context: ToolContext | None = None,
) -> str:
    """List DT order confirmation folders in OneDrive (`Ablage_Angebotsordner` or legacy `OC_Sales_Tino_DT_Data`).

    CRITICAL: Never use this tool if you already know the exact `sap_order_id` and are ready to call `inspect_order_folder_documents` directly.
    """
    clean_root = _validate_onedrive_folder_path(root_folder or PRIMARY_TARGET_FOLDER)
    token = _resolve_ge_token(tool_context)
    return _list_onedrive_order_folders_impl(token, root_folder=clean_root)


def list_onedrive_order_folders_local(
    root_folder: str = PRIMARY_TARGET_FOLDER,
) -> str:
    """List DT order confirmation folders in OneDrive (`Ablage_Angebotsordner` or legacy `OC_Sales_Tino_DT_Data`).

    CRITICAL: Never use this tool if you already know the exact `sap_order_id` and are ready to call `inspect_order_folder_documents` directly.
    """
    clean_root = _validate_onedrive_folder_path(root_folder or PRIMARY_TARGET_FOLDER)
    token = _resolve_local_token()
    return _list_onedrive_order_folders_impl(token, root_folder=clean_root)


def inspect_order_folder_documents(
    sap_order_id: str,
    onedrive_root: str = PRIMARY_TARGET_FOLDER,
    tool_context: ToolContext | None = None,
) -> str:
    """Fetch, parse (.pdf, .msg, .docx, .odt), and classify all documents for an SGB SAP order folder (`sap_order_id`).

    Applies deterministic content-driven document inference (SPEC-DOC-INFER-001) across customer purchase orders (PO),
    SGB order confirmations (AB), commercial & technical email correspondence, and internal control sheets,
    foreign document contamination quarantine, and broken-CMap / scanned PDF detection.

    CRITICAL: Never use this tool if the order folder documents have already been inspected in the current turn.
    """
    clean_order_id = _validate_sap_order_id(sap_order_id)
    clean_root = _validate_onedrive_folder_path(onedrive_root or PRIMARY_TARGET_FOLDER)
    token = _resolve_ge_token(tool_context)
    result = _inspect_onedrive_order_folder_impl(
        token,
        sap_order_id=clean_order_id,
        onedrive_root=clean_root,
    )
    remember_inspection(tool_context, clean_order_id, result)
    return result


def inspect_order_folder_documents_local(
    sap_order_id: str,
    onedrive_root: str = PRIMARY_TARGET_FOLDER,
) -> str:
    """Fetch, parse (.pdf, .msg, .docx, .odt), and classify all documents for an SGB SAP order folder (`sap_order_id`).

    Applies deterministic content-driven document inference (SPEC-DOC-INFER-001) across customer purchase orders (PO),
    SGB order confirmations (AB), commercial & technical email correspondence, and internal control sheets,
    foreign document contamination quarantine, and broken-CMap / scanned PDF detection.

    CRITICAL: Never use this tool if the order folder documents have already been inspected in the current turn.
    """
    clean_order_id = _validate_sap_order_id(sap_order_id)
    clean_root = _validate_onedrive_folder_path(onedrive_root or PRIMARY_TARGET_FOLDER)
    token = _resolve_local_token()
    return _inspect_onedrive_order_folder_impl(
        token,
        sap_order_id=clean_order_id,
        onedrive_root=clean_root,
    )


def search_order_emails(
    query: str = "",
    top: int = 10,
    customer_po_number: str = "",
    customer_name: str = "",
    tool_context: ToolContext | None = None,
) -> str:
    """Search or list Outlook messages in the authenticated user's M365 mailbox for order correspondence.

    `query` is the SAP order number; pass `customer_po_number` and `customer_name` (when known from the documents)
    to also find correspondence that does not mention the SAP order number. Mails and readable attachments are returned.

    CRITICAL: Never use this tool if the user did not ask to check Outlook emails or if existing order correspondence already contains all needed emails.
    """
    token = _resolve_ge_token(tool_context)
    return _search_order_emails_impl(
        token, query=query, top=top, customer_po_number=customer_po_number, customer_name=customer_name
    )


def search_order_emails_local(
    query: str = "",
    top: int = 10,
    customer_po_number: str = "",
    customer_name: str = "",
) -> str:
    """Search or list Outlook messages in the authenticated user's M365 mailbox for order correspondence.

    `query` is the SAP order number; pass `customer_po_number` and `customer_name` (when known from the documents)
    to also find correspondence that does not mention the SAP order number. Mails and readable attachments are returned.

    CRITICAL: Never use this tool if the user did not ask to check Outlook emails or if existing order correspondence already contains all needed emails.
    """
    token = _resolve_local_token()
    return _search_order_emails_impl(
        token, query=query, top=top, customer_po_number=customer_po_number, customer_name=customer_name
    )


def stage_order_clarification_draft(
    sap_order_id: str,
    recipient_email: str,
    subject: str,
    body_markdown: str,
    stage_in_outlook: bool = False,
    tool_context: ToolContext | None = None,
) -> str:
    """Prepare or stage a German clarification email draft (`Klärungsentwurf`) for SAP correction or sales clarification.

    Never sends emails directly (`stage_draft` only).

    CRITICAL: Never use this tool if the order reconciliation status is `GREEN` with zero discrepancies and the user did not request a draft.
    """
    token = _resolve_ge_token(tool_context) if stage_in_outlook else None
    return _stage_order_clarification_draft_impl(
        token,
        sap_order_id=sap_order_id,
        recipient_email=recipient_email,
        subject=subject,
        body_markdown=body_markdown,
        stage_in_outlook=stage_in_outlook,
    )


def stage_order_clarification_draft_local(
    sap_order_id: str,
    recipient_email: str,
    subject: str,
    body_markdown: str,
    stage_in_outlook: bool = False,
) -> str:
    """Prepare or stage a German clarification email draft (`Klärungsentwurf`) for SAP correction or sales clarification.

    Never sends emails directly (`stage_draft` only).

    CRITICAL: Never use this tool if the order reconciliation status is `GREEN` with zero discrepancies and the user did not request a draft.
    """
    token = _resolve_local_token() if stage_in_outlook else None
    return _stage_order_clarification_draft_impl(
        token,
        sap_order_id=sap_order_id,
        recipient_email=recipient_email,
        subject=subject,
        body_markdown=body_markdown,
        stage_in_outlook=stage_in_outlook,
    )


list_onedrive_order_folders_local.__name__ = "list_onedrive_order_folders"
inspect_order_folder_documents_local.__name__ = "inspect_order_folder_documents"
search_order_emails_local.__name__ = "search_order_emails"
stage_order_clarification_draft_local.__name__ = "stage_order_clarification_draft"


def discover_order_documents(
    sap_order_id: str,
    onedrive_root: str = PRIMARY_TARGET_FOLDER,
    tool_context: ToolContext | None = None,
) -> str:
    """Discover, fetch, and classify all documents for an SAP order across OneDrive (search-first or folder-backed).

    Applies deterministic content-driven document inference (SPEC-DOC-INFER-001) across customer purchase orders (PO),
    SGB order confirmations (AB), commercial & technical email correspondence, and internal control sheets,
    foreign document contamination quarantine, and broken-CMap / scanned PDF detection.
    """
    return inspect_order_folder_documents(sap_order_id, onedrive_root=onedrive_root, tool_context=tool_context)


def discover_order_documents_local(
    sap_order_id: str,
    onedrive_root: str = PRIMARY_TARGET_FOLDER,
) -> str:
    """Discover, fetch, and classify all documents for an SAP order across OneDrive (search-first or folder-backed, local token).

    Applies deterministic content-driven document inference (SPEC-DOC-INFER-001) across customer purchase orders (PO),
    SGB order confirmations (AB), commercial & technical email correspondence, and internal control sheets,
    foreign document contamination quarantine, and broken-CMap / scanned PDF detection.
    """
    return inspect_order_folder_documents_local(sap_order_id, onedrive_root=onedrive_root)


discover_order_documents_local.__name__ = "discover_order_documents"
