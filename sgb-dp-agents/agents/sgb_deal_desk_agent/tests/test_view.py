import copy
from datetime import date

import pytest

from sgb_deal_desk_agent.rules import cbam, cbam_scenario, periods as per, rfq_analysis as ra
import cbam_fixture
from sgb_deal_desk_agent.tools.rfq_source import load_rfq_config
from sgb_deal_desk_agent.view import a2ui, charts, negotiation_view as nv
from sgb_deal_desk_agent.view.store import LocalChartStore

from test_rfq_analysis import RFQ, TODAY, row, sample_rows

CFG = per.load_analysis()


@pytest.fixture()
def results():
    rows = sample_rows()
    fb = cbam_fixture.load()
    scenario = cbam_scenario.build_scenario(
        {"countries": fb["countries"], "benchmarks": fb["benchmark_by_route_tco2e_per_t"]}, cbam.load_country_sheets(),
        75.32, cbam.load_cbam(), [2025, 2026, 2027, 2028])
    return {
        "prices": ra.analyze_prices(rows, RFQ, CFG, TODAY),
        "allocations": ra.analyze_allocations(rows, RFQ, CFG, TODAY),
        "cbam": scenario,
    }


def test_charts_are_png_images():
    png = charts.line_chart("t", "y", ["a", "b"], [{"name": "s", "values": [1.0, None]}])
    assert charts.is_png(png) and len(png) > 1000
    assert charts.is_png(charts.stacked_bar_chart("t", "y", ["a"], [{"name": "s", "values": [1.0]}]))
    assert charts.is_png(charts.grouped_bar_chart("t", "y", ["g"], [{"name": "s", "values": [None]}]))


def test_the_view_is_valid_a2ui_and_saves_its_charts(tmp_path, results):
    store = LocalChartStore(tmp_path)
    view = nv.build_view(results, store, "DRY-SGB-DE", chart_mode="png")
    a2ui.validate(view["messages"])
    assert {"prices_M120", "allocations", "cbam"} <= set(view["charts"])
    assert all((tmp_path / f"{name}.png").read_bytes()[:4] == b"\x89PNG" for name in view["charts"])


def test_sections_that_were_not_loaded_say_so_instead_of_inventing_data(tmp_path, results):
    view = nv.build_view({"prices": results["prices"]}, LocalChartStore(tmp_path), "DRY-SGB-DE")
    assert view["unavailable"]["cbam"] == "not loaded" and view["unavailable"]["drivers"] == "not loaded"
    assert any("not loaded" in str(c) for c in view["messages"][1]["updateComponents"]["components"])


def test_a_failed_source_is_named_in_the_view(tmp_path, results):
    results["drivers"] = {"fx": {"error": "ECB unreachable"}}
    view = nv.build_view(results, LocalChartStore(tmp_path), "DRY-SGB-DE")
    assert view["unavailable"]["drivers.fx"] == "ECB unreachable"


def test_facts_are_written_from_the_numbers_and_never_recommend_a_price(results):
    facts = nv.price_facts(results["prices"])
    text = " ".join(facts)
    assert "M120: Over two years" in text and "Lowest price in 2026Q4" in text
    for word in ("should pay", "target price", "recommend", "negotiate down to"):
        assert word not in text.lower()


def test_empty_grades_are_reported_in_the_facts(results):
    assert "M080: No price data in the review window." in nv.price_facts(results["prices"])


def test_unavailable_prices_do_not_break_the_view(tmp_path):
    view = nv.build_view({"prices": {"error": "RFQ data source is not configured"}}, LocalChartStore(tmp_path), "X")
    assert view["unavailable"]["prices"].startswith("RFQ data source")


# --- A2UI validation -------------------------------------------------------------------------------------------------


def _surface():
    s = a2ui.Surface()
    t = s.text("hi", "h1")
    return s, s.column([t])


def test_a_valid_surface_passes():
    s, root = _surface()
    a2ui.validate(s.messages(root))


def test_unknown_component_types_are_rejected():
    s, root = _surface()
    msgs = s.messages(root)
    msgs[1]["updateComponents"]["components"].append({"id": "x1", "component": "Chart", "data": []})
    with pytest.raises(a2ui.A2uiError, match="basic component"):
        a2ui.validate(msgs)


def test_a_missing_child_is_rejected():
    s = a2ui.Surface()
    root = s.column(["ghost"])
    with pytest.raises(a2ui.A2uiError, match="not defined"):
        a2ui.validate(s.messages(root))


