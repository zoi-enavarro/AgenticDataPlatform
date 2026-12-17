from datetime import date

import pytest

from sgb_deal_desk_agent.rules import periods as per
from sgb_deal_desk_agent.rules import rfq_analysis as ra
from sgb_deal_desk_agent.tools.rfq_source import load_rfq_config

TODAY = date(2026, 11, 23)
CFG = per.load_analysis()
RFQ = load_rfq_config()["rfqs"]["DRY-SGB-DE"]


def row(period, supplier, grade, price, plant="SGB-DE", first=None, allocated=None, bu="DRY", core="Assembled Core"):
    return {
        "bu": bu, "plant": plant, "core": core, "period": period, "supplier": supplier, "grade": grade,
        "price": price, "first_offer": first, "allocated": allocated,
    }


def sample_rows():
    rows = []
    # Four suppliers, one grade, four periods. TSPT (Turkey) must count only in the "all" average.
    table = {
        "LTC, IT": [3.20, 3.20, 3.35, 3.50],
        "Lagor, IT": [3.03, 3.25, 3.40, 3.40],
        "PTTX, CN": [2.22, 2.22, 2.22, 2.22],
        "TSPT, TR": [2.65, 2.52, 2.52, None],
    }
    for supplier, prices in table.items():
        for period, price in zip(["2026Q1", "2026Q2", "2026Q3", "2026Q4"], prices):
            rows.append(row(period, supplier, "M120", price, first=(price + 0.1) if price else None, allocated=1000))
    return rows


def test_countries_and_regions():
    assert ra.supplier_country("Enpay, SK") == "SK"
    assert ra.supplier_name("Enpay, SK") == "Enpay"
    assert ra.supplier_country("NoCountry") == ""
    assert ra.region_of("LTC, IT", CFG) == "EU"
    assert ra.region_of("PTTX, CN", CFG) == "CN"
    assert ra.region_of("TSPT, TR", CFG) == "OTHER"


def test_averages_are_simple_means_and_turkey_only_counts_in_all():
    g = ra.analyze_prices(sample_rows(), RFQ, CFG, TODAY)["grades"]["M120"]
    avg = g["averages"]
    assert avg["eu"]["2026Q1"] == round((3.20 + 3.03) / 2, 4)
    assert avg["china"]["2026Q1"] == 2.22
    assert avg["all"]["2026Q1"] == round((3.20 + 3.03 + 2.22 + 2.65) / 4, 4)


def test_a_missing_price_is_left_out_not_counted_as_zero():
    g = ra.analyze_prices(sample_rows(), RFQ, CFG, TODAY)["grades"]["M120"]
    assert "2026Q4" not in g["suppliers"]["TSPT, TR"]
    assert g["averages"]["all"]["2026Q4"] == round((3.50 + 3.40 + 2.22) / 3, 4)


def test_most_competitive_supplier_of_the_latest_period():
    g = ra.analyze_prices(sample_rows(), RFQ, CFG, TODAY)["grades"]["M120"]
    assert g["latest_period"] == "2026Q4"
    assert g["most_competitive_latest"] == {"supplier": "PTTX, CN", "price": 2.22}
    assert [r["supplier"] for r in g["ranking_latest"]] == ["PTTX, CN", "Lagor, IT", "LTC, IT"]


def test_movement_over_the_window_and_over_the_key_message_window():
    g = ra.analyze_prices(sample_rows(), RFQ, CFG, TODAY)["grades"]["M120"]
    first, last = g["averages"]["all"]["2026Q1"], g["averages"]["all"]["2026Q4"]
    assert g["movement"]["change_pct_window"] == round((last - first) / first * 100, 2)
    # Key-message window = last two periods; the base is the period before them (2026Q2 of Q1..Q4).
    base = g["averages"]["all"]["2026Q2"]
    assert g["movement"]["change_pct_key_message_window"] == round((last - base) / base * 100, 2)


