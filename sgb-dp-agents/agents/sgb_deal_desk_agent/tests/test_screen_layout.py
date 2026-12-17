"""The screen reads easily: short bullets first, interactive charts, real tables, long notes folded away (2026-11-27)."""

from __future__ import annotations

import json

import pytest

from sgb_deal_desk_agent.rules import trend
from sgb_deal_desk_agent.view import a2ui, negotiation_view as nv, vega
from sgb_deal_desk_agent.view.store import LocalChartStore

from test_view import results  # noqa: F401  (pytest fixture)


def _components(view):
    return view["messages"][1]["updateComponents"]["components"]


def test_changes_are_written_in_words_without_a_sign_after_the_verb(results):  # noqa: F811
    text = " ".join(nv.price_facts(results["prices"]))
    assert ("fell " in text or "rose " in text) and "fell -" not in text and "rose +" not in text and "moved" not in text
    assert nv._verb(-10.6) == "fell 10.6%" and nv._verb(6.0) == "rose 6.0%" and nv._verb(0.01) == "stayed the same"
    assert trend.movement(-8.24) == "down 8.2%" and trend.movement(0.0) == "unchanged"


def test_dates_are_written_for_people():
    assert trend.readable("2026-09") == "Sep 2026" and trend.readable("2026-11-19") == "19 Nov 2026"
    assert trend.readable("2026Q4") == "2026Q4"


def test_by_default_charts_are_interactive_and_no_image_is_sent(tmp_path, results):  # noqa: F811
    view = nv.build_view(results, LocalChartStore(tmp_path), "DRY-SGB-DE")
    comps = _components(view)
    assert any(c["component"] == "VegaChart" for c in comps) and not any(c["component"] == "Image" for c in comps)
    assert not list(tmp_path.iterdir()), "no chart files are written in the interactive mode"
    assert len(json.dumps(view["messages"])) < 300_000  # far below the Gemini Enterprise limit of about 1 MB


def test_png_mode_still_works_as_a_fallback(tmp_path, results, monkeypatch):  # noqa: F811
    monkeypatch.setenv(nv.CHART_MODE_ENV, "png")
    comps = _components(nv.build_view(results, LocalChartStore(tmp_path), "DRY-SGB-DE"))
    assert any(c["component"] == "Image" for c in comps) and not any(c["component"] == "VegaChart" for c in comps)


def test_tables_are_real_tables_with_numbers_aligned_right(tmp_path, results):  # noqa: F811
    tables = [c for c in _components(nv.build_view(results, LocalChartStore(tmp_path), "X")) if c["component"] == "DataTable"]
    assert tables and all(t.get("caption") for t in tables), "every table has a title"
    price = next(t for t in tables if t["caption"].startswith("Price per supplier and quarter"))
    assert price["columns"][0]["align"] == "start" and all(col["align"] == "end" for col in price["columns"][1:])


def test_long_notes_and_calculation_steps_are_folded_away(tmp_path, results):  # noqa: F811
    comps = _components(nv.build_view(results, LocalChartStore(tmp_path), "X"))
    panels = [c for c in comps if c["component"] == "MaterialExpansionPanel"]
    assert {p["title"].split(" at ")[0] for p in panels} >= {"Calculation steps", "Good to know: assumptions and sources"}
    assert all(p["expanded"] is False for p in panels)


def test_key_messages_are_short_bullets_under_headings(tmp_path, results):  # noqa: F811
    comps = _components(nv.build_view(results, LocalChartStore(tmp_path), "X"))
    texts = [c["text"] for c in comps if c["component"] == "Text"]
    assert any(t.startswith("**M120**\n\n- Over two years") for t in texts)
    assert {"Prices", "Volumes"} <= {c["text"] for c in comps if c["component"] == "Text" and c.get("variant") == "h3"}


def test_a_long_note_becomes_one_sentence_per_bullet():
    note = "Source: T&D Europe (licence CC BY-NC-SA 4.0). Index base April 2017 = 100. The newest month is 2026-09."
    assert nv.sentences(note) == ["Source: T&D Europe (licence CC BY-NC-SA 4.0).", "Index base April 2017 = 100.", "The newest month is 2026-09."]
    assert nv.bullets(["a", "", "b"]) == "- a\n- b"


def test_the_line_chart_spec_keeps_the_period_order_and_draws_averages_thicker():
    spec = vega.line_chart("t", "EUR/kg", ["2026Q3", "2026Q4"], [
        {"name": "A, IT", "values": [3.4, None]},
        {"name": "Average, all suppliers", "values": [3.4, 3.5], "emphasis": True, "color": "#5f6368"},
    ])
    assert spec["encoding"]["x"]["sort"] == ["2026Q3", "2026Q4"]
    assert len(spec["data"]["values"]) == 3, "missing values are left out, never drawn as zero"
    assert spec["encoding"]["color"]["scale"]["range"][1] == "#5f6368"
    assert spec["encoding"]["strokeWidth"]["condition"]["test"] == "datum.strong"


def test_new_components_must_have_their_children_defined():
    s = a2ui.Surface()
    root = s.panel("Notes", ["ghost"])
    with pytest.raises(a2ui.A2uiError, match="not defined"):
        a2ui.validate(s.messages(root))
