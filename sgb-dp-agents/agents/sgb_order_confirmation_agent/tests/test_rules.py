"""Unit tests for deterministic DT order confirmation rules (`rules/`)."""

from __future__ import annotations

import json
import re

from sgb_order_confirmation_agent.rules import (
    ExtractedOrderHeader,
    ExtractedOrderPosition,
    OrderDocumentArtifact,
    classify_and_filter_artifacts,
    load_reconciliation_policy,
    reconcile_order_package,
    resolve_document_precedence,
)
from sgb_order_confirmation_agent.rules.reconciliation_engine import (
    match_positions_bipartite,
    parse_iso_calendar_week,
)
from sgb_order_confirmation_agent.tools.reconcile_order_tool import reconcile_order_confirmation


def test_policy_loaded_and_complete() -> None:
    policy = load_reconciliation_policy()
    assert policy["business_unit"] == "DT"
    assert policy["tolerances"]["weight_tolerance_pct"] == 10.0
    assert policy["tolerances"]["dimension_tolerance_pct"] == 10.0
    assert policy["tolerances"]["price_tolerance_eur"] == 0.0
    assert policy["tolerances"]["quantity_tolerance"] == 0
    assert "CONTAMINATION_QUARANTINED" in policy["escalation_categories"]
    assert "SGB_BASELINE_ALLOWED" in policy["escalation_categories"]


def test_parse_iso_calendar_week() -> None:
    assert parse_iso_calendar_week("KW 38/2026") == (2026, 38)
    assert parse_iso_calendar_week("28.KW 2026") == (2026, 28)
    assert parse_iso_calendar_week("W21.26") == (2026, 21)
    assert parse_iso_calendar_week("15.09.2026") == (2026, 38)
    assert parse_iso_calendar_week("09.06.2026") == (2026, 24)
    assert parse_iso_calendar_week("") is None


def test_contamination_guard_quarantines_foreign_files_and_locks() -> None:
    raw = [
        OrderDocumentArtifact(
            relative_path="~$ersicht.docx",
            filename="~$ersicht.docx",
            subfolder="",
            extracted_text="",
        ),
        OrderDocumentArtifact(
            relative_path="05_Lieferscheine und Rechnungen/281134329.pdf",
            filename="281134329.pdf",
            subfolder="05_Lieferscheine und Rechnungen",
            extracted_text="Rechnung 281134329 zu SGB Auftrag 212074267",
        ),
        OrderDocumentArtifact(
            relative_path="AB_212073561.pdf",
            filename="AB_212073561.pdf",
            subfolder="",
            extracted_text="Auftragsbestätigung 212073561 Ihre Bestellung BES385510",
        ),
        OrderDocumentArtifact(
            relative_path="02_Werksaufträge/212074266+10_Rev1.pdf",
            filename="212074266+10_Rev1.pdf",
            subfolder="02_Werksaufträge",
            extracted_text="Werksauftrag 212074266",
        ),
        OrderDocumentArtifact(
            relative_path="03_Auftragsbestätigung/AB_212074266.pdf",
            filename="AB_212074266.pdf",
            subfolder="03_Auftragsbestätigung",
            extracted_text="Auftragsbestätigung 212074266",
        ),
    ]
    classified = classify_and_filter_artifacts("212074266", raw)
    by_path = {a.relative_path: a for a in classified}

    assert by_path["~$ersicht.docx"].document_role == "quarantined_temp_lock"
    assert by_path["~$ersicht.docx"].is_quarantined is True

    assert by_path["05_Lieferscheine und Rechnungen/281134329.pdf"].document_role == "quarantined_foreign"
    assert by_path["05_Lieferscheine und Rechnungen/281134329.pdf"].is_quarantined is True
    assert "212074267" in (by_path["05_Lieferscheine und Rechnungen/281134329.pdf"].quarantine_reason or "")

    assert by_path["AB_212073561.pdf"].document_role == "quarantined_foreign"
    assert by_path["AB_212073561.pdf"].is_quarantined is True

    assert by_path["02_Werksaufträge/212074266+10_Rev1.pdf"].document_role == "ignored_out_of_scope"
    assert by_path["02_Werksaufträge/212074266+10_Rev1.pdf"].is_in_scope is False
    assert by_path["02_Werksaufträge/212074266+10_Rev1.pdf"].is_quarantined is False

    assert by_path["03_Auftragsbestätigung/AB_212074266.pdf"].document_role == "initial_ab"
    assert by_path["03_Auftragsbestätigung/AB_212074266.pdf"].is_in_scope is True


