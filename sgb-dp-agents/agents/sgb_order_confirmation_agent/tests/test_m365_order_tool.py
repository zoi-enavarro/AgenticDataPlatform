"""Unit tests for M365 OneDrive & Outlook tools resilience and parameter validation."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest

from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact
from sgb_order_confirmation_agent.tools.m365_order_tool import (
    _dump_artifact,
    _inspect_onedrive_order_folder_impl,
    _list_onedrive_order_folders_impl,
    _search_order_emails_impl,
    _stage_order_clarification_draft_impl,
)


def test_search_order_emails_uses_query_param_and_handles_400_gracefully(monkeypatch) -> None:
    monkeypatch.delenv("ADK_LOCAL_DEV", raising=False)
    monkeypatch.delenv("SGB_ORDER_LOAD_FIXTURES", raising=False)
    mock_client = MagicMock()
    # Simulate Discovery Engine returning HTTP 400 Bad Request
    request = httpx.Request("POST", "https://eu-discoveryengine.googleapis.com/test")
    response = httpx.Response(400, request=request, text="Bad Request: invalid argument")
    mock_client.invoke_tool.side_effect = httpx.HTTPStatusError(
        "Client error '400 Bad Request'", request=request, response=response
    )

    with patch(
        "sgb_order_confirmation_agent.tools.m365_order_tool._build_de_client",
        return_value=mock_client,
    ):
        raw_result = _search_order_emails_impl("fake_token", query="212074266", top=5)
        parsed = json.loads(raw_result)

        # Must not raise DynamicNodeFailError / unhandled exception
        assert parsed["connector"] == "outlook"
        assert parsed["count"] == 0
        assert parsed["status"] == "UNAVAILABLE"
        assert "400 Bad Request" in parsed["note"]

        # The live connector filters only on `search_query`; a plain `query` is ignored (newest mails come back).
        first_call = mock_client.invoke_tool.call_args_list[0]
        assert first_call.kwargs["connector_name"] == "outlook"
        assert first_call.kwargs["tool_name"] == "search_messages"
        assert first_call.kwargs["arguments"]["search_query"] == "212074266"
        assert "query" not in first_call.kwargs["arguments"]


def test_search_order_emails_no_token_returns_structured_payload() -> None:
    raw_result = _search_order_emails_impl(None, query="212074266")
    parsed = json.loads(raw_result)
    assert parsed["status"] == "NO_TOKEN"
    assert parsed["count"] == 0
    assert parsed["messages"] == []


def test_list_onedrive_order_folders_resilient_to_connector_failure() -> None:
    failing = MagicMock()
    failing.invoke_tool.side_effect = RuntimeError("Discovery Engine connector timeout")
    with patch("sgb_order_confirmation_agent.tools.m365_order_tool._build_de_client", return_value=failing):
        raw_result = _list_onedrive_order_folders_impl("fake_token", root_folder="OC_Sales_Tino_DT_Data")
        parsed = json.loads(raw_result)
        assert parsed["status"] == "UNAVAILABLE"
        assert parsed["count"] == 0
        assert "Discovery Engine connector timeout" in parsed["error"]


def test_inspect_onedrive_order_folder_no_token_returns_clean_report() -> None:
    raw_result = _inspect_onedrive_order_folder_impl(None, sap_order_id="212073998")
    parsed = json.loads(raw_result)
    assert parsed["status"] == "NO_TOKEN"
    assert parsed["sap_order_id"] == "212073998"
    assert parsed["artifacts"] == []


def test_inspect_onedrive_order_folder_no_token_for_known_orders_returns_no_token(monkeypatch) -> None:
    """Per-user OAuth must not be bypassed for known orders in prod (PR review #18256)."""
    monkeypatch.delenv("ADK_LOCAL_DEV", raising=False)
    monkeypatch.delenv("SGB_ORDER_LOAD_FIXTURES", raising=False)
    for known_id in ("212073800", "212074122", "212074266"):
        raw_result = _inspect_onedrive_order_folder_impl(None, sap_order_id=known_id)
        parsed = json.loads(raw_result)
        assert parsed["status"] == "NO_TOKEN"
        assert parsed["sap_order_id"] == known_id
        assert parsed["artifacts"] == []


def test_list_onedrive_order_folders_no_token_returns_no_token(monkeypatch) -> None:
    monkeypatch.delenv("ADK_LOCAL_DEV", raising=False)
    monkeypatch.delenv("SGB_ORDER_LOAD_FIXTURES", raising=False)
    raw_result = _list_onedrive_order_folders_impl(None)
    parsed = json.loads(raw_result)
    assert parsed["status"] == "NO_TOKEN"
    assert parsed["count"] == 0
    assert parsed["items"] == []


def test_fixture_loading_enabled_only_when_flag_set(monkeypatch) -> None:
    monkeypatch.delenv("ADK_LOCAL_DEV", raising=False)
    monkeypatch.setenv("SGB_ORDER_LOAD_FIXTURES", "true")
    list_res = json.loads(_list_onedrive_order_folders_impl(None))
    assert list_res["status"] == "OK"
    assert list_res["count"] > 0

    inspect_res = json.loads(_inspect_onedrive_order_folder_impl(None, sap_order_id="212073800"))
    assert inspect_res.get("status") != "NO_TOKEN"
    assert inspect_res["sap_order_id"] == "212073800"
    assert len(inspect_res["artifacts"]) > 0


def test_fixture_loading_in_adk_local_dev_with_ambient_token(monkeypatch) -> None:
    """In local dev / CI eval (ADK_LOCAL_DEV=1), ambient GCP SA tokens must not prevent fixture loading."""
    monkeypatch.setenv("ADK_LOCAL_DEV", "1")
    monkeypatch.delenv("SGB_ORDER_LOAD_FIXTURES", raising=False)

    ambient_token = "ya29.c.b0_dummy_ambient_pipeline_token"

    # 1. Folder listing returns mock fixtures
    list_res = json.loads(_list_onedrive_order_folders_impl(ambient_token))
    assert list_res["status"] == "OK"
    assert list_res["count"] > 0
    assert "Standard-Fixtures" in list_res["note"]

    # 2. Known order folder inspection returns parsed fixture artifacts
    inspect_res = json.loads(_inspect_onedrive_order_folder_impl(ambient_token, sap_order_id="212073800"))
    assert inspect_res.get("status") != "NO_TOKEN"
    assert inspect_res["sap_order_id"] == "212073800"
    assert len(inspect_res["artifacts"]) > 0
    assert inspect_res["active_po_source"] is not None

    # 3. Known order email search returns fixture emails
    email_res = json.loads(_search_order_emails_impl(ambient_token, query="212074266"))
    assert email_res["status"] == "OK"
    assert email_res["count"] > 0
    assert len(email_res["messages"]) > 0
    assert "Fixture-E-Mails" in email_res["note"]


def test_inspect_onedrive_order_folder_resilient_to_connector_failure() -> None:
    failing = MagicMock()
    failing.invoke_tool.side_effect = RuntimeError("403 Forbidden on collection")
    with patch("sgb_order_confirmation_agent.tools.m365_order_tool._build_de_client", return_value=failing):
        raw_result = _inspect_onedrive_order_folder_impl("fake_token", sap_order_id="212073998")
        parsed = json.loads(raw_result)
        assert parsed["status"] == "UNAVAILABLE"
        assert "403 Forbidden" in parsed["error"]
        assert parsed["artifacts"] == []


def test_stage_order_clarification_draft_resilient_to_failure() -> None:
    mock_client = MagicMock()
    mock_client.invoke_tool.side_effect = RuntimeError("Quota exceeded")
    with patch(
        "sgb_order_confirmation_agent.tools.m365_order_tool._build_de_client",
        return_value=mock_client,
    ):
        raw_result = _stage_order_clarification_draft_impl(
            "fake_token",
            sap_order_id="212073998",
            recipient_email="test@example.com",
            subject="Klärung",
            body_markdown="Hallo",
            stage_in_outlook=True,
        )
        parsed = json.loads(raw_result)
        assert parsed["staged_in_outlook"] is False
        assert "Quota exceeded" in parsed["outlook_error"]


def _wrap(payload):
    import json as _j

    return {"result": {"content": [{"text": _j.dumps({"result": payload})}]}}


def _fake_gcs(monkeypatch, names):
    from google.cloud import storage

    class _Blob:
        def __init__(self, name: str) -> None:
            self.name = name

        def download_as_bytes(self) -> bytes:
            return b"%PDF-1.4 " + self.name.encode()

    class _Client:
        def list_blobs(self, bucket, prefix=""):
            return [_Blob(n) for n in names if n.startswith(prefix)]

    monkeypatch.setenv("GCS_BUCKET", "test-bucket")
    monkeypatch.setattr(storage, "Client", lambda *a, **k: _Client())


def test_stage_report_pdf_uses_standard_onedrive_connector_and_newest_report(monkeypatch) -> None:
    """Prod has only the standard M365 connectors: the upload uses the standard OneDrive connector."""
    import base64
    import json as _json

    from sgb_order_confirmation_agent.tools import m365_order_tool as m365

    _fake_gcs(
        monkeypatch,
        [
            "orders/212073561/20261110T080000Z/00_Review_Report_212073561.pdf",
            "orders/212073561/20261111T090000Z/00_Review_Report_212073561.pdf",
            "orders/212073561/20261111T090000Z/00_Prüfbericht_212073561.pdf",
        ],
    )
    calls: list[tuple[str, dict]] = []

    class FakeClient:
        def invoke_tool(self, connector_name, tool_name, arguments):
            calls.append((tool_name, arguments))
            assert connector_name == "onedrive"
            if tool_name == "get_item_by_path":
                return _wrap({"id": "FOLDERID", "name": "2026", "webUrl": "https://x/Reports/2026",
                              "folder": {}, "parentReference": {"driveId": "b!drive"}})
            if tool_name == "upload_file":
                return _wrap({"webUrl": "https://onedrive/x", "name": arguments["FileName"]})
            raise AssertionError(tool_name)

    monkeypatch.setattr(m365, "_build_de_client", lambda token, policy=None: FakeClient())

    out = _json.loads(m365._stage_order_report_pdf_impl("tok", "212073561", "Reports/2026", "en"))

    assert out["status"] == "STAGED" and out["connector"] == "onedrive_native"
    upload = [a for t, a in calls if t == "upload_file"][0]
    assert upload["ParentId"] == "FOLDERID" and upload["driveId"] == "b!drive" and upload["HasBytes"] is True
    assert upload["FileName"] == "00_Review_Report_212073561.pdf"
    assert base64.b64decode(upload["ContentBytes"]) == b"%PDF-1.4 orders/212073561/20261111T090000Z/00_Review_Report_212073561.pdf"


def test_stage_report_pdf_reports_error_when_standard_connector_fails(monkeypatch) -> None:
    import json as _json

    from sgb_order_confirmation_agent.tools import m365_order_tool as m365

    _fake_gcs(monkeypatch, ["orders/212073561/20261111T090000Z/00_Review_Report_212073561.pdf"])

    class BrokenClient:
        def invoke_tool(self, **kwargs):
            raise RuntimeError("native connector unavailable")

    monkeypatch.setattr(m365, "_build_de_client", lambda token, policy=None: BrokenClient())

    out = _json.loads(m365._stage_order_report_pdf_impl("tok", "212073561", "Reports/2026", "en"))
    assert out["status"] == "ERROR" and "native connector unavailable" in out["error_message"]


def test_list_order_folders_works_with_standard_connector_only(monkeypatch) -> None:
    """Folders from the own copy and from a drive shared by someone else are merged with the standard connector only."""
    import json as _json

    from sgb_order_confirmation_agent.tools import m365_order_tool as m365

    monkeypatch.setattr(m365, "_should_load_fixtures", lambda: False)
    own = "https://x-my.sharepoint.com/personal/me/Documents/Ablage_Angebotsordner"
    shared = "https://x-my.sharepoint.com/personal/other/Documents/AICircle/OC-Agent/Ablage_Angebotsordner"

    def folder(url):
        return {"title": url.rsplit("/", 1)[-1], "url": url, "id": "i", "driveId": "d"}

    class FakeClient:
        def invoke_tool(self, connector_name, tool_name, arguments):
            q = arguments["query"]
            assert tool_name == "list_folders"
            if q == "Ablage_Angebotsordner":
                return _wrap({"results": [folder(own), folder(shared)], "total": 2})
            if q == f'path:"{own}"':
                return _wrap({"results": [folder(f"{own}/110013305-OVAG")], "total": 1})
            if q == f'path:"{shared}"':
                return _wrap({"results": [folder(f"{shared}/110013369-SW-Reutlingen"),
                                          folder(f"{shared}/110013305-OVAG"),
                                          folder(f"{shared}/110013369-SW-Reutlingen/030 Docs")], "total": 3})
            return _wrap({"results": [], "total": 0})

    monkeypatch.setattr(m365, "_build_de_client", lambda token, policy=None: FakeClient())

    out = _json.loads(m365._list_onedrive_order_folders_impl("tok", "Ablage_Angebotsordner"))
    assert out["source"] == "onedrive_native"
    assert [i["name"] for i in out["items"]] == ["110013305-OVAG", "110013369-SW-Reutlingen"]


def test_native_discovery_finds_shared_folder_with_arbitrary_structure(monkeypatch) -> None:
    """The order folder is found via native list_folders/list_files at any depth, in another user's drive."""
    import base64
    import json

    from sgb_order_confirmation_agent.tools import m365_order_tool as m

    monkeypatch.delenv("SGB_ORDER_LOAD_FIXTURES", raising=False)
    monkeypatch.setattr(m, "_should_load_fixtures", lambda: False)

    base = "https://x-my.sharepoint.com/personal/other_user/Documents/Any/Where"
    folder_url = f"{base}/110099001-Kunde"
    drive = "b!drive"

    def wrap(results):
        return {"result": {"content": [{"text": json.dumps({"result": {"results": results, "total": len(results)}})}]}}

    class FakeClient:
        def __init__(self) -> None:
            self.calls: list[tuple[str, dict]] = []

        def invoke_tool(self, connector_name, tool_name, arguments):
            self.calls.append((tool_name, arguments))
            if tool_name == "list_folders":
                return wrap(
                    [
                        {"title": "deep", "url": f"{folder_url}/a/b/110099001-sub", "driveId": drive},
                        {"title": "110099001-Kunde", "url": folder_url, "driveId": drive},
                    ]
                )
            if tool_name == "list_files":
                if arguments.get("from"):
                    return wrap([])
                return wrap(
                    [
                        {"title": "Bestellung 110099001.txt", "url": f"{folder_url}/x/y/z/Bestellung%20110099001.txt",
                         "id": "ID1", "driveId": drive, "file_size": 20},
                    ]
                )
            if tool_name == "download_file":
                data = base64.b64encode("Bestellung 110099001\nPosition 1".encode()).decode()
                return {"result": {"content": [{"text": json.dumps({"result": {"response": [{"ContentBytes": data}]}})}]}}
            raise AssertionError(tool_name)

    fake = FakeClient()
    monkeypatch.setattr(m, "_build_de_client", lambda token, policy=None: fake)
    out = json.loads(m._inspect_onedrive_order_folder_impl("tok", "110099001"))

    assert out["folder_path"] == folder_url  # shallowest matching folder wins
    assert [a["relative_path"] for a in out["artifacts"]] == ["x/y/z/Bestellung 110099001.txt"]
    assert out["artifacts"][0]["subfolder"] == "x"
    assert not any(name in ("list_folder",) for name, _ in fake.calls)


def test_search_order_emails_reads_body_and_attachments_and_reports_failures(monkeypatch) -> None:
    import base64
    import json as _json

    import docx
    import io

    from sgb_order_confirmation_agent.tools import m365_order_tool as m

    monkeypatch.setattr(m, "_should_load_fixtures", lambda: False)
    document = docx.Document()
    document.add_paragraph("Preisanpassung laut Anlage")
    buf = io.BytesIO()
    document.save(buf)

    msgs = [
        {"id": "m1", "title": "AW: Auftrag 212074266", "description": "<html><body><p>Preis steigt</p></body></html>",
         "hasAttachments": True},
        {"id": "m2", "title": "Zweite Mail", "description": "Text", "hasAttachments": True},
        {"id": "m3", "title": "Ohne Anhang", "description": "Text", "hasAttachments": False},
    ]

    class FakeClient:
        def invoke_tool(self, connector_name, tool_name, arguments):
            if tool_name == "search_messages":
                return _wrap({"results": msgs})
            assert tool_name == "download_attachments" and arguments["HasBytes"] is True
            if arguments["MessageId"] == "m2":
                raise TimeoutError("read timed out")
            return _wrap([
                {"FileName": "Anlage.docx", "ContentBytes": base64.b64encode(buf.getvalue()).decode()},
                {"FileName": "logo.png", "ContentBytes": "AAAA"},
                {"FileName": "kaputt.pdf", "ContentBytes": base64.b64encode(b"not a pdf").decode()},
            ])

    monkeypatch.setattr(m, "_build_de_client", lambda token, policy=None: FakeClient())
    out = _json.loads(m._search_order_emails_impl("tok", "212074266", top=5))

    by_id = {x["id"]: x for x in out["messages"]}
    assert "Preis steigt" in by_id["m1"]["body_text"] and "<" not in by_id["m1"]["body_text"]
    atts = {a["file_name"]: a for a in by_id["m1"]["attachments"]}
    assert atts["Anlage.docx"]["status"] == "OK" and "Preisanpassung" in atts["Anlage.docx"]["text"]
    assert atts["logo.png"]["status"] == "SKIPPED" and atts["logo.png"]["reason"]
    assert atts["kaputt.pdf"]["status"] == "UNREADABLE" and atts["kaputt.pdf"]["reason"]
    assert by_id["m2"]["attachments"][0]["status"] == "UNREADABLE" and "timed out" in by_id["m2"]["attachments"][0]["reason"]
    assert "attachments" not in by_id["m3"]


def test_sharepoint_search_items_are_normalised_and_download_uses_real_tool_arguments() -> None:
    from sgb_order_confirmation_agent.tools import m365_order_tool as m

    url = "https://x-my.sharepoint.com/personal/other/Documents/Ablage/110013369-SW/060%20Vertrag/Check%20-%20signed.pdf?web=1"
    items = m._extract_sharepoint_items(
        {"results": [
            {"title": "110013369-SW", "url": "https://x-my.sharepoint.com/personal/other/Documents/Ablage/110013369-SW",
             "entity_type": "federated_sharepoint", "file_size": 0},
            {"title": "Check - signed", "url": url, "entity_type": "file", "file_size": 338778},
        ]}
    )
    assert [i["type"] for i in items] == ["folder", "file"]
    assert items[1]["name"] == "Check - signed.pdf" and items[1]["size"] == 338778
    assert m._sharepoint_rel_path(url, "110013369", "x") == ("060 Vertrag/Check - signed.pdf", "060 Vertrag")

    args = m._sharepoint_download_args(url)
    assert args == {
        "SiteURL": "https://x-my.sharepoint.com/personal/other",
        "Library": "Documents",
        "RemoteFile": "Ablage/110013369-SW/060 Vertrag/Check - signed.pdf",
        "HasBytes": True,
    }
    team = m._sharepoint_download_args("https://x.sharepoint.com/sites/Vertrieb/Shared%20Documents/a/b.docx")
    assert team["SiteURL"] == "https://x.sharepoint.com/sites/Vertrieb" and team["Library"] == "Shared Documents"
    assert team["RemoteFile"] == "a/b.docx"


def test_search_order_emails_also_searches_customer_po_and_name_and_merges_hits(monkeypatch) -> None:
    import json as _json

    from sgb_order_confirmation_agent.tools import m365_order_tool as m

    monkeypatch.setattr(m, "_should_load_fixtures", lambda: False)
    by_term = {
        "212074266": [{"id": "a", "title": "Auftrag 212074266", "description": "x", "hasAttachments": False}],
        "PO-45009003": [
            {"id": "a", "title": "Auftrag 212074266", "description": "x", "hasAttachments": False},
            {"id": "b", "title": "Ihre Bestellung PO-45009003", "description": "y", "hasAttachments": False},
        ],
        "MetropolNetz Verteilnetz GmbH": [{"id": "c", "title": "Anfrage", "description": "z", "hasAttachments": False}],
    }
    queried: list[str] = []

    class FakeClient:
        def invoke_tool(self, connector_name, tool_name, arguments):
            assert tool_name == "search_messages"
            queried.append(arguments["search_query"])
            return _wrap({"results": by_term.get(arguments["search_query"], [])})

    monkeypatch.setattr(m, "_build_de_client", lambda token, policy=None: FakeClient())
    out = _json.loads(
        m._search_order_emails_impl(
            "tok", "212074266", top=5, customer_po_number="PO-45009003", customer_name="MetropolNetz Verteilnetz GmbH"
        )
    )
    assert queried == ["212074266", "PO-45009003", "MetropolNetz Verteilnetz GmbH"]
    assert out["searched_terms"] == queried
    by_id = {x["id"]: x for x in out["messages"]}
    assert set(by_id) == {"a", "b", "c"}
    assert by_id["a"]["matched_on"] == ["212074266", "PO-45009003"]
    assert by_id["b"]["matched_on"] == ["PO-45009003"]
    assert by_id["c"]["matched_on"] == ["MetropolNetz Verteilnetz GmbH"]


def test_native_upload_returns_file_url_and_fails_on_unsuccessful_upload() -> None:
    import pytest

    from sgb_order_confirmation_agent.tools import m365_order_tool as m

    class FakeClient:
        def __init__(self, success: str) -> None:
            self.success = success

        def invoke_tool(self, connector_name, tool_name, arguments):
            if tool_name == "get_item_by_path":
                return _wrap({"id": "F", "name": "Ordner", "webUrl": "https://x/personal/me/Documents/Ordner",
                              "folder": {}, "parentReference": {"driveId": "d"}})
            return _wrap([{"Success": self.success}])

    ok = m._native_upload_file(FakeClient("true"), "Ordner", "00_Prüfbericht_1.pdf", b"%PDF")
    assert ok["webUrl"] == "https://x/personal/me/Documents/Ordner/00_Pr%C3%BCfbericht_1.pdf"
    with pytest.raises(RuntimeError):
        m._native_upload_file(FakeClient("false"), "Ordner", "00_Prüfbericht_1.pdf", b"%PDF")



def test_dump_artifact_strips_out_of_scope_text():
    art = OrderDocumentArtifact(
        relative_path="test.pdf",
        filename="test.pdf",
        document_role="ignored_out_of_scope",
        extracted_text="THIS IS SOME SECRET OUT OF SCOPE TEXT" * 10,
    )
    dumped = _dump_artifact(art)
    assert dumped["extracted_text"] == ""

    art2 = OrderDocumentArtifact(
        relative_path="foreign.pdf",
        filename="foreign.pdf",
        document_role="quarantined_foreign",
        extracted_text="FOREIGN TEXT",
    )
    assert _dump_artifact(art2)["extracted_text"] == ""

    art3 = OrderDocumentArtifact(
        relative_path="~$lock.docx",
        filename="~$lock.docx",
        document_role="quarantined_temp_lock",
        extracted_text="LOCK FILE TEXT",
    )
    assert _dump_artifact(art3)["extracted_text"] == ""

def test_dump_artifact_truncates_large_in_scope_text():
    long_text = "A" * 60000
    art = OrderDocumentArtifact(
        relative_path="in_scope.pdf",
        filename="in_scope.pdf",
        document_role="initial_po",
        extracted_text=long_text,
    )
    dumped = _dump_artifact(art)
    assert len(dumped["extracted_text"]) == 50000 + len("... [TRUNCATED FOR CONTEXT]")
    assert dumped["extracted_text"].endswith("... [TRUNCATED FOR CONTEXT]")
    assert dumped.get("text_truncated") is True
    assert dumped.get("original_text_length") == 60000

def test_dump_artifact_preserves_normal_in_scope_text():
    normal_text = "B" * 40000
    art = OrderDocumentArtifact(
        relative_path="normal.pdf",
        filename="normal.pdf",
        document_role="initial_ab",
        extracted_text=normal_text,
    )
    dumped = _dump_artifact(art)
    assert dumped["extracted_text"] == normal_text
