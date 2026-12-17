"""End-to-end: tool JSON in -> Prüfbericht Markdown + rendered PDF out, checked on the PDF's own text."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from pypdf import PdfReader

from sgb_order_confirmation_agent.rules.i18n import LABELS
from sgb_order_confirmation_agent.tools.reconcile_order_tool import reconcile_order_confirmation


def _position(**over: object) -> dict:
    base = {
        "position_number": "10",
        "description": "Leistungstransformator DOTR 50000/110",
        "power_kva": 50000.0,
        "primary_voltage_kv": 110.0,
        "secondary_voltage_v": 20000.0,
        "vector_group": "YNd5",
        "quantity": 2,
        "unit_price_eur": 100000.0,
        "total_price_eur": 200000.0,
        "delivery_calendar_week": "KW 20/2027",
    }
    base.update(over)
    return base


def _header(source: str, **over: object) -> dict:
    base = {
        "sap_order_id": "110013369",
        "customer_name": "FairNetz GmbH",
        "customer_po_number": "4500143189",
        "payment_terms": "30 Tage netto",
        "incoterms": "DAP",
        "source_filename": source,
        "positions": [_position()],
    }
    base.update(over)
    return base


def _artifact(path: str, role: str, text: str = "Text") -> dict:
    return {
        "relative_path": path,
        "filename": path,
        "document_role": role,
        "extraction_status": "OK",
        "extracted_text": text,
    }


def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, payload: dict) -> tuple[dict, str, list[str]]:
    monkeypatch.setenv("SGB_ORDER_ARTIFACT_DIR", str(tmp_path))
    monkeypatch.setenv("CI", "1")  # never write to GCS from tests
    result = json.loads(reconcile_order_confirmation(json.dumps(payload)))
    pdf_path = Path(result["artifact_paths"]["local_pdf_artifact"])
    assert pdf_path.exists()
    reader = PdfReader(str(pdf_path))
    text = "\n".join(page.extract_text() for page in reader.pages)
    # Section headings only: numbered action items start with a "[CATEGORY]" tag.
    headings = re.findall(r"^(\d+)\. (?!\[)(.+)$", text, flags=re.MULTILINE)
    return result, text, [f"{num}. {title}" for num, title in headings]


@pytest.mark.parametrize("language", ["de", "en"])
def test_pdf_without_ab_has_all_relevant_sections(tmp_path: Path, monkeypatch, language: str) -> None:
    """Order 110013369: only the customer PO is in the folder."""
    L = LABELS[language]
    payload = {
        "sap_order_id": "110013369",
        "po_header": _header("Zuschlagserteilung 4500143189.pdf"),
        "ab_header": {"sap_order_id": "110013369", "positions": []},
        "raw_artifacts": [_artifact("Zuschlagserteilung 4500143189.pdf", "initial_po")],
        "language": language,
    }
    result, text, headings = _run(tmp_path, monkeypatch, payload)

    expected = ["h_summary", "h_documents", "h_po", "h_ab", "h_detail", "h_actions"]
    assert [h.split(". ", 1)[1] for h in headings] == [L[k] for k in expected]
    assert [h.split(". ", 1)[0] for h in headings] == [str(i) for i in range(1, len(expected) + 1)]
    # The evidence is in the PDF, not only the verdict.
    assert "Zuschlagserteilung 4500143189.pdf" in text
    assert "Leistungstransformator DOTR 50000/110" in text
    assert "200.000,00" in text or "200,000.00" in text
    assert L["ab_missing"].split(";")[0][:30] in text.replace("\n", " ")
    # The markdown the agent relays verbatim contains the same sections.
    for key in expected:
        assert L[key] in result["markdown_report_de"]


def test_pdf_with_ab_compares_and_lists_both_documents(tmp_path: Path, monkeypatch) -> None:
    payload = {
        "sap_order_id": "110013369",
        "po_header": _header("Zuschlagserteilung 4500143189.pdf"),
        "ab_header": _header(
            "AB_110013369.pdf",
            payment_terms="60 Tage netto",
            positions=[_position(unit_price_eur=100000.0, total_price_eur=200000.0)],
        ),
        "raw_artifacts": [
            _artifact("Zuschlagserteilung 4500143189.pdf", "initial_po", "Zahlungsbedingungen: 30 Tage netto"),
            _artifact("AB_110013369.pdf", "initial_ab", "Zahlungsbedingungen: 60 Tage netto"),
        ],
        "language": "de",
    }
    result, text, headings = _run(tmp_path, monkeypatch, payload)
    titles = [h.split(". ", 1)[1] for h in headings]
    L = LABELS["de"]
    assert titles == [L[k] for k in ("h_summary", "h_documents", "h_po", "h_ab", "h_detail", "h_actions")]
    assert "AB_110013369.pdf" in text
    assert "Zahlungsbedingungen" in text  # payment terms deviation (30 vs 60 days) is in the comparison
    assert "60 Tage netto" in text
    assert result["overall_status"] == "RED"