def test_precedence_resolver_supersedes_ab_and_filters_storno() -> None:
    artifacts = [
        OrderDocumentArtifact(
            relative_path="01_Bestellung/Bestellung - UESA - BES385510.pdf",
            filename="Bestellung - UESA - BES385510.pdf",
            subfolder="01_Bestellung",
            document_role="initial_po",
            is_in_scope=True,
        ),
        OrderDocumentArtifact(
            relative_path="01_Bestellung/Bestelländerung - UESA - BES385510.pdf",
            filename="Bestelländerung - UESA - BES385510.pdf",
            subfolder="01_Bestellung",
            document_role="po_amendment",
            is_in_scope=True,
        ),
        OrderDocumentArtifact(
            relative_path="03_Auftragsbestätigung/AB_212073561.pdf",
            filename="AB_212073561.pdf",
            subfolder="03_Auftragsbestätigung",
            document_role="initial_ab",
            is_in_scope=True,
        ),
        OrderDocumentArtifact(
            relative_path="03_Auftragsbestätigung/Änderung zur AB_212073561.pdf",
            filename="Änderung zur AB_212073561.pdf",
            subfolder="03_Auftragsbestätigung",
            document_role="ab_amendment",
            is_in_scope=True,
        ),
    ]
    amended_ab = ExtractedOrderHeader(
        sap_order_id="212073561",
        customer_name="UESA GmbH",
        customer_po_number="BES385510",
        source_filename="03_Auftragsbestätigung/Änderung zur AB_212073561.pdf",
        positions=[
            ExtractedOrderPosition(
                position_number="10",
                description="STORNO - Drehstrom-Öl-Verteilungstransformator 800 kVA",
                power_kva=800,
                quantity=1,
                unit_price_eur=0.0,
                total_price_eur=0.0,
                is_storno=True,
            ),
            ExtractedOrderPosition(
                position_number="20",
                description="Drehstrom-Öl-Verteilungstransformator 630 kVA",
                enr_code="VE171627",
                power_kva=630,
                quantity=1,
                unit_price_eur=16920.0,
                total_price_eur=16920.0,
                delivery_calendar_week="KW 24/2026",
            ),
        ],
    )
    resolved = resolve_document_precedence(artifacts=artifacts, ab_header=amended_ab)
    assert resolved.active_ab_source == "03_Auftragsbestätigung/Änderung zur AB_212073561.pdf"
    assert any("AB_212073561.pdf" in s for s in resolved.superseded_sources)
    assert len(resolved.storno_positions) == 1
    assert "Pos. 10" in resolved.storno_positions[0]
    assert resolved.effective_ab is not None
    assert len(resolved.effective_ab.positions) == 1
    assert resolved.effective_ab.positions[0].position_number == "20"
    assert resolved.effective_ab.positions[0].power_kva == 630


def test_consolidated_position_matching_212074122() -> None:
    po = ExtractedOrderHeader(
        sap_order_id="212074122",
        customer_name="Nord-Hafen Logistik GmbH",
        customer_po_number="PO-45009002",
        positions=[
            ExtractedOrderPosition(
                position_number="10",
                description="Drehstrom-Verteilungstransformator 630 kVA",
                enr_code="VEBFAA26",
                power_kva=630,
                quantity=1,
                unit_price_eur=12250.00,
                total_price_eur=12250.00,
                delivery_calendar_week="KW 24/2026",
            ),
            ExtractedOrderPosition(
                position_number="20",
                description="Befüllung mit synthetischem Ester (Midel 7131)",
                quantity=1,
                unit_price_eur=550.00,
                total_price_eur=550.00,
                is_accessory_or_fluid=True,
            ),
        ],
    )
    ab = ExtractedOrderHeader(
        sap_order_id="212074122",
        customer_name="Nord-Hafen Logistik GmbH",
        customer_po_number="PO-45009002",
        terms_and_conditions=["Orgalime S 2014", "CBAM"],
        positions=[
            ExtractedOrderPosition(
                position_number="10",
                description="Drehstrom-Verteilungstransformator 630 kVA inkl. Ester-Befüllung",
                enr_code="VEBFAA26",
                power_kva=630,
                quantity=1,
                unit_price_eur=12800.00,
                total_price_eur=12800.00,
                delivery_calendar_week="24.KW 2026",
            )
        ],
    )
    report = reconcile_order_package("212074122", po, ab)
    assert report.overall_status == "GREEN"
    categories = {f.category for f in report.findings}
    assert "MATCH" in categories
    assert "SGB_BASELINE_ALLOWED" in categories
    assert "RED" not in {f.severity for f in report.findings}


