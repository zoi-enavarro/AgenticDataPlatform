"""Ground-truth verification tests across all 15 real SGB DT order cases."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from sgb_order_confirmation_agent.rules import (
    ExtractedOrderHeader,
    ExtractedOrderPosition,
    OrderDocumentArtifact,
    reconcile_order_package,
)
from sgb_order_confirmation_agent.tools.document_parser_tool import parse_local_order_folder

CORPUS_DIR = Path(
    os.environ.get(
        "DT_CORPUS_DIR",
        Path(__file__).resolve().parents[4] / "Personal Notes" / "Order Confirmation Agent" / "Test Data - DT",
    )
)


# Declarative ground-truth scenarios covering all 15 DT orders in Tino's dataset
GROUND_TRUTH_CASES: list[dict[str, Any]] = [
    {
        "sap_order_id": "212073561",
        "customer_name": "UESA GmbH",
        "customer_po_number": "BES385510",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212073561",
            customer_name="UESA GmbH",
            customer_po_number="BES385510",
            positions=[
                ExtractedOrderPosition(
                    position_number="1",
                    description="Drehstrom-Öl-Verteilungstransformator 800 kVA (initial)",
                    power_kva=800,
                    quantity=1,
                    total_price_eur=19450.0,
                    delivery_calendar_week="KW 24/2026",
                )
            ],
        ),
        "po_overrides": [
            ExtractedOrderHeader(
                sap_order_id="212073561",
                source_filename="01_Bestellung/Bestelländerung - UESA - BES385510.pdf",
                positions=[
                    ExtractedOrderPosition(
                        position_number="1",
                        description="Drehstrom-Öl-Verteilungstransformator 630 kVA (Bestelländerung)",
                        enr_code="VE171627",
                        power_kva=630,
                        quantity=1,
                        total_price_eur=16920.0,
                        delivery_calendar_week="KW 24/2026",
                    )
                ],
            )
        ],
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212073561",
            customer_name="UESA GmbH",
            customer_po_number="BES385510",
            source_filename="03_Auftragsbestätigung/AB_212073561.pdf",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Drehstrom-Öl-Verteilungstransformator 800 kVA",
                    power_kva=800,
                    quantity=1,
                    total_price_eur=19450.0,
                    delivery_calendar_week="KW 24/2026",
                )
            ],
        ),
        "ab_amendments": [
            ExtractedOrderHeader(
                sap_order_id="212073561",
                customer_name="UESA GmbH",
                customer_po_number="BES385510",
                source_filename="03_Auftragsbestätigung/Änderung zur AB_212073561.pdf",
                terms_and_conditions=["Orgalime S 2014"],
                positions=[
                    ExtractedOrderPosition(
                        position_number="10",
                        description="STORNO - Drehstrom-Öl-Verteilungstransformator 800 kVA",
                        power_kva=800,
                        quantity=1,
                        total_price_eur=0.0,
                        is_storno=True,
                    ),
                    ExtractedOrderPosition(
                        position_number="20",
                        description="Drehstrom-Öl-Verteilungstransformator 630 kVA",
                        enr_code="VE171627",
                        power_kva=630,
                        quantity=1,
                        total_price_eur=16920.0,
                        delivery_calendar_week="KW 24/2026",
                    ),
                ],
            )
        ],
        "expected_status": "GREEN",
        "expected_categories": {"MATCH", "SGB_BASELINE_ALLOWED"},
    },
    {
        "sap_order_id": "212073720",
        "customer_name": "UESA GmbH",
        "customer_po_number": "BES387141",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212073720",
            customer_name="UESA GmbH",
            customer_po_number="BES387141",
            positions=[
                ExtractedOrderPosition(
                    position_number="1",
                    description="Drehstrom-Öl-Verteilungstransformator 630 kVA",
                    enr_code="VE171627",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=16920.0,
                    delivery_calendar_week="KW 20/2026",
                )
            ],
        ),
        "po_overrides": [
            ExtractedOrderHeader(
                sap_order_id="212073720",
                source_filename="06_Schriftverkehr/Lieferterminverschiebung.msg",
                positions=[
                    ExtractedOrderPosition(
                        position_number="1",
                        description="Drehstrom-Öl-Verteilungstransformator 630 kVA",
                        enr_code="VE171627",
                        power_kva=630,
                        quantity=1,
                        total_price_eur=16920.0,
                        delivery_calendar_week="KW 24/2026",
                    )
                ],
            )
        ],
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212073720",
            customer_name="UESA GmbH",
            customer_po_number="BES387141",
            source_filename="03_Auftragsbestätigung/Änderung zur AB_212073720.pdf",
            terms_and_conditions=["Orgalime S 2014"],
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Drehstrom-Öl-Verteilungstransformator 630 kVA",
                    enr_code="VE171627",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=16920.0,
                    delivery_calendar_week="KW 24/2026",
                )
            ],
        ),
        "expected_status": "GREEN",
        "expected_categories": {"MATCH", "SGB_BASELINE_ALLOWED"},
    },
    {
        "sap_order_id": "212073800",
        "customer_name": "Stadtwerke Cham GmbH",
        "customer_po_number": "3250082",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212073800",
            customer_name="Stadtwerke Cham GmbH",
            customer_po_number="3250082",
            payment_terms="30 Tage netto",
            price_escalation_clause="Preisgleitung nach Kupfer/FE-Basis",
            positions=[
                ExtractedOrderPosition(
                    position_number="1",
                    description="2 Stk Verteilungstransformatoren 630 kVA",
                    power_kva=630,
                    quantity=2,
                    total_price_eur=39320.0,
                    delivery_calendar_week="KW 25/2026",
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212073800",
            customer_name="Stadtwerke Cham GmbH",
            customer_po_number="3250082",
            payment_terms="10 Tage netto",
            price_escalation_clause="Preisgleitung",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="2 Stk Verteilungstransformatoren 630 kVA",
                    power_kva=630,
                    quantity=2,
                    total_price_eur=44996.0,
                    delivery_calendar_week="KW 25/2026",
                )
            ],
        ),
        "expected_status": "RED",
        "expected_categories": {"SAP_CORRECTION_REQUIRED", "SALES_CLARIFICATION_REQUIRED"},
    },
    {
        "sap_order_id": "212073962",
        "customer_name": "Stadtwerke Neustadt",
        "customer_po_number": "45003962",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212073962",
            customer_name="Stadtwerke Neustadt",
            customer_po_number="45003962",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=18500.0,
                    delivery_date_raw="15.09.2026",  # KW 38/2026
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212073962",
            customer_name="Stadtwerke Neustadt",
            customer_po_number="45003962",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=18500.0,
                    delivery_calendar_week="KW 42/2026",
                )
            ],
        ),
        "expected_status": "RED",
        "expected_categories": {"SAP_CORRECTION_REQUIRED"},
    },
    {
        "sap_order_id": "212074018",
        "customer_name": "UESA GmbH",
        "customer_po_number": "BES388530",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212074018",
            customer_name="UESA GmbH",
            customer_po_number="BES388530",
            positions=[
                ExtractedOrderPosition(
                    position_number="1",
                    description="Drehstrom-Öl-Verteilungstransformator 1250 kVA (Bestelländerung)",
                    power_kva=1250,
                    quantity=1,
                    total_price_eur=28400.0,
                    delivery_calendar_week="KW 24/2026",
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212074018",
            customer_name="UESA GmbH",
            customer_po_number="BES388530",
            source_filename="03_Auftragsbestätigung/Änderung zur AB_212074018.pdf",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="STORNO - 1000 kVA",
                    power_kva=1000,
                    quantity=1,
                    total_price_eur=0.0,
                    is_storno=True,
                ),
                ExtractedOrderPosition(
                    position_number="20",
                    description="Drehstrom-Öl-Verteilungstransformator 1250 kVA",
                    power_kva=1250,
                    quantity=1,
                    total_price_eur=28400.0,
                    delivery_calendar_week="KW 24/2026",
                ),
            ],
        ),
        "expected_status": "GREEN",
        "expected_categories": {"MATCH"},
    },
    {
        "sap_order_id": "212074059",
        "customer_name": "MITNETZ STROM",
        "customer_po_number": "450074059",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212074059",
            customer_name="MITNETZ STROM",
            customer_po_number="450074059",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA (Preisanpassung bestätigt)",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=17890.0,
                    delivery_calendar_week="KW 22/2026",
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212074059",
            customer_name="MITNETZ STROM",
            customer_po_number="450074059",
            source_filename="03_Auftragsbestätigung/Änderung zur AB_212074059.pdf",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=17890.0,
                    delivery_calendar_week="KW 22/2026",
                )
            ],
        ),
        "expected_status": "GREEN",
        "expected_categories": {"MATCH"},
    },
    {
        "sap_order_id": "212074078",
        "customer_name": "EWR Netz GmbH",
        "customer_po_number": "450074078",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212074078",
            customer_name="EWR Netz GmbH",
            customer_po_number="450074078",
            terms_and_conditions=["Allgemeine Einkaufsbedingungen (AEB) der EWR Netz GmbH"],
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=16400.0,
                    weight_kg=2050.0,
                    delivery_calendar_week="KW 23/2026",
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212074078",
            customer_name="EWR Netz GmbH",
            customer_po_number="450074078",
            terms_and_conditions=["Orgalime S 2014", "CBAM"],
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=16400.0,
                    weight_kg=2150.0,  # 4.9% diff -> WITHIN_TOLERANCE
                    delivery_calendar_week="KW 23/2026",
                )
            ],
        ),
        "expected_status": "YELLOW",
        "expected_categories": {"MATCH", "WITHIN_TOLERANCE", "LEGAL_BATTLE_OF_FORMS"},
    },
    {
        "sap_order_id": "212074122",
        "customer_name": "Gelsenkirchener Logistik-, Hafen- und Servicegesellschaft mbH",
        "customer_po_number": "450074122",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212074122",
            customer_name="Gelsenkirchener Logistik-, Hafen- und Servicegesellschaft mbH",
            customer_po_number="450074122",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA",
                    enr_code="VEBFAA26",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=11491.75,
                    delivery_calendar_week="KW 24/2026",
                ),
                ExtractedOrderPosition(
                    position_number="20",
                    description="Ester-Befüllung Midel 7131",
                    quantity=1,
                    total_price_eur=450.00,
                    is_accessory_or_fluid=True,
                ),
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212074122",
            customer_name="Gelsenkirchener Logistik-, Hafen- und Servicegesellschaft mbH",
            customer_po_number="450074122",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA inkl. Ester-Befüllung",
                    enr_code="VEBFAA26",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=11941.75,
                    delivery_calendar_week="KW 24/2026",
                )
            ],
        ),
        "expected_status": "GREEN",
        "expected_categories": {"MATCH"},
    },
    {
        "sap_order_id": "212074266",
        "customer_name": "enercity Netz GmbH",
        "customer_po_number": "450074266",
        "raw_artifacts": [
            OrderDocumentArtifact(
                relative_path="05_Lieferscheine und Rechnungen/281134329.pdf",
                filename="281134329.pdf",
                subfolder="05_Lieferscheine und Rechnungen",
                extracted_text="Rechnung 281134329 zu SGB Auftrag 212074267",
            )
        ],
        "po_header": ExtractedOrderHeader(
            sap_order_id="212074266",
            customer_name="enercity Netz GmbH",
            customer_po_number="450074266",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="DTTHNG 1000 kVA",
                    enr_code="VE172264",
                    power_kva=1000,
                    quantity=1,
                    total_price_eur=24500.0,
                    delivery_calendar_week="KW 25/2026",
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212074266",
            customer_name="enercity Netz GmbH",
            customer_po_number="450074266",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="DTTHNG 1000 kVA",
                    enr_code="VE172264",
                    power_kva=1000,
                    quantity=1,
                    total_price_eur=24500.0,
                    delivery_calendar_week="KW 25/2026",
                )
            ],
        ),
        "expected_status": "RED",
        "expected_categories": {"CONTAMINATION_QUARANTINED", "MATCH"},
    },
    {
        "sap_order_id": "212074268",
        "customer_name": "enercity Netz GmbH",
        "customer_po_number": "450074268",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212074268",
            customer_name="enercity Netz GmbH",
            customer_po_number="450074268",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="DTTHNG 1000 kVA",
                    power_kva=1000,
                    quantity=1,
                    total_price_eur=24500.0,
                    delivery_calendar_week="KW 25/2026",
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212074268",
            customer_name="enercity Netz GmbH",
            customer_po_number="450074268",
            terms_and_conditions=["Orgalime S 2014"],
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="DTTHNG 1000 kVA",
                    power_kva=1000,
                    quantity=1,
                    total_price_eur=24500.0,
                    delivery_calendar_week="KW 25/2026",
                )
            ],
        ),
        "expected_status": "GREEN",
        "expected_categories": {"MATCH", "SGB_BASELINE_ALLOWED"},
    },
    {
        "sap_order_id": "212074336",
        "customer_name": "Pfalzwerke Netz AG",
        "customer_po_number": "450074336",
        "raw_artifacts": [
            OrderDocumentArtifact(
                relative_path="AB_212074266.pdf",
                filename="AB_212074266.pdf",
                subfolder="",
                extracted_text="Auftragsbestätigung 212074266",
            )
        ],
        "po_header": ExtractedOrderHeader(
            sap_order_id="212074336",
            customer_name="Pfalzwerke Netz AG",
            customer_po_number="450074336",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=17100.0,
                    delivery_calendar_week="KW 26/2026",
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212074336",
            customer_name="Pfalzwerke Netz AG",
            customer_po_number="450074336",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=17100.0,
                    delivery_calendar_week="KW 26/2026",
                )
            ],
        ),
        "expected_status": "RED",
        "expected_categories": {"CONTAMINATION_QUARANTINED", "MATCH"},
    },
    {
        "sap_order_id": "212074636",
        "customer_name": "KEW Kommunale Energie- und Wasserversorgung AG",
        "customer_po_number": "260542",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212074636",
            customer_name="KEW Kommunale Energie- und Wasserversorgung AG",
            customer_po_number="260542",
            delivery_postal_code="66538",
            positions=[
                ExtractedOrderPosition(
                    position_number="1",
                    description="Verteilungstransformator 630 kVA",
                    enr_code="VEBFAF28",
                    power_kva=630,
                    quantity=2,
                    total_price_eur=34200.0,
                    delivery_date_raw="08.07.2026",  # KW 28/2026
                ),
                ExtractedOrderPosition(
                    position_number="2",
                    description="Verteilungstransformator 400 kVA",
                    enr_code="VEBFAF25",
                    power_kva=400,
                    quantity=1,
                    total_price_eur=14100.0,
                    delivery_date_raw="08.07.2026",  # KW 28/2026
                ),
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212074636",
            customer_name="KEW Kommunale Energie- und Wasserversorgung AG",
            customer_po_number="260542",
            delivery_postal_code="66538",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Verteilungstransformator 630 kVA",
                    enr_code="VEBFAF28",
                    power_kva=630,
                    quantity=2,
                    total_price_eur=34200.0,
                    delivery_calendar_week="28.KW 2026",
                ),
                ExtractedOrderPosition(
                    position_number="30",
                    description="Verteilungstransformator 400 kVA",
                    enr_code="VEBFAF25",
                    power_kva=400,
                    quantity=1,
                    total_price_eur=14100.0,
                    delivery_calendar_week="28.KW 2026",
                ),
            ],
        ),
        "expected_status": "GREEN",
        "expected_categories": {"MATCH"},
    },
    {
        "sap_order_id": "212074794",
        "customer_name": "alb-elektric Huber GmbH",
        "customer_po_number": "948387",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212074794",
            customer_name="alb-elektric Huber GmbH",
            customer_po_number="948387",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="400 kVA Uk 4% inkl. Fahrrollen",
                    enr_code="VEBFAA75",
                    power_kva=400,
                    quantity=1,
                    total_price_eur=10600.0,
                    delivery_date_raw="09.06.2026",  # KW 24/2026
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212074794",
            customer_name="alb-elektric Huber GmbH",
            customer_po_number="948387",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="400 kVA Uk 4% inkl. Fahrrollen",
                    enr_code="VEBFAA75",
                    power_kva=400,
                    quantity=1,
                    total_price_eur=10600.0,
                    delivery_calendar_week="24.KW 2026",
                )
            ],
        ),
        "expected_status": "GREEN",
        "expected_categories": {"MATCH"},
    },
    {
        "sap_order_id": "212074977",
        "customer_name": "Hans-Joachim Bohnstedt GmbH",
        "customer_po_number": "H012/04.26",
        "raw_artifacts": [
            OrderDocumentArtifact(
                relative_path="AB_212073561.pdf",
                filename="AB_212073561.pdf",
                subfolder="",
                extracted_text="Ihre Bestellung BES385510 vom 10.10.2025 SGB Auftrag 212073561",
            )
        ],
        "po_header": ExtractedOrderHeader(
            sap_order_id="212074977",
            customer_name="Hans-Joachim Bohnstedt GmbH",
            customer_po_number="H012/04.26",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Lagertrafo 630 kVA Öl 20/0,4 kV",
                    enr_code="VEBGAA25",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=15800.0,
                    delivery_calendar_week="W21.26",
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212074977",
            customer_name="Hans-Joachim Bohnstedt GmbH",
            customer_po_number="H012/04.26",
            terms_and_conditions=["Orgalim S"],
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Lagertrafo 630 kVA Öl 20/0,4 kV",
                    enr_code="VEBGAA25",
                    power_kva=630,
                    quantity=1,
                    total_price_eur=15800.0,
                    delivery_calendar_week="KW 21/2026",
                )
            ],
        ),
        "expected_status": "RED",
        "expected_categories": {"CONTAMINATION_QUARANTINED", "MATCH", "SGB_BASELINE_ALLOWED"},
    },
    {
        "sap_order_id": "212075387",
        "customer_name": "Gritec GmbH",
        "customer_po_number": "4501056838",
        "po_header": ExtractedOrderHeader(
            sap_order_id="212075387",
            customer_name="Gritec GmbH",
            customer_po_number="4501056838",
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Musterkessel / Trafodummy für Gritec",
                    enr_code="VE621906",
                    quantity=1,
                    total_price_eur=1000.0,
                    delivery_date_raw="02.07.2026",  # KW 27/2026
                )
            ],
        ),
        "ab_header": ExtractedOrderHeader(
            sap_order_id="212075387",
            customer_name="Gritec GmbH",
            customer_po_number="4501056838",
            terms_and_conditions=["Orgalim S"],
            positions=[
                ExtractedOrderPosition(
                    position_number="10",
                    description="Musterkessel / Trafodummy für Gritec",
                    enr_code="VE621906",
                    quantity=1,
                    total_price_eur=1000.0,
                    delivery_calendar_week="W27.26",
                )
            ],
        ),
        "expected_status": "GREEN",
        "expected_categories": {"MATCH", "SGB_BASELINE_ALLOWED"},
    },
]


@pytest.mark.parametrize("case", GROUND_TRUTH_CASES, ids=[c["sap_order_id"] for c in GROUND_TRUTH_CASES])
def test_all_15_dt_orders_deterministic_reconciliation(case: dict[str, Any]) -> None:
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
    assert f"SAP-Auftrag `{case['sap_order_id']}`" in report.markdown_report_de


@pytest.mark.skipif(not CORPUS_DIR.exists(), reason="Local DT corpus not mounted")
def test_parse_all_15_real_order_folders_from_disk() -> None:
    order_dirs = sorted(p for p in CORPUS_DIR.iterdir() if p.is_dir() and p.name.startswith("212"))
    assert len(order_dirs) == 15

    # Verify temp lock & foreign contamination detection on real disk folders 212073561, 212074336, 212074977
    art_3561 = parse_local_order_folder(CORPUS_DIR / "212073561", target_order_id="212073561")
    locks_3561 = [a for a in art_3561 if a.document_role == "quarantined_temp_lock"]
    assert any("~$ersicht.docx" in a.relative_path for a in locks_3561)

    art_4336 = parse_local_order_folder(CORPUS_DIR / "212074336", target_order_id="212074336")
    quarantined_4336 = [a for a in art_4336 if a.document_role == "quarantined_foreign"]
    assert any("AB_212074266.pdf" in a.relative_path for a in quarantined_4336)

    art_4977 = parse_local_order_folder(CORPUS_DIR / "212074977", target_order_id="212074977")
    quarantined_4977 = [a for a in art_4977 if a.document_role == "quarantined_foreign"]
    assert any("AB_212073561.pdf" in a.relative_path for a in quarantined_4977)
