"""A review that could not read or compare anything must never pass as GREEN or claim readable files."""

from __future__ import annotations

import json

import pytest

from sgb_order_confirmation_agent.rules import resolve_document_precedence
from sgb_order_confirmation_agent.rules.models import (
    ExtractedOrderHeader,
    ExtractedOrderPosition,
    OrderDocumentArtifact,
)
from sgb_order_confirmation_agent.rules.readability import readability_summary
from sgb_order_confirmation_agent.rules.reconciliation_engine import reconcile_order_package
from sgb_order_confirmation_agent.tools import m365_order_tool
from sgb_order_confirmation_agent.tools.reconcile_order_tool import reconcile_order_confirmation

_PO_FILE = "Bestelländerung - UESA - BES385510.pdf"
_AB_FILE = "Änderung zur AB_212073561.pdf"


def _headers_without_positions() -> dict:
    """What the model sent when neither the upload nor the connector delivered any document text."""
    return {
        "sap_order_id": "212073561",
        "language": "de",
        "po_header": {"customer_name": "UESA", "customer_po_number": "BES385510", "source_filename": _PO_FILE, "positions": []},
        "ab_header": {"customer_name": "UESA", "customer_po_number": "BES385510", "source_filename": _AB_FILE, "positions": []},
    }


def _summary_line(markdown: str, label: str) -> str:
    return next(line for line in markdown.splitlines() if label in line)


@pytest.fixture(autouse=True)
def _no_fixtures(monkeypatch):
    monkeypatch.delenv("ADK_LOCAL_DEV", raising=False)
    monkeypatch.delenv("SGB_ORDER_LOAD_FIXTURES", raising=False)


def test_review_without_documents_and_positions_is_red_not_green() -> None:
    report = json.loads(reconcile_order_confirmation(json.dumps(_headers_without_positions())))

    assert report["overall_status"] == "RED"
    assert any(f["severity"] == "RED" and f["category"] == "SALES_CLARIFICATION_REQUIRED" for f in report["findings"])
    md = report["markdown_report_de"]
    assert "GRÜN" not in _summary_line(md, "Gesamtstatus")
    assert "Alle Dateien konnten gelesen werden" not in md
    assert _summary_line(md, "Prüfgrundlage").count("fehlt") == 2


def test_review_without_documents_is_red_in_english_too() -> None:
    payload = {**_headers_without_positions(), "language": "en"}
    report = json.loads(reconcile_order_confirmation(json.dumps(payload)))

    assert report["overall_status"] == "RED"
    md = report["markdown_report_de"]
    assert "All files could be read" not in md
    assert "kein Abgleich" not in md and "keine Positionen" not in md.lower()


def test_engine_refuses_green_when_no_positions_were_compared() -> None:
    report = reconcile_order_package("212073561", ExtractedOrderHeader(), ExtractedOrderHeader())

    assert report.overall_status == "RED"


def test_no_comparison_finding_only_when_both_sides_are_empty() -> None:
    po = ExtractedOrderHeader(
        source_filename="Bestellung.pdf",
        positions=[ExtractedOrderPosition(position_number="10", description="Trafo", quantity=1, total_price_eur=100.0)],
    )
    report = reconcile_order_package("212073561", po, ExtractedOrderHeader())

    assert not any(f.ab_value == "Keine Positionen ausgelesen" for f in report.findings)
    assert any(f.ab_value == "Keine Auftragsbestätigung im Ordner" for f in report.findings)


def test_model_typed_filename_without_data_is_not_an_active_source() -> None:
    resolved = resolve_document_precedence(
        artifacts=[],
        po_header=ExtractedOrderHeader(source_filename=_PO_FILE),
        ab_header=ExtractedOrderHeader(source_filename=_AB_FILE),
    )

    assert resolved.active_po_source == ""
    assert resolved.active_ab_source == ""


def test_header_with_extracted_positions_still_names_its_source() -> None:
    ab = ExtractedOrderHeader(
        source_filename=_AB_FILE,
        positions=[ExtractedOrderPosition(position_number="10", description="Trafo", quantity=1)],
    )
    resolved = resolve_document_precedence(artifacts=[], po_header=ExtractedOrderHeader(), ab_header=ab)

    assert resolved.active_ab_source == _AB_FILE


def test_no_files_is_not_all_readable() -> None:
    summary = readability_summary([])

    assert summary["files_total"] == 0
    assert summary["all_files_readable"] is False


