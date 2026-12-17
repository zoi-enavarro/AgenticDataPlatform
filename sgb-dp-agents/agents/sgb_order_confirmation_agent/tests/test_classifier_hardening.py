"""Classifier ground truth for uploaded order documents without a folder structure.

The fixtures are synthetic. They mirror the layout of real uploads: an SGB order confirmation whose
payment terms mention the test protocol, a customer order that describes e-invoicing, and a customer
e-mail asking for a change, all uploaded without the 01_/03_ subfolder hint.
"""

from __future__ import annotations

import unicodedata

import pytest

from sgb_order_confirmation_agent.rules import classify_and_filter_artifacts
from sgb_order_confirmation_agent.rules import document_classifier
from sgb_order_confirmation_agent.rules.document_classifier import infer_document_role, score_content_fingerprint
from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact
from sgb_order_confirmation_agent.rules.precedence_resolver import resolve_document_precedence
from sgb_order_confirmation_agent.tools.document_parser_tool import parse_local_order_folder

from test_corpus_ground_truth import CORPUS_DIR

ORDER_A = "212099001"
ORDER_B = "212099002"

_AB_BODY = """Ihre Bestellung BES900001 - PJ: 11110000-001 vom 01.10.2026
Sehr geehrte Frau Muster,
wir danken für Ihren Auftrag, den wir auf der Grundlage unseres Rahmenangebotes wie folgt realisieren werden:
Position Anzahl ME Preis PE Gesamt
10 DOTML 400 H/20
in Ausführung gemäß Spezifikation TESTSPEC01
1 ST 12.000,00 EUR/1 ST 12.000,00 EUR
Summe Positionen 12.000,00 EUR
Mehrwertsteuer 19,00 % 2.280,00 EUR
Endbetrag 14.280,00 EUR
Lieferbedingungen: frei Baustelle, Unterwerk Musterstadt
Zahlungsbedingungen: innerhalb 21 Tagen ohne Abzug
Dokumentation: Prüfprotokoll 1x am Trafo, 1x per E-Mail
Bedienanleitung 1x per E-Mail
Sächsisch-Bayerische Starkstrom-Gerätebau GmbH
Ohmstraße 1, 08496 Neumark
www.sgb-smit.com
Auftragsbestätigung
Unsere Auftragsnummer: {order}
Anlagen:
Technische Spezifikation
Maßbild
"""

AB_TEXT = _AB_BODY.format(order=ORDER_A)

AB_AMENDMENT_TEXT = (
    "Ihre Bestellung BES900001 - PJ: 11110000-001 vom 01.10.2026\n"
    "Ersatz für unsere Auftragsbestätigung vom 24.10.2026.\n"
    "(Änderung der Trafogröße)\n" + _AB_BODY.format(order=ORDER_A).split("\n", 1)[1].replace("400", "630")
)

PO_EMAIL_TEXT = f"""Von: Kunde, Max <m.kunde@stadtwerke-musterstadt.de>
Gesendet: Dienstag, 10. Februar 2026 05:31
An: Vertrieb, Petra
Betreff: AW: Auftragsbestätigung - Ihre Bestellung "BES900001" - SGB Auftrag {ORDER_A}
Hallo Herr Vertrieb,
bitte den Trafo auf 630 kVA ändern. Danke
Für Rückfragen stehen wir Ihnen gern zur Verfügung.
"""

PO_E_INVOICE_TEXT = """Stadtwerke Musterstadt GmbH ▪ Musterweg 1 ▪ 12345 Musterstadt
Ansprechpartner: Hr. Max Mustermann
Sächsisch-Bayrische Starkstrom-
Gerätebau GmbH
Ohmstraße 1   08496 Neumark
Datum: 25.09.2026
Bestellnummer: 900002
Gemäß den vorliegenden Einkaufsbedingungen und in Anlehnung an Ihr Angebot bestellen wir die unten aufgeführten Leistungen.
Die Rechnungslegung hat gemäß der E-Rechnungsverordnung im XRechnungs-Format zu erfolgen.
Weitere Informationen: https://www.stadtwerke-musterstadt.de/e-rechnung/
Pos Menge Bezeichnung
1 1 ST Verteiltransformator Typ: DOTML1250 H20 17.870,00 EUR
Die Bestellung wurde maschinell erstellt und ist ohne Unterschrift gültig.
"""

