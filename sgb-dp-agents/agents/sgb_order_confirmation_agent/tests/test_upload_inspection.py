"""Files uploaded in the Gemini Enterprise chat reach the deterministic pipeline via session artifacts."""

from __future__ import annotations

import asyncio
import io
import json
import unicodedata
from pathlib import Path
from typing import Any

import pytest
from google.adk.models.llm_request import LlmRequest
from google.genai import types
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from sgb_order_confirmation_agent.tools import upload_inspection_tool
from sgb_order_confirmation_agent.tools.inspection_cache import recall_inspection
from sgb_order_confirmation_agent.tools.reconcile_order_tool import reconcile_order_confirmation
from sgb_order_confirmation_agent.tools.upload_inspection_tool import inspect_uploaded_documents
from sgb_order_confirmation_agent.workflow.upload_callbacks import save_inline_uploads_before_model_callback

ORDER_ID = "212099001"

PO_LINES = [
    "Stadtwerke Musterstadt GmbH",
    "Bahnhofstraße 5, 01234 Musterstadt",
    "BESTELLUNG Nr. BES900100",
    "Datum: 12.01.2026",
    "Lieferant: Sächsisch-Bayerische Starkstrom-Gerätebau GmbH, Ohmstraße 1, 08496 Neumark",
    "Wir bestellen hiermit gemäß Ihren Bedingungen:",
    "Pos. 1: Drehstrom-Öl-Verteilungstransformator 630 kVA",
    "Menge: 1 Stck.",
    "Einzelpreis: 16.920,00 EUR",
    "Liefertermin: KW 24/2026",
    "Zahlungsbedingungen: 30 Tage netto",
]

AB_LINES = [
    "Sächsisch-Bayerische Starkstrom-Gerätebau GmbH",
    "Ohmstraße 1, 08496 Neumark",
    "AUFTRAGSBESTÄTIGUNG",
    f"Auftrags-Nr.: {ORDER_ID}",
    "Datum: 15.01.2026",
    "Ihre Bestellung: BES900100 vom 12.01.2026",
    "Pos. Material-Nr. Bezeichnung Menge Gesamtpreis Netto",
    "10 VE171627 Drehstrom-Öl-Transformator 630 kVA 1 ST 16.920,00 EUR",
    "Liefertermin: KW 24/2026",
    "Zahlungsbedingung: 30 Tage netto",
    "Lieferung erfolgt auf Basis von Orgalime S 2014 sowie CBAM-Erklärung.",
]


def _pdf(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    cv = canvas.Canvas(buf, pagesize=A4)
    for idx, line in enumerate(lines):
        cv.drawString(60, 790 - idx * 16, line)
    cv.save()
    return buf.getvalue()


def _part(data: bytes, mime: str, name: str | None = None) -> types.Part:
    return types.Part(inline_data=types.Blob(data=data, mime_type=mime, display_name=name))


class _FakeContext:
    """Session-artifact and state surface of ADK's ToolContext / CallbackContext."""

    def __init__(self, artifacts: dict[str, types.Part] | None = None) -> None:
        self.state: dict[str, Any] = {}
        self.artifacts: dict[str, types.Part] = dict(artifacts or {})
        self.saved: list[str] = []

    async def list_artifacts(self) -> list[str]:
        return list(self.artifacts)

    async def load_artifact(self, filename: str, version: int | None = None) -> types.Part | None:
        return self.artifacts.get(filename)

    async def save_artifact(self, filename: str, artifact: types.Part, custom_metadata: Any = None) -> int:
        self.artifacts[filename] = artifact
        self.saved.append(filename)
        return 0


@pytest.fixture(autouse=True)
def _no_llm_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "sgb_order_confirmation_agent.rules.document_classifier.classify_document_llm_fallback",
        lambda *args, **kwargs: None,
    )


def _inspect(ctx: _FakeContext, order_id: str = ORDER_ID) -> dict[str, Any]:
    return json.loads(asyncio.run(inspect_uploaded_documents(sap_order_id=order_id, tool_context=ctx)))


def _nfd(name: str) -> str:
    return unicodedata.normalize("NFD", name)


def test_uploaded_po_and_ab_are_parsed_classified_and_remembered() -> None:
    po_name = _nfd("Bestellung Stadtwerke Müllheim - BES900100.pdf")
    ab_name = f"AB_{ORDER_ID}.pdf"
    ctx = _FakeContext(
        {
            po_name: _part(_pdf(PO_LINES), "application/pdf"),
            ab_name: _part(_pdf(AB_LINES), "application/pdf"),
        }
    )

    result = _inspect(ctx)

    assert result["source"] == "chat_upload"
    assert result["status"] == "OK"
    po_nfc = unicodedata.normalize("NFC", po_name)
    assert result["active_po_source"] == po_nfc
    assert result["active_ab_source"] == ab_name
    assert sorted(result["uploaded_files"]) == sorted([po_nfc, ab_name])
    assert result["readability"]["files_total"] == 2
    assert result["readability"]["all_files_readable"] is True
    roles = {a["relative_path"]: a["document_role"] for a in result["artifacts"]}
    assert roles == {po_nfc: "initial_po", ab_name: "initial_ab"}
    assert "16.920,00" in next(a for a in result["artifacts"] if a["relative_path"] == ab_name)["extracted_text"]

    snapshot = recall_inspection(ctx, ORDER_ID)
    assert snapshot is not None
    assert {a["relative_path"] for a in snapshot["artifacts"]} == {po_nfc, ab_name}
    assert all("extracted_text" not in a for a in snapshot["artifacts"])


