import pytest

from sgb_deal_desk_agent.rules import cbam

CFG = {
    "free_share_by_year": {2026: 0.975, 2027: 0.95, 2034: 0.0},
    "default_markup_by_year": {2026: 0.10, 2027: 0.20, 2028: 0.30},
    "cross_sectoral_correction_factor": 1.0,
    "unlisted_origin_sheet": "_Other Countries and Territorie",
}
BENCH = {"C": 1.779, "D": 0.635, "E": 0.109}


def test_year_value_exact_and_after_last_key():
    assert cbam.year_value(CFG["default_markup_by_year"], 2027) == 0.20
    assert cbam.year_value(CFG["default_markup_by_year"], 2031) == 0.30   # last value is kept


def test_year_value_gap_uses_previous_year():
    assert cbam.year_value({2026: 0.975, 2034: 0.0}, 2030) == 0.975


def test_year_value_before_first_year_is_an_error():
    with pytest.raises(ValueError):
        cbam.year_value(CFG["default_markup_by_year"], 2025)


def test_addon_free_allocation_model_for_japan_2026():
    # (4.62 * 1.10 - 1.779 * 0.975) * 82.32
    r = cbam.addon_eur_per_t(4.62, "C", 2026, 82.32, BENCH, CFG)
    assert r["emissions_with_markup"] == pytest.approx(5.082)
    assert r["free_allocation"] == pytest.approx(1.734525)
    assert r["chargeable"] == pytest.approx(3.347475)
    assert r["eur_per_t"] == pytest.approx(275.56, abs=0.01)


def test_addon_is_zero_when_emissions_below_free_allocation():
    # route E benchmark 0.109 is tiny, so use a low default against the high route C benchmark
    r = cbam.addon_eur_per_t(1.0, "C", 2026, 82.32, BENCH, CFG)
    assert r["chargeable"] == 0.0 and r["eur_per_t"] == 0.0


def test_addon_correction_factor_lowers_free_allocation_and_raises_cost():
    cfg = dict(CFG, cross_sectoral_correction_factor=0.9)
    base = cbam.addon_eur_per_t(4.62, "C", 2026, 82.32, BENCH, CFG)["eur_per_t"]
    assert cbam.addon_eur_per_t(4.62, "C", 2026, 82.32, BENCH, cfg)["eur_per_t"] > base


def test_addon_unknown_route_is_an_error():
    with pytest.raises(ValueError):
        cbam.addon_eur_per_t(4.62, "Z", 2026, 82.32, BENCH, CFG)


@pytest.mark.parametrize("bad", [-1.0, float("nan")])
def test_addon_rejects_bad_price(bad):
    with pytest.raises(ValueError):
        cbam.addon_eur_per_t(4.62, "C", 2026, bad, BENCH, CFG)


def test_delivery_year_from_month_and_date():
    assert cbam.delivery_year("2026-11") == 2026
    assert cbam.delivery_year("2027-01-15") == 2027


@pytest.mark.parametrize("bad", ["", "soon", "26-11", None])
def test_delivery_year_rejects_garbage(bad):
    with pytest.raises(ValueError):
        cbam.delivery_year(bad)


def test_match_country_sheet_exact_and_truncated():
    sheets = ["Japan", "Korea, Republic of (South Korea", "_Other Countries and Territorie"]
    assert cbam.match_country_sheet("Japan", sheets, CFG) == ("Japan", True)
    assert cbam.match_country_sheet("Korea, Republic of (South Korea)", sheets, CFG) == ("Korea, Republic of (South Korea", True)


def test_match_country_sheet_falls_back_to_other_countries():
    sheets = ["Japan", "_Other Countries and Territorie"]
    assert cbam.match_country_sheet("Brazil", sheets, CFG) == ("_Other Countries and Territorie", False)


TABLE = [
    {"period": "Q1 2026", "published": "7 April 2026", "price": 75.36},
    {"period": "Q2 2026", "published": "6 July 2026", "price": 75.28},
    {"period": "Q3 2026", "published": "5 October 2026", "price": 82.32},
    {"period": "Q4 2026", "published": "4 January 2027", "price": None},
]


def test_select_price_uses_the_delivery_quarter_when_published():
    r = cbam.select_price(TABLE, "2026-08")
    assert r["price"] == 82.32 and r["exact"] is True


def test_select_price_uses_latest_published_when_quarter_is_not_published():
    r = cbam.select_price(TABLE, "2026-11")
    assert r["price"] == 82.32 and r["period"] == "Q3 2026" and r["exact"] is False


def test_select_price_for_a_future_year_uses_latest_and_says_so():
    assert cbam.select_price(TABLE, "2027-03")["exact"] is False


def test_select_price_without_any_price_is_an_error():
    with pytest.raises(ValueError):
        cbam.select_price([{"period": "Q4 2026", "published": "", "price": None}], "2026-11")
