"""Comprehensive unit and integration tests for generic document inference (SPEC-DOC-INFER-001).

Covers all 10 verification scenarios defined in Section 9.1:
- TEST-INFER-01: Flat folder with loose customer PO and AB
- TEST-INFER-02: Flat folder with loose Kontrollblatt (.docx)
- TEST-INFER-03: Non-standard arbitrary subfolder names
- TEST-INFER-04: English language Purchase Order
- TEST-INFER-05: PO Amendment vs Initial PO distinction and precedence resolution
- TEST-INFER-06: Out-of-scope files loose in root folder (Werksauftrag, Prüfprotokoll, Maßbild, Rechnung)
- TEST-INFER-07: Loose foreign invoice contamination quarantine
- TEST-INFER-08: Temporary Office lock files quarantine
- TEST-INFER-09: Scanned image PDF triggers LLM multimodal fallback
- TEST-INFER-10: 100% Backwards compatibility with ground-truth corpus
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest

from sgb_order_confirmation_agent.rules import (
    ClassificationResult,
    ExtractedOrderHeader,
    ExtractedOrderPosition,
    OrderDocumentArtifact,
    classify_and_filter_artifacts,
    infer_document_role,
    reconcile_order_package,
    resolve_document_precedence,
    score_content_fingerprint,
    score_filename_heuristics,
)
from tests.test_corpus_ground_truth import GROUND_TRUTH_CASES

MOCK_PO_TEXT = """
UESA GmbH
Gutenbergstraße 2
01968 Senftenberg

BESTELLUNG Nr. BES385510
Datum: 12.01.2026

Lieferant:
Sächsisch-Bayerische Starkstrom-Gerätebau GmbH
Ohmstraße 1
08496 Neumark

Wir bestellen hiermit gemäß Ihren Bedingungen:
Pos. 1: Drehstrom-Öl-Verteilungstransformator 630 kVA
Menge: 1 Stck.
Einzelpreis: 16.920,00 EUR
Liefertermin: KW 24/2026
Lieferanschrift: Lager UESA, Werk 2
Zahlungsbedingungen: 30 Tage netto
"""

MOCK_AB_TEXT = """
Sächsisch-Bayerische Starkstrom-Gerätebau GmbH
Ohmstraße 1, 08496 Neumark

AUFTRAGSBESTÄTIGUNG
Auftrags-Nr.: 212074266
Datum: 15.01.2026
Ihre Bestellung: BES385510 vom 12.01.2026
Kunden-Nr.: 104230

Pos. Material-Nr. Bezeichnung                       Menge     Gesamtpreis Netto
10   VE171627     Drehstrom-Öl-Transformator 630 kVA 1 ST      16.920,00 EUR

Liefertermin: KW 24/2026
Zahlungsbedingung: 30 Tage netto

