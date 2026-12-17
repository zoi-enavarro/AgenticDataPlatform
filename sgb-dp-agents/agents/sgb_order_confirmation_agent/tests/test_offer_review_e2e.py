"""Offer / tender folders (`Ablage_Angebotsordner`): classification, form fields, evidence rule and the rendered PDF."""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from sgb_order_confirmation_agent.rules.contamination_guard import classify_and_filter_artifacts
from sgb_order_confirmation_agent.rules.document_classifier import classify_offer_document
from sgb_order_confirmation_agent.rules.i18n import LABELS
from sgb_order_confirmation_agent.rules.models import OfferRequirementItem, OfferReview, OrderDocumentArtifact
from sgb_order_confirmation_agent.rules.offer_review import parse_date, review_offer_findings
from sgb_order_confirmation_agent.tools.document_parser_tool import parse_pdf_bytes
from sgb_order_confirmation_agent.tools.inspection_cache import remember_inspection
from sgb_order_confirmation_agent.tools.reconcile_order_tool import reconcile_order_confirmation

FOLDER_FILES = {
    "Zuschlagserteilung 4500143189.pdf": "Zuschlagserteilung zu Ihrem Angebot Nr. 110013369. Auftragssumme netto: 2.138.000,00 Euro.",
    "030 Dokumente an Kunden/SGB-Angebot_110013369/SGB Standardangebot-110013369_encrypted_.pdf": "SGB Angebot 110013369 DOTR 50000/110",
    "020 Bearbeitung NTV/110013369_11_462236141.pdf": "Kalkulation Verkaufspreis Gewinn/Verlust Gesamtverkaufspreis in EUR 2.138.000,00 Typ DOTR",
    "050 Technische Auslegung/Angebot-110013369-10-Berechnung.xlsx": "Berechnung Angebot 110013369",
    "060 Vertragscheckliste/110013369_Vertragscheckliste - unterzeichnet.pdf": "Vertragscheckliste 110013369 signiert",
    "010 Anfragedokumente/b)_Verfahrensbedingungen.pdf": "Verfahrensbedingungen Beschaffung von zwei Leistungstransformatoren",
    "030 Dokumente an Kunden/SGB-Angebot_110013369/d)_Technische Spezifikationen_14.07.2026.pdf": "Technische Spezifikationen Lieferzeit 23 Monate",
    "030 Dokumente an Kunden/SGB-Angebot_110013369/SGB_Nachforderung und Aufklärung_ausgefüllt.pdf": (
        "Nachforderung und Aufklärung zu Ihrem Angebot Nr. 110013369\nSeite 2 Formularfelder: [x] Ja | [ ] Nein"
    ),
    "030 Dokumente an Kunden/SGB-Angebot_110013369.zip": "",
}


def _artifact(path: str, text: str) -> OrderDocumentArtifact:
    name = path.rsplit("/", 1)[-1]
    unreadable = name.endswith(".zip")
    return OrderDocumentArtifact(
        relative_path=path,
        filename=name,
        subfolder=path.split("/")[0] if "/" in path else "",
        extracted_text=text,
        extraction_status="BINARY_UNREADABLE" if unreadable else "OK",
        document_role="ignored_out_of_scope" if unreadable else "initial_po",
        is_in_scope=not unreadable,
    )


def _inspection_snapshot_json() -> str:
    classified = classify_and_filter_artifacts(
        "110013369", [_artifact(p, t) for p, t in FOLDER_FILES.items() if not p.endswith(".zip")]
    )
    return json.dumps({"artifacts": [a.model_dump() for a in classified], "detected_price_escalation": {"po": None, "ab": None}})


@pytest.mark.parametrize(
    ("name", "role"),
    [
        ("SGB_Nachforderung und Aufklärung_ausgefüllt.pdf", "offer_clarification"),
        ("SGB Standardangebot-110013369_encrypted_.pdf", "offer_letter"),
        ("d)_Technische Spezifikationen_14.07.2026.pdf", "tender_requirements"),
        ("b)_Verfahrensbedingungen.docx", "tender_requirements"),
        ("110013369_Angebotskalkulation_encrypted_.pdf", "offer_calculation"),
        ("Angebot-110013369-11-Berechnung.xlsx", "offer_calculation"),
    ],
)
def test_offer_folder_documents_are_in_scope_with_their_own_role(name: str, role: str) -> None:
    hit = classify_offer_document(name, "")
    assert hit is not None and hit[0] == role


