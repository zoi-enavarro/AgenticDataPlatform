from datetime import date

import pytest

from sgb_deal_desk_agent.rules import cbam, cbam_scenario as cs
import cbam_fixture

CFG = cbam.load_cbam()
CODES = cbam.load_country_sheets()
YEARS = [2025, 2026, 2027, 2028]


@pytest.fixture(scope="module")
def params():
    fb = cbam_fixture.load()
    return {"countries": fb["countries"], "benchmarks": fb["benchmark_by_route_tco2e_per_t"]}


def test_price_is_the_mean_of_the_latest_years_published_quarters():
    table = [
        {"period": "Q1 2026", "price": 75.36}, {"period": "Q2 2026", "price": 75.28},
        {"period": "Q3 2026", "price": 82.32}, {"period": "Q4 2025", "price": 70.0},
    ]
    got = cs.scenario_price(table)
    assert got["price"] == 77.65 and got["quarters"] == [1, 2, 3] and "Q1-Q3 2026" in got["basis"]
    # The business example used the two quarters published at the time: 75.32.
    assert cs.scenario_price(table[:2])["price"] == 75.32


def test_price_rows_are_found_by_period_not_position():
    table = [{"period": "Q2 2026", "price": 80.0}, {"period": "Q1 2026", "price": 70.0}, {"period": "week 3 2027", "price": 1.0}]
    assert cs.scenario_price(table)["price"] == 75.0


def test_no_readable_price_is_an_error():
    with pytest.raises(ValueError):
        cs.scenario_price([{"period": "week 1", "price": 5.0}])


def test_eu_standard_bars_reproduce_the_business_example(params):
    # Chart in the requirements document: EUR/t GOES at a certificate price of 75.32.
    s = cs.build_scenario(params, CODES, 75.32, CFG, YEARS)
    expected = {"CN": (604, 672), "KR": (354, 400), "JP": (290, 332)}
    for code, (y2027, y2028) in expected.items():
        by_year = s["countries"][code]["by_year"]
        assert by_year[2027]["eu_standard"] == pytest.approx(y2027, abs=1)
        assert by_year[2028]["eu_standard"] == pytest.approx(y2028, abs=1)


def test_supplier_specific_bars_reproduce_the_example_when_the_implied_emissions_are_supplied(params):
    implied = {"CN": 2.47, "KR": 2.38, "JP": 2.31}
    s = cs.build_scenario(params, CODES, 75.32, CFG, YEARS, supplier_emissions=implied)
    expected = {"CN": (59, 65), "KR": (52, 59), "JP": (47, 54)}
    for code, (y2027, y2028) in expected.items():
        by_year = s["countries"][code]["by_year"]
        assert by_year[2027]["supplier_specific"] == pytest.approx(y2027, abs=1.5)
        assert by_year[2028]["supplier_specific"] == pytest.approx(y2028, abs=1.5)


def test_without_supplier_emissions_the_answer_says_so(params):
    s = cs.build_scenario(params, CODES, 75.32, CFG, YEARS, supplier_emissions={})
    assert "supplier_specific" not in s["countries"]["CN"]["by_year"][2027]
    assert any("Supplier-reported" in n for n in s["notes"])


def test_supplier_cost_never_goes_below_zero(params):
    s = cs.build_scenario(params, CODES, 75.32, CFG, YEARS, supplier_emissions={"JP": 0.5})
    assert s["countries"]["JP"]["by_year"][2027]["supplier_specific"] == 0.0


def test_a_country_without_a_default_is_left_out_with_a_note(params):
    s = cs.build_scenario(params, {**CODES, "KR": "No such sheet"}, 75.32, CFG, YEARS)
    assert "KR" not in s["countries"] and any("KR" in n for n in s["notes"])


def test_the_year_before_the_definitive_period_has_no_certificate_cost(params):
    s = cs.build_scenario(params, CODES, 75.32, CFG, YEARS)
    assert s["years"] == [2025, 2026, 2027, 2028]
    for code in ("CN", "KR", "JP"):
        y2025 = s["countries"][code]["by_year"][2025]
        assert y2025["eu_standard"] == 0.0 and y2025["no_certificate_cost"] and y2025["supplier_specific"] == 0.0
    assert any("2025: no CBAM certificate cost" in n for n in s["notes"])