def test_bipartite_matching_ignores_line_number_mismatch() -> None:
    po_positions = [
        ExtractedOrderPosition(position_number="1", description="Trafo 400 kVA", enr_code="VEB100", power_kva=400),
        ExtractedOrderPosition(position_number="2", description="Trafo 1000 kVA", enr_code="VEB999", power_kva=1000),
    ]
    ab_positions = [
        ExtractedOrderPosition(position_number="10", description="Trafo 1000 kVA", enr_code="VEB999", power_kva=1000),
        ExtractedOrderPosition(position_number="20", description="Trafo 400 kVA", enr_code="VEB100", power_kva=400),
    ]
    pairs, unmatched_po, unmatched_ab = match_positions_bipartite(po_positions, ab_positions)
    assert not unmatched_po
    assert not unmatched_ab
    pair_map = {p.position_number: a.position_number for p, a in pairs}
    assert pair_map == {"2": "10", "1": "20"}


def test_weight_tolerance_and_battle_of_forms_yellow() -> None:
    po = ExtractedOrderHeader(
        sap_order_id="212074078",
        customer_name="EWR Netz GmbH",
        customer_po_number="45009988",
        terms_and_conditions=["Allgemeine Einkaufsbedingungen (AEB) der EWR Netz GmbH"],
        positions=[
            ExtractedOrderPosition(
                position_number="10",
                description="Trafo 630 kVA",
                power_kva=630,
                quantity=1,
                total_price_eur=15200.0,
                weight_kg=2000.0,
                delivery_date_raw="15.09.2026",
            )
        ],
    )
    ab = ExtractedOrderHeader(
        sap_order_id="212074078",
        customer_name="EWR Netz GmbH",
        customer_po_number="45009988",
        terms_and_conditions=["Orgalime S 2014", "CBAM"],
        positions=[
            ExtractedOrderPosition(
                position_number="10",
                description="Trafo 630 kVA",
                power_kva=630,
                quantity=1,
                total_price_eur=15200.0,
                weight_kg=2120.0,  # +6.0% within ±10% tolerance
                delivery_calendar_week="KW 38/2026",
            )
        ],
    )
    payload_str = json.dumps(
        {
            "sap_order_id": "212074078",
            "po_header": po.model_dump(),
            "ab_header": ab.model_dump(),
        }
    )
    out = json.loads(reconcile_order_confirmation(payload_str))
    assert out["overall_status"] == "YELLOW"
    cats = {f["category"] for f in out["findings"]}
    assert "WITHIN_TOLERANCE" in cats
    assert "LEGAL_BATTLE_OF_FORMS" in cats


def test_path_traversal_rejected_in_m365_tools() -> None:
    import pytest
    from sgb_order_confirmation_agent.tools.m365_order_tool import (
        inspect_order_folder_documents,
        inspect_order_folder_documents_local,
        list_onedrive_order_folders,
        list_onedrive_order_folders_local,
    )

    for bad_order_id in ("../../etc", "../212073800", "212073800/../../secret", "212073800\\..\\secret", ""):
        with pytest.raises(ValueError, match="Invalid sap_order_id"):
            inspect_order_folder_documents(sap_order_id=bad_order_id)
        with pytest.raises(ValueError, match="Invalid sap_order_id"):
            inspect_order_folder_documents_local(sap_order_id=bad_order_id)

    for bad_folder in ("../../etc", "OC_Sales_Tino_DT_Data/../../etc", "C:\\Windows"):
        with pytest.raises(ValueError, match="Invalid OneDrive folder path"):
            list_onedrive_order_folders(root_folder=bad_folder)
        with pytest.raises(ValueError, match="Invalid OneDrive folder path"):
            list_onedrive_order_folders_local(root_folder=bad_folder)

    # The model sometimes passes an empty root: fall back to the default instead of crashing the turn.
    assert '"status"' in list_onedrive_order_folders_local(root_folder="") or '"items"' in list_onedrive_order_folders_local(root_folder="")