def test_offer_template_without_offer_number_and_plain_documents_are_not_offer_documents() -> None:
    assert classify_offer_document("SGB Standardangebot-deutsch_04.04.2025.docx", "") is None
    assert classify_offer_document("AB_212074122.pdf", "") is None
    assert classify_offer_document("Bestellung_PO-45009001.pdf", "") is None


def test_costing_pdf_named_by_sap_number_is_recognised_by_content() -> None:
    hit = classify_offer_document("110013369_11_462236141.pdf", "Verkaufspreis Gesamtverkaufspreis in EUR 2.138.000,00")
    assert hit is not None and hit[0] == "offer_calculation"


def _checkbox_pdf(ticked: tuple[bool, bool]) -> bytes:
    buf = io.BytesIO()
    cv = canvas.Canvas(buf, pagesize=A4)
    cv.drawString(100, 700, "1. Lieferzeit bestaetigen Sie die Annahme?")
    for idx, (label, state) in enumerate(zip(("Ja", "Nein"), ticked)):
        y = 660 - idx * 24
        cv.acroForm.checkbox(name=f"cb_{idx}", x=100, y=y - 2, size=12, checked=state, borderStyle="solid")
        cv.drawString(120, y, label)
    cv.save()
    return buf.getvalue()


def test_pdf_checkbox_state_is_part_of_the_extracted_text() -> None:
    answered = parse_pdf_bytes(_checkbox_pdf((True, False)))["text"]
    blank = parse_pdf_bytes(_checkbox_pdf((False, False)))["text"]
    assert "Seite 1 Formularfelder: [x] Ja | [ ] Nein" in answered
    assert "Seite 1 Formularfelder: [ ] Ja | [ ] Nein" in blank


def _review(**over: object) -> OfferReview:
    base = dict(
        customer_name="FairNetz GmbH",
        customer_po_number="4500143189",
        offer_reference="110013369",
        offer_date="20.07.2026",
        award_date="27.07.2026",
        award_value_eur=2138000.0,
        offer_value_eur=2138000.0,
        award_source="Zuschlagserteilung 4500143189.pdf",
        offer_source="SGB Standardangebot-110013369_encrypted_.pdf",
        items=[
            OfferRequirementItem(
                topic="Lieferzeit",
                requirement="max. 23 Monate nach Zuschlag",
                offered="18 Monate",
                status="CLARIFIED",
                evidence="SGB_Nachforderung und Aufklärung_ausgefüllt.pdf (Ja angekreuzt)",
            ),
            OfferRequirementItem(
                topic="Prüfzertifikat Typprüfung DIN EN 60076-1",
                requirement="Nachweis für die Baureihe DOTR",
                offered="kein Nachweis im Ordner",
                status="OPEN",
                due_date="27.07.2026",
            ),
        ],
    )
    base.update(over)
    return OfferReview(**base)


def test_evidence_rule_open_item_deadline_and_value_comparison() -> None:
    docs = list(FOLDER_FILES)
    findings = {f.field_or_position: f for f in review_offer_findings(_review(), docs, "de")}
    assert findings["Lieferzeit"].severity == "GREEN"
    cert = findings["Prüfzertifikat Typprüfung DIN EN 60076-1"]
    assert cert.severity == "YELLOW" and "27.07.2026" in cert.explanation_de and "Zuschlag" in cert.explanation_de
    assert findings["Auftragssumme vs. Angebotspreis"].severity == "GREEN"

    mismatch = {f.field_or_position: f for f in review_offer_findings(_review(award_value_eur=2000000.0), docs, "de")}
    assert mismatch["Auftragssumme vs. Angebotspreis"].severity == "RED"

    unsupported = _review(
        items=[OfferRequirementItem(topic="Schallpegel", status="CONFIRMED", evidence="Mail vom Vertrieb")]
    )
    assert review_offer_findings(unsupported, docs, "de")[-1].severity == "YELLOW"  # no file of the folder named


