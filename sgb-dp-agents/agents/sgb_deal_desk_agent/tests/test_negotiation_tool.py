"""The three tools of the negotiation view, run against a small workbook built in the test (no real data, no network)."""

from __future__ import annotations

from datetime import date

import cbam_fixture
import openpyxl
import pytest

from sgb_deal_desk_agent.tools import cbam_client, negotiation_tool as nt, rfq_source
from sgb_deal_desk_agent.tools._http import SourceError

HEADER = ["Region", "SSG-BU", "SSG-Plant", "Period", "Supplier", "Core", "Grade", "Nego Start-Price\n(per kg)",
          "CBAM incl. in Price", "Price \n(per kg)", "Incoterm", "Price  Basis", "Allocated\n(kg)", "Actual\n(kg)"]


class Ctx:
    def __init__(self):
        self.state = {}


def workbook(path, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Cores_Data"
    ws.cell(row=2, column=4, value="SGB-SMIT Group - Cores")  # the real sheet has a banner above the header
    for c, h in enumerate(HEADER, start=1):
        ws.cell(row=16, column=c, value=h)
    for r, values in enumerate(rows, start=17):
        for c, v in enumerate(values, start=1):
            ws.cell(row=r, column=c, value=v)
    wb.save(path)


def data_row(period, supplier, grade, price, first=None, allocated=1000, plant="SGB-DE"):
    return ["EU", "DRY", plant, period, supplier, "Assembled Core", grade, first, None, price, "DAP", "Date of Delivery", allocated, 5]


ROWS = [
    data_row("2026Q3", "LTC, IT", "M120", 3.35, first=3.45), data_row("2026Q4", "LTC, IT", "M120", 3.50, first=3.60),
    data_row("2026Q3", "PTTX, CN", "M120", 2.22), data_row("2026Q4", "PTTX, CN", "M120", 2.22),
    data_row("2026Q4", "Enpay, SK", "M120", 3.39, allocated=500, plant="SGB-CZ"),
    data_row("2026Q4", "Enpay, SK", "M095", None, allocated=0),
]


@pytest.fixture(autouse=True)
def _today(monkeypatch):
    """The tools read today's date; freeze it so the review window of the test data does not move."""

    class Fixed(date):
        @classmethod
        def today(cls):
            return date(2026, 11, 23)

    monkeypatch.setattr(nt, "date", Fixed)


@pytest.fixture()
def xlsx(tmp_path, monkeypatch):
    path = tmp_path / "rfq.xlsx"
    workbook(path, ROWS)
    monkeypatch.setenv("SGB_RFQ_FILE", str(path))
    return path


def test_the_reader_maps_columns_despite_line_breaks_and_ignores_the_actual_column(xlsx):
    rows = rfq_source.read_rows(xlsx)
    assert rows[0]["price"] == 3.35 and rows[0]["first_offer"] == 3.45 and rows[0]["allocated"] == 1000
    assert all("actual" not in r for r in rows)
    assert rows[-1]["price"] is None  # a blank price is None, not zero


def test_the_reader_names_a_missing_column(tmp_path):
    wb = openpyxl.Workbook()
    wb.active.title = "Cores_Data"
    wb.active.cell(row=16, column=1, value="Region")
    wb.save(tmp_path / "bad.xlsx")
    with pytest.raises(SourceError, match="column"):
        rfq_source.read_rows(tmp_path / "bad.xlsx")


def test_the_reader_reports_a_missing_file_and_a_missing_sheet(tmp_path):
    with pytest.raises(SourceError, match="not found"):
        rfq_source.read_rows(tmp_path / "nope.xlsx")
    wb = openpyxl.Workbook()
    wb.save(tmp_path / "other.xlsx")
    with pytest.raises(SourceError, match="sheet"):
        rfq_source.read_rows(tmp_path / "other.xlsx")


def test_decimal_commas_in_text_cells_are_read_as_numbers():
    assert rfq_source._number("3,88") == 3.88 and rfq_source._number("TBD") is None and rfq_source._number(True) is None


def test_an_unconfigured_source_says_which_variable_to_set(monkeypatch):
    monkeypatch.delenv("SGB_RFQ_FILE", raising=False)
    with pytest.raises(SourceError, match="SGB_RFQ_FILE"):
        rfq_source.configured_path()


def test_analyze_rfq_returns_sentences_and_keeps_the_series_in_the_state(xlsx):
    ctx = Ctx()
    out = nt.analyze_rfq("dry-sgb-de", ctx)
    assert out["rfq_id"] == "DRY-SGB-DE"
    assert any(s.startswith("M120: Over two years") for s in out["price_facts"])
    assert ctx.state[nt.RESULTS_KEY]["prices"]["grades"]["M120"]["suppliers"]["LTC, IT"]["2026Q4"] == 3.5
    # The model gets sentences, not the series behind the charts.
    assert set(out) == {"rfq_id", "review_window_periods", "price_facts", "volume_facts", "supplier_countries", "limits"}
    assert out["supplier_countries"] == ["CN", "IT"]  # the price rows of SGB-DE; Enpay SK only has a CZ row
    assert out["limits"]


def test_analyze_rfq_accepts_the_rfq_name_the_business_uses(xlsx):
    # Florian's name for the pilot RFQ works as well as our short ID, in any case and with stray spaces.
    for text in ("SSG-RFQ: EU / BU DRY & DT: Cores & Laminations", "  ssg-rfq:  EU / BU DRY & DT: cores & laminations "):
        out = nt.analyze_rfq(text, Ctx())
        assert out["rfq_id"] == "DRY-SGB-DE", text


def test_analyze_rfq_declines_an_rfq_outside_the_pilot(xlsx):
    out = nt.analyze_rfq("DRY-SGB-CZ", Ctx())
    assert out["error"] == "rfq_not_in_pilot" and "DRY-SGB-DE" in out["detail"]


def test_analyze_rfq_reports_a_missing_source_and_remembers_it(monkeypatch):
    monkeypatch.delenv("SGB_RFQ_FILE", raising=False)
    ctx = Ctx()
    out = nt.analyze_rfq("DRY-SGB-DE", ctx)
    assert out["error"] == "source_unavailable"
    assert "error" in ctx.state[nt.RESULTS_KEY]["prices"]


def test_cbam_scenario_shows_the_stored_read_warning(monkeypatch):
    def boom(cfg, *a, **k):
        raise SourceError("offline")

    monkeypatch.setattr(cbam_client, "_cache", {})
    monkeypatch.setattr(cbam_client, "load_price_table_info", lambda cfg: ([{"period": "Q1 2026", "published": "x", "price": 75.36}, {"period": "Q2 2026", "published": "x", "price": 75.28}], {"source": "live", "warnings": []}))
    fb = cbam_fixture.load()
    monkeypatch.setattr(cbam_client, "load_parameters", lambda cfg: {"countries": fb["countries"], "benchmarks": fb["benchmark_by_route_tco2e_per_t"], "source": "stored", "as_of": fb["source"]["as_of"], "warnings": ["live read failed"]})
    ctx = Ctx()
    out = nt.calculate_cbam_scenario(ctx)
    assert out["certificate_price_eur_per_tco2"] == 75.32
    assert out["eur_per_ton_eu_standard"]["CN"][2027] == pytest.approx(604, abs=1)
    assert "live read failed" in out["notes"]
    assert ctx.state[nt.RESULTS_KEY]["cbam"]["countries"]["CN"]["by_year"][2028]["eu_standard"] == pytest.approx(672, abs=1)


def test_cbam_scenario_failure_is_reported_not_estimated(monkeypatch):
    def boom(cfg):
        raise SourceError("Commission page unreachable")

    monkeypatch.setattr(cbam_client, "load_price_table_info", boom)
    ctx = Ctx()
    out = nt.calculate_cbam_scenario(ctx)
    assert out["error"] == "source_unavailable" and "unreachable" in out["detail"]
    assert ctx.state[nt.RESULTS_KEY]["cbam"]["error"]


def test_the_view_needs_an_analysis_first():
    assert nt.build_negotiation_view(Ctx())["error"] == "nothing_to_show"


def test_the_full_flow_builds_a_valid_view_and_a_preview_page(xlsx, tmp_path, monkeypatch):
    monkeypatch.setenv("SGB_PREVIEW_DIR", str(tmp_path / "out"))
    ctx = Ctx()
    nt.analyze_rfq("DRY-SGB-DE", ctx)
    ctx.state[nt.RISK_KEY] = {"level": "medium", "items": [{"date": "2026-11-01", "title": "Tariff news", "why": "Raises prices.", "url": "https://example.com/x"}]}
    out = nt.build_negotiation_view(ctx)
    assert out["status"] == "view_built" and "prices_M120" in out["charts"]
    assert out["not_available"]["cbam"] == "not loaded"
    assert (tmp_path / "out" / "preview.html").is_file()
    components = ctx.state[nt.MESSAGES_KEY][1]["updateComponents"]["components"]
    assert any(c["component"] == "VegaChart" for c in components)  # interactive charts by default, no image files
    assert ctx.state[nt.MESSAGES_KEY][0]["createSurface"]["surfaceId"].startswith("deal_desk_")