AB_B_TEXT = _AB_BODY.format(order=ORDER_B).replace("BES900001 - PJ: 11110000-001", "900002")


@pytest.fixture(autouse=True)
def _no_llm_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(document_classifier, "classify_document_llm_fallback", lambda *a, **k: None)


def _artifact(name: str, text: str, status: str = "OK") -> OrderDocumentArtifact:
    return OrderDocumentArtifact(relative_path=name, filename=name, extracted_text=text, extraction_status=status)


def _role(name: str, text: str, order: str = ORDER_A) -> str:
    return infer_document_role(_artifact(name, text), target_order_id=order).role


def test_ab_mentioning_test_protocol_in_terms_is_an_ab() -> None:
    assert _role(f"AB_{ORDER_A}.pdf", AB_TEXT) == "initial_ab"


def test_ab_amendment_mentioning_test_protocol_is_an_ab_amendment() -> None:
    assert _role(f"Änderung zur AB_{ORDER_A}.pdf", AB_AMENDMENT_TEXT) == "ab_amendment"


def test_ab_amendment_with_decomposed_umlaut_filename() -> None:
    name = unicodedata.normalize("NFD", f"Änderung zur AB_{ORDER_A}.pdf")
    assert _role(name, AB_AMENDMENT_TEXT) == "ab_amendment"


def test_ab_amendment_recognised_from_content_alone() -> None:
    assert _role("scan_0001.pdf", AB_AMENDMENT_TEXT) == "ab_amendment"


def test_order_describing_e_invoicing_is_an_order() -> None:
    assert _role("Bestellung_Stadtwerke Musterstadt.pdf", PO_E_INVOICE_TEXT, ORDER_B) == "initial_po"


def test_customer_change_email_is_a_po_amendment() -> None:
    assert _role("Bestelländerung - Stadtwerke - BES900001.pdf", PO_EMAIL_TEXT) == "po_amendment"


def test_customer_change_email_without_telling_filename_is_a_po_amendment() -> None:
    assert _role("AW Kunde.pdf", PO_EMAIL_TEXT) == "po_amendment"


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("AB_212099001.pdf", "Lieferschein\nLieferschein-Nr. 4711\nAuftrag 212099001\n" + "x " * 30),
        ("Bestellung_Stadtwerke Musterstadt.pdf", "Prüfprotokoll\nAuftrag 212099001\nBestellnummer 900002\n" + "x " * 30),
    ],
)
def test_positive_order_or_ab_filename_wins_over_out_of_scope_content(name: str, text: str) -> None:
    assert _role(name, text) in ("initial_ab", "initial_po")


@pytest.mark.parametrize(
    ("name", "text", "sub"),
    [
        ("scan_0002.pdf", "Prüfprotokoll\nRoutine Test Report\nAuftrag 212099001\n" + "x " * 30, "test_protocol"),
        ("scan_0003.pdf", "Rechnung\nRechnungs-Nr. 281134001\nAuftrag 212099001\n" + "x " * 30, "invoice"),
        ("Rechnung zur Bestellung 900002.pdf", "Rechnung\nRechnungsdatum 01.12.2026\nAuftrag 212099001\n" + "x " * 30, "invoice"),
        ("scan_0004.pdf", "Lieferschein\nAuftrag 212099001\nVersand per Spedition\n" + "x " * 30, "delivery_note"),
    ],
)
def test_real_out_of_scope_documents_stay_out_of_scope(name: str, text: str, sub: str) -> None:
    result = infer_document_role(_artifact(name, text), target_order_id=ORDER_A)
    assert result.role == "ignored_out_of_scope"
    assert result.sub_category == sub