def test_root_agent_uses_gemini_with_delegated_user_credentials() -> None:
    from types import SimpleNamespace
    from google.adk.models.google_llm import Gemini
    from sgb_agent_auth import DelegatedUserCredentials
    from sgb_order_confirmation_agent.agent import _ADK_LOCAL_DEV, root_agent
    from sgb_order_confirmation_agent.tools.m365_order_tool import _resolve_ge_token

    assert isinstance(root_agent.model, Gemini)
    assert root_agent.model.model == "gemini-3.8-flash"
    if not _ADK_LOCAL_DEV:
        assert root_agent.model.client_kwargs is not None
        assert isinstance(root_agent.model.client_kwargs.get("credentials"), DelegatedUserCredentials)

    ctx = SimpleNamespace(state={"temp:sgb-ge-user-auth": {"access_token": "ya29.test-delegated-token"}})
    assert _resolve_ge_token(ctx) == "ya29.test-delegated-token"  # type: ignore[arg-type]


def test_sgb_theme_html_report_and_artifact_generation(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("SGB_ORDER_ARTIFACT_DIR", str(tmp_path))
    po = ExtractedOrderHeader(
        sap_order_id="212074122",
        customer_name="Stadtwerke Radolfzell GmbH",
        customer_po_number="CS.BE 252117",
        positions=[
            ExtractedOrderPosition(
                position_number="10",
                description="DNTML 160 H/20",
                power_kva=160.0,
                quantity=1.0,
                total_price_eur=11941.75,
                delivery_calendar_week="KW 20/2026",
            )
        ],
    )
    ab = ExtractedOrderHeader(
        sap_order_id="212074122",
        customer_name="Stadtwerke Radolfzell GmbH",
        customer_po_number="CS.BE 252117",
        positions=[
            ExtractedOrderPosition(
                position_number="10",
                description="DNTML 160 H/20",
                power_kva=160.0,
                quantity=1.0,
                total_price_eur=11941.75,
                delivery_calendar_week="Woche 20.2026",
            )
        ],
    )
    payload_str = json.dumps(
        {
            "sap_order_id": "212074122",
            "po_header": po.model_dump(),
            "ab_header": ab.model_dump(),
        }
    )
    from sgb_order_confirmation_agent.rules.reconciliation_engine import reconcile_order_package
    report = reconcile_order_package("212074122", po, ab)
    assert "<!DOCTYPE html>" in report.html_report_de
    assert "#004899" in report.html_report_de
    assert "#EB6209" in report.html_report_de
    assert "SGB-SMIT" in report.html_report_de
    assert "Stadtwerke Radolfzell GmbH" in report.html_report_de

    out = json.loads(reconcile_order_confirmation(payload_str))
    assert "local_pdf_artifact" in out["artifact_paths"]
    assert "local_html_artifact" not in out["artifact_paths"]
    pdf = (tmp_path / "00_Prüfbericht_212074122.pdf").read_bytes()
    assert pdf.startswith(b"%PDF")
    assert not (tmp_path / "00_Prüfbericht_212074122.html").exists()


_GERMAN_MARKERS = (
    "Abweich", "Bestellung", "Auftrag", "Zahlungs", "Lieferung", "Liefer", "stimmt", "Keine ", "Nennleistung",
    "Preis ", "Gewicht", "Menge", "Stk", "Tage", "Monate", "Prüf", "erforderlich", "Fremdbeleg", "Klärung",
    "korrigieren", "Kunde ", "Toleranz überschreit", "innerhalb",
)


def test_english_report_has_no_german_finding_text(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("SGB_ORDER_ARTIFACT_DIR", str(tmp_path))

    def header(payment: str, price: float, kw: str, power: float) -> ExtractedOrderHeader:
        return ExtractedOrderHeader(
            sap_order_id="212074122",
            customer_name="Stadtwerke Radolfzell GmbH",
            customer_po_number="CS.BE 252117",
            payment_terms=payment,
            incoterms="DAP Halle 3",
            warranty_months=24,
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="DNTML 160 H/20",
                    power_kva=power,
                    quantity=1.0,
                    total_price_eur=price,
                    delivery_calendar_week=kw,
                    weight_kg=1000.0,
                )
            ],
        )

    po = header("30 Tage netto", 11941.75, "KW 20/2026", 160.0)
    ab = header("21 Tage netto", 12000.0, "KW 22/2026", 250.0)
    payload = {"sap_order_id": "212074122", "po_header": po.model_dump(), "ab_header": ab.model_dump()}

    en = json.loads(reconcile_order_confirmation(json.dumps({**payload, "language": "en"})))
    de = json.loads(reconcile_order_confirmation(json.dumps(payload)))

    assert en["language"] == "en" and de["language"] == "de"
    assert "Review report" in en["markdown_report_de"]
    assert "Prüfbericht" in de["markdown_report_de"]
    assert "Payment terms" in en["markdown_report_de"]
    # File paths and names stay as they are on disk; only the report prose must be English.
    prose = re.sub(r"`[^`]*`|\S*/\S*", "", en["markdown_report_de"])
    leftovers = [m for m in _GERMAN_MARKERS if m in prose]
    assert not leftovers, f"German text left in English report: {leftovers}\n{en['markdown_report_de']}"
    assert (tmp_path / "00_Review_Report_212074122.pdf").read_bytes().startswith(b"%PDF")
    assert (tmp_path / "00_Prüfbericht_212074122.pdf").read_bytes().startswith(b"%PDF")