Lieferung erfolgt auf Basis von Orgalime S 2014 sowie CBAM-Erklärung.
"""


def test_infer_01_flat_folder_loose_po() -> None:
    """TEST-INFER-01: Flat folder with loose PO without 'Bestellung' in filename."""
    art_po = OrderDocumentArtifact(
        relative_path="20929309_22500289.pdf",
        filename="20929309_22500289.pdf",
        subfolder="",
        extracted_text=MOCK_PO_TEXT,
    )
    art_ab = OrderDocumentArtifact(
        relative_path="AB_212074266.pdf",
        filename="AB_212074266.pdf",
        subfolder="",
        extracted_text=MOCK_AB_TEXT,
    )
    classified = classify_and_filter_artifacts("212074266", [art_po, art_ab])
    by_name = {a.filename: a for a in classified}

    po = by_name["20929309_22500289.pdf"]
    assert po.document_role == "initial_po"
    assert po.sub_category == "customer_po"
    assert po.confidence >= 0.85
    assert po.is_in_scope is True
    assert po.is_quarantined is False
    assert po.detected_issuer == "UESA GmbH"

    ab = by_name["AB_212074266.pdf"]
    assert ab.document_role == "initial_ab"
    assert ab.sub_category == "sgb_ab"
    assert ab.confidence >= 0.85
    assert ab.is_in_scope is True
    assert ab.is_quarantined is False


def test_infer_02_flat_folder_loose_kontrollblatt() -> None:
    """TEST-INFER-02: Flat folder with loose Kontrollblatt (.docx)."""
    kb_text = (
        "Kontrollblatt zur Auftragsprüfung\n"
        "Auftrags-Nr: 212074122\n"
        "Kunde: Stadtwerke\n"
        "Checkliste: Technische Prüfung erfolgt\n"
        "Freigabe erteilt durch Vertrieb"
    )
    art_kb = OrderDocumentArtifact(
        relative_path="212074122.docx",
        filename="212074122.docx",
        subfolder="",
        extracted_text=kb_text,
    )
    classified = classify_and_filter_artifacts("212074122", [art_kb])
    assert len(classified) == 1
    kb = classified[0]
    assert kb.document_role == "control_sheet"
    assert kb.sub_category == "control_sheet"
    assert kb.confidence >= 0.90
    assert kb.is_in_scope is True
    assert kb.is_quarantined is False


def test_infer_03_non_standard_arbitrary_subfolders() -> None:
    """TEST-INFER-03: Non-standard arbitrary subfolder names."""
    art_po = OrderDocumentArtifact(
        relative_path="Customer_Docs/Order_BES385510.pdf",
        filename="Order_BES385510.pdf",
        subfolder="Customer_Docs",
        extracted_text=MOCK_PO_TEXT,
    )
    art_ab = OrderDocumentArtifact(
        relative_path="SGB_Internal/Confirmation.pdf",
        filename="Confirmation.pdf",
        subfolder="SGB_Internal",
        extracted_text=MOCK_AB_TEXT,
    )
    art_mail = OrderDocumentArtifact(
        relative_path="Mails/Reschedule.msg",
        filename="Reschedule.msg",
        subfolder="Mails",
        extracted_text=(
            "Von: kundenbetreuung@sgb-neumark.de\n"
            "Gesendet: 18.01.2026\n"
            "Betreff: Terminverschiebung KW 24\n"
            "Sehr geehrte Damen und Herren,\n"
            "wir bestätigen die Terminverschiebung auf KW 26/2026."
        ),
    )
    classified = classify_and_filter_artifacts("212074266", [art_po, art_ab, art_mail])
    by_name = {a.filename: a for a in classified}

    assert by_name["Order_BES385510.pdf"].document_role == "initial_po"
    assert by_name["Order_BES385510.pdf"].is_in_scope is True
    assert by_name["Confirmation.pdf"].document_role == "initial_ab"
    assert by_name["Confirmation.pdf"].is_in_scope is True
    assert by_name["Reschedule.msg"].document_role == "schriftverkehr_override"
    assert by_name["Reschedule.msg"].is_in_scope is True


def test_infer_04_english_purchase_order() -> None:
    """TEST-INFER-04: English language Purchase Order."""
    en_po_text = (
        "PURCHASE ORDER\n"
        "Order No: PO-987654\n"
        "Vendor: Starkstrom-Gerätebau GmbH\n"
        "Ohmstraße 1, 08496 Neumark\n"
        "Delivery Address: Distribution Substation West\n"
        "We hereby order the following equipment:\n"
        "Item 1: Distribution Transformer 400 kVA\n"
        "Delivery Date: Week 30/2026\n"
        "Payment Terms: Net 30 Days\n"
    )
    art_en_po = OrderDocumentArtifact(
        relative_path="PO_987654.pdf",
        filename="PO_987654.pdf",
        subfolder="",
        extracted_text=en_po_text,
    )
    classified = classify_and_filter_artifacts("212079999", [art_en_po])
    assert len(classified) == 1
    po = classified[0]
    assert po.document_role == "initial_po"
    assert po.confidence >= 0.85
    assert po.detected_doc_type_raw == "Purchase Order"
    assert po.is_in_scope is True
    assert po.is_quarantined is False


def test_infer_05_po_amendment_vs_initial_po() -> None:
    """TEST-INFER-05: PO Amendment vs Initial PO distinction and precedence resolution."""
    art_po = OrderDocumentArtifact(
        relative_path="PO_100.pdf",
        filename="PO_100.pdf",
        subfolder="",
        extracted_text=(
            "BESTELLUNG Nr. PO_100\n"
            "Datum: 10.01.2026\n"
            "Lieferant: SGB Neumark\n"
            "Wir bestellen hiermit:\n"
            "Pos 1: Transformator 630 kVA\n"
            "Liefertermin: KW 24/2026\n"
        ),
    )
    art_rev = OrderDocumentArtifact(
        relative_path="Revision_PO_100.pdf",
        filename="Revision_PO_100.pdf",
        subfolder="",
        extracted_text=(
            "BESTELLÄNDERUNG zu PO_100\n"
            "Datum: 20.01.2026\n"
            "Lieferant: SGB Neumark\n"
            "Änderung Liefertermin auf KW 28/2026 für Pos 1."
        ),
    )
    classified = classify_and_filter_artifacts("212074266", [art_po, art_rev])
    by_name = {a.filename: a for a in classified}

    assert by_name["PO_100.pdf"].document_role == "initial_po"
    assert by_name["Revision_PO_100.pdf"].document_role == "po_amendment"

    resolved = resolve_document_precedence(classified)
    assert any("PO_100.pdf" in s and "Revision_PO_100.pdf" in s for s in resolved.superseded_sources)
    assert "Revision_PO_100.pdf" in resolved.active_po_source


def test_infer_06_out_of_scope_files_loose_in_root() -> None:
    """TEST-INFER-06: Out-of-scope files loose in root folder."""
    art_wa = OrderDocumentArtifact(
        relative_path="212074122+10_Rev1.pdf",
        filename="212074122+10_Rev1.pdf",
        subfolder="",
        extracted_text=(
            "SGB Neumark - Fertigung DT\n"
            "WERKSAUFTRAG\n"
            "Auftrag: 212074122+10_Rev1\n"
            "Routing / Arbeitsgang 10: Wickelei\n"
            "Routing / Arbeitsgang 20: Kernmontage\n"
        ),
    )
    art_pp = OrderDocumentArtifact(
        relative_path="Prüfprotokoll 2860798.pdf",
        filename="Prüfprotokoll 2860798.pdf",
        subfolder="",
        extracted_text=(
            "SGB Neumark - Prüffeld\n"
            "PRÜFPROTOKOLL Nr. 2860798\n"
            "Prüfung gemäß IEC 60076\n"
            "Leerlaufverluste gemessen: 920 W\n"
        ),
    )
    art_mb = OrderDocumentArtifact(
        relative_path="Maßbild ADR282.pdf",
        filename="Maßbild ADR282.pdf",
        subfolder="",
        extracted_text=(
            "Maßbild Transformator ADR282\n"
            "Abmessungen L: 1400mm B: 900mm H: 1600mm\n"
            "Gesamtgewicht: 2450 kg\n"
        ),
    )
    art_re = OrderDocumentArtifact(
        relative_path="281134184.pdf",
        filename="281134184.pdf",
        subfolder="",
        extracted_text=(
            "SGB Neumark - Rechnungswesen\n"
            "RECHNUNG Nr. 281134184\n"
            "Zu SGB Auftrag: 212074122\n"
            "Lieferschein: 271118230\n"
            "Endbetrag: 20.134,80 EUR\n"
        ),
    )
    classified = classify_and_filter_artifacts("212074122", [art_wa, art_pp, art_mb, art_re])
    for art in classified:
        assert art.document_role == "ignored_out_of_scope"
        assert art.is_in_scope is False
        assert art.is_quarantined is False


def test_infer_07_loose_foreign_invoice_contamination() -> None:
    """TEST-INFER-07: Loose foreign invoice contamination triggers quarantine."""
    art_foreign = OrderDocumentArtifact(
        relative_path="281134329.pdf",
        filename="281134329.pdf",
        subfolder="",
        extracted_text=(
            "SGB Neumark - Rechnungswesen\n"
            "RECHNUNG Nr. 281134329\n"
            "Rechnungsdatum: 20.06.2026\n"
            "Zu SGB Auftrag: 212074267\n"
            "Gesamtbetrag Netto: 15.000,00 EUR\n"
        ),
    )
    classified = classify_and_filter_artifacts("212074266", [art_foreign])
    assert len(classified) == 1
    foreign = classified[0]
    assert foreign.document_role == "quarantined_foreign"
    assert foreign.is_in_scope is False
    assert foreign.is_quarantined is True
    assert "212074267" in (foreign.quarantine_reason or "")


def test_infer_08_temporary_office_lock_files() -> None:
    """TEST-INFER-08: Temporary Office lock files quarantined."""
    art_lock1 = OrderDocumentArtifact(
        relative_path="~$ersicht.docx",
        filename="~$ersicht.docx",
        subfolder="",
        extracted_text="",
    )
    art_lock2 = OrderDocumentArtifact(
        relative_path=".~lock.Order.pdf#",
        filename=".~lock.Order.pdf#",
        subfolder="",
        extracted_text="",
    )
    classified = classify_and_filter_artifacts("212074266", [art_lock1, art_lock2])
    for art in classified:
        assert art.document_role == "quarantined_temp_lock"
        assert art.is_in_scope is False
        assert art.is_quarantined is True


def test_infer_09_scanned_image_triggers_llm_fallback() -> None:
    """TEST-INFER-09: Scanned image PDF triggers LLM multimodal fallback."""
    art_scanned = OrderDocumentArtifact(
        relative_path="Scanned_Document.pdf",
        filename="Scanned_Document.pdf",
        subfolder="",
        extracted_text="",
        extraction_status="SCANNED_IMAGE_ONLY",
        needs_multimodal_vision=True,
    )

    mock_llm_result = ClassificationResult(
        role="initial_po",
        sub_category="customer_po",
        confidence=0.92,
        inference_method="llm_multimodal_fallback",
        detected_issuer="Kunde GmbH",
        detected_doc_type_raw="Purchase Order",
        rationale="Multimodal vision identified purchase order layout",
        is_in_scope=True,
        is_quarantined=False,
    )

    with patch(
        "sgb_order_confirmation_agent.rules.document_classifier.classify_document_llm_fallback",
        return_value=mock_llm_result,
    ) as mock_classify:
        classified = classify_and_filter_artifacts("212074266", [art_scanned])
        mock_classify.assert_called_once()
        assert len(classified) == 1
        res = classified[0]
        assert res.document_role == "initial_po"
        assert res.sub_category == "customer_po"
        assert res.inference_method == "llm_multimodal_fallback"
        assert res.confidence == 0.92
        assert res.is_in_scope is True
        assert res.is_quarantined is False


def test_infer_10_backwards_compatibility_ground_truth() -> None:
    """TEST-INFER-10: 100% Backwards compatibility across all 15 ground-truth corpus orders."""
    assert len(GROUND_TRUTH_CASES) == 15
    for case in GROUND_TRUTH_CASES:
        report = reconcile_order_package(
            sap_order_id=case["sap_order_id"],
            po_header=case["po_header"],
            ab_header=case["ab_header"],
            raw_artifacts=case.get("raw_artifacts"),
            po_overrides=case.get("po_overrides"),
            ab_amendments=case.get("ab_amendments"),
        )
        assert report.overall_status == case["expected_status"]
        actual_categories = {f.category for f in report.findings}
        assert case["expected_categories"].issubset(actual_categories)


def test_infer_11_no_legacy_folder_names_in_prompts_and_docstrings() -> None:
    """TEST-INFER-11: Ensure prompts, greeting templates, and tool docstrings are folder-agnostic."""
    from sgb_order_confirmation_agent.agent import INSTRUCTION
    from sgb_order_confirmation_agent.tools import (
        inspect_order_folder_documents,
        inspect_order_folder_documents_local,
        reconcile_order_confirmation,
        search_order_emails,
        search_order_emails_local,
    )

    forbidden_folders = [
        "01_Bestellung",
        "03_Auftragsbestätigung",
        "06_Schriftverkehr",
        "02_Werksaufträge",
        "04_Dokumentationen",
        "05_Lieferscheine und Rechnungen",
    ]

    for forbidden in forbidden_folders:
        assert forbidden not in INSTRUCTION, f"Legacy folder '{forbidden}' found in agent INSTRUCTION!"

    # Must contain generic document types
    assert "Kundenbestellungen (PO / Purchase Orders)" in INSTRUCTION
    assert "SGB Auftragsbestätigungen (AB / Order Confirmations)" in INSTRUCTION
    assert "Kaufmännischem & technischem Schriftverkehr / Freigaben" in INSTRUCTION or "Kaufmännischer & technischer Schriftverkehr / Freigaben" in INSTRUCTION
    assert "Internen Kontrollblättern & Stammdaten" in INSTRUCTION or "Interne Kontrollblätter & Stammdaten" in INSTRUCTION

    # Tools docstrings must be free of legacy folder names
    for tool_fn in (
        inspect_order_folder_documents,
        inspect_order_folder_documents_local,
        search_order_emails,
        search_order_emails_local,
        reconcile_order_confirmation,
    ):
        doc = tool_fn.__doc__ or ""
        for forbidden in forbidden_folders:
            assert forbidden not in doc, f"Legacy folder '{forbidden}' found in docstring of {tool_fn.__name__}!"


def test_infer_12_gcs_upload_uses_dedicated_bucket_and_never_overwrites(monkeypatch: pytest.MonkeyPatch) -> None:
    """TEST-INFER-12: dedicated bucket only, one new object per run (objectCreator cannot overwrite)."""
    import sys
    from unittest.mock import MagicMock

    from sgb_order_confirmation_agent.tools.reconcile_order_tool import _persist_report_artifacts

    monkeypatch.setenv("GCS_BUCKET", "agents-sgb_order_confirmation_agent-output")
    monkeypatch.setenv("ENVIRONMENT", "dev")
    monkeypatch.setenv("ADK_EVAL_MODE", "0")
    monkeypatch.setenv("CI", "")
    monkeypatch.delenv("TF_BUILD", raising=False)
    monkeypatch.setattr("sgb_order_confirmation_agent.tools.reconcile_order_tool.is_adk_local_dev", lambda: False)

    blob = MagicMock()
    client = MagicMock()
    client.bucket.return_value.blob.return_value = blob
    storage_module = MagicMock()
    storage_module.Client.return_value = client
    monkeypatch.setitem(sys.modules, "google.cloud.storage", storage_module)

    first = _persist_report_artifacts("212074122", "<html></html>", "# Report")
    second = _persist_report_artifacts("212074122", "<html></html>", "# Report")

    for res in (first, second):
        assert res["gcs_pdf_uri"].startswith("gs://agents-sgb_order_confirmation_agent-output/orders/212074122/")
        assert res["gcs_pdf_uri"].endswith("/00_Prüfbericht_212074122.pdf")
        assert res["gcs_pdf_download_url"]
        assert "gcs_persist_warning" not in res
    assert "agents-legal_agent-output" not in first["gcs_pdf_uri"]
    assert blob.upload_from_string.call_args.kwargs["if_generation_match"] == 0

    # A failing upload is reported as a warning, never raised and never redirected to another bucket.
    blob.upload_from_string.side_effect = Exception("403 storage.objects.create denied")
    failed = _persist_report_artifacts("212074122", "<html></html>", "# Report")
    assert "gcs_pdf_download_url" not in failed and "403" in failed["gcs_persist_warning"]
    assert {c.args[0] for c in client.bucket.call_args_list} == {"agents-sgb_order_confirmation_agent-output"}


def test_infer_13_messy_onedrive_arbitrary_folders_and_noise_disqualification() -> None:
    """TEST-INFER-13: Messy OneDrive with arbitrary folders, personal noise, and non-control Word docs."""
    art_po = OrderDocumentArtifact(
        relative_path="Messy_Desk/Random_Folder/Kundenauftrag_Westnetz.pdf",
        filename="Kundenauftrag_Westnetz.pdf",
        subfolder="Messy_Desk/Random_Folder",
        extracted_text=(
            "Westnetz GmbH\n"
            "Florianstraße 15-21\n"
            "44139 Dortmund\n\n"
            "BESTELLUNG Nr. WN-45009812\n"
            "Datum: 10.02.2026\n\n"
            "Lieferant: SGB Neumark\n"
            "Wir bestellen hiermit:\n"
            "Pos 1: Transformator 400 kVA\n"
            "Preis: 14.500 EUR\n"
            "Liefertermin: KW 30/2026\n"
        ),
    )
    art_ab = OrderDocumentArtifact(
        relative_path="Miscellaneous_2026/SGB_Bestätigung.pdf",
        filename="SGB_Bestätigung.pdf",
        subfolder="Miscellaneous_2026",
        extracted_text=(
            "Sächsisch-Bayerische Starkstrom-Gerätebau GmbH\n"
            "Ohmstraße 1, 08496 Neumark\n\n"
            "AUFTRAGSBESTÄTIGUNG 212074999\n"
            "Empfänger: Westnetz GmbH\n"
            "Pos 1: Transformator 400 kVA\n"
            "Preis: 14.500 EUR\n"
            "Liefertermin: KW 30/2026\n"
        ),
    )
    art_vacation = OrderDocumentArtifact(
        relative_path="Personal_Stuff/Urlaubsantrag_Sommer.docx",
        filename="Urlaubsantrag_Sommer.docx",
        subfolder="Personal_Stuff",
        extracted_text="Urlaubsantrag für Daniel Rauser\nZeitraum: 15.07.2026 bis 30.07.2026\nVertretung: Kollege",
    )
    art_notes = OrderDocumentArtifact(
        relative_path="Meeting_Minutes_Weekly_Sync.docx",
        filename="Meeting_Minutes_Weekly_Sync.docx",
        subfolder="",
        extracted_text="Weekly Sync Team Meeting Minutes\nTopics: Sprint planning, lunch schedule, coffee machine repair.",
    )
    art_unrelated_word = OrderDocumentArtifact(
        relative_path="Unrelated_Letter.docx",
        filename="Unrelated_Letter.docx",
        subfolder="",
        extracted_text="Sehr geehrte Damen und Herren,\nhiermit kündige ich mein Zeitschriftenabonnement.",
    )

    artifacts = [art_po, art_ab, art_vacation, art_notes, art_unrelated_word]
    classified = classify_and_filter_artifacts("212074999", artifacts)
    by_name = {a.filename: a for a in classified}

    # PO & AB in arbitrary folders must be correctly identified
    assert by_name["Kundenauftrag_Westnetz.pdf"].document_role == "initial_po"
    assert by_name["Kundenauftrag_Westnetz.pdf"].is_in_scope is True
    assert by_name["Kundenauftrag_Westnetz.pdf"].detected_issuer == "Westnetz GmbH"

    assert by_name["SGB_Bestätigung.pdf"].document_role == "initial_ab"
    assert by_name["SGB_Bestätigung.pdf"].is_in_scope is True

    # Personal noise & meeting notes must be disqualified
    assert by_name["Urlaubsantrag_Sommer.docx"].document_role == "ignored_out_of_scope"
    assert by_name["Urlaubsantrag_Sommer.docx"].is_in_scope is False

    assert by_name["Meeting_Minutes_Weekly_Sync.docx"].document_role == "ignored_out_of_scope"
    assert by_name["Meeting_Minutes_Weekly_Sync.docx"].is_in_scope is False

    # Unrelated Word doc must NOT be classified as control_sheet
    assert by_name["Unrelated_Letter.docx"].document_role == "ignored_out_of_scope"
    assert by_name["Unrelated_Letter.docx"].is_in_scope is False


def test_infer_14_version_disambiguation_draft_vs_final() -> None:
    """TEST-INFER-14: Version disambiguation between Draft and Final versions."""
    ab_text_212074122 = MOCK_AB_TEXT.replace("212074266", "212074122")
    art_po_v1 = OrderDocumentArtifact(
        relative_path="Bestellung_v1.pdf",
        filename="Bestellung_v1.pdf",
        subfolder="",
        extracted_text=MOCK_PO_TEXT,
    )
    art_po_final = OrderDocumentArtifact(
        relative_path="Bestellung_final.pdf",
        filename="Bestellung_final.pdf",
        subfolder="",
        extracted_text=MOCK_PO_TEXT,
    )
    art_ab_draft = OrderDocumentArtifact(
        relative_path="AB_212074122_entwurf.pdf",
        filename="AB_212074122_entwurf.pdf",
        subfolder="",
        extracted_text=ab_text_212074122,
    )
    art_ab_final = OrderDocumentArtifact(
        relative_path="AB_212074122_unterschrieben.pdf",
        filename="AB_212074122_unterschrieben.pdf",
        subfolder="",
        extracted_text=ab_text_212074122,
    )

    artifacts = [art_po_v1, art_po_final, art_ab_draft, art_ab_final]
    classified = classify_and_filter_artifacts("212074122", artifacts)
    resolved = resolve_document_precedence(classified)

    # Final PO must supersede v1
    assert resolved.active_po_source == "Bestellung_final.pdf"
    assert any("Bestellung_v1.pdf" in s for s in resolved.superseded_sources)

    # Signed/final AB must supersede draft
    assert resolved.active_ab_source == "AB_212074122_unterschrieben.pdf"
    assert any("AB_212074122_entwurf.pdf" in s for s in resolved.superseded_sources)


def test_infer_15_search_fallback_when_order_folder_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """TEST-INFER-15: When the OneDrive folder search finds nothing, SharePoint search is the fallback."""
    import json
    from sgb_order_confirmation_agent.tools import m365_order_tool as m365
    from sgb_order_confirmation_agent.tools.m365_order_tool import _inspect_onedrive_order_folder_impl

    monkeypatch.setattr(m365, "_should_load_fixtures", lambda: False)

    def wrap(payload: Any) -> dict[str, Any]:
        return {"result": {"content": [{"text": json.dumps({"result": payload})}]}}

    sp_url = "https://x.sharepoint.com/sites/Vertrieb/Shared%20Documents/Orders/212074122/AB_212074122.pdf"

    class FakeClient:
        def invoke_tool(self, connector_name: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            if connector_name == "onedrive":
                return wrap({"results": [], "total": 0})  # no order folder in OneDrive
            assert connector_name == "sharepoint" and tool_name == "search_sharepoint"
            assert arguments["query"] == "212074122"
            return wrap({"results": [{"title": "AB_212074122", "url": sp_url, "entity_type": "file", "file_size": 1024}]})

    monkeypatch.setattr(m365, "_build_de_client", lambda token, policy=None: FakeClient())
    monkeypatch.setattr(m365, "_download_sharepoint_document_bytes", lambda client, item: b"%PDF-1.4 mock pdf bytes")
    monkeypatch.setattr(
        m365,
        "parse_document_bytes",
        lambda b, relative_path="": OrderDocumentArtifact(
            relative_path=relative_path,
            filename=relative_path,
            subfolder="",
            extracted_text="AUFTRAGSBESTÄTIGUNG 212074122 SGB Neumark",
        ),
    )

    data = json.loads(_inspect_onedrive_order_folder_impl("mock-token", "212074122"))

    assert data["sap_order_id"] == "212074122"
    assert len(data["artifacts"]) == 1
    art = data["artifacts"][0]
    assert art["filename"] == "AB_212074122.pdf"
    assert art["document_role"] == "initial_ab"


def test_infer_16_ablage_angebotsordner_exact_folder_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    """TEST-INFER-16: Exact folder resolution and document inference for offer/order in Ablage_Angebotsordner."""
    import json
    from sgb_order_confirmation_agent.tools.m365_order_tool import inspect_order_folder_documents_local

    monkeypatch.setenv("SGB_ORDER_LOAD_FIXTURES", "1")
    res_raw = inspect_order_folder_documents_local(
        sap_order_id="110013305",
        onedrive_root="Ablage_Angebotsordner",
    )
    res = json.loads(res_raw)
    assert res["sap_order_id"] == "110013305"
    assert "Ablage_Angebotsordner" in res["folder_path"]
    assert "Zuschlagserteilung_PO-OVAG-88219.pdf" in (res["active_po_source"] or "")
    assert len(res["artifacts"]) == 2

    roles = {a["filename"]: a["document_role"] for a in res["artifacts"]}
    assert roles["Zuschlagserteilung_PO-OVAG-88219.pdf"] == "initial_po"
    assert "SGB-Angebot_110013305.pdf" in roles


def test_infer_17_ablage_angebotsordner_prefix_project_matching(monkeypatch: pytest.MonkeyPatch) -> None:
    """TEST-INFER-17: Prefix project folder matching (e.g. 110013305-OVAG, 212074122-Westnetz)."""
    import json
    from sgb_order_confirmation_agent.tools.m365_order_tool import matches_order_folder, inspect_order_folder_documents_local
    from sgb_order_confirmation_agent.rules.corpus_fixtures import get_order_fixture

    monkeypatch.setenv("SGB_ORDER_LOAD_FIXTURES", "1")
    # Test matching heuristics
    assert matches_order_folder("110013305", "110013305") is True
    assert matches_order_folder("110013305-OVAG", "110013305") is True
    assert matches_order_folder("110013305_OVAG", "110013305") is True
    assert matches_order_folder("OVAG-110013305", "110013305") is True
    assert matches_order_folder("Project 110013305 Tender", "110013305") is True
    assert matches_order_folder("212074122-Westnetz", "212074122") is True
    assert matches_order_folder("999999-Unrelated", "110013305") is False

    # Test fixture resolution with prefix project folder name
    fix = get_order_fixture("110013305-OVAG")
    assert fix is not None
    assert fix["sap_order_id"] == "110013305"

    res_raw = inspect_order_folder_documents_local(
        sap_order_id="110013305-OVAG",
        onedrive_root="Ablage_Angebotsordner",
    )
    res = json.loads(res_raw)
    assert res["sap_order_id"] == "110013305-OVAG"
    assert "Zuschlagserteilung_PO-OVAG-88219.pdf" in (res["active_po_source"] or "")


def test_infer_18_sharepoint_server_relative_path_and_url_normalization() -> None:
    """TEST-INFER-18: SharePoint web URL and server-relative path normalization."""
    from sgb_order_confirmation_agent.tools.m365_order_tool import (
        _normalize_folder_input,
        _validate_onedrive_folder_path,
        PRIMARY_TARGET_SERVER_RELATIVE,
        PRIMARY_TARGET_WEB_URL,
    )

    sharepoint_url = (
        "https://sgbsmit-my.sharepoint.com/:f:/r/personal/grossa_sgb-trafo_de/Documents/AICircle/OC-Agent/Ablage_Angebotsordner"
        "?d=w48e04dac3a9042ba983571477283969d&csf=1&web=1&e=pqN8EY"
    )
    norm = _normalize_folder_input(sharepoint_url)
    assert norm == PRIMARY_TARGET_SERVER_RELATIVE

    # Validating the full URL should succeed and yield the normalized path
    validated_url = _validate_onedrive_folder_path(sharepoint_url)
    assert validated_url == PRIMARY_TARGET_SERVER_RELATIVE

    # Server-relative path starting with /
    rel = "/personal/grossa_sgb-trafo_de/Documents/AICircle/OC-Agent/Ablage_Angebotsordner"
    assert _normalize_folder_input(rel) == PRIMARY_TARGET_SERVER_RELATIVE
    assert _validate_onedrive_folder_path(rel) == PRIMARY_TARGET_SERVER_RELATIVE

    # Empty string should normalize to empty and be rejected by validate
    assert _normalize_folder_input("") == ""
    with pytest.raises(ValueError, match="Invalid OneDrive folder path"):
        _validate_onedrive_folder_path("")


def test_infer_19_policy_declares_ablage_angebotsordner_and_project_matching() -> None:
    """TEST-INFER-19: Policy YAML explicitly declares Ablage_Angebotsordner and project folder matching."""
    import yaml
    from pathlib import Path

    policy_file = (
        Path(__file__).resolve().parent.parent
        / "sgb_order_confirmation_agent"
        / "knowledge"
        / "dt_reconciliation_policy.yaml"
    )
    assert policy_file.exists(), f"Policy file not found at {policy_file}"

    with open(policy_file, "r", encoding="utf-8") as f:
        policy = yaml.safe_load(f)

    # Check primary source paths
    primary_paths = policy.get("primary_source_paths", [])
    assert any("Ablage_Angebotsordner" in p for p in primary_paths)
    assert any("grossa_sgb-trafo_de" in p for p in primary_paths)

    # Check target repository metadata
    target_repo = policy.get("target_repository", {})
    assert target_repo.get("name") == "Ablage_Angebotsordner"
    assert "grossa_sgb-trafo_de" in target_repo.get("server_relative_path", "")

    # Check project folder matching
    folder_matching = policy.get("project_folder_matching", {})
    assert folder_matching.get("enabled") is True
    assert "{id}-*" in folder_matching.get("patterns", [])






def test_llm_fallback_multimodal_vision(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test classify_document_llm_fallback uses raw_pdf_bytes and populates extracted_text."""
    from sgb_order_confirmation_agent.rules.document_classifier import classify_document_llm_fallback
    from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact
    from google.genai import types

    class MockResponse:
        text = '{"role": "initial_po", "sub_category": "customer_po", "confidence": 0.9, "extracted_text": "Vision OCR Output"}'

    class MockModels:
        def generate_content(self, model, contents, config):
            self.last_model = model
            self.last_contents = contents
            self.last_config = config
            return MockResponse()

    class MockClient:
        def __init__(self, **kwargs):
            self.models = MockModels()

    monkeypatch.setattr("google.genai.Client", MockClient)

    artifact = OrderDocumentArtifact(
        relative_path="scan.pdf",
        filename="scan.pdf",
        extracted_text="!$#%&",
        needs_multimodal_vision=True,
        extraction_status="BROKEN_CMAP_SUBSET_FONT",
        raw_pdf_bytes=b"fake-pdf-bytes",
    )

    res = classify_document_llm_fallback(artifact, "212000000")
    assert res is not None
    assert res.role == "initial_po"
    assert artifact.extracted_text == "Vision OCR Output"
    assert artifact.extraction_status == "OK"
    assert artifact.error_message is None

    # check serialization
    dump = artifact.model_dump()
    assert "raw_pdf_bytes" not in dump