def test_validated_values_come_from_the_configured_assumption_and_say_so(params):
    s = cs.build_scenario(params, CODES, 75.32, CFG, YEARS)
    assert s["countries"]["CN"]["by_year"][2027]["supplier_specific"] == pytest.approx(59, abs=1.5)
    assert "business example" in s["supplier_basis"] and any("assumption" in n for n in s["notes"])


def test_the_years_are_derived_from_today_and_move_on_every_year():
    # No year before the definitive period (2026) is shown: the scenario starts in the current year.
    assert cs.scenario_years(date(2026, 11, 23), CFG) == [2026, 2027, 2028]
    assert cs.scenario_years(date(2027, 1, 2), CFG) == [2027, 2028, 2029]


def test_without_a_year_before_2026_a_note_says_costs_arise_from_2026(params):
    s = cs.build_scenario(params, CODES, 75.32, CFG, [2026, 2027, 2028])
    assert any("arise from 2026 onwards" in n for n in s["notes"])
    assert not any("no CBAM certificate cost" in n for n in s["notes"])
    assert "years" not in CFG["scenario"], "the years must never be typed into the configuration"


def test_steps_match_the_confirmed_china_example_and_are_shown_to_four_decimals(params):
    # The method e-mail example, confirmed by procurement with the Dutch customs calculator.
    s = cs.build_scenario(params, CODES, 82.32, CFG, YEARS)
    cn = s["countries"]["CN"]["by_year"][2026]
    assert cn["emissions_with_markup"] == 8.899 and cn["free_allocation"] == 1.7345 and cn["chargeable_tco2e_per_t"] == 7.1645
    assert cn["eu_standard"] == 589.78 and cn["markup"] == 0.10 and cn["free_share"] == 0.975


def test_nothing_is_rounded_before_the_final_figure(params):
    # Rounding the steps to 3 digits first (8.90 - 1.73 = 7.17) would give 590.23; full precision gives 589.78.
    s = cs.build_scenario(params, CODES, 82.32, CFG, YEARS)
    assert s["countries"]["CN"]["by_year"][2026]["eu_standard"] != round((8.90 - 1.73) * 82.32, 2)


ACTUAL = {2026: {1: 75.36, 2: 75.28, 3: 82.32}}


def test_a_year_with_published_prices_is_calculated_quarter_by_quarter(params):
    s = cs.build_scenario(params, CODES, 77.65, CFG, YEARS, actual=ACTUAL)
    y2026 = s["countries"]["CN"]["by_year"][2026]
    # Q3 2026 is the quarter of the method e-mail that procurement confirmed: about 590 EUR per ton for China.
    assert y2026["by_quarter"]["Q3 2026"]["price"] == 82.32 and y2026["by_quarter"]["Q3 2026"]["eu_standard"] == 589.78
    assert y2026["by_quarter"]["Q1 2026"]["eu_standard"] == pytest.approx(7.164475 * 75.36, abs=0.01)
    assert y2026["price_basis"] == "published quarterly prices" and y2026["price_used"] == pytest.approx(77.65, abs=0.01)


def test_the_year_is_the_mean_of_its_quarters_and_later_years_stay_flat(params):
    s = cs.build_scenario(params, CODES, 77.65, CFG, YEARS, actual=ACTUAL)
    by_year = s["countries"]["CN"]["by_year"]
    quarters = [q["eu_standard"] for q in by_year[2026]["by_quarter"].values()]
    assert by_year[2026]["eu_standard"] == pytest.approx(sum(quarters) / 3, abs=0.01)
    assert by_year[2027]["price_basis"] == "flat scenario price" and "by_quarter" not in by_year[2027]


def test_without_published_prices_every_year_uses_the_flat_price(params):
    s = cs.build_scenario(params, CODES, 75.32, CFG, YEARS)
    assert all(v["by_year"][2026]["price_basis"] == "flat scenario price" for v in s["countries"].values())


def test_actual_prices_are_picked_by_period_text():
    table = [{"period": "Q3 2026", "price": 82.32}, {"period": "Q1 2026", "price": 75.36}, {"period": "Q4 2026", "price": None}, {"period": "week 3 2027", "price": 1.0}]
    assert cs.actual_prices(table) == {2026: {3: 82.32, 1: 75.36}}
