import pytest

from sgb_deal_desk_agent.rules import pricing

CFG = {"window_months": 3, "min_origin_share": 0.02, "eu_members": ["DE", "FR", "GR"]}


def test_unit_value_converts_100kg_to_tons():
    # 212,878 EUR for 994.15 x 100 kg = 99.415 t -> about 2,141 EUR/t
    assert pricing.unit_value_eur_per_t(212878, 994.15) == pytest.approx(2141.3, abs=0.1)


@pytest.mark.parametrize("qty", [0, -1, None])
def test_unit_value_is_none_without_quantity(qty):
    assert pricing.unit_value_eur_per_t(1000, qty) is None


def test_monthly_unit_values_sums_cn_codes_before_dividing():
    rows = [
        {"month": "2026-01", "value_eur": 1000.0, "quantity_100kg": 10.0},  # 1 t
        {"month": "2026-01", "value_eur": 3000.0, "quantity_100kg": 10.0},  # 1 t -> 2000 EUR/t weighted
        {"month": "2026-02", "value_eur": 500.0, "quantity_100kg": 0.0},   # no quantity: dropped
    ]
    assert pricing.monthly_unit_values(rows) == [("2026-01", 2000.0)]


def test_trailing_window_takes_latest_months_only():
    values = [("2026-01", 1.0), ("2026-02", 2.0), ("2026-03", 3.0), ("2026-04", 4.0)]
    assert pricing.trailing(values, 3) == [("2026-02", 2.0), ("2026-03", 3.0), ("2026-04", 4.0)]


def test_trailing_window_with_fewer_months_keeps_all():
    assert pricing.trailing([("2026-01", 1.0)], 6) == [("2026-01", 1.0)]


def test_price_range_is_min_and_max():
    r = pricing.price_range([("2026-01", 2000.0), ("2026-02", 2100.0), ("2026-03", 2050.0)])
    assert r == {"low": 2000.0, "high": 2100.0, "months": ["2026-01", "2026-02", "2026-03"]}


def test_price_range_of_nothing_is_none():
    assert pricing.price_range([]) is None


def test_scale_to_volume_gives_totals():
    # the brief's worked example: 500 t, 2,000 to 2,100 EUR/t
    assert pricing.scale({"low": 2000.0, "high": 2100.0}, 500) == {"low": 1_000_000.0, "high": 1_050_000.0}


def test_scale_rejects_non_positive_volume():
    with pytest.raises(ValueError):
        pricing.scale({"low": 1.0, "high": 2.0}, 0)


@pytest.mark.parametrize(
    "code,expected",
    [("CN", True), ("JP", True), ("DE", False), ("GR", False), ("QS", False), ("INT_EU27_2020", False), ("EXT_EU27_2020", False), ("", False)],
)
def test_is_non_eu_country(code, expected):
    assert pricing.is_non_eu_country(code, CFG) is expected


def test_select_origins_drops_small_shares_and_reports_the_rest():
    listed, other = pricing.select_origins({"CN": 60.0, "JP": 38.0, "XX": 2.0 - 0.5}, 0.02)
    assert [c for c, _ in listed] == ["CN", "JP"]
    assert other == pytest.approx(1.5 / 99.5)
    assert listed[0][1] == pytest.approx(60 / 99.5)


def test_select_origins_empty():
    assert pricing.select_origins({}, 0.02) == ([], 0.0)
