"""Header fallback: values the model leaves empty are read from the document text (synthetic layouts)."""

from __future__ import annotations

from sgb_order_confirmation_agent.rules.header_hints import (
    apply_header_hints,
    extract_header_hints,
)
from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact
from sgb_order_confirmation_agent.rules.reconciliation_engine import (
    _normalize_payment_days,
)

PO_TEXT = (
    "Musterwerke Nord GmbH\nMusterstrasse 1\n12345 Musterstadt\n\nDatum: 01.03.2027\n\nBestellnummer: 400111\n\n"
    "Ihr Angebot per Mail vom: 20.02.2027\n\n"
    "1 St 1.000,00 1.000,00\n\nGesamtpreis zzgl. MwSt.: 1.000,00\n\n"
    "Lieferad\nresse: \nBeispiel Süd GmbH & Co. KG \nStandort Beispielhausen \nHauptweg 5-6 \n98765 Beispielhausen \n \n \n"
    "1x TESTPOS\nPT:10 / 2027\n"
)
AB_TEXT = (
    "Auftragsbestätigung\nUnsere Auftragsnummer: 900000001\nDatum: 05.03.2027\n"
    "Ihre Bestellung 400111 vom 01.03.2027 \nSehr geehrte Damen und Herren,\n"
    "Preisstellung: CIP (D), ohne Abladen \nZahlungsbedingungen: Innerhalb 30 Tagen ohne Abzug \n"
    "Gewährleistung: 18 Monate nach Lieferung\n"
    "Warenempfänger:\nFirma\nBeispiel Süd GmbH & Co.KG\nHauptweg 5-6\nD-98765 Beispielhausen\nDie genannten Liefertermine setzen voraus\n"
)


def _art(role: str, text: str, name: str = "doc.pdf") -> OrderDocumentArtifact:
    return OrderDocumentArtifact(relative_path=name, filename=name, document_role=role, extracted_text=text)


def _hints(po_text: str = PO_TEXT, ab_text: str = AB_TEXT) -> dict:
    return extract_header_hints([_art("initial_po", po_text, "Bestellung.pdf"), _art("initial_ab", ab_text, "AB.pdf")])


def test_payment_terms_label_line_with_tagen() -> None:
    ab = _hints()["ab"]
    assert ab["payment_terms"] == "Innerhalb 30 Tagen ohne Abzug"
    assert _normalize_payment_days(ab["payment_terms"]) == 30


def test_payment_terms_zahlungsziel_and_legacy_netto_still_work() -> None:
    assert _hints(ab_text="Zahlungsziel: 45 Tage netto\n")["ab"]["payment_terms"] == "45 Tage netto"
    assert _hints(ab_text="Standard sind 30 Tage netto ab Rechnungsdatum.")["ab"]["payment_terms"].startswith("30 Tage netto")
    assert "payment_terms" not in _hints(ab_text="Zahlungsbedingungen:\nsiehe Anlage\n")["ab"]


def test_ab_order_date_comes_from_ihre_bestellung_not_own_date() -> None:
    hints = _hints()
    assert hints["ab"]["order_date"] == "01.03.2027"
    assert hints["po"]["order_date"] == "01.03.2027"
    assert "order_date" not in _hints(ab_text="Datum: 05.03.2027\nZahlungsziel: 30 Tage netto")["ab"]


def test_po_delivery_address_split_label() -> None:
    po = _hints()["po"]
    assert po["delivery_address"] == "Beispiel Süd GmbH & Co. KG, Standort Beispielhausen, Hauptweg 5-6, 98765 Beispielhausen"
    assert po["delivery_postal_code"] == "98765"


def test_ab_delivery_address_skips_firma_line_and_strips_country_prefix() -> None:
    ab = _hints()["ab"]
    assert ab["delivery_address"] == "Beispiel Süd GmbH & Co.KG, Hauptweg 5-6, D-98765 Beispielhausen"
    assert ab["delivery_postal_code"] == "98765"


def test_delivery_address_without_postcode_is_not_guessed() -> None:
    assert "delivery_address" not in _hints(po_text="Lieferadresse:\nNur ein Name\n\n\n\nSpäter 12345 Ort\n")["po"]


def test_quote_reference_prefers_sgb_offer_number() -> None:
    assert _hints(po_text=PO_TEXT + "\nIhr Angebot 110012345 liegt vor")["po"]["quote_reference"] == "110012345"
    assert _hints(ab_text=AB_TEXT + "Unser Angebot 110099999-01")["ab"]["quote_reference"] == "110099999"


def test_quote_reference_falls_back_to_angebot_line() -> None:
    assert _hints()["po"]["quote_reference"] == "Ihr Angebot per Mail vom: 20.02.2027"
    assert "quote_reference" not in _hints(po_text="Bestellnummer: 400111\nAngebot 1100123456789")["po"]


def test_model_values_are_never_overwritten() -> None:
    po = apply_header_hints({"order_date": "02.03.2027", "delivery_address": "Modell"}, _hints()["po"])
    assert po["order_date"] == "02.03.2027"
    assert po["delivery_address"] == "Modell"
    assert po["delivery_postal_code"] == "98765"
