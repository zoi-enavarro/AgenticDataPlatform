import pytest

from sgb_deal_desk_agent.rules import cbam, pricing, ranges
from sgb_deal_desk_agent.tools import pricing_tool
from sgb_deal_desk_agent.tools._http import SourceError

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
    "countries": {"Japan": {"total_tco2e_per_t": 4.62, "route": "C"}, "_Other Countries and Territorie": {"total_tco2e_per_t": 7.1, "route": "C"}},
    "benchmarks": {"C": 1.779},
    "source": "live", "as_of": "2026-08-06", "warnings": [],
}
PRICE = {"price": 82.32, "period": "Q3 2026", "published": "5 October 2026", "exact": True}


def rows(partner, per_month):
    """per_month: {month: (eur_per_t, tons)} -> rows of CN 7225 11 only."""
    return [{"partner": partner, "month": m, "product": "72251100", "value_eur": p * t, "quantity_100kg": t * 10} for m, (p, t) in per_month.items()]


def comext():
    eu = rows("INT_EU27_2020", {"2026-03": (2000, 100), "2026-04": (2100, 100), "2026-05": (2050, 100), "2026-06": (2050, 100)})
    jp = rows("JP", {"2026-04": (1800, 90), "2026-05": (1850, 90), "2026-06": (1820, 90)})
    br = rows("BR", {"2026-06": (1700, 5)})  # about 1.8% of non-EU volume: below the listing threshold
    de = rows("DE", {"2026-06": (9999, 999)})  # an EU member is never a non-EU origin
    agg = rows("EXT_EU27_2020", {"2026-06": (1, 1)})
    return {"rows": eu + jp + br + de + agg, "labels": {"JP": "Japan", "BR": "Brazil", "DE": "Germany"}}


def test_eu_range_uses_trailing_window_and_scales_to_volume():
    r = ranges.build_price_ranges(500, "2026-11", comext(), PRICE, PARAMS, PCFG, CCFG)
    assert r["months_used"] == ["2026-04", "2026-05", "2026-06"]
    assert r["eu_sourced"]["eur_per_t"] == {"low": 2050.0, "high": 2100.0}
    assert r["eu_sourced"]["total_eur"] == {"low": 1_025_000.0, "high": 1_050_000.0}
    assert "not applicable" in r["eu_sourced"]["cbam"]


def test_non_eu_list_has_one_entry_per_listed_origin_with_cbam():
    r = ranges.build_price_ranges(500, "2026-11", comext(), PRICE, PARAMS, PCFG, CCFG)
    countries = r["non_eu_sourced"]["countries"]
    assert [c["country"] for c in countries] == ["Japan"]
    jp = countries[0]
    assert jp["unit_value_eur_per_t"] == {"low": 1800.0, "high": 1850.0}
    assert jp["cbam_addon_eur_per_t"] == 275.56
    assert jp["eur_per_t_incl_cbam"] == {"low": 2075.56, "high": 2125.56}
    assert jp["total_eur_incl_cbam"] == {"low": 1_037_782.0, "high": 1_062_782.0}
    assert jp["cbam_basis"]["country_listed_in_commission_file"] is True
    assert r["non_eu_sourced"]["other_origins_share_pct"] == pytest.approx(1.8, abs=0.1)
    assert r["non_eu_sourced"]["overall_eur_per_t_incl_cbam"] == {"low": 2075.56, "high": 2125.56}


def test_unlisted_country_uses_other_countries_default_and_is_flagged():
    data = comext()
    data["rows"] += rows("BR", {"2026-04": (1700, 60), "2026-05": (1700, 60)})
    r = ranges.build_price_ranges(100, "2026-11", data, PRICE, PARAMS, PCFG, CCFG)
    br = next(c for c in r["non_eu_sourced"]["countries"] if c["country"] == "Brazil")
    assert br["cbam_basis"]["country_listed_in_commission_file"] is False
    assert br["cbam_basis"]["default_emissions_tco2e_per_t"] == 7.1


def test_no_eu_data_is_an_error():
    only_jp = {"rows": rows("JP", {"2026-06": (1800, 90)}), "labels": {"JP": "Japan"}}
    with pytest.raises(ValueError):
        ranges.build_price_ranges(100, "2026-11", only_jp, PRICE, PARAMS, PCFG, CCFG)


def test_no_non_eu_origins_gives_empty_list_not_a_crash():
    eu_only = {"rows": rows("INT_EU27_2020", {"2026-06": (2000, 100)}), "labels": {}}
    r = ranges.build_price_ranges(100, "2026-11", eu_only, PRICE, PARAMS, PCFG, CCFG)
    assert r["non_eu_sourced"] == {"countries": [], "other_origins_share_pct": 0.0, "overall_eur_per_t_incl_cbam": None}


# ---- the tool: sources are replaced, the arithmetic above is what runs ----

@pytest.fixture
def wired(monkeypatch):
    monkeypatch.setattr(pricing_tool.comext_client, "fetch_rows", lambda cfg: comext())
    monkeypatch.setattr(pricing_tool.cbam_client, "load_price_table", lambda cfg: [{"period": "Q3 2026", "published": "5 October 2026", "price": 82.32}])
    monkeypatch.setattr(pricing_tool.cbam_client, "load_parameters", lambda cfg: PARAMS)
    monkeypatch.setattr(pricing_tool.fx_client, "fetch_eur_usd", lambda: {"eur_usd": 1.1177, "date": "2026-10-07", "source": "ECB"})


def test_tool_returns_ranges_assumptions_and_fx(wired):
    r = pricing_tool.calculate_price_ranges(500, "2026-11")
    assert "error" not in r
    assert r["eu_sourced"]["eur_per_t"]["high"] == 2100.0
    assert r["eur_usd"]["eur_usd"] == 1.1177 and r["latest_eu_data_month"] == "2026-06"
    assert r["cbam"]["price_is_for_delivery_quarter"] is False   # Q4 not published: latest used
    assert any("No CBAM certificate price is published" in w for w in r["warnings"])
    assert any("supplier quotes" in a for a in r["assumptions"])


@pytest.mark.parametrize("tons,start", [(0, "2026-11"), (-5, "2026-11"), (500, ""), (500, "soon")])
def test_tool_rejects_bad_input_without_calling_sources(wired, monkeypatch, tons, start):
    monkeypatch.setattr(pricing_tool.comext_client, "fetch_rows", lambda cfg: pytest.fail("source called"))
    assert pricing_tool.calculate_price_ranges(tons, start)["error"] == "invalid_request_or_data"


def test_tool_reports_the_failing_source_and_invents_nothing(wired, monkeypatch):
    def boom(cfg):
        raise SourceError("Eurostat Comext returned no values")

    monkeypatch.setattr(pricing_tool.comext_client, "fetch_rows", boom)
    r = pricing_tool.calculate_price_ranges(500, "2026-11")
    assert r["error"] == "source_unavailable" and "Eurostat" in r["detail"] and "eu_sourced" not in r


def test_tool_survives_fx_failure(wired, monkeypatch):
    def boom():
        raise SourceError("ECB down")

    monkeypatch.setattr(pricing_tool.fx_client, "fetch_eur_usd", boom)
    r = pricing_tool.calculate_price_ranges(500, "2026-11")
    assert r["eur_usd"] is None and any("EUR/USD" in w for w in r["warnings"])


def test_tool_warns_when_window_spans_two_years(wired):
    r = pricing_tool.calculate_price_ranges(500, "2026-12", "2027-02")
    assert any("more than one year" in w for w in r["warnings"])
