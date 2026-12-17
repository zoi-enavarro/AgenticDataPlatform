"""What the buyer reads: findings of the 2026-11-26 verification, kept fixed by tests."""

from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace

from sgb_deal_desk_agent.rules import cbam, cbam_scenario
from sgb_deal_desk_agent.tools import fx_client, risk_tool
from sgb_deal_desk_agent.view import a2ui, negotiation_view as nv

import cbam_fixture
from test_fx_history import POINTS, ecb_doc


def test_the_supplier_count_is_the_suppliers_with_volume_in_the_latest_period():
    alloc = {
        "latest_period": "2026Q4",
        "totals": {"2026Q3": 3000.0, "2026Q4": 1725000.0},
        "suppliers": {"A, IT": {"2026Q3": 1000.0, "2026Q4": 1000000.0}, "B, CN": {"2026Q4": 725000.0}, "C, TR": {"2026Q3": 2000.0}},
        "largest_share_latest": None,
        "delivered_vs_allocated": {"detail": "pending"},
    }
    assert "1,725 t across 2 suppliers" in nv.volume_facts(alloc)[0].replace("1725", "1,725")


def test_the_volumes_tab_says_the_plants_are_combined_and_the_prices_are_not():
    note = nv.volume_scope_note({"plants": ["SGB-CZ", "SGB-DE"], "price_plants": ["SGB-DE"]})
    assert note == "Allocated volumes combine SGB-CZ and SGB-DE. Prices are for SGB-DE only."
    assert nv.volume_scope_note({"plants": ["SGB-DE"], "price_plants": ["SGB-DE"]}) == ""


def test_the_six_month_movement_names_its_base_period():
    prices = {"currency": "EUR", "grades": {"M080": {
        "movement": {"first_period": "2024Q4", "last_period": "2026Q4", "first_avg": 4.03, "last_avg": 3.6,
                     "change_pct_window": -10.6, "change_pct_key_message_window": 6.0, "key_message_base_period": "2026Q2"},
        "most_competitive_latest": None, "eu_vs_china_latest": None, "latest_period": "2026Q4"}}}
    assert any("the last six months (2026Q2 to 2026Q4)" in f for f in nv.price_facts(prices))


def test_the_risk_tab_lists_only_items_with_a_price_impact_and_counts_the_rest():
    link = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/x"
    items = [
        {"title": "Safeguard", "url": link + "1", "date": "2026-11-17", "topic": "trade_tariff", "impact": "raises_price", "why": "costs"},
        {"title": "Service centre", "url": link + "2", "date": "2026-11-05", "topic": "logistics", "impact": "none", "why": "neutral"},
    ]
    ctx = SimpleNamespace(state={})
    risk_tool.assess_risk_level(items, ctx)
    assert [i["title"] for i in ctx.state["dd_risk"]["items"]] == ["Safeguard"] and ctx.state["dd_risk"]["other_items"] == 1


def test_table_cells_share_the_row_equally_so_columns_line_up():
    s = a2ui.Surface()
    root = s.table(["Supplier", "Price"], [["A", "1.00"], ["B", "2.00"]])
    msgs = s.messages(root)
    a2ui.validate(msgs)
    texts = [c for c in msgs[1]["updateComponents"]["components"] if c["component"] == "Text"]
    assert texts and all(c.get("weight") == 1 for c in texts)


def test_the_cbam_notes_say_which_figures_are_assumptions_and_upper_cases():
    fb = cbam_fixture.load()
    s = cbam_scenario.build_scenario({"countries": fb["countries"], "benchmarks": fb["benchmark_by_route_tco2e_per_t"]},
                                     cbam.load_country_sheets(), 77.65, cbam.load_cbam(), [2025, 2026, 2027, 2028])
    notes = " ".join(s["notes"])
    assert "assumption" in notes and "own quarter" in notes and "upper case" in notes and "Article 9" in notes


def test_the_usd_eur_facts_say_when_the_latest_month_is_not_complete():
    d = fx_client.fetch_history(date(2026, 11, 23), get=lambda url, accept="*/*": json.dumps(ecb_doc(POINTS)).encode())
    assert any("Nov 2026 value is the average of the 2 days published so far" in f for f in d["facts"])


def test_the_cbam_tool_returns_a_fixed_sentence_on_supplier_specific_values(monkeypatch):
    from sgb_deal_desk_agent.tools import negotiation_tool as nt

    fb = cbam_fixture.load()
    monkeypatch.setattr(nt.cbam_client, "load_price_table_info",
                        lambda cfg: ([{"period": "Q1 2026", "published": "x", "price": 75.36}], {"source": "live", "warnings": []}))
    monkeypatch.setattr(nt.cbam_client, "load_parameters",
                        lambda cfg: {"countries": fb["countries"], "benchmarks": fb["benchmark_by_route_tco2e_per_t"],
                                     "source": "stored", "as_of": fb["source"]["as_of"], "warnings": []})
    out = nt.calculate_cbam_scenario(SimpleNamespace(state={}))
    status = out["supplier_specific_status"]
    assert status.startswith("Supplier-reported values are only an illustration")
    assert "no accredited body has verified them" in status and "EU standard values apply" in status
    assert "validated" not in status.lower()