def test_price_escalation_is_detected_from_documents_not_from_model_json(monkeypatch) -> None:
    monkeypatch.setenv("SGB_ORDER_LOAD_FIXTURES", "1")  # demo fixture documents carry the clause text
    from sgb_order_confirmation_agent.rules.escalation import find_price_escalation_clause

    assert find_price_escalation_clause("Zahlungsbedingungen: 10 Tage\nPreisgleitung nach Kupfer/FE-Basis") == (
        "Preisgleitung nach Kupfer/FE-Basis"
    )
    assert find_price_escalation_clause("Rohstoffpreisgleitklausel gilt") is not None
    assert find_price_escalation_clause("Festpreis, 30 Tage netto") is None

    # The model's JSON carries positions but no clause and no raw_artifacts (the failing eval case).
    def pos(price: float, number: str) -> dict:
        return {
            "position_number": number, "description": "2 Stk Verteilungstransformatoren 630 kVA",
            "power_kva": 630.0, "quantity": 2.0, "total_price_eur": price, "delivery_calendar_week": "KW 25/2026",
        }

    payload = {
        "sap_order_id": "212073800",
        "po_header": {"payment_terms": "30 Tage netto", "positions": [pos(41200.0, "1")]},
        "ab_header": {"payment_terms": "10 Tage netto", "positions": [pos(46800.0, "10")]},
    }
    out = json.loads(reconcile_order_confirmation(json.dumps(payload)))
    price = [f for f in out["findings"] if "Preisabweichung" in f["field_or_position"]]
    assert price and price[0]["category"] == "SALES_CLARIFICATION_REQUIRED"
    pay = [f for f in out["findings"] if f["field_or_position"] == "Zahlungsbedingungen"]
    assert pay and pay[0]["category"] == "SAP_CORRECTION_REQUIRED"

    # Hint copied from the inspect result works for an order without fixture documents.
    payload["sap_order_id"] = "299999999"
    payload["po_header"]["sap_order_id"] = payload["ab_header"]["sap_order_id"] = "299999999"
    no_hint = json.loads(reconcile_order_confirmation(json.dumps(payload)))
    assert [f for f in no_hint["findings"] if "Preisabweichung" in f["field_or_position"]][0][
        "category"
    ] == "SAP_CORRECTION_REQUIRED"
    payload["detected_price_escalation"] = {"po": "Preisgleitung", "ab": None}
    with_hint = json.loads(reconcile_order_confirmation(json.dumps(payload)))
    assert [f for f in with_hint["findings"] if "Preisabweichung" in f["field_or_position"]][0][
        "category"
    ] == "SALES_CLARIFICATION_REQUIRED"


def test_deployed_agent_never_overlays_demo_fixtures_on_real_orders(monkeypatch) -> None:
    monkeypatch.delenv("SGB_ORDER_LOAD_FIXTURES", raising=False)
    monkeypatch.delenv("ADK_LOCAL_DEV", raising=False)
    po = ExtractedOrderHeader(
        sap_order_id="212074122",
        customer_po_number="CS.BE 252117",
        positions=[
            ExtractedOrderPosition(position_number="10", description="DNTML 160 H/20", quantity=1.0, total_price_eur=11941.75)
        ],
    )
    out = json.loads(
        reconcile_order_confirmation(
            json.dumps({"sap_order_id": "212074122", "po_header": po.model_dump(), "ab_header": po.model_dump()})
        )
    )
    assert out["quarantined_files"] == []
    assert "PO-45009002" not in json.dumps(out)
    assert out["overall_status"] == "GREEN"