def test_parse_date_formats() -> None:
    assert str(parse_date("Montag, 27.07.2026 um 12:00 Uhr")) == "2026-07-27"
    assert str(parse_date("2026-07-27")) == "2026-07-27"
    assert parse_date("bald") is None


def _run_offer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, language: str) -> tuple[dict, str, list[str]]:
    monkeypatch.setenv("SGB_ORDER_ARTIFACT_DIR", str(tmp_path))
    monkeypatch.setenv("CI", "1")
    ctx = SimpleNamespace(state={})
    remember_inspection(ctx, "110013369", _inspection_snapshot_json())
    payload = {
        "sap_order_id": "110013369",
        "language": language,
        "offer_review": _review().model_dump(),
    }  # no raw_artifacts: the document list comes from the session snapshot
    result = json.loads(reconcile_order_confirmation(json.dumps(payload), tool_context=ctx))
    text = "\n".join(p.extract_text() for p in PdfReader(str(Path(result["artifact_paths"]["local_pdf_artifact"]))).pages)
    headings = [t for n, t in re.findall(r"^(\d+)\. (?!\[)(.+)$", text, flags=re.MULTILINE)]
    return result, text, headings


@pytest.mark.parametrize("language", ["de", "en"])
def test_offer_folder_pdf_shows_award_offer_open_points_and_all_documents(tmp_path: Path, monkeypatch, language: str) -> None:
    L = LABELS[language]
    result, text, headings = _run_offer(tmp_path, monkeypatch, language)

    assert headings == [L[k] for k in ("h_summary", "h_documents", "h_offer", "h_detail_offer", "h_actions")]
    assert result["overall_status"] == "YELLOW"  # open type-test certificate, everything else matches
    assert result["active_offer_source"].endswith("SGB Standardangebot-110013369_encrypted_.pdf")
    assert "4500143189" in text and "2.138.000,00" in text.replace(" ", " ") or "2,138,000.00" in text
    assert "DIN EN 60076-1" in text and "27.07.2026" in text
    # No customer PO / offer chain glued together from every file of the folder.
    assert " + " not in result["active_po_source"]
    # Documents of the offer folder are in scope (not 1 of 41), the unreadable archive is named.
    assert len(result["documents_in_scope"]) >= 8
    assert "Nachforderung" in text and "Verfahrensbedingungen" in text


