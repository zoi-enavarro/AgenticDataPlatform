"""Tests for the 2026-10-09 review fixes: numbers that could be silently wrong, and one failing source.

Each test names the buyer-visible failure it pins.
"""

import json
import logging
from pathlib import Path

import pytest
import yaml

import cbam_fixture
from sgb_deal_desk_agent.rules import cbam, pricing, ranges
from sgb_deal_desk_agent.tools import cbam_client, fx_client, pricing_tool
from sgb_deal_desk_agent.tools._http import SourceError

KNOWLEDGE = Path(__file__).resolve().parents[1] / "sgb_deal_desk_agent" / "knowledge"

PCFG = {
    "window_months": 3,
    "min_origin_share": 0.02,
    "eu_partner_aggregate": "INT_EU27_2020",
    "eu_members": ["DE", "FR"],
}
CCFG = {
    "free_share_by_year": {2026: 0.975},
    "default_markup_by_year": {2026: 0.10},
    "cross_sectoral_correction_factor": 1.0,
    "unlisted_origin_sheet": "_Other Countries and Territorie",
}
PARAMS = {
    "countries": {
        "Japan": {"total_tco2e_per_t": 4.62, "route": "C"},
        "United States": {"total_tco2e_per_t": 4.73, "route": "C"},
        "_Other Countries and Territorie": {"total_tco2e_per_t": 7.1, "route": "C"},
    },
    "benchmarks": {"C": 1.779},
    "source": "live", "as_of": "2026-08-06", "warnings": [],
}
PRICE = {"price": 82.32, "period": "Q3 2026", "published": "5 October 2026", "exact": True}


def rows(partner, per_month):
    """per_month: {month: (eur_per_t, tons)} -> rows of CN 7225 11 only."""
    return [{"partner": partner, "month": m, "product": "72251100", "value_eur": p * t, "quantity_100kg": t * 10} for m, (p, t) in per_month.items()]


# ---- 1. a value without a quantity must not inflate the unit price ----------------------------------------------

def test_a_month_with_a_value_but_no_quantity_does_not_inflate_the_price():
    # CN 7225: 2.0 M EUR for 1,000 t; CN 7226: 0.5 M EUR with the quantity suppressed. Correct: 2,000 EUR/t, not 2,500.
    mixed = [
        {"month": "2026-01", "value_eur": 2_000_000.0, "quantity_100kg": 10_000.0},
        {"month": "2026-01", "value_eur": 500_000.0, "quantity_100kg": None},
    ]
    assert pricing.monthly_unit_values(mixed) == [("2026-01", 2000.0)]


def test_a_quantity_without_a_value_does_not_dilute_the_price():
    mixed = [
        {"month": "2026-01", "value_eur": 1000.0, "quantity_100kg": 10.0},
        {"month": "2026-01", "value_eur": None, "quantity_100kg": 10.0},
    ]
    assert pricing.monthly_unit_values(mixed) == [("2026-01", 1000.0)]


def test_rows_without_a_usable_quantity_are_counted():
    data = [
        {"month": "2026-01", "value_eur": 5.0, "quantity_100kg": None},
        {"month": "2026-01", "value_eur": 5.0, "quantity_100kg": 0},
        {"month": "2026-01", "value_eur": 5.0, "quantity_100kg": 3.0},
        {"month": "2026-01", "value_eur": 0.0, "quantity_100kg": None},
        {"month": "2026-01", "value_eur": None, "quantity_100kg": None},
    ]
    assert pricing.rows_without_quantity(data) == 2


def comext_with_a_suppressed_row():
    eu = rows("INT_EU27_2020", {"2026-04": (2000, 100), "2026-05": (2050, 100), "2026-06": (2100, 100)})
    eu.append({"partner": "INT_EU27_2020", "month": "2026-06", "product": "72261100", "value_eur": 500_000.0, "quantity_100kg": None})
    jp = rows("JP", {"2026-04": (1800, 90), "2026-05": (1850, 90), "2026-06": (1820, 90)})
    return {"rows": eu + jp, "labels": {"JP": "Japan"}}


def test_the_range_ignores_the_suppressed_row_and_reports_how_many():
    r = ranges.build_price_ranges(500, "2026-11", comext_with_a_suppressed_row(), PRICE, PARAMS, PCFG, CCFG, country_sheets={"JP": "Japan"})
    assert r["eu_sourced"]["eur_per_t"] == {"low": 2000.0, "high": 2100.0}
    assert r["data_quality"]["rows_without_quantity"] == 1