def test_classification_runs_concurrently_and_keeps_order(monkeypatch) -> None:
    import threading
    import time

    from sgb_order_confirmation_agent.rules import document_classifier as dc
    from sgb_order_confirmation_agent.rules.contamination_guard import classify_and_filter_artifacts
    from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact

    active = 0
    peak = 0
    lock = threading.Lock()

    def slow_llm(artifact, target_id):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.05)
        with lock:
            active -= 1
        return None

    monkeypatch.setattr(dc, "classify_document_llm_fallback", slow_llm)
    arts = [
        OrderDocumentArtifact(relative_path=f"x/unklar_{i}.xlsx", filename=f"unklar_{i}.xlsx", subfolder="x", extracted_text="")
        for i in range(12)
    ]
    out = classify_and_filter_artifacts("212073800", arts)
    assert [a.filename for a in out] == [a.filename for a in arts]
    assert peak > 1


def test_llm_fallback_calls_are_capped_per_run(monkeypatch) -> None:
    from sgb_order_confirmation_agent.rules import contamination_guard as cg
    from sgb_order_confirmation_agent.rules import document_classifier as dc
    from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact

    calls: list[str] = []
    monkeypatch.setattr(dc, "classify_document_llm_fallback", lambda a, t: calls.append(a.filename))
    arts = [
        OrderDocumentArtifact(relative_path=f"x/unklar_{i}.xlsx", filename=f"unklar_{i}.xlsx", subfolder="x", extracted_text="")
        for i in range(40)
    ]
    out = cg.classify_and_filter_artifacts("212073800", arts)
    assert len(out) == 40
    assert len(calls) == cg._MAX_LLM_FALLBACKS_PER_RUN


def test_report_sections_are_numbered_sequentially_and_list_unreadable_files() -> None:
    from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact
    from sgb_order_confirmation_agent.rules.reconciliation_engine import reconcile_order_package

    po = ExtractedOrderHeader(
        sap_order_id="110013369",
        customer_name="FairNetz GmbH",
        customer_po_number="4500143189",
        positions=[ExtractedOrderPosition(position_number="10", description="DOTR 50000/110", quantity=2.0)],
    )
    artifacts = [
        OrderDocumentArtifact(relative_path="Zuschlag.pdf", filename="Zuschlag.pdf", document_role="initial_po"),
        OrderDocumentArtifact(
            relative_path="020/Technische Daten.xlsx",
            filename="Technische Daten.xlsx",
            is_in_scope=False,
            extraction_status="BINARY_UNREADABLE",
        ),
        OrderDocumentArtifact(relative_path="030/Angebot.pdf", filename="Angebot.pdf", is_in_scope=False),
    ]
    report = reconcile_order_package("110013369", po, ExtractedOrderHeader(), raw_artifacts=artifacts)

    md = report.markdown_report_de
    headings = re.findall(r"^## (\d+)\. ", md, flags=re.MULTILINE)
    assert headings == [str(i) for i in range(1, len(headings) + 1)], md  # no gap like "5., 6." alone
    assert "Dokumentenbasis & Lesbarkeit" in md
    assert "Technische Daten.xlsx (BINARY_UNREADABLE)" in md
    assert report.documents_out_of_scope_count >= 1


def test_quarantine_survives_when_model_relays_artifacts_without_text() -> None:
    """Eval case 212074266: the model drops `extracted_text` when relaying raw_artifacts to reconcile."""
    payload = {
        "sap_order_id": "212074266",
        "po_header": {
            "sap_order_id": "212074266",
            "customer_po_number": "PO-45009003",
            "positions": [{"position_number": "10", "description": "DTTHNG 1000 kVA", "power_kva": 1000.0,
                           "quantity": 1.0, "unit_price_eur": 28500.0, "total_price_eur": 28500.0,
                           "delivery_calendar_week": "KW 25/2026"}],
        },
        "ab_header": {
            "sap_order_id": "212074266",
            "customer_po_number": "PO-45009003",
            "positions": [{"position_number": "10", "description": "DTTHNG 1000 kVA", "power_kva": 1000.0,
                           "quantity": 1.0, "unit_price_eur": 28500.0, "total_price_eur": 28500.0,
                           "delivery_calendar_week": "KW 25/2026"}],
        },
        "raw_artifacts": [
            {"relative_path": "01_Bestellung/Bestellung_PO-45009003.pdf", "filename": "Bestellung_PO-45009003.pdf",
             "subfolder": "01_Bestellung", "document_role": "initial_po", "sub_category": "customer_po"},
            {"relative_path": "05_Lieferscheine und Rechnungen/281134329.pdf", "filename": "281134329.pdf",
             "subfolder": "05_Lieferscheine und Rechnungen", "document_role": "quarantined_foreign",
             "sub_category": "generic_document", "is_in_scope": False, "is_quarantined": True,
             "quarantine_reason": "Fremdbeleg isoliert: Verweist auf fremden SAP-Auftrag 212074267 (Ziel: 212074266)."},
        ],
    }
    report = json.loads(reconcile_order_confirmation(json.dumps(payload)))
    assert report["overall_status"] == "RED"
    assert any(f["category"] == "CONTAMINATION_QUARANTINED" for f in report["findings"])
    assert "212074267" in report["markdown_report_de"]


