"""analyze_price_drivers: every source on its own, a failing one is named and never blanks the others."""

from datetime import date

import pytest

from sgb_deal_desk_agent.tools import drewry_client, fx_client, goes_price_client, history_store, inflation_client, negotiation_tool as nt, tde_client
from sgb_deal_desk_agent.tools._http import SourceError


class Ctx:
    def __init__(self, state=None):
        self.state = state or {}


def driver(name, facts=None):
    return {"labels": ["2026-10"], "series": [{"name": name, "values": [1.0]}], "unit": "u", "source": f"{name} source",
            "as_of": "2026-11-23", "facts": facts or [f"{name}: fact."]}


@pytest.fixture()
def clients(monkeypatch, tmp_path):
    monkeypatch.setenv(history_store.ENV, str(tmp_path))
    seen = {}
    monkeypatch.setattr(fx_client, "fetch_history", lambda today: driver("fx"))
    monkeypatch.setattr(tde_client, "fetch_indices", lambda today: driver("index"))
    monkeypatch.setattr(goes_price_client, "fetch_goes_prices", lambda today: driver("goes_prices"))

    def inflation(countries, today):
        seen["countries"] = countries
        return driver("inflation")

    monkeypatch.setattr(inflation_client, "fetch_inflation", inflation)
    monkeypatch.setattr(drewry_client, "fetch_wci", lambda today, history=None: {
        "composite": driver("wci"), "shanghai": driver("routes"),
        "latest_record": {"date": "2026-11-19", "composite": 4176.0, "routes": {}}})
    return seen


def test_all_sources_return_and_the_state_gets_the_series(clients):
    ctx = Ctx()
    out = nt.analyze_price_drivers(ctx)
    assert set(out) == {"as_of", "inflation_countries", "fx", "index", "goes_prices", "inflation", "freight", "freight_shanghai"}
    assert out["fx"]["facts"] == ["fx: fact."]
    assert set(ctx.state[nt.RESULTS_KEY]["drivers"]) == {"fx", "index", "goes_prices", "inflation", "freight", "freight_shanghai"}


def test_inflation_countries_come_from_the_suppliers_of_the_analysed_rfq(clients):
    prices = {"grades": {"M120": {"suppliers": {"LTC, IT": {}, "PTTX, CN": {}, "TSPT, TR": {}}}}}
    nt.analyze_price_drivers(Ctx({nt.RESULTS_KEY: {"prices": prices}}))
    assert clients["countries"] == ["CN", "IT", "TR"]


def test_without_an_analysed_rfq_no_countries_are_assumed(clients):
    out = nt.analyze_price_drivers(Ctx())
    assert "countries" not in clients  # inflation was not even asked for
    assert "needs an RFQ ID" in out["inflation"]["error"] and "analyze_rfq" not in out["inflation"]["error"] and "facts" in out["fx"]


def test_one_failing_source_is_named_and_the_others_still_return(clients, monkeypatch):
    def boom(today):
        raise SourceError("T&D Europe: no PDF links on the page")

    monkeypatch.setattr(tde_client, "fetch_indices", boom)
    out = nt.analyze_price_drivers(Ctx({nt.RESULTS_KEY: {"prices": {"grades": {"M120": {"suppliers": {"LTC, IT": {}}}}}}}))
    assert out["index"] == {"error": "T&D Europe: no PDF links on the page"}
    assert "facts" in out["fx"] and "facts" in out["inflation"] and "facts" in out["freight"]


def test_an_unexpected_bug_in_a_source_does_not_crash_the_answer(clients, monkeypatch):
    monkeypatch.setattr(fx_client, "fetch_history", lambda today: 1 / 0)
    out = nt.analyze_price_drivers(Ctx())
    assert "ZeroDivisionError" in out["fx"]["error"] and "facts" in out["index"]


def test_a_drewry_failure_marks_both_freight_views(clients, monkeypatch):
    def boom(today, history=None):
        raise SourceError("Drewry: layout changed")

    monkeypatch.setattr(drewry_client, "fetch_wci", boom)
    out = nt.analyze_price_drivers(Ctx())
    assert out["freight"]["error"] == out["freight_shanghai"]["error"] == "Drewry: layout changed"


def test_the_newest_drewry_week_is_kept_for_the_next_run(clients):
    nt.analyze_price_drivers(Ctx())
    assert history_store.load("drewry_wci")[0]["date"] == "2026-11-19"


def test_a_snapshot_driver_is_shown_as_a_table_not_a_chart(clients, monkeypatch, tmp_path):
    from sgb_deal_desk_agent.view import negotiation_view as nv
    from sgb_deal_desk_agent.view.store import LocalChartStore

    snap = {**driver("routes"), "snapshot": True}
    view = nv.build_view({"drivers": {"freight_shanghai": snap}}, LocalChartStore(tmp_path), "X")
    assert "driver_freight_shanghai" not in view["charts"]


def test_a_failing_goes_price_file_is_named_and_the_others_still_return(clients, monkeypatch):
    def boom(today):
        raise SourceError("GOES master file is not configured: set SGB_GOES_FILE to the path of the file")

    monkeypatch.setattr(goes_price_client, "fetch_goes_prices", boom)
    out = nt.analyze_price_drivers(Ctx())
    assert "SGB_GOES_FILE" in out["goes_prices"]["error"] and "facts" in out["fx"] and "facts" in out["index"]