# ---- 2. the CBAM price is chosen by period, not by position on the page -------------------------------------------

NEWEST_FIRST = [
    {"period": "Q3 2026", "published": "5 October 2026", "price": 82.32},
    {"period": "Q2 2026", "published": "6 July 2026", "price": 75.28},
    {"period": "Q1 2026", "published": "7 April 2026", "price": 75.36},
]


def test_the_latest_price_is_the_latest_period_even_if_the_page_lists_newest_first():
    r = cbam.select_price(NEWEST_FIRST, "2026-11")
    assert r["period"] == "Q3 2026" and r["price"] == 82.32 and r["exact"] is False


def test_the_latest_price_is_found_when_rows_are_in_any_order():
    shuffled = [NEWEST_FIRST[1], NEWEST_FIRST[2], NEWEST_FIRST[0]]
    assert cbam.select_price(shuffled, "2026-11")["period"] == "Q3 2026"


def test_a_row_with_a_period_format_we_cannot_read_is_ignored_and_reported():
    table = NEWEST_FIRST + [{"period": "Week 3 2027", "published": "18 January 2027", "price": 99.0}]
    r = cbam.select_price(table, "2027-02")
    assert r["period"] == "Q3 2026" and r["exact"] is False
    assert r["ignored_periods"] == ["Week 3 2027"]


def test_no_readable_period_at_all_is_an_error_not_a_guess():
    with pytest.raises(ValueError, match="Q1 2026"):
        cbam.select_price([{"period": "Week 3 2027", "published": "x", "price": 99.0}], "2027-02")


def test_a_clean_table_reports_no_ignored_periods():
    assert cbam.select_price(NEWEST_FIRST, "2026-08")["ignored_periods"] == []


# ---- 3. a country is matched by its code, not by its label text ---------------------------------------------------

REAL_LONG_US_LABEL = "United States (incl. Navassa Island (part of 'UM') from 1995 -> 2000)"


def test_a_country_with_a_long_comext_label_still_gets_its_own_default():
    # On live data this label did not match its sheet and the US silently got the generic 7.10 default.
    sheet, listed = cbam.sheet_for_origin("US", REAL_LONG_US_LABEL, list(PARAMS["countries"]), CCFG, {"US": "United States"})
    assert (sheet, listed) == ("United States", True)


def test_a_code_missing_from_the_mapping_falls_back_to_the_label_then_to_the_generic_default():
    sheets = list(PARAMS["countries"])
    assert cbam.sheet_for_origin("JP", "Japan", sheets, CCFG, {}) == ("Japan", True)
    assert cbam.sheet_for_origin("BR", "Brazil", sheets, CCFG, {}) == ("_Other Countries and Territorie", False)


def test_a_mapping_to_a_sheet_the_file_no_longer_has_falls_back_instead_of_crashing():
    assert cbam.sheet_for_origin("US", "United States", ["Japan"], CCFG, {"US": "United States"}) == (CCFG["unlisted_origin_sheet"], False)


def test_the_range_uses_the_country_default_for_a_long_label():
    comext = {
        "rows": rows("INT_EU27_2020", {"2026-06": (2000, 100)}) + rows("US", {"2026-06": (1800, 90)}),
        "labels": {"US": REAL_LONG_US_LABEL},
    }
    r = ranges.build_price_ranges(500, "2026-11", comext, PRICE, PARAMS, PCFG, CCFG, country_sheets={"US": "United States"})
    us = r["non_eu_sourced"]["countries"][0]
    assert us["code"] == "US"
    assert us["cbam_basis"]["country_listed_in_commission_file"] is True
    assert us["cbam_basis"]["default_emissions_tco2e_per_t"] == 4.73


def test_the_mapping_covers_every_country_of_the_commission_file_and_only_real_sheets():
    mapping = cbam.load_country_sheets()
    fallback = cbam_fixture.load()["countries"]
    country_sheets = {s for s in fallback if s not in ("Annex IV", CCFG["unlisted_origin_sheet"])}
    assert set(mapping.values()) == country_sheets, "every country sheet needs exactly the codes that map to it"
    assert all(len(code) == 2 and code.isupper() for code in mapping)


def test_an_origin_without_a_commission_sheet_is_named_in_the_warning(monkeypatch):
    comext = {
        "rows": rows("INT_EU27_2020", {"2026-06": (2000, 100)}) + rows("BR", {"2026-06": (1700, 90)}),
        "labels": {"BR": "Brazil"},
    }
    _wire(monkeypatch, comext)
    r = pricing_tool.calculate_price_ranges(500, "2026-06")
    assert any("Brazil" in w and "other countries" in w for w in r["warnings"])