def test_reconcile_uses_snapshot_even_when_the_model_relays_too_few_documents(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SGB_ORDER_ARTIFACT_DIR", str(tmp_path))
    monkeypatch.setenv("CI", "1")
    ctx = SimpleNamespace(state={})
    remember_inspection(ctx, "110013369", _inspection_snapshot_json())
    one_doc = [_artifact("Zuschlagserteilung 4500143189.pdf", "x").model_dump()]
    payload = {"sap_order_id": "110013369", "raw_artifacts": one_doc, "offer_review": _review().model_dump()}
    result = json.loads(reconcile_order_confirmation(json.dumps(payload), tool_context=ctx))
    assert len(result["documents_in_scope"]) >= 8


def test_offer_number_without_offer_review_is_flagged_not_passed_silently(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SGB_ORDER_ARTIFACT_DIR", str(tmp_path))
    monkeypatch.setenv("CI", "1")
    result = json.loads(reconcile_order_confirmation(json.dumps({"sap_order_id": "110013369"})))
    assert LABELS["de"]["f_missing_review_topic"] in result["markdown_report_de"]
    assert result["overall_status"] in ("YELLOW", "RED")


def test_header_fields_are_read_from_the_text_when_the_model_leaves_them_empty(tmp_path: Path, monkeypatch) -> None:
    """Customer, customer order number and terms must not show as "k. A." when the documents state them."""
    from sgb_order_confirmation_agent.rules.header_hints import apply_header_hints, extract_header_hints

    monkeypatch.setenv("SGB_ORDER_ARTIFACT_DIR", str(tmp_path))
    monkeypatch.setenv("CI", "1")
    award_text = (
        "FairNetz GmbH Telefon: 0 71 21/5 82-30 00 Vorsitzende des Aufsichtsrates\n"
        "Ein Unternehmen der FairEnergie GmbH\n4500143189\nDatum: 27.07.2026\nHier: Zuschlagserteilung"
    )
    offer_text = "2.2 Lieferbedingungen\nDPU Reutlingen\nDie Standardbedingungen sind 30 Tage netto ab Rechnungsdatum.\nDer Gewährleistungszeitraum beträgt 60 Monate nach Übergabe"
    arts = [
        OrderDocumentArtifact(relative_path="Zuschlagserteilung 4500143189.pdf", filename="Zuschlagserteilung 4500143189.pdf",
                              document_role="initial_po", extracted_text=award_text),
        OrderDocumentArtifact(relative_path="030/SGB Standardangebot-110013369.pdf", filename="SGB Standardangebot-110013369.pdf",
                              document_role="offer_letter", extracted_text=offer_text),
    ]
    hints = extract_header_hints(arts)
    assert hints["po"]["customer_name"] == "FairNetz GmbH"
    assert hints["po"]["customer_po_number"] == "4500143189"
    assert hints["po"]["order_date"] == "27.07.2026"
    assert hints["ab"]["incoterms"] == "DPU Reutlingen"
    assert hints["ab"]["payment_terms"].startswith("30 Tage netto")
    assert hints["ab"]["warranty_months"] == 60
    # Own company names are never taken as the customer; model values are never overwritten.
    own = OrderDocumentArtifact(relative_path="a.pdf", filename="a.pdf", document_role="initial_po",
                                extracted_text="Starkstrom-Gerätebau GmbH Ohmstraße 10 93055 Regensburg " * 3)
    assert "customer_name" not in extract_header_hints([own])["po"]
    assert apply_header_hints({"customer_name": "Modell GmbH", "incoterms": ""}, {"customer_name": "X", "incoterms": "DAP"}) == {
        "customer_name": "Modell GmbH",
        "incoterms": "DAP",
    }

    # End to end: PO/AB case where the model passes empty headers; the report names customer and order number.
    ctx = SimpleNamespace(state={})
    snapshot = {"artifacts": [a.model_dump() for a in arts], "detected_price_escalation": {}}
    remember_inspection(ctx, "212074122", json.dumps(snapshot))
    payload = {"sap_order_id": "212074122", "po_header": {}, "ab_header": {}}
    result = json.loads(reconcile_order_confirmation(json.dumps(payload), tool_context=ctx))
    assert result["customer_name"] == "FairNetz GmbH" and result["customer_po_number"] == "4500143189"
    assert "k. A." not in result["markdown_report_de"].split("## 1.")[0].split("**Kunde:**")[1].split("\n")[0]

    # Offer case: customer, award reference, award date and sources come from the text when `offer_review` omits them.
    offer = _review(customer_name="", customer_po_number="", award_date=None, award_source="", offer_source="").model_dump()
    remember_inspection(ctx, "110013369", json.dumps(snapshot))
    out = json.loads(reconcile_order_confirmation(json.dumps({"sap_order_id": "110013369", "offer_review": offer}), tool_context=ctx))
    assert out["customer_name"] == "FairNetz GmbH" and out["customer_po_number"] == "4500143189"
    assert "27.07.2026" in out["markdown_report_de"]


def test_user_authorized_inspection_tool_receives_tool_context_and_stores_the_snapshot(monkeypatch) -> None:
    """Live runtime path: the wrapper must hand `tool_context` to the tool, otherwise no snapshot is stored."""
    import asyncio
    import inspect
    import sys

    from sgb_order_confirmation_agent.agent import _StatefulUserAuthorizedTool
    from sgb_order_confirmation_agent.tools.inspection_cache import recall_inspection
    from sgb_order_confirmation_agent.tools.m365_order_tool import inspect_order_folder_documents

    # The real tool must accept the context, and the model must not be shown it.
    assert "tool_context" in inspect.signature(inspect_order_folder_documents).parameters
    declaration = _StatefulUserAuthorizedTool(func=inspect_order_folder_documents)._get_declaration()
    assert "tool_context" not in declaration.parameters_json_schema["properties"]

    seen: dict = {}

    def fake_inspect(sap_order_id: str, tool_context=None) -> str:
        seen["ctx"] = tool_context
        remember_inspection(tool_context, sap_order_id, _inspection_snapshot_json())
        return "{}"

    state = {"temp:delegated_token": "x"}
    ctx = SimpleNamespace(state=state, session=SimpleNamespace(id="s1", state=state))
    tool = _StatefulUserAuthorizedTool(func=fake_inspect)
    # The shared wrapper needs a delegated token; bypass it so only the context hand-over is exercised.
    monkeypatch.setattr(
        sys.modules["sgb_agent_auth.ge_authorized_tool"], "_extract_tokens_from_state", lambda *a, **k: {"access_token": "t"}
    )
    asyncio.run(tool.run_async(args={"sap_order_id": "110013369"}, tool_context=ctx))
    assert seen["ctx"] is ctx
    assert recall_inspection(ctx, "110013369") is not None


def test_folder_with_only_out_of_scope_documents_does_not_claim_a_missing_document_list() -> None:
    from sgb_order_confirmation_agent.rules.reconciliation_engine import reconcile_order_package
    from sgb_order_confirmation_agent.rules.models import ExtractedOrderHeader

    artifact = _artifact("Fotos/Skizze.zip", "")  # unreadable archive: counted as out of scope, not as in scope
    report = reconcile_order_package(
        sap_order_id="110013369",
        po_header=ExtractedOrderHeader(),
        ab_header=ExtractedOrderHeader(),
        raw_artifacts=[artifact],
        offer_review=_review(),
    )
    assert report.inspection_available is True
    assert LABELS["de"]["docs_list_missing"] not in report.markdown_report_de
    assert not any("Dokumentenliste" in f.explanation_de for f in report.findings)


def test_missing_document_list_is_reported_as_such_not_as_missing_evidence(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SGB_ORDER_ARTIFACT_DIR", str(tmp_path))
    monkeypatch.setenv("CI", "1")
    payload = {"sap_order_id": "110013369", "offer_review": _review().model_dump()}  # no snapshot, no raw_artifacts
    result = json.loads(reconcile_order_confirmation(json.dumps(payload), tool_context=SimpleNamespace(state={})))
    text = "\n".join(p.extract_text() for p in PdfReader(str(Path(result["artifact_paths"]["local_pdf_artifact"]))).pages)
    flat = " ".join(text.split())
    assert "Dokumentenliste der Ordnerprüfung" in flat
    assert "ohne auffindbaren Beleg" not in flat
    assert "Zuschlag: vorhanden" in flat  # award source is named, so the basis is not reported as missing
    assert "Angebots- und Zuschlagsabgleich (4-Augen-Prinzip)" in flat
    assert "Auftragsbestätigungsabgleich" not in flat


def test_inspected_but_empty_folder_is_not_reported_as_missing_document_list(tmp_path: Path, monkeypatch) -> None:
    """A stored snapshot with zero documents means "inspected, nothing found", not "inspection missing"."""
    monkeypatch.setenv("SGB_ORDER_ARTIFACT_DIR", str(tmp_path))
    monkeypatch.setenv("CI", "1")
    ctx = SimpleNamespace(state={})
    remember_inspection(ctx, "110013369", json.dumps({"artifacts": []}))
    payload = {"sap_order_id": "110013369", "offer_review": _review().model_dump()}
    result = json.loads(reconcile_order_confirmation(json.dumps(payload), tool_context=ctx))
    assert LABELS["de"]["docs_list_missing"] not in result["markdown_report_de"]
    assert "ohne auffindbaren Beleg" in result["markdown_report_de"]  # the real "no evidence" findings stay


def test_summary_names_the_number_of_open_points_not_shown() -> None:
    from sgb_order_confirmation_agent.rules.models import ReconciliationReport  # noqa: F401
    from sgb_order_confirmation_agent.rules.reconciliation_engine import format_pruefbericht_markdown
    from sgb_order_confirmation_agent.rules.offer_review import review_offer_findings as rof

    items = [OfferRequirementItem(topic=f"T{i}", status="OPEN") for i in range(10)]
    findings = rof(_review(items=items), [], "de")
    report = ReconciliationReport(
        sap_order_id="110013369", overall_status="YELLOW", findings=findings, offer_review=_review(items=items)
    )
    md = format_pruefbericht_markdown(report, "de")
    assert re.search(r"… und \d+ weitere \(siehe Detailabgleich\)", md), md[:1500]