def test_reconciliation_uses_the_uploaded_documents() -> None:
    ctx = _FakeContext(
        {
            "Bestellung.pdf": _part(_pdf(PO_LINES), "application/pdf"),
            f"AB_{ORDER_ID}.pdf": _part(_pdf(AB_LINES), "application/pdf"),
        }
    )
    _inspect(ctx)

    report = json.loads(reconcile_order_confirmation(json.dumps({"sap_order_id": ORDER_ID}), tool_context=ctx))

    markdown = report["markdown_report_de"]
    assert "Bestellung.pdf" in markdown
    assert f"AB_{ORDER_ID}.pdf" in markdown


def test_oversized_upload_is_not_parsed_and_reported_with_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(upload_inspection_tool, "_MAX_UPLOAD_BYTES", 1_000)
    parsed: list[str] = []
    monkeypatch.setattr(
        upload_inspection_tool,
        "parse_document_bytes",
        lambda data, relative_path: parsed.append(relative_path),
    )
    ctx = _FakeContext({"Großer Scan.pdf": _part(b"%PDF-" + b"0" * 2_000, "application/pdf")})

    result = _inspect(ctx)

    assert parsed == []
    unreadable = result["readability"]["unreadable_files"]
    assert [u["path"] for u in unreadable] == ["Großer Scan.pdf"]
    assert "zu groß" in unreadable[0]["reason"]
    assert result["readability"]["all_files_readable"] is False


def test_unsupported_format_is_listed_as_unreadable() -> None:
    ctx = _FakeContext({"Foto Typenschild.png": _part(b"\x89PNG\r\n", "image/png")})

    result = _inspect(ctx)

    unreadable = result["readability"]["unreadable_files"]
    assert [u["path"] for u in unreadable] == ["Foto Typenschild.png"]
    assert ".png" in unreadable[0]["reason"]


def test_upload_without_extension_is_parsed_by_mime_type() -> None:
    ctx = _FakeContext({"Auftragsbestaetigung": _part(_pdf(AB_LINES), "application/pdf")})

    result = _inspect(ctx)

    assert result["readability"]["all_files_readable"] is True
    assert "AUFTRAGSBEST" in result["artifacts"][0]["extracted_text"]


def test_artifact_without_bytes_is_reported_not_skipped() -> None:
    ctx = _FakeContext({"leer.pdf": types.Part(text="")})

    result = _inspect(ctx)

    assert [u["path"] for u in result["readability"]["unreadable_files"]] == ["leer.pdf"]


def test_no_uploads_returns_no_uploads_without_snapshot() -> None:
    ctx = _FakeContext()

    result = _inspect(ctx)

    assert result["status"] == "NO_UPLOADS"
    assert result["artifacts"] == []
    assert result["readability"]["files_total"] == 0
    assert result["readability"]["all_files_readable"] is False
    assert recall_inspection(ctx, ORDER_ID) is None


def test_no_artifact_service_is_treated_as_no_uploads() -> None:
    class _NoService(_FakeContext):
        async def list_artifacts(self) -> list[str]:
            raise ValueError("Artifact service is not initialized.")

    assert _inspect(_NoService())["status"] == "NO_UPLOADS"


def test_invalid_order_id_is_rejected() -> None:
    with pytest.raises(ValueError):
        _inspect(_FakeContext(), order_id="../etc")


def _request(*parts: types.Part) -> LlmRequest:
    return LlmRequest(contents=[types.Content(role="user", parts=[types.Part.from_text(text="Bitte prüfen"), *parts])])


def test_inline_document_parts_become_artifacts_and_leave_the_request() -> None:
    pdf = _pdf(AB_LINES)
    name = _nfd("Änderung zur AB_212099001.pdf")
    image = _part(b"\x89PNG\r\n", "image/png", "screenshot.png")
    request = _request(_part(pdf, "application/pdf", name), image)
    ctx = _FakeContext()

    assert asyncio.run(save_inline_uploads_before_model_callback(ctx, request)) is None

    nfc = unicodedata.normalize("NFC", name)
    assert ctx.artifacts[nfc].inline_data.data == pdf
    parts = request.contents[0].parts
    assert all(p.inline_data is None or p.inline_data.mime_type == "image/png" for p in parts)
    assert any(p.text and nfc in p.text and "inspect_uploaded_documents" in p.text for p in parts)


def test_inline_part_is_saved_once_across_model_calls() -> None:
    pdf = _pdf(PO_LINES)
    ctx = _FakeContext()
    asyncio.run(save_inline_uploads_before_model_callback(ctx, _request(_part(pdf, "application/pdf", "Bestellung.pdf"))))
    asyncio.run(save_inline_uploads_before_model_callback(ctx, _request(_part(pdf, "application/pdf", "Bestellung.pdf"))))

    assert ctx.saved == ["Bestellung.pdf"]


