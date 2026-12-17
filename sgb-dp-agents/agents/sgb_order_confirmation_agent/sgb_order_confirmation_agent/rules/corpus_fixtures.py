"""Deterministic test fixtures for SGB DT order confirmation evaluation and local dev."""

from __future__ import annotations

from typing import Any

from .models import (
    ExtractedOrderHeader,
    ExtractedOrderPosition,
    OrderDocumentArtifact,
)

# Canonical mock order folders for OneDrive listing
DEFAULT_MOCK_ORDER_FOLDERS: list[dict[str, Any]] = [
    {"name": "212073561", "type": "folder"},
    {"name": "212073800", "type": "folder"},
    {"name": "212073962", "type": "folder"},
    {"name": "212074122", "type": "folder"},
    {"name": "212074266", "type": "folder"},
    {"name": "212074268", "type": "folder"},
    {"name": "110013305-OVAG", "type": "folder"},
    {"name": "110013369", "type": "folder"},
    {"name": "Ablage_Angebotsordner", "type": "folder"},
]

# Detailed order fixtures for the 3 DT evaluation orders (synthetic data, no real customer/pricing info)
_ORDER_FIXTURES: dict[str, dict[str, Any]] = {
    "212073800": {
        "sap_order_id": "212073800",
        "customer_name": "Stadtwerke Musterstadt GmbH",
        "customer_po_number": "PO-45009001",
        "recipient_email": "einkauf@musterstadt-stadtwerke.example.com",
        "active_po_source": "01_Bestellung/Bestellung_PO-45009001.pdf",
        "active_ab_source": "03_Auftragsbestätigung/AB_212073800.pdf",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212073800",
            customer_name="Stadtwerke Musterstadt GmbH",
            customer_po_number="PO-45009001",
            payment_terms="30 Tage netto",
            price_escalation_clause="Preisgleitung nach Kupfer/FE-Basis",
            source_filename="01_Bestellung/Bestellung_PO-45009001.pdf",
            positions=[
                ExtractedOrderPosition(
                    position_number="1",
                    description="2 Stk Verteilungstransformatoren 630 kVA",
                    power_kva=630.0,
                    quantity=2.0,
                    total_price_eur=41200.0,
                    delivery_calendar_week="KW 25/2026",
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212073800",
            customer_name="Stadtwerke Musterstadt GmbH",
            customer_po_number="PO-45009001",
            payment_terms="10 Tage netto",
            price_escalation_clause="Preisgleitung",
            source_filename="03_Auftragsbestätigung/AB_212073800.pdf",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="2 Stk Verteilungstransformatoren 630 kVA",
                    power_kva=630.0,
                    quantity=2.0,
                    total_price_eur=46800.0,
                    delivery_calendar_week="KW 25/2026",
                )
            ],
        ),
        "raw_artifacts": [
            OrderDocumentArtifact(
                relative_path="01_Bestellung/Bestellung_PO-45009001.pdf",
                filename="Bestellung_PO-45009001.pdf",
                subfolder="01_Bestellung",
                document_role="initial_po",
                sub_category="customer_po",
                confidence=1.0,
                is_in_scope=True,
                extracted_text=(
                    "Bestellung Nr. PO-45009001\n"
                    "Kunde: Stadtwerke Musterstadt GmbH\n"
                    "Pos 1: 2 Stk Verteilungstransformatoren 630 kVA, Gesamtpreis 41.200,00 EUR, KW 25/2026\n"
                    "Zahlungsbedingungen: 30 Tage netto\n"
                    "Preisgleitung nach Kupfer/FE-Basis"
                ),
            ),
            OrderDocumentArtifact(
                relative_path="03_Auftragsbestätigung/AB_212073800.pdf",
                filename="AB_212073800.pdf",
                subfolder="03_Auftragsbestätigung",
                document_role="initial_ab",
                sub_category="sgb_ab",
                confidence=1.0,
                is_in_scope=True,
                extracted_text=(
                    "Auftragsbestätigung zu SAP-Auftrag 212073800\n"
                    "Kunde: Stadtwerke Musterstadt GmbH, Ihre Bestellung: PO-45009001\n"
                    "Pos 10: 2 Stk Verteilungstransformatoren 630 kVA, Gesamtpreis 46.800,00 EUR, KW 25/2026\n"
                    "Zahlungsbedingungen: 10 Tage netto\n"
                    "Preisgleitung"
                ),
            ),
        ],
        "emails": [
            {
                "id": "msg-212073800-01",
                "subject": "SGB Auftrag 212073800 - Abstimmung Zahlungsziel",
                "from": "vertrieb-dt@sgb-trafo.de",
                "receivedDateTime": "2026-03-10T09:00:00Z",
                "bodyPreview": "Rückfrage zu Auftrag 212073800: Bitte Zahlungsziel 30 Tage prüfen.",
                "hasAttachments": False,
            }
        ],
    },
    "212074122": {
        "sap_order_id": "212074122",
        "customer_name": "Nord-Hafen Logistik GmbH",
        "customer_po_number": "PO-45009002",
        "recipient_email": "einkauf@nord-hafen-logistik.example.com",
        "active_po_source": "01_Bestellung/Bestellung_PO-45009002.pdf",
        "active_ab_source": "03_Auftragsbestätigung/AB_212074122.pdf",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212074122",
            customer_name="Nord-Hafen Logistik GmbH",
            customer_po_number="PO-45009002",
            source_filename="01_Bestellung/Bestellung_PO-45009002.pdf",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA",
                    enr_code="VEBFAA26",
                    power_kva=630.0,
                    quantity=1.0,
                    total_price_eur=12250.0,
                    delivery_calendar_week="KW 24/2026",
                ),
                ExtractedOrderPosition(
                    position_number="20",
                    description="Ester-Befüllung Midel 7131",
                    quantity=1.0,
                    total_price_eur=550.0,
                    is_accessory_or_fluid=True,
                ),
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212074122",
            customer_name="Nord-Hafen Logistik GmbH",
            customer_po_number="PO-45009002",
            source_filename="03_Auftragsbestätigung/AB_212074122.pdf",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA inkl. Ester-Befüllung",
                    enr_code="VEBFAA26",
                    power_kva=630.0,
                    quantity=1.0,
                    total_price_eur=12800.0,
                    delivery_calendar_week="KW 24/2026",
                )
            ],
        ),
        "raw_artifacts": [
            OrderDocumentArtifact(
                relative_path="01_Bestellung/Bestellung_PO-45009002.pdf",
                filename="Bestellung_PO-45009002.pdf",
                subfolder="01_Bestellung",
                document_role="initial_po",
                sub_category="customer_po",
                confidence=1.0,
                is_in_scope=True,
                extracted_text=(
                    "Bestellung PO-45009002\n"
                    "Kunde: Nord-Hafen Logistik GmbH\n"
                    "Pos 10: Verteilungstransformator 630 kVA VEBFAA26, 12.250,00 EUR, KW 24/2026\n"
                    "Pos 20: Ester-Befüllung Midel 7131, 550,00 EUR\n"
                    "Gesamtsumme Bestellung: 12.800,00 EUR"
                ),
            ),
            OrderDocumentArtifact(
                relative_path="03_Auftragsbestätigung/AB_212074122.pdf",
                filename="AB_212074122.pdf",
                subfolder="03_Auftragsbestätigung",
                document_role="initial_ab",
                sub_category="sgb_ab",
                confidence=1.0,
                is_in_scope=True,
                extracted_text=(
                    "Auftragsbestätigung 212074122\n"
                    "Kunde: Nord-Hafen Logistik GmbH, Bestell-Nr. PO-45009002\n"
                    "Pos 10: Verteilungstransformator 630 kVA inkl. Ester-Befüllung VEBFAA26, Gesamtpreis 12.800,00 EUR (12,800.00 EUR), KW 24/2026"
                ),
            ),
        ],
        "emails": [],
    },
    "212074266": {
        "sap_order_id": "212074266",
        "customer_name": "MetropolNetz Verteilnetz GmbH",
        "customer_po_number": "PO-45009003",
        "recipient_email": "einkauf@metropolnetz.example.com",
        "active_po_source": "01_Bestellung/Bestellung_PO-45009003.pdf",
        "active_ab_source": "03_Auftragsbestätigung/AB_212074266.pdf",
        "quarantined_files": ["05_Lieferscheine und Rechnungen/281134329.pdf"],
        "po_header": ExtractedOrderHeader(
            sap_order_id="212074266",
            customer_name="MetropolNetz Verteilnetz GmbH",
            customer_po_number="PO-45009003",
            source_filename="01_Bestellung/Bestellung_PO-45009003.pdf",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="DTTHNG 1000 kVA",
                    enr_code="VE172264",
                    power_kva=1000.0,
                    quantity=1.0,
                    total_price_eur=28500.0,
                    delivery_calendar_week="KW 25/2026",
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212074266",
            customer_name="MetropolNetz Verteilnetz GmbH",
            customer_po_number="PO-45009003",
            source_filename="03_Auftragsbestätigung/AB_212074266.pdf",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="DTTHNG 1000 kVA",
                    enr_code="VE172264",
                    power_kva=1000.0,
                    quantity=1.0,
                    total_price_eur=28500.0,
                    delivery_calendar_week="KW 25/2026",
                )
            ],
        ),
        "raw_artifacts": [
            OrderDocumentArtifact(
                relative_path="01_Bestellung/Bestellung_PO-45009003.pdf",
                filename="Bestellung_PO-45009003.pdf",
                subfolder="01_Bestellung",
                document_role="initial_po",
                sub_category="customer_po",
                confidence=1.0,
                is_in_scope=True,
                extracted_text=(
                    "Bestellung PO-45009003\n"
                    "Kunde: MetropolNetz Verteilnetz GmbH\n"
                    "Pos 10: DTTHNG 1000 kVA VE172264, 28.500,00 EUR, KW 25/2026"
                ),
            ),
            OrderDocumentArtifact(
                relative_path="03_Auftragsbestätigung/AB_212074266.pdf",
                filename="AB_212074266.pdf",
                subfolder="03_Auftragsbestätigung",
                document_role="initial_ab",
                sub_category="sgb_ab",
                confidence=1.0,
                is_in_scope=True,
                extracted_text=(
                    "Auftragsbestätigung zu SAP-Auftrag 212074266\n"
                    "Kunde: MetropolNetz Verteilnetz GmbH, Bestellung PO-45009003\n"
                    "Pos 10: DTTHNG 1000 kVA VE172264, 28.500,00 EUR, KW 25/2026"
                ),
            ),
            OrderDocumentArtifact(
                relative_path="05_Lieferscheine und Rechnungen/281134329.pdf",
                filename="281134329.pdf",
                subfolder="05_Lieferscheine und Rechnungen",
                document_role="quarantined_foreign",
                sub_category="invoice",
                confidence=1.0,
                is_in_scope=False,
                is_quarantined=True,
                quarantine_reason="Rechnung 281134329 zu fremdem SGB Auftrag 212074267 isoliert.",
                sap_order_ids_found=["212074267"],
                extracted_text="Rechnung 281134329 zu SGB Auftrag 212074267",
            ),
        ],
        "emails": [
            {
                "id": "msg-212074266-01",
                "subject": "AW: SGB Auftrag 212074266 - Klärung Liefertermin und Belege",
                "from": "einkauf@metropolnetz.example.com",
                "receivedDateTime": "2026-03-12T10:15:00Z",
                "bodyPreview": "Sehr geehrte Damen und Herren, zu Auftrag 212074266 senden wir die Bestätigung. Bitte beachten Sie die Prüfung der Belege.",
                "hasAttachments": False,
            }
        ],
    },
    "110013305": {
        "sap_order_id": "110013305",
        "customer_name": "OVAG Netz GmbH",
        "customer_po_number": "PO-OVAG-88219",
        "recipient_email": "einkauf@ovag-netz.example.com",
        "active_po_source": "010 Anfragedokumente/Zuschlagserteilung_PO-OVAG-88219.pdf",
        "active_ab_source": "030 Dokumente an Kunden/SGB-Angebot_110013305.pdf",
        "po_header": ExtractedOrderHeader(
            sap_order_id="110013305",
            customer_name="OVAG Netz GmbH",
            customer_po_number="PO-OVAG-88219",
            payment_terms="30 Tage netto",
            price_escalation_clause="Basis Metallnotierung",
            source_filename="010 Anfragedokumente/Zuschlagserteilung_PO-OVAG-88219.pdf",
            positions=[
                ExtractedOrderPosition(
                    position_number="1",
                    description="Drehstrom-Ölverteiltransformator 630 kVA 20/0,4 kV",
                    power_kva=630.0,
                    quantity=1.0,
                    total_price_eur=18950.0,
                    delivery_calendar_week="KW 32/2026",
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="110013305",
            customer_name="OVAG Netz GmbH",
            customer_po_number="PO-OVAG-88219",
            payment_terms="30 Tage netto",
            price_escalation_clause="Basis Metallnotierung",
            source_filename="030 Dokumente an Kunden/SGB-Angebot_110013305.pdf",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Drehstrom-Ölverteiltransformator 630 kVA 20/0,4 kV",
                    power_kva=630.0,
                    quantity=1.0,
                    total_price_eur=18950.0,
                    delivery_calendar_week="KW 32/2026",
                )
            ],
        ),
        "raw_artifacts": [
            OrderDocumentArtifact(
                relative_path="010 Anfragedokumente/Zuschlagserteilung_PO-OVAG-88219.pdf",
                filename="Zuschlagserteilung_PO-OVAG-88219.pdf",
                subfolder="010 Anfragedokumente",
                document_role="initial_po",
                sub_category="customer_po",
                confidence=0.95,
                is_in_scope=True,
                extracted_text=(
                    "OVAG Netz GmbH\n"
                    "Zuschlagserteilung zu Angebot 110013305\n"
                    "Bestellnummer: PO-OVAG-88219\n"
                    "Pos 1: Drehstrom-Ölverteiltransformator 630 kVA 20/0,4 kV, 18.950,00 EUR, KW 32/2026\n"
                    "Zahlungsbedingungen: 30 Tage netto"
                ),
            ),
            OrderDocumentArtifact(
                relative_path="030 Dokumente an Kunden/SGB-Angebot_110013305.pdf",
                filename="SGB-Angebot_110013305.pdf",
                subfolder="030 Dokumente an Kunden",
                document_role="initial_ab",
                sub_category="sgb_ab",
                confidence=0.95,
                is_in_scope=True,
                extracted_text=(
                    "Sächsisch-Bayerische Starkstrom-Gerätebau GmbH (SGB Neumark)\n"
                    "Angebot Nr. 110013305\n"
                    "Kunde: OVAG Netz GmbH\n"
                    "Pos 10: Drehstrom-Ölverteiltransformator 630 kVA 20/0,4 kV, 18.950,00 EUR, KW 32/2026\n"
                    "Zahlungsbedingungen: 30 Tage netto\n"
                    "Lieferung erfolgt auf Basis von Orgalime S 2014 sowie CBAM-Erklärung."
                ),
            ),
        ],
        "emails": [
            {
                "id": "msg-110013305-01",
                "subject": "Beauftragung Angebot 110013305 - OVAG Netz GmbH",
                "from": "einkauf@ovag-netz.example.com",
                "receivedDateTime": "2026-04-02T08:30:00Z",
                "bodyPreview": "Sehr geehrte Damen und Herren, anbei erhalten Sie das Zuschlagsschreiben zu Angebot 110013305.",
                "hasAttachments": True,
            }
        ],
    },
}


def get_order_fixture(sap_order_id: str) -> dict[str, Any] | None:
    """Retrieve mock/ground-truth order fixture by SAP order ID or project folder name."""
    clean_id = (sap_order_id or "").strip()
    if clean_id in _ORDER_FIXTURES:
        return _ORDER_FIXTURES[clean_id]
    core_id = clean_id.split("-")[0].split("_")[0]
    return _ORDER_FIXTURES.get(core_id)