def test_an_origin_when_even_the_generic_sheet_is_missing_is_skipped_not_a_crash():
    comext = {
        "rows": rows("INT_EU27_2020", {"2026-06": (2000, 100)}) + rows("BR", {"2026-06": (1700, 90)}),
        "labels": {"BR": "Brazil"},
    }
    params = {**PARAMS, "countries": {"Japan": PARAMS["countries"]["Japan"]}}
    r = ranges.build_price_ranges(500, "2026-11", comext, PRICE, params, PCFG, CCFG, country_sheets={})
    assert r["non_eu_sourced"]["countries"] == []
    assert r["non_eu_sourced"]["skipped_origins"][0]["country"] == "Brazil"


# ---- 4. one failing source must not wipe out the whole answer -----------------------------------------------------

def _wire(monkeypatch, comext=None, price=PRICE, params=PARAMS):
    comext = comext or {"rows": rows("INT_EU27_2020", {"2026-04": (2000, 100), "2026-05": (2050, 100), "2026-06": (2100, 100)})
                        + rows("JP", {"2026-04": (1800, 90), "2026-05": (1850, 90), "2026-06": (1820, 90)}),
                        "labels": {"JP": "Japan"}}
    monkeypatch.setattr(pricing_tool.comext_client, "fetch_rows", lambda cfg: comext)
    monkeypatch.setattr(pricing_tool.cbam_client, "load_price_table", lambda cfg: [{"period": "Q3 2026", "published": "5 October 2026", "price": 82.32}])
    monkeypatch.setattr(pricing_tool.cbam_client, "load_parameters", lambda cfg: params)
    monkeypatch.setattr(pricing_tool.fx_client, "fetch_eur_usd", lambda: {"eur_usd": 1.1177, "date": "2026-10-07", "source": "ECB"})


def test_the_eu_range_survives_when_the_cbam_price_page_fails(monkeypatch):
    _wire(monkeypatch)

    def boom(cfg):
        raise SourceError("CBAM price page: the 'CBAM Certificate price' table was not found")

    monkeypatch.setattr(pricing_tool.cbam_client, "load_price_table", boom)
    r = pricing_tool.calculate_price_ranges(500, "2026-11")
    assert "error" not in r
    assert r["eu_sourced"]["eur_per_t"] == {"low": 2000.0, "high": 2100.0}
    assert r["non_eu_sourced"]["countries"] == []
    assert "CBAM certificate price" in r["non_eu_sourced"]["unavailable_reason"]
    assert any("non-EU" in w for w in r["warnings"])


def test_the_eu_range_survives_a_price_table_we_cannot_read(monkeypatch):
    _wire(monkeypatch)
    monkeypatch.setattr(pricing_tool.cbam_client, "load_price_table", lambda cfg: [{"period": "Week 3 2027", "published": "x", "price": 99.0}])
    r = pricing_tool.calculate_price_ranges(500, "2027-02")
    assert r["eu_sourced"]["eur_per_t"]["high"] == 2100.0
    assert "unavailable_reason" in r["non_eu_sourced"]


def test_a_comext_failure_still_gives_no_price_at_all(monkeypatch):
    _wire(monkeypatch)

    def boom(cfg):
        raise SourceError("Eurostat Comext returned no values")

    monkeypatch.setattr(pricing_tool.comext_client, "fetch_rows", boom)
    r = pricing_tool.calculate_price_ranges(500, "2026-11")
    assert r["error"] == "source_unavailable" and "eu_sourced" not in r


def test_a_parser_bug_in_the_default_values_uses_the_stored_read_instead_of_blaming_the_buyer(monkeypatch):
    cbam_client._cache.clear()
    from datetime import date as _date

    from sgb_deal_desk_agent.tools import history_store

    fb = cbam_fixture.load()
    history_store.save_json("cbam_params", {"read_on": "2026-10-08", "value": {"as_of": "2026-10-08", "countries": fb["countries"], "benchmarks": fb["benchmark_by_route_tco2e_per_t"]}})
    cfg = {"legislation_page": "https://example.test/leg", "price_page": "https://example.test/p", "stored_max_age_days": 100000}
    page = b'<a href="https://example.test/document/download/1?filename=DV%20x.xlsx">d</a><a href="https://example.test/document/download/2?filename=Benchmarks.xlsx">b</a>'
    monkeypatch.setattr(cbam_client, "parse_default_values", lambda data: (_ for _ in ()).throw(IndexError("short row")))
    params = cbam_client.load_parameters(cfg, get=lambda url, **_: page if url == cfg["legislation_page"] else b"xlsx", today=_date(2026, 10, 9))
    assert params["source"] == "stored"
    assert any("could not be read live" in w for w in params["warnings"])
    cbam_client._cache.clear()