def test_readability_summary_names_every_unreadable_file_with_reason() -> None:
    from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact
    from sgb_order_confirmation_agent.rules.readability import readability_summary, unreadable_entries

    arts = [
        OrderDocumentArtifact(relative_path="a.pdf", filename="a.pdf"),
        OrderDocumentArtifact(
            relative_path="big.pdf",
            filename="big.pdf",
            extraction_status="SCANNED_IMAGE_ONLY",
            error_message="Datei zu groß für den Inline-Download (26 MB, Limit 10 MB)",
        ),
        OrderDocumentArtifact(relative_path="x.zip", filename="x.zip", extraction_status="BINARY_UNREADABLE"),
        OrderDocumentArtifact(
            relative_path="~$lock.docx",
            filename="~$lock.docx",
            document_role="quarantined_temp_lock",
            extraction_status="BINARY_UNREADABLE",
        ),
    ]
    summary = readability_summary(arts)
    assert summary["files_total"] == 3  # lock file is noise
    assert summary["files_unreadable"] == 2 and not summary["all_files_readable"]
    assert {u["path"] for u in summary["unreadable_files"]} == {"big.pdf", "x.zip"}
    entries = unreadable_entries(arts)
    assert any("big.pdf (SCANNED_IMAGE_ONLY) – Datei zu groß" in e for e in entries)
    assert all("lock" not in e for e in entries)


def test_missing_ab_is_never_reported_green_and_translates() -> None:
    from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact
    from sgb_order_confirmation_agent.rules.reconciliation_engine import reconcile_order_package

    arts = [OrderDocumentArtifact(relative_path="Zuschlag.pdf", filename="Zuschlag.pdf", document_role="initial_po")]
    for lang, needle in (("de", "Keine Auftragsbestätigung im Ordner"), ("en", "No order confirmation in the folder")):
        report = reconcile_order_package(
            "110013369", ExtractedOrderHeader(sap_order_id="110013369"), ExtractedOrderHeader(),
            raw_artifacts=arts, language=lang,
        )
        assert report.overall_status == "YELLOW"
        assert needle in report.markdown_report_de
    assert "Keine Auftragsbestätigung" not in report.markdown_report_de  # English report is fully translated


def test_files_beyond_the_ai_check_limit_are_listed_in_the_report(monkeypatch) -> None:
    from sgb_order_confirmation_agent.rules import contamination_guard as cg
    from sgb_order_confirmation_agent.rules.models import ClassificationResult, OrderDocumentArtifact
    from sgb_order_confirmation_agent.rules.reconciliation_engine import reconcile_order_package

    monkeypatch.setattr(cg, "_MAX_LLM_FALLBACKS_PER_RUN", 1)

    def _fake_infer(art, target_order_id, expected_customer_po=None, llm_allowed=None):
        if llm_allowed is not None:
            llm_allowed()  # every file asks for a model check; only the first gets one
        return ClassificationResult(
            role="initial_po", sub_category="customer_po", confidence=0.5, inference_method="rule_filename_heuristic"
        )

    monkeypatch.setattr("sgb_order_confirmation_agent.rules.document_classifier.infer_document_role", _fake_infer)
    arts = [OrderDocumentArtifact(relative_path=f"{i}.pdf", filename=f"{i}.pdf") for i in range(3)]
    report = reconcile_order_package("110013369", ExtractedOrderHeader(), ExtractedOrderHeader(), raw_artifacts=arts)
    assert len(report.classification_capped_files) == 2
    assert "KI-Limit" in report.markdown_report_de
    english = reconcile_order_package(
        "110013369", ExtractedOrderHeader(), ExtractedOrderHeader(), raw_artifacts=arts, language="en"
    )
    assert "AI check limit" in english.markdown_report_de and "KI-Limit" not in english.markdown_report_de