def test_llm_fallback_multimodal_vision_null_text(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test classify_document_llm_fallback handles null extracted_text robustly."""
    from sgb_order_confirmation_agent.rules.document_classifier import classify_document_llm_fallback
    from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact

    class MockResponse:
        text = '{"role": "initial_po", "sub_category": "customer_po", "confidence": 0.9, "extracted_text": null}'

    class MockModels:
        def generate_content(self, model, contents, config):
            return MockResponse()

    class MockClient:
        def __init__(self, **kwargs):
            self.models = MockModels()

    monkeypatch.setattr("google.genai.Client", MockClient)

    artifact = OrderDocumentArtifact(
        relative_path="scan.pdf",
        filename="scan.pdf",
        extracted_text="!$#%&",
        needs_multimodal_vision=True,
        extraction_status="BROKEN_CMAP_SUBSET_FONT",
        raw_pdf_bytes=b"fake-pdf-bytes",
    )

    res = classify_document_llm_fallback(artifact, "212000000")
    assert res is not None
    assert res.role == "initial_po"
    assert artifact.extracted_text == "!$#%&"
    assert artifact.extraction_status == "BROKEN_CMAP_SUBSET_FONT"


def _vision_artifact():
    from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact

    return OrderDocumentArtifact(
        relative_path="scan.pdf",
        filename="scan.pdf",
        extracted_text="!$#%&",
        needs_multimodal_vision=True,
        extraction_status="BROKEN_CMAP_SUBSET_FONT",
        raw_pdf_bytes=b"fake-pdf-bytes",
    )


@pytest.mark.parametrize("response_text", ['{"role": "initial_po", "extracted_text": "cut o', None])
def test_llm_fallback_vision_clears_pdf_bytes_on_unusable_response(
    monkeypatch: pytest.MonkeyPatch, response_text: str | None
) -> None:
    from sgb_order_confirmation_agent.rules.document_classifier import classify_document_llm_fallback

    class MockResponse:
        text = response_text

    class MockModels:
        def generate_content(self, model, contents, config):
            return MockResponse()

    class MockClient:
        def __init__(self, **kwargs):
            self.models = MockModels()

    monkeypatch.setattr("google.genai.Client", MockClient)

    artifact = _vision_artifact()
    assert classify_document_llm_fallback(artifact, "212000000") is None
    assert artifact.raw_pdf_bytes is None
    assert artifact.extracted_text == "!$#%&"
    assert artifact.extraction_status == "BROKEN_CMAP_SUBSET_FONT"


def test_llm_fallback_vision_clears_pdf_bytes_when_model_call_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    from sgb_order_confirmation_agent.rules.document_classifier import classify_document_llm_fallback

    class MockModels:
        def generate_content(self, model, contents, config):
            raise RuntimeError("model unavailable")

    class MockClient:
        def __init__(self, **kwargs):
            self.models = MockModels()

    monkeypatch.setattr("google.genai.Client", MockClient)

    artifact = _vision_artifact()
    assert classify_document_llm_fallback(artifact, "212000000") is None
    assert artifact.raw_pdf_bytes is None


def test_report_link_is_signed_as_the_signer_service_account(monkeypatch: pytest.MonkeyPatch) -> None:
    """The Agent Identity has no service account to sign with, so the link is signed as GCS_REPORT_SIGNER_SA."""
    from unittest.mock import MagicMock

    import google.auth

    from sgb_order_confirmation_agent.tools import reconcile_order_tool as tool

    creds = MagicMock(token="tok")
    monkeypatch.setattr(google.auth, "default", lambda *a, **k: (creds, "p"))
    blob = MagicMock()
    blob.generate_signed_url.return_value = "https://storage.googleapis.com/b/o?X-Goog-Signature=abc"

    monkeypatch.setenv("GCS_REPORT_SIGNER_SA", "signer@p.iam.gserviceaccount.com")
    assert "X-Goog-Signature" in tool._gcs_report_link(blob, "b", "orders/1/Prüfbericht 1.pdf")
    kwargs = blob.generate_signed_url.call_args.kwargs
    assert kwargs["service_account_email"] == "signer@p.iam.gserviceaccount.com"
    assert kwargs["access_token"] == "tok" and kwargs["version"] == "v4"

    blob.generate_signed_url.side_effect = Exception("signBlob denied")
    assert tool._gcs_report_link(blob, "b", "orders/1/x.pdf") == "https://storage.cloud.google.com/b/orders/1/x.pdf"

    monkeypatch.delenv("GCS_REPORT_SIGNER_SA")
    assert tool._gcs_report_link(blob, "b", "orders/1/x.pdf").startswith("https://storage.cloud.google.com/")
