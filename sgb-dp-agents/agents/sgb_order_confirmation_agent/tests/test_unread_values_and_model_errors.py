"""Payment terms that are in no readable document are not compared; Gemini capacity errors are retried and answered."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from google.genai import errors

from sgb_order_confirmation_agent.rules.header_hints import drop_unread_payment_terms, payment_days_in_documents
from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact
from sgb_order_confirmation_agent.tools.reconcile_order_tool import reconcile_order_confirmation
from sgb_order_confirmation_agent.workflow.model_errors import _BUSY_MESSAGE, reply_when_model_busy

ORDER = "212000001"
BROKEN_FONT_TEXT = '!"# $ "#%&’()*$ ;=>L<+19GHE7A%]7269CG6ZYB Q:+,7E9+*)&'


def _artifact(name: str, role: str, text: str, status: str = "OK") -> dict:
    return {
        "relative_path": name,
        "filename": name,
        "document_role": role,
        "extraction_status": status,
        "extracted_text": text,
    }


def _position() -> dict:
    return {
        "position_number": "10",
        "description": "Verteilungstransformator 630 kVA",
        "power_kva": 630.0,
        "primary_voltage_kv": 20.0,
        "secondary_voltage_v": 400.0,
        "vector_group": "Dyn5",
        "quantity": 1,
        "unit_price_eur": 10000.0,
        "total_price_eur": 10000.0,
        "delivery_calendar_week": "KW 27/2027",
    }


def _header(source: str, payment_terms: str | None) -> dict:
    return {
        "sap_order_id": ORDER,
        "customer_name": "Musterwerke Nord GmbH",
        "customer_po_number": "BES000001",
        "payment_terms": payment_terms,
        "source_filename": source,
        "positions": [_position()],
    }


def _reconcile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, po_terms: str, po_text: str, po_status: str) -> dict:
    monkeypatch.setenv("SGB_ORDER_ARTIFACT_DIR", str(tmp_path))
    monkeypatch.setenv("CI", "1")
    monkeypatch.setattr(
        "sgb_order_confirmation_agent.rules.document_classifier.classify_document_llm_fallback", lambda *a, **k: None
    )
    payload = {
        "sap_order_id": ORDER,
        "po_header": _header("Bestellung BES000001.pdf", po_terms),
        "ab_header": _header(f"AB_{ORDER}.pdf", "Innerhalb 21 Tagen ohne Abzug"),
        "raw_artifacts": [
            _artifact("Bestellung BES000001.pdf", "initial_po", po_text, po_status),
            _artifact("Bestelländerung BES000001.pdf", "po_amendment", "Bitte Liefertermin auf KW 27 ändern."),
            _artifact(f"AB_{ORDER}.pdf", "initial_ab", "Zahlungsbedingungen: Innerhalb 21 Tagen ohne Abzug"),
        ],
        "language": "de",
    }
    return json.loads(reconcile_order_confirmation(json.dumps(payload)))


def _payment_findings(result: dict) -> list[dict]:
    return [f for f in result["findings"] if f["field_or_position"] == "Zahlungsbedingungen"]


def test_unreadable_order_gets_no_invented_payment_term(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result = _reconcile(tmp_path, monkeypatch, "30 Tage netto", BROKEN_FONT_TEXT, "BROKEN_CMAP_SUBSET_FONT")

    [finding] = _payment_findings(result)
    assert finding["severity"] == "YELLOW"
    assert finding["po_value"] == "nicht lesbar"
    assert "30 Tage netto" in finding["explanation_de"]
    assert not any("30 Tage" in item for item in result["action_items_de"])
    assert "SAP_CORRECTION_REQUIRED" not in {f["category"] for f in _payment_findings(result)}


def test_payment_term_read_from_the_order_is_still_compared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    po_text = "Zahlungsbedingung: 30 Tage netto ab Datum der Rechnungslegung"
    result = _reconcile(tmp_path, monkeypatch, "30 Tage netto", po_text, "OK")

    [finding] = _payment_findings(result)
    assert finding["severity"] == "RED"
    assert finding["category"] == "SAP_CORRECTION_REQUIRED"


def test_unread_payment_term_is_replaced_by_the_term_in_the_document_text() -> None:
    header, dropped = drop_unread_payment_terms(
        {"payment_terms": "30 Tage netto"}, {"payment_terms": "21 Tage REB ab Datum der Rechnungslegung"}, [21]
    )
    assert dropped == "30 Tage netto"
    assert header["payment_terms"] == "21 Tage REB ab Datum der Rechnungslegung"


def test_payment_terms_are_not_checked_without_document_text() -> None:
    header = {"payment_terms": "30 Tage netto"}
    assert drop_unread_payment_terms(header, {}, None) == (header, None)


def test_payment_days_skip_unreadable_and_quarantined_files() -> None:
    artifacts = [
        OrderDocumentArtifact.model_validate(a)
        for a in (
            _artifact("PO.pdf", "initial_po", "Zahlungsziel 14 Tage", "BROKEN_CMAP_SUBSET_FONT"),
            _artifact("Mail.msg", "schriftverkehr_override", "Zahlung innerhalb 45 Tagen"),
            _artifact("Eng.msg", "po_amendment", "Payment in 30 days net"),
            _artifact("AB.pdf", "initial_ab", "Innerhalb 21 Tagen ohne Abzug"),
            {**_artifact("Fremd.pdf", "quarantined_foreign", "60 Tage netto"), "is_quarantined": True},
        )
    ]
    assert payment_days_in_documents(artifacts) == {"po": [30, 45], "ab": [21]}


def _api_error(code: int, status: str) -> errors.APIError:
    return errors.ClientError(code, {"error": {"code": code, "message": status, "status": status}})


def test_capacity_error_becomes_an_answer_for_the_user() -> None:
    response = reply_when_model_busy(None, None, _api_error(429, "RESOURCE_EXHAUSTED"))
    assert response is not None
    assert response.content.parts[0].text == _BUSY_MESSAGE


def test_other_model_errors_are_raised_as_before() -> None:
    assert reply_when_model_busy(None, None, _api_error(400, "INVALID_ARGUMENT")) is None
    assert reply_when_model_busy(None, None, RuntimeError("boom")) is None


def test_agent_retries_and_answers_on_capacity_errors() -> None:
    from sgb_order_confirmation_agent.agent import root_agent

    assert 429 in root_agent.model.retry_options.http_status_codes
    assert root_agent.on_model_error_callback is reply_when_model_busy


def test_vision_ocr_gets_a_longer_timeout_than_text_classification(monkeypatch: pytest.MonkeyPatch) -> None:
    from sgb_order_confirmation_agent.rules import document_classifier

    timeouts: list[int] = []

    class _Response:
        text = '{"role": "initial_po", "sub_category": "customer_po", "confidence": 0.9, "extracted_text": "OCR"}'

    class _Client:
        def __init__(self, http_options):
            timeouts.append(http_options.timeout)
            self.models = self

        def generate_content(self, **_kwargs):
            return _Response()

    monkeypatch.setattr("google.genai.Client", _Client)
    scanned = OrderDocumentArtifact(
        relative_path="scan.pdf", filename="scan.pdf", extracted_text="!$#%", needs_multimodal_vision=True,
        extraction_status="BROKEN_CMAP_SUBSET_FONT", raw_pdf_bytes=b"%PDF",
    )
    text_only = OrderDocumentArtifact(relative_path="a.pdf", filename="a.pdf", extracted_text="Bestellung")

    document_classifier.classify_document_llm_fallback(scanned, ORDER)
    document_classifier.classify_document_llm_fallback(text_only, ORDER)

    assert timeouts == [document_classifier._LLM_VISION_TIMEOUT_MS, document_classifier._LLM_FALLBACK_TIMEOUT_MS]
    assert timeouts[0] > timeouts[1]
