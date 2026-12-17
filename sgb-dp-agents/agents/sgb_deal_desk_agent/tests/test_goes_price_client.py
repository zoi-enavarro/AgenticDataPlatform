"""SGB-SMIT's own GOES contract prices (the GOES master file), read from a small workbook built in the test."""

from __future__ import annotations

from datetime import date

import openpyxl
import pytest

from sgb_deal_desk_agent.tools import goes_price_client as gp
from sgb_deal_desk_agent.tools._http import SourceError

HEADER = ["", "Year", "Semester", "Steel Mill", "Supply Chain", "Destination", "Mill Grade", "Contract NO", "Grade",
          "Harmonized Grade", "Trading House", "Width", "Contracted (MT)", "Currency", "Price", "Price in EUR",
          "Spend\n(local currency)", "Spend\n(EUR)"]
TODAY = date(2026, 12, 9)


def row(semester, mill, grade, price, mt, mill_grade="B20R070", destination="DT Neumark"):
    return [None, int(semester[:4]), semester, mill, mill, destination, mill_grade, "contract", f"{grade}-20", grade, "No",
            "FW", mt, "EUR", price, price, None, None]


ROWS = [
    row("2024H1", "BAO", "M070", 2780, 20),  # before the two-year window
    row("2024H2", "BAO", "M070", 2900, 100),
    row("2025H2", "BAO", "M070", 2750, 200, "B20R070"), row("2025H2", "BAO", "M070", 2850, 100, "B23R070"),
    row("2026H1", "BAO", "M070", 2220, 20, "B20R070LN"),
    row("2026H2", "BAO", "M070", 2150, 0, "B20R070LN"), row("2026H2", "BAO", "M070", 2250, 0, "B23R070LN"),
    row("2025H2", "TKES", "M070", 3335, 20), row("2026H2", "TKES", "M070", 3050, 100),
    row("2025H2", "JFE", "M070", 3370, 1000), row("2026H2", "JFE", "M070", 2810, 1100),
    row("2025H2", "BAO", "M120", 1920, 200), row("2026H2", "BAO", "M120", 1570, 300),
    row("2026H2", "BAO", "M070", 9999, 50, destination="PT Regensburg"),  # another destination: ignored
    row("2026H2", "NSC", "M070", 9999, 50),  # a mill that is not asked for: ignored
]


def workbook(path, rows=ROWS, sheet="GOES Contract"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    ws.cell(row=2, column=3, value="GOES Pricing")  # the real sheet has a banner above the header
    for c, h in enumerate(HEADER, start=1):
        ws.cell(row=4, column=c, value=h)
    for r, values in enumerate(rows, start=5):
        for c, v in enumerate(values, start=1):
            ws.cell(row=r, column=c, value=v)
    wb.save(path)


@pytest.fixture()
def driver(tmp_path):
    path = tmp_path / "GOES Master File-20260704.xlsx"
    workbook(path)
    return gp.fetch_goes_prices(TODAY, path)


def by_name(driver):
    return {s["name"]: s["values"] for s in driver["series"]}


def test_each_series_is_the_average_price_per_half_year_inside_the_two_year_window(driver):
    assert driver["labels"] == ["2024H2", "2025H1", "2025H2", "2026H1", "2026H2"]  # 2024H1 is outside the window
    series = by_name(driver)
    assert series["M070 BAO (China)"] == [2900.0, None, 2800.0, 2220.0, 2200.0]  # two prices in a half-year are averaged
    assert series["M070 TKES (Europe)"] == [None, None, 3335.0, None, 3050.0]
    assert series["M120 BAO (China)"] == [None, None, 1920.0, None, 1570.0]
    assert driver["unit"] == "EUR/t"


def test_other_destinations_and_other_mills_are_ignored(driver):
    assert 9999.0 not in [v for s in driver["series"] for v in s["values"]]


def test_the_facts_give_the_latest_price_and_the_change_on_the_previous_half_year(driver):
    facts = " ".join(driver["facts"])
    assert "M070 TKES (Europe): 3,050 EUR/t in 2026H2, down 8.5% on 2025H2" in facts
    assert "M070 JFE (Japan): 2,810 EUR/t in 2026H2, down 16.6% on 2025H2" in facts


def test_a_latest_half_year_without_contracted_tonnes_is_marked(driver):
    bao = next(f for f in driver["facts"] if f.startswith("M070 BAO"))
    assert "not yet contracted" in bao
    assert "not yet contracted" not in next(f for f in driver["facts"] if f.startswith("M070 TKES"))


def test_the_table_lists_each_contract_price_of_the_last_two_half_years(driver):
    rows = driver["table"]["rows"]
    assert {r["period"] for r in rows} == {"2026H1", "2026H2"}
    assert any(r["series"] == "M070 BAO (China)" and r["mill_grade"] == "B23R070LN" and r["price"] == "2,250" for r in rows)


def test_the_note_names_the_source_and_the_file_date(driver):
    assert "20260704" not in driver["note"] and "4 Jul 2026" in driver["note"]
    assert driver["as_of"] == "2026-07-04" and "GOES master file" in driver["source"]


def test_a_missing_file_sheet_or_column_is_named(tmp_path):
    with pytest.raises(SourceError, match="not found"):
        gp.fetch_goes_prices(TODAY, tmp_path / "nope.xlsx")
    workbook(tmp_path / "other.xlsx", sheet="Other")
    with pytest.raises(SourceError, match="sheet"):
        gp.fetch_goes_prices(TODAY, tmp_path / "other.xlsx")
    wb = openpyxl.Workbook()
    wb.active.title = "GOES Contract"
    wb.active.cell(row=4, column=2, value="Year")
    wb.save(tmp_path / "bad.xlsx")
    with pytest.raises(SourceError, match="column"):
        gp.fetch_goes_prices(TODAY, tmp_path / "bad.xlsx")


def test_a_file_without_any_requested_price_fails_loudly(tmp_path):
    workbook(tmp_path / "empty.xlsx", [row("2026H2", "NSC", "M070", 3000, 10)])
    with pytest.raises(SourceError, match="no contract price"):
        gp.fetch_goes_prices(TODAY, tmp_path / "empty.xlsx")


def test_an_unconfigured_source_says_which_variable_to_set(monkeypatch):
    monkeypatch.delenv("SGB_GOES_FILE", raising=False)
    monkeypatch.delenv("ADK_LOCAL_DEV", raising=False)
    with pytest.raises(SourceError, match="SGB_GOES_FILE"):
        gp.configured_path()


def test_a_file_name_without_a_date_falls_back_to_the_date_the_workbook_was_saved(tmp_path):
    path = tmp_path / "GOES_Master_File.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "GOES Contract"
    for c, h in enumerate(HEADER, start=1):
        ws.cell(row=4, column=c, value=h)
    for r, values in enumerate(ROWS, start=5):
        for c, v in enumerate(values, start=1):
            ws.cell(row=r, column=c, value=v)
    wb.save(path)  # openpyxl stamps the save time itself
    saved = openpyxl.load_workbook(path).properties.modified.date()
    out = gp.fetch_goes_prices(TODAY, path)
    assert out["as_of"] == saved.isoformat() and "file last saved on" in out["note"]