def test_orphan_components_are_rejected():
    s, root = _surface()
    s.text("never used")
    with pytest.raises(a2ui.A2uiError, match="not reachable"):
        a2ui.validate(s.messages(root))


def test_cycles_are_rejected():
    s, root = _surface()
    msgs = s.messages(root)
    msgs[1]["updateComponents"]["components"][-1]["children"].append("root")
    with pytest.raises(a2ui.A2uiError, match="contains itself"):
        a2ui.validate(msgs)


def test_protocol_fields_are_checked_by_the_official_schema():
    s, root = _surface()
    msgs = copy.deepcopy(s.messages(root))
    msgs[0]["createSurface"]["rooot"] = "x"
    with pytest.raises(a2ui.A2uiError, match="schema"):
        a2ui.validate(msgs)


def test_the_cbam_tab_shows_the_published_quarters_and_the_calculation_steps(tmp_path):
    fb = cbam_fixture.load()
    scenario = cbam_scenario.build_scenario(
        {"countries": fb["countries"], "benchmarks": fb["benchmark_by_route_tco2e_per_t"]}, cbam.load_country_sheets(), 77.65, cbam.load_cbam(),
        [2025, 2026, 2027, 2028], actual={2026: {1: 75.36, 2: 75.28, 3: 82.32}})
    view = nv.build_view({"cbam": scenario}, LocalChartStore(tmp_path), "X")
    comps = view["messages"][1]["updateComponents"]["components"]
    tables = [c for c in comps if c["component"] == "DataTable"]
    headers = {col["header"] for t in tables for col in t["columns"]}
    cells = {str(v) for t in tables for row in t["rows"] for v in row.values()}
    assert "Q3 2026" in headers and {"589.78", "7.1645", "1.7345"} <= cells
    assert any(c["component"] == "MaterialExpansionPanel" and c["title"].startswith("Calculation steps at") for c in comps)
    assert any(t.get("caption", "").startswith("Published certificate prices, quarter by quarter") for t in tables)


def test_the_goes_prices_get_a_chart_a_table_and_their_key_messages(tmp_path, results):
    from sgb_deal_desk_agent.tools import goes_price_client as gp

    rows = [{"semester": half, "mill": "BAO", "destination": "DT Neumark", "mill_grade": "B20R070", "grade": "M070",
             "contracted": 20.0, "price_eur": price} for half, price in (("2026H1", 2220.0), ("2026H2", 2150.0))]
    results["drivers"] = {"goes_prices": gp.build_driver(rows, gp.load_config(), date(2026, 12, 9), date(2026, 7, 4))}
    view = nv.build_view(results, LocalChartStore(tmp_path), "DRY-SGB-DE")
    a2ui.validate(view["messages"])
    assert "driver_goes_prices" in view["charts"]
    text = str(view["messages"][1]["updateComponents"]["components"])
    assert "SGB-SMIT GOES Prices" in text and "M070 BAO (China): 2,150 EUR/t in 2026H2" in text and "B20R070" in text


def test_the_volume_sentence_says_when_two_plants_are_combined():
    alloc = {"latest_period": "2026Q4", "totals": {"2026Q4": 1725000.0}, "suppliers": {"A": {"2026Q4": 1.0}},
             "largest_share_latest": None, "delivered_vs_allocated": {"detail": "x"}, "plants": ["SGB-CZ", "SGB-DE"]}
    assert nv.volume_facts(alloc)[0] == "Total allocated in 2026Q4 (SGB-CZ and SGB-DE combined): 1,725 t across 1 suppliers."
    alloc["plants"] = ["SGB-DE"]
    assert "(SGB-DE)" in nv.volume_facts(alloc)[0] and "combined" not in nv.volume_facts(alloc)[0]


def test_a_news_item_without_a_why_sentence_shows_its_topic_and_impact(tmp_path, results):
    results["risk"] = {"level": "medium", "items": [{"date": "2026-11-01", "title": "Tariff news", "topic": "trade_measures",
                                                      "impact": "raises_price", "url": "https://example.com/x"}]}
    view = nv.build_view(results, LocalChartStore(tmp_path), "DRY-SGB-DE")
    text = str(view["messages"][1]["updateComponents"]["components"])
    assert "Topic: trade measures; could raise prices" in text