def test_electrical_parameters_reconciliation() -> None:
    from sgb_order_confirmation_agent.rules.reconciliation_engine import _compare_position_pair
    from sgb_order_confirmation_agent.rules.models import ExtractedOrderPosition, ExtractedOrderHeader

    po = ExtractedOrderPosition(
        position_number="10",
        primary_voltage_kv=20.0,
        secondary_voltage_v=400.0,
        vector_group="Dyn 5",
        uk_percent=4.0
    )
    ab = ExtractedOrderPosition(
        position_number="10",
        primary_voltage_kv=20.0,
        secondary_voltage_v=400.0,
        vector_group="Dyn5",
        uk_percent=4.0
    )
    po_h = ExtractedOrderHeader()
    ab_h = ExtractedOrderHeader()
    policy = {"tolerances": {}}

    findings = _compare_position_pair(po, ab, po_h, ab_h, policy)

    # GREEN matches
    green_count = 0
    for f in findings:
        if "Oberspannung" in f.field_or_position or "Unterspannung" in f.field_or_position or "Schaltgruppe" in f.field_or_position or "Kurzschlussspannung" in f.field_or_position:
            assert f.severity == "GREEN"
            assert f.category == "MATCH"
            green_count += 1
    assert green_count == 4

    # RED mismatches
    ab.primary_voltage_kv = 10.0
    ab.secondary_voltage_v = 420.0
    ab.vector_group = "Yzn5"
    ab.uk_percent = 6.0

    findings2 = _compare_position_pair(po, ab, po_h, ab_h, policy)

    red_count = 0
    for f in findings2:
        if "Oberspannung" in f.field_or_position or "Unterspannung" in f.field_or_position or "Schaltgruppe" in f.field_or_position or "Kurzschlussspannung" in f.field_or_position:
            assert f.severity == "RED"
            assert f.category == "SAP_CORRECTION_REQUIRED"
            red_count += 1
    assert red_count == 4

    # None case guard
    ab.primary_voltage_kv = None
    ab.secondary_voltage_v = None
    ab.vector_group = None
    ab.uk_percent = None
    findings_none = _compare_position_pair(po, ab, po_h, ab_h, policy)
    none_count = 0
    for f in findings_none:
        if "Oberspannung" in f.field_or_position or "Unterspannung" in f.field_or_position or "Schaltgruppe" in f.field_or_position or "Kurzschlussspannung" in f.field_or_position:
            none_count += 1
    assert none_count == 0


def test_electrical_findings_translate_fully_to_english() -> None:
    from sgb_order_confirmation_agent.rules.i18n import translate
    from sgb_order_confirmation_agent.rules.models import ExtractedOrderHeader, ExtractedOrderPosition
    from sgb_order_confirmation_agent.rules.reconciliation_engine import _compare_position_pair

    po = ExtractedOrderPosition(
        position_number="10",
        primary_voltage_kv=20.0,
        secondary_voltage_v=400.0,
        vector_group="Dyn5",
        uk_percent=4.0,
    )
    ab_match = po.model_copy()
    ab_diff = po.model_copy(
        update={"primary_voltage_kv": 10.0, "secondary_voltage_v": 420.0, "vector_group": "Yzn5", "uk_percent": 6.0}
    )
    german = (
        "Oberspannung", "Unterspannung", "Schaltgruppe", "Kurzschlussspannung",
        "Transformator", "weicht", "stimmt", "überein", "prüfen", "Keine Aktion",
    )
    for ab in (ab_match, ab_diff):
        findings = _compare_position_pair(po, ab, ExtractedOrderHeader(), ExtractedOrderHeader(), {"tolerances": {}})
        electrical = [f for f in findings if "(kV)" in f.field_or_position or "(V)" in f.field_or_position
                      or "Schaltgruppe" in f.field_or_position or "(uk %)" in f.field_or_position]
        assert len(electrical) == 4
        for f in electrical:
            for text in (f.field_or_position, f.explanation_de, f.recommended_action_de):
                english = translate(text, "en")
                assert not any(word in english for word in german), english