@pytest.mark.parametrize("word", ["Mehrwertsteuer", "Unterwerk", "Abbildung", "Leonberg", "Synapse"])
def test_issuer_names_match_whole_words_only(word: str) -> None:
    text = f"Ihre Bestellung 900002\n{word} 19,00 %\nAuftragsbestätigung\nSächsisch-Bayerische Starkstrom-Gerätebau GmbH\n"
    _, _, _, meta = score_content_fingerprint(text)
    assert meta.get("detected_issuer") == "SGB Neumark"


def test_issuer_name_as_whole_word_is_detected() -> None:
    text = "RWE Netz GmbH\nBestellung 900002\nLieferant: Sächsisch-Bayerische Starkstrom-Gerätebau GmbH\n" + "x " * 20
    _, _, _, meta = score_content_fingerprint(text)
    assert meta.get("detected_issuer") == "RWE"


def test_upload_package_with_ab_amendment_and_customer_change_email() -> None:
    artifacts = classify_and_filter_artifacts(
        target_order_id=ORDER_A,
        raw_artifacts=[
            _artifact(f"AB_{ORDER_A}.pdf", AB_TEXT),
            _artifact(f"Änderung zur AB_{ORDER_A}.pdf", AB_AMENDMENT_TEXT),
            _artifact("Bestellung - Stadtwerke - BES900001.pdf", "!\"# $%& ()*+ ,-./ 0123 " * 10, "BROKEN_CMAP_SUBSET_FONT"),
            _artifact("Bestelländerung - Stadtwerke - BES900001.pdf", PO_EMAIL_TEXT),
        ],
    )
    roles = {a.filename: a.document_role for a in artifacts}
    assert roles == {
        f"AB_{ORDER_A}.pdf": "initial_ab",
        f"Änderung zur AB_{ORDER_A}.pdf": "ab_amendment",
        "Bestellung - Stadtwerke - BES900001.pdf": "initial_po",
        "Bestelländerung - Stadtwerke - BES900001.pdf": "po_amendment",
    }
    resolved = resolve_document_precedence(artifacts)
    assert resolved.active_ab_source == f"Änderung zur AB_{ORDER_A}.pdf"
    assert resolved.active_po_source.endswith("Bestelländerung - Stadtwerke - BES900001.pdf")


def test_upload_package_with_order_describing_e_invoicing() -> None:
    artifacts = classify_and_filter_artifacts(
        target_order_id=ORDER_B,
        raw_artifacts=[
            _artifact("Bestellung_Stadtwerke Musterstadt.pdf", PO_E_INVOICE_TEXT),
            _artifact(f"AB_{ORDER_B}.pdf", AB_B_TEXT),
        ],
    )
    assert all(a.is_in_scope for a in artifacts)
    resolved = resolve_document_precedence(artifacts)
    assert resolved.active_po_source == "Bestellung_Stadtwerke Musterstadt.pdf"
    assert resolved.active_ab_source == f"AB_{ORDER_B}.pdf"


@pytest.mark.skipif(not CORPUS_DIR.exists(), reason="Local DT corpus not mounted")
def test_customer_orders_in_local_corpus_stay_in_scope() -> None:
    order_dirs = sorted(p for p in CORPUS_DIR.iterdir() if p.is_dir() and p.name.startswith("212"))
    dropped = [
        a.relative_path
        for d in order_dirs
        for a in parse_local_order_folder(d, target_order_id=d.name)
        if a.subfolder.startswith("01_")
        and a.filename.lower().endswith(".pdf")
        and ("bestellung" in a.filename.lower() or a.filename.lower().startswith("kw_"))
        and not a.is_in_scope
    ]
    assert dropped == []


def test_customer_change_email_mentioning_drawing_is_a_po_amendment() -> None:
    text = PO_EMAIL_TEXT.replace(
        "bitte den Trafo auf 630 kVA ändern. Danke",
        "bitte den Trafo laut beigefügtem Maßbild und technischer Spezifikation auf 630 kVA ändern. Danke",
    )
    assert _role("AW Kunde.pdf", text) == "po_amendment"