def test_reupload_with_same_name_and_new_content_is_saved_again() -> None:
    old, new = _pdf(PO_LINES), _pdf([*PO_LINES, "Nachtrag"])
    ctx = _FakeContext()
    request = _request(_part(old, "application/pdf", "Bestellung.pdf"), _part(new, "application/pdf", "Bestellung.pdf"))
    asyncio.run(save_inline_uploads_before_model_callback(ctx, request))
    asyncio.run(save_inline_uploads_before_model_callback(ctx, _request(_part(old, "application/pdf", "Bestellung.pdf"), _part(new, "application/pdf", "Bestellung.pdf"))))

    assert ctx.saved == ["Bestellung.pdf", "Bestellung.pdf"]
    assert ctx.artifacts["Bestellung.pdf"].inline_data.data == new


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../etc/passwd.txt", "passwd.txt"),
        ("a\\b\\..\\Bestellung.pdf", "Bestellung.pdf"),
        ("/abs/path/AB.pdf", "AB.pdf"),
        ("Bestellung.pdf", "Bestellung.pdf"),
        ("..", ""),
        ("folder/", ""),
    ],
)
def test_safe_filename_strips_directories(raw: str, expected: str) -> None:
    assert upload_inspection_tool.safe_filename(raw) == expected


def test_inline_upload_with_path_in_name_is_saved_under_the_plain_name() -> None:
    ctx = _FakeContext()
    request = _request(_part(_pdf(PO_LINES), "application/pdf", "../../secret/Bestellung.pdf"))
    asyncio.run(save_inline_uploads_before_model_callback(ctx, request))

    assert ctx.saved == ["Bestellung.pdf"]


def test_artifact_name_with_path_is_listed_by_plain_name() -> None:
    ctx = _FakeContext({"../x/Bestellung.pdf": _part(_pdf(PO_LINES), "application/pdf")})
    result = _inspect(ctx)

    assert result["uploaded_files"] == ["Bestellung.pdf"]


@pytest.mark.parametrize("suffix", sorted(upload_inspection_tool.DOCUMENT_SUFFIXES))
def test_every_parser_format_is_saved_from_inline_parts(suffix: str) -> None:
    ctx = _FakeContext()
    request = _request(_part(b"x", "application/octet-stream", f"Datei{suffix}"))
    asyncio.run(save_inline_uploads_before_model_callback(ctx, request))

    assert ctx.saved == [f"Datei{suffix}"]


def test_chat_upload_eval_case_carries_files_the_pipeline_reads() -> None:
    evalset = json.loads((Path(__file__).parent / "eval" / "order_confirmation.evalset.json").read_text(encoding="utf-8"))
    case = next(c for c in evalset["eval_cases"] if c["eval_id"] == "chat_upload_212099001_reconcile")
    content = types.Content.model_validate(case["conversation"][0]["user_content"])
    request = LlmRequest(contents=[content])
    ctx = _FakeContext()

    asyncio.run(save_inline_uploads_before_model_callback(ctx, request))
    result = _inspect(ctx, "212099001")

    assert result["status"] == "OK"
    assert result["active_po_source"] and result["active_ab_source"]


def test_inline_part_without_name_gets_a_stable_name() -> None:
    pdf = _pdf(PO_LINES)
    ctx = _FakeContext()
    request = _request(_part(pdf, "application/pdf"))

    asyncio.run(save_inline_uploads_before_model_callback(ctx, request))

    assert len(ctx.saved) == 1 and ctx.saved[0].endswith(".pdf")
    assert all(p.inline_data is None for p in request.contents[0].parts)


def test_agent_wires_upload_tool_and_callback() -> None:
    from sgb_order_confirmation_agent.agent import root_agent

    names = {getattr(t, "name", None) or getattr(t, "__name__", None) for t in root_agent.tools}
    assert "inspect_uploaded_documents" in names
    assert callable(root_agent.before_model_callback)


def test_before_model_callback_saves_inline_uploads_after_the_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    from sgb_order_confirmation_agent import agent

    monkeypatch.setattr(agent, "_guard_before_model_callback", lambda ctx, req: None)
    ctx = _FakeContext()
    request = _request(_part(_pdf(PO_LINES), "application/pdf"))

    assert asyncio.run(agent.root_agent.before_model_callback(ctx, request)) is None
    assert len(ctx.saved) == 1
    assert all(p.inline_data is None for p in request.contents[0].parts)


def test_before_model_callback_returns_guard_response_without_saving(monkeypatch: pytest.MonkeyPatch) -> None:
    from sgb_order_confirmation_agent import agent

    blocked = object()
    monkeypatch.setattr(agent, "_guard_before_model_callback", lambda ctx, req: blocked)
    ctx = _FakeContext()
    request = _request(_part(_pdf(PO_LINES), "application/pdf"))

    assert asyncio.run(agent.root_agent.before_model_callback(ctx, request)) is blocked
    assert ctx.saved == []