def test_first_offers_are_not_part_of_the_analysis():
    """The business does not need the first-offer comparison (2026-12); the analysis returns final prices only."""
    g = ra.analyze_prices(sample_rows(), RFQ, CFG, TODAY)["grades"]["M120"]
    assert "first_offer_vs_final" not in g and "first_offers" not in g


def test_eu_versus_china_gap():
    gap = ra.analyze_prices(sample_rows(), RFQ, CFG, TODAY)["grades"]["M120"]["eu_vs_china_latest"]
    assert gap["period"] == "2026Q4" and gap["eu_avg"] == 3.45 and gap["china_avg"] == 2.22
    assert gap["difference"] == 1.23


def test_only_the_rfq_plant_grades_and_core_are_used_for_prices():
    rows = sample_rows() + [
        row("2026Q4", "LTC, IT", "M120", 9.99, plant="SGB-CZ"),
        row("2026Q4", "LTC, IT", "M120", 9.99, core="Gapped Core"),
        row("2026Q4", "LTC, IT", "M120", 9.99, bu="PT"),
        row("2026Q4", "LTC, IT", "M999", 9.99),
    ]
    g = ra.analyze_prices(rows, RFQ, CFG, TODAY)["grades"]["M120"]
    assert g["suppliers"]["LTC, IT"]["2026Q4"] == 3.50


def test_periods_outside_the_window_are_dropped():
    rows = sample_rows() + [row("2023Q1", "LTC, IT", "M120", 6.0)]
    result = ra.analyze_prices(rows, RFQ, CFG, TODAY)
    assert "2023Q1" not in result["periods"]


def test_unparseable_periods_are_ignored():
    rows = sample_rows() + [row("Q1/2026", "LTC, IT", "M120", 6.0)]
    assert "Q1/2026" not in ra.analyze_prices(rows, RFQ, CFG, TODAY)["periods"]


def test_grades_without_data_come_back_empty_not_missing():
    g = ra.analyze_prices(sample_rows(), RFQ, CFG, TODAY)["grades"]
    assert set(g) == {"M080", "M095", "M120"}
    assert g["M080"]["suppliers"] == {} and g["M080"]["most_competitive_latest"] is None
    assert g["M080"]["movement"]["change_pct_window"] is None


def test_allocations_sum_plants_and_give_shares():
    rows = [
        row("2026Q3", "LTC, IT", "M120", 3.3, allocated=300),
        row("2026Q3", "LTC, IT", "M095", 3.3, allocated=100),
        row("2026Q3", "Lagor, IT", "M120", 3.4, allocated=400, plant="SGB-CZ"),
        row("2026Q3", "Enpay, SK", "M120", 3.4, allocated=200, plant="SGB-CZ"),
        row("2026Q3", "Ignored, IT", "M120", 3.4, allocated=999, plant="BCV-FR"),
        row("2026Q3", "Zero, IT", "M120", 3.4, allocated=0),
    ]
    a = ra.analyze_allocations(rows, RFQ, CFG, TODAY)
    assert a["totals"]["2026Q3"] == 1000.0
    assert a["suppliers"]["LTC, IT"]["2026Q3"] == 400.0
    assert a["shares_pct"]["Lagor, IT"]["2026Q3"] == 40.0
    assert sum(v["2026Q3"] for v in a["shares_pct"].values()) == pytest.approx(100.0)
    assert a["largest_share_latest"]["share_pct"] == 40.0  # LTC and Lagor tie at 400 kg
    assert "Ignored, IT" not in a["suppliers"] and "Zero, IT" not in a["suppliers"]


def test_delivered_comparison_is_reported_as_pending_not_invented():
    a = ra.analyze_allocations([row("2026Q3", "LTC, IT", "M120", 3.3, allocated=100)], RFQ, CFG, TODAY)
    assert a["delivered_vs_allocated"]["status"] == "source_pending"