def test_a_non_numeric_benchmark_is_a_source_error_not_a_value_error():
    import io

    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Benchmarks"
    ws.append(["CN code", "d", "A", "A route", "B", "B route"])
    ws.append([72251100, "GOES", 0.073, None, "-", "(C)"])
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(SourceError):
        cbam_client.parse_benchmarks(buf.getvalue())


def test_frankfurter_returning_non_json_is_a_source_error():
    with pytest.raises(SourceError):
        fx_client.fetch_eur_usd(get=lambda *a, **k: b"<html>blocked</html>")


def test_a_failing_exchange_rate_never_kills_the_price_answer(monkeypatch):
    _wire(monkeypatch)

    def boom():
        raise SourceError("Frankfurter: unexpected layout")

    monkeypatch.setattr(pricing_tool.fx_client, "fetch_eur_usd", boom)
    r = pricing_tool.calculate_price_ranges(500, "2026-11")
    assert r["eur_usd"] is None and r["eu_sourced"]["eur_per_t"]["low"] == 2000.0


def test_suppressed_quantities_are_reported_to_the_buyer(monkeypatch):
    _wire(monkeypatch, comext=comext_with_a_suppressed_row())
    r = pricing_tool.calculate_price_ranges(500, "2026-11")
    assert any("no quantity" in w and "ignored" in w for w in r["warnings"])


# ---- 5. an operator must be able to see what went wrong -----------------------------------------------------------

def test_a_failing_price_page_is_logged(monkeypatch, caplog):
    _wire(monkeypatch)

    def boom(cfg):
        raise SourceError("CBAM price page: the table was not found")

    monkeypatch.setattr(pricing_tool.cbam_client, "load_price_table", boom)
    with caplog.at_level(logging.WARNING, logger="sgb_deal_desk"):
        pricing_tool.calculate_price_ranges(500, "2026-11")
    assert any("CBAM certificate price" in rec.getMessage() for rec in caplog.records)


def test_a_failing_comext_call_is_logged_as_an_error(monkeypatch, caplog):
    _wire(monkeypatch)

    def boom(cfg):
        raise SourceError("Eurostat Comext returned no values")

    monkeypatch.setattr(pricing_tool.comext_client, "fetch_rows", boom)
    with caplog.at_level(logging.ERROR, logger="sgb_deal_desk"):
        pricing_tool.calculate_price_ranges(500, "2026-11")
    assert any(rec.levelno >= logging.ERROR and "Eurostat" in rec.getMessage() for rec in caplog.records)


def test_using_the_stored_read_is_logged(caplog):
    cbam_client._cache.clear()
    from datetime import date as _date

    from sgb_deal_desk_agent.tools import history_store

    fb = cbam_fixture.load()
    history_store.save_json("cbam_params", {"read_on": "2026-10-08", "value": {"as_of": "2026-10-08", "countries": fb["countries"], "benchmarks": fb["benchmark_by_route_tco2e_per_t"]}})
    cfg = {"legislation_page": "https://example.test/leg", "price_page": "https://example.test/p", "stored_max_age_days": 100000}

    def get(url, **_):
        raise SourceError("blocked")

    with caplog.at_level(logging.WARNING, logger="sgb_deal_desk"):
        cbam_client.load_parameters(cfg, get=get, today=_date(2026, 10, 9))
    assert any("stored read" in rec.getMessage() for rec in caplog.records)
    cbam_client._cache.clear()


def test_ignored_rows_are_logged(monkeypatch, caplog):
    _wire(monkeypatch, comext=comext_with_a_suppressed_row())
    with caplog.at_level(logging.WARNING, logger="sgb_deal_desk"):
        pricing_tool.calculate_price_ranges(500, "2026-11")
    assert any("no quantity" in rec.getMessage() for rec in caplog.records)


def test_the_country_mapping_file_is_valid_yaml_with_codes_as_keys():
    data = json.loads(json.dumps(yaml.safe_load((KNOWLEDGE / "country_sheets.yaml").read_text(encoding="utf-8"))))
    assert isinstance(data, dict) and data