def test_report_without_files_says_nothing_was_read() -> None:
    report = reconcile_order_package("212073561", ExtractedOrderHeader(), ExtractedOrderHeader(), raw_artifacts=[])

    assert "Alle Dateien konnten gelesen werden" not in report.markdown_report_de
    assert "Keine Dateien gelesen" in report.markdown_report_de


def test_pdf_with_broken_font_mapping_counts_as_unreadable() -> None:
    garbled = OrderDocumentArtifact(
        relative_path="Bestellung - UESA - BES385510.pdf",
        filename="Bestellung - UESA - BES385510.pdf",
        extraction_status="BROKEN_CMAP_SUBSET_FONT",
        needs_multimodal_vision=True,
        extracted_text='!"# $ "#%&()*$ "#)+',
    )
    summary = readability_summary([garbled])

    assert summary["files_unreadable"] == 1
    assert summary["all_files_readable"] is False
    assert summary["unreadable_files"][0]["reason"]


@pytest.mark.parametrize("token", [None, "token"])
def test_failed_folder_inspection_reports_nothing_readable(monkeypatch, token) -> None:
    class _FailingClient:
        def invoke_tool(self, *args, **kwargs):
            raise RuntimeError("Client error '400 Bad Request'")

    monkeypatch.setattr(m365_order_tool, "_build_de_client", lambda *a, **k: _FailingClient())
    monkeypatch.setattr(m365_order_tool, "_native_find_order_folder", lambda *a, **k: None)

    result = json.loads(m365_order_tool._inspect_onedrive_order_folder_impl(token, sap_order_id="212073561"))

    assert result["status"] in ("NO_TOKEN", "UNAVAILABLE")
    assert result["readability"]["files_total"] == 0
    assert result["readability"]["all_files_readable"] is False


def _ab_with_one_item() -> ExtractedOrderHeader:
    return ExtractedOrderHeader(
        source_filename="03_Auftragsbestätigung/AB_212076223.pdf",
        positions=[ExtractedOrderPosition(position_number="10", description="DOTML 1250", quantity=1, total_price_eur=17870.0)],
    )


def test_missing_po_is_reported_instead_of_additional_ab_items() -> None:
    arts = [
        OrderDocumentArtifact(
            relative_path="01_Bestellung/Scan_0815.pdf",
            filename="Scan_0815.pdf",
            subfolder="01_Bestellung",
            extracted_text="Rechnung\nRechnungs-Nr. 281134001\nBetrag 100,00 EUR",
            extraction_status="OK",
        ),
    ]
    report = reconcile_order_package("212076223", ExtractedOrderHeader(), _ab_with_one_item(), raw_artifacts=arts)

    assert report.overall_status == "YELLOW"
    assert not any(f.field_or_position.startswith("Zusätzliche AB-Position") for f in report.findings)
    missing = next(f for f in report.findings if f.po_value == "Keine Kundenbestellung erkannt")
    assert "01_Bestellung/Scan_0815.pdf" in missing.explanation_de


def test_missing_po_translates_to_english() -> None:
    report = reconcile_order_package("212076223", ExtractedOrderHeader(), _ab_with_one_item(), language="en")

    assert "No customer purchase order recognised" in report.markdown_report_de
    assert "Kundenbestellung" not in report.markdown_report_de


def test_additional_ab_item_still_reported_when_po_has_positions() -> None:
    po = ExtractedOrderHeader(
        source_filename="01_Bestellung/Bestellung.pdf",
        positions=[ExtractedOrderPosition(position_number="10", description="DOTML 1250", quantity=1, total_price_eur=17870.0)],
    )
    ab = _ab_with_one_item()
    ab.positions.append(ExtractedOrderPosition(position_number="20", description="Rollensatz", quantity=1, total_price_eur=500.0))
    report = reconcile_order_package("212076223", po, ab)

    assert any(f.field_or_position.startswith("Zusätzliche AB-Position") for f in report.findings)
    assert not any(f.po_value == "Keine Kundenbestellung erkannt" for f in report.findings)


def test_po_without_items_is_named_instead_of_additional_ab_items() -> None:
    po = ExtractedOrderHeader(source_filename="01_Bestellung/Bestellung.pdf")
    arts = [OrderDocumentArtifact(relative_path="01_Bestellung/Bestellung.pdf", filename="Bestellung.pdf", subfolder="01_Bestellung")]
    report = reconcile_order_package("212076223", po, _ab_with_one_item(), raw_artifacts=arts)

    assert report.overall_status == "YELLOW"
    assert not any(f.field_or_position.startswith("Zusätzliche AB-Position") for f in report.findings)
    assert any(f.po_value.endswith("(keine Positionen ausgelesen)") for f in report.findings)