def _texts_of(s, component_id):
    """A DataTable as rows of cell texts, the header first."""
    table = {c["id"]: c for c in s._components}[component_id]
    fields = [col["field"] for col in table["columns"]]
    return [[col["header"] for col in table["columns"]]] + [[row.get(f, "") for f in fields] for row in table["rows"]]


def test_the_price_table_shows_every_supplier_in_every_quarter_and_the_averages():
    g = {"suppliers": {"A, IT": {"2026Q3": 3.35, "2026Q4": 3.5}, "B, CN": {"2026Q4": 2.22}},
         "averages": {"all": {"2026Q3": 3.35, "2026Q4": 2.86}, "eu": {"2026Q3": 3.35, "2026Q4": 3.5}, "china": {"2026Q4": 2.22}}}
    s = a2ui.Surface()
    rows = _texts_of(s, nv._price_table(s, g, ["2026Q2", "2026Q3", "2026Q4"]))
    assert rows[0] == ["Supplier", "2026Q3", "2026Q4"], "quarters without any price are left out"
    assert rows[1] == ["A, IT", "3.35", "3.50"] and rows[2] == ["B, CN", "–", "2.22"]
    assert [r[0] for r in rows[3:]] == ["Average, all suppliers", "Average, EU suppliers", "Average, China suppliers"]


def test_the_volume_table_shows_tonnes_per_supplier_and_quarter_with_totals():
    alloc = {"totals": {"2026Q3": 3000.0, "2026Q4": 1725000.0},
             "suppliers": {"A, IT": {"2026Q3": 1000.0, "2026Q4": 1000000.0}, "B, CN": {"2026Q4": 725000.0}, "C, TR": {"2026Q3": 2000.0}}}
    s = a2ui.Surface()
    rows = _texts_of(s, nv._volume_table(s, alloc))
    assert rows[0] == ["Supplier", "2026Q3", "2026Q4"] and rows[-1][0] == "Total"
    assert rows[3] == ["C, TR", "2", "–"] and rows[-1][2].replace(",", "") == "1725"


def test_a_link_is_a_borderless_button_that_opens_the_url_and_the_surface_stays_valid():
    s = a2ui.Surface()
    link = s.link("2026-11-17 - Safeguard", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc")
    msgs = s.messages(s.column([link]))
    a2ui.validate(msgs)
    button = next(c for c in msgs[1]["updateComponents"]["components"] if c["component"] == "Button")
    assert button["variant"] == "borderless"
    assert button["action"] == {"functionCall": {"call": "openUrl", "args": {"url": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc"}}}


def test_the_risk_tab_shows_titles_as_links_not_the_long_urls(tmp_path):
    from sgb_deal_desk_agent.view.store import LocalChartStore

    url = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc"
    risk = {"level": "high", "items": [{"date": "2026-11-17", "title": "Safeguard", "url": url, "why": "costs"}], "other_items": 0}
    view = nv.build_view({"risk": risk}, LocalChartStore(tmp_path), "X")
    comps = view["messages"][1]["updateComponents"]["components"]
    assert not any(url in c.get("text", "") for c in comps if c["component"] == "Text")
    [news] = [c for c in comps if c["component"] == "DataTable" and c.get("caption") == "Relevant news"]
    assert news["rows"][0]["url"] == url and "url" not in [col["field"] for col in news["columns"]]
    # The button sits in its own column: a cell with a button shows only the button, so the title and the reason
    # (the subtitle) must stay in a column without one.
    [title] = [col for col in news["columns"] if col["field"] == "title"]
    assert "actions" not in title and title["subtitleField"] == "why"
    assert news["rows"][0]["title"] == "Safeguard" and news["rows"][0]["why"] == "costs"
    [source] = [col for col in news["columns"] if col["field"] == "link"]
    assert source["actions"][0]["action"] == {"functionCall": {"call": "openUrl", "args": {"url": "$row.url"}}}


def test_charts_are_small_palette_pngs_so_the_screen_stays_below_the_gemini_enterprise_limit():
    import io

    from PIL import Image

    from sgb_deal_desk_agent.view import charts

    labels = [f"20{y}Q{q}" for y in (24, 25, 26) for q in (1, 2, 3, 4)]
    series = [{"name": f"S{i}", "values": [3 + i * 0.1 + q * 0.01 for q in range(len(labels))], "markers": True} for i in range(7)]
    png = charts.line_chart("Prices", "EUR/kg", labels, series, subtitle="test")
    assert Image.open(io.BytesIO(png)).mode == "P" and len(png) < 80_000
