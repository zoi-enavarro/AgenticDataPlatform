"""Folder listing: path query spellings and the browse fallback when search returns nothing."""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest

from sgb_order_confirmation_agent.tools import m365_order_tool

BASE = "https://sgbsmit-my.sharepoint.com/personal/ext-rauser_sgb-trafo_de/Documents"
FOLDER_ENC = f"{BASE}/Order%20Confirmation_Sales_DT_Data/Test%20Data%20-%20DT/212076223"
FOLDER_SPACES = f"{BASE}/Order Confirmation_Sales_DT_Data/Test Data - DT/212076223"
DRIVE = "b!drive"


def _wrap(payload: Any) -> dict[str, Any]:
    return {"result": {"content": [{"type": "text", "text": json.dumps({"result": payload})}]}}


def _hit(rel: str, size: int = 1000) -> dict[str, Any]:
    return {"title": rel.split("/")[-1], "url": f"{FOLDER_ENC}/{rel.replace(' ', '%20')}", "id": f"id-{rel}",
            "driveId": DRIVE, "file_size": size}


def _child(name: str, item_id: str, *, folder: bool = False) -> dict[str, Any]:
    child: dict[str, Any] = {"name": name, "id": item_id, "size": 500, "parentReference": {"driveId": DRIVE}}
    child["folder" if folder else "file"] = {"childCount": 1} if folder else {}
    return child


class _FakeClient:
    def __init__(self, *, search: dict[str, list[dict[str, Any]]] | None = None,
                 children: dict[str, list[dict[str, Any]]] | None = None,
                 folders: list[dict[str, Any]] | None = None) -> None:
        self.search = search or {}
        self.children = children or {}
        self.folders = folders or []
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def invoke_tool(self, *, connector_name: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((tool_name, arguments))
        if tool_name == "list_files":
            if arguments.get("from"):
                return _wrap({"results": []})
            return _wrap({"results": self.search.get(arguments["query"], [])})
        if tool_name == "list_folders":
            return _wrap({"results": self.folders})
        if tool_name == "get_item_by_id":
            folder_id = arguments["item_id"].removesuffix("/children")
            return _wrap({"full_response": {"value": self.children.get(folder_id, [])}})
        raise AssertionError(f"unexpected tool {tool_name}")


def _rels(files: list[tuple[dict[str, Any], str, str]]) -> list[tuple[str, str]]:
    return sorted((rel, sub) for _, rel, sub in files)


def test_folder_url_with_spaces_is_queried_encoded() -> None:
    client = _FakeClient(search={f'path:"{FOLDER_ENC}"': [_hit("01_Bestellung/PO 1.pdf"), _hit("Übersicht.docx")]})
    files = m365_order_tool._native_list_folder_files(client, {"url": FOLDER_SPACES, "id": "f1", "driveId": DRIVE})
    assert _rels(files) == [("01_Bestellung/PO 1.pdf", "01_Bestellung"), ("Übersicht.docx", "")]
    queries = [a["query"] for t, a in client.calls if t == "list_files"]
    assert queries[0] == f'path:"{FOLDER_SPACES}"'
    assert f'path:"{FOLDER_ENC}"' in queries
    assert not any(t == "get_item_by_id" for t, _ in client.calls)


def test_encoded_folder_url_falls_back_to_decoded_query() -> None:
    client = _FakeClient(search={f'path:"{FOLDER_SPACES}"': [_hit("AB.pdf")]})
    files = m365_order_tool._native_list_folder_files(client, {"url": FOLDER_ENC, "id": "f1"})
    assert _rels(files) == [("AB.pdf", "")]


def test_empty_search_falls_back_to_browsing_subfolders(caplog: pytest.LogCaptureFixture) -> None:
    client = _FakeClient(
        children={
            "f1": [_child("Übersicht.docx", "c1"), _child("01_Bestellung", "d1", folder=True),
                   _child("03_Auftragsbestätigung", "d3", folder=True)],
            "d1": [_child("Bestellung.pdf", "c2")],
            "d3": [_child("AB_212076223.pdf", "c3"), _child("Archiv", "d4", folder=True)],
            "d4": [_child("AB_alt.pdf", "c4")],
        }
    )
    with caplog.at_level(logging.WARNING, logger=m365_order_tool.logger.name):
        files = m365_order_tool._native_list_folder_files(client, {"url": FOLDER_ENC, "id": "f1", "driveId": DRIVE})
    assert _rels(files) == [
        ("01_Bestellung/Bestellung.pdf", "01_Bestellung"),
        ("03_Auftragsbestätigung/AB_212076223.pdf", "03_Auftragsbestätigung"),
        ("03_Auftragsbestätigung/Archiv/AB_alt.pdf", "03_Auftragsbestätigung"),
        ("Übersicht.docx", ""),
    ]
    item = next(i for i, rel, _ in files if rel.endswith("Bestellung.pdf"))
    assert item["id"] == "c2" and item["parentReference"]["driveId"] == DRIVE
    assert "returned 0 files" in caplog.text
    assert "Browse fallback" in caplog.text and "returned 4 files" in caplog.text


def test_browse_fallback_error_returns_empty_and_logs(caplog: pytest.LogCaptureFixture) -> None:
    class _BrowseFails(_FakeClient):
        def invoke_tool(self, *, connector_name: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            if tool_name == "get_item_by_id":
                raise RuntimeError("itemNotFound")
            return super().invoke_tool(connector_name=connector_name, tool_name=tool_name, arguments=arguments)

    with caplog.at_level(logging.WARNING, logger=m365_order_tool.logger.name):
        files = m365_order_tool._native_list_folder_files(_BrowseFails(), {"url": FOLDER_ENC, "id": "f1"})
    assert files == []
    assert "Browse fallback failed" in caplog.text


def test_inspection_reads_subfolder_files_when_search_index_is_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ADK_LOCAL_DEV", raising=False)
    monkeypatch.delenv("SGB_ORDER_LOAD_FIXTURES", raising=False)
    client = _FakeClient(
        folders=[{"title": "212076223", "url": FOLDER_ENC, "id": "f1", "driveId": DRIVE}],
        children={"f1": [_child("01_Bestellung", "d1", folder=True)], "d1": [_child("Bestellung.pdf", "c2")]},
    )
    downloaded: list[str] = []

    def _fake_download(_client: Any, path: str, **kwargs: Any) -> bytes:
        downloaded.append(kwargs["resource_id"])
        return b"%PDF-1.4"

    monkeypatch.setattr(m365_order_tool, "_build_de_client", lambda *a, **k: client)
    monkeypatch.setattr(m365_order_tool, "_download_onedrive_file_bytes", _fake_download)
    result = json.loads(m365_order_tool._inspect_onedrive_order_folder_impl("token", "212076223"))
    assert result["folder_path"] == FOLDER_ENC
    assert downloaded == ["c2"]
    assert [a["relative_path"] for a in result["artifacts"]] == ["01_Bestellung/Bestellung.pdf"]
