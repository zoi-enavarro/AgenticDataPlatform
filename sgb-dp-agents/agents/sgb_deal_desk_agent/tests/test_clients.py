"""Parsers of the public sources. Samples copy the real layout seen on 2026-10-08; a layout change must fail loudly."""

import io
import json
from datetime import date, datetime

import openpyxl
import pytest

from sgb_deal_desk_agent.tools import cbam_client, comext_client, fx_client
from sgb_deal_desk_agent.tools._http import SourceError

PRICE_PAGE = """<html><body><table class="ecl-table"><caption>CBAM Certificate price</caption><thead><tr>
<th>Quarter of application</th><th>Date of publication</th><th>Price (EUR)</th></tr></thead><tbody>
<tr><td data-ecl-table-header="Quarter of application">Q1 2026</td><td>7 April 2026</td><td>75.36</td></tr>
<tr><td>Q3 2026</td><td>5 October 2026</td><td>82.32</td></tr>
<tr><td>Q4 2026</td><td>4 January 2027</td><td></td></tr></tbody></table></body></html>"""

LEGISLATION_PAGE = """<a href="/document/download/1c05-en?filename=DV%20correcting%20act_final%20update_06.08.xlsx">Download (627 KB - XLSX)</a>
<a href="/document/download/9877-en?filename=CBAM%20Benchmarks_20260206.xlsx">Download (93 KB - XLSX)</a>
<a href="/document/download/aaaa-en?filename=Guidance.pdf">Download (1 MB - PDF)</a>"""


def test_price_table_parsed_with_unpublished_quarter():
    rows = cbam_client.parse_price_table(PRICE_PAGE)
    assert rows[0] == {"period": "Q1 2026", "published": "7 April 2026", "price": 75.36}
    assert rows[-1]["price"] is None and len(rows) == 3


def test_price_table_missing_fails_loudly():
    with pytest.raises(SourceError):
        cbam_client.parse_price_table("<html><body>no table</body></html>")


def test_find_links_by_file_name():
    links = cbam_client.find_xlsx_links(LEGISLATION_PAGE, "https://taxation-customs.ec.europa.eu/x/y_en")
    assert links["default_values"][0].startswith("https://taxation-customs.ec.europa.eu/document/download/1c05-en")
    assert links["benchmarks"][0].endswith("CBAM%20Benchmarks_20260206.xlsx")


def _dv_workbook(countries=12, goes_row=True):
    wb = openpyxl.Workbook()
    wb.active.title = "Overview"
    vh = wb.create_sheet("Version History")
    vh.append(["Version", "Date", "Notes"])
    vh.append([1, datetime(2026, 2, 4), "v1"])
    vh.append([2, datetime(2026, 8, 6), "v2"])
    for i in range(countries):
        ws = wb.create_sheet(f"Country{i}")
        ws.append([f"Country{i}", "", "", "", "", ""])
        ws.append(["Iron and steel", "", "", "", "", ""])
        if goes_row:
            ws.append(["7225 11 00", "GOES", f"{4 + i / 10:.3f}".replace(".", ","), "N/A", f"{4 + i / 10:.3f}".replace(".", ","), "(C)"])
    ws = wb.create_sheet("Annex IV")
    ws.append(["7225 11 00", "GOES", "13,240", "(C)"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_default_values_parsed_with_decimal_comma_and_short_annex_sheet():
    data = cbam_client.parse_default_values(_dv_workbook())
    assert data["version_date"] == "2026-08-06"
    assert data["countries"]["Country0"] == {"total_tco2e_per_t": 4.0, "route": "C"}
    assert data["countries"]["Annex IV"] == {"total_tco2e_per_t": 13.24, "route": "C"}


def test_default_values_without_goes_rows_fail_loudly():
    with pytest.raises(SourceError):
        cbam_client.parse_default_values(_dv_workbook(goes_row=False))


def test_default_values_not_excel_fails_loudly():
    with pytest.raises(SourceError):
        cbam_client.parse_default_values(b"<html>blocked</html>")


def _bm_workbook(with_goes=True):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Benchmarks"
    ws.append(["CN code", "CN Description", "A", "A route", "B", "B route"])
    ws.append([72251100 if with_goes else 72251900, "GOES", 0.073, None, 1.779, "(C)"])
    ws.append([None, None, None, None, 0.635, "(D)"])
    ws.append([None, None, None, None, 0.109, "(E)"])
    ws.append([72251910, "hot-rolled", 0.073, None, 1.399, "(C)"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_benchmarks_parsed_per_route_and_stop_at_next_cn_code():
    assert cbam_client.parse_benchmarks(_bm_workbook()) == {"C": 1.779, "D": 0.635, "E": 0.109}


def test_benchmarks_without_goes_fail_loudly():
    with pytest.raises(SourceError):
        cbam_client.parse_benchmarks(_bm_workbook(with_goes=False))


CFG = {
    "legislation_page": "https://example.test/leg",
    "price_page": "https://example.test/price",
    "stored_max_age_days": 120,
}


@pytest.fixture(autouse=True)
def _clear_cache():
    cbam_client._cache.clear()
    yield
    cbam_client._cache.clear()


def test_load_parameters_live():
    files = {"https://example.test/dv": _dv_workbook(), "https://example.test/bm": _bm_workbook()}

    def get(url, **_):
        if url == CFG["legislation_page"]:
            return b'<a href="https://example.test/document/download/1?filename=DV%20x.xlsx">d</a><a href="https://example.test/document/download/2?filename=Benchmarks.xlsx">b</a>'
        return files["https://example.test/dv"] if "filename=DV" in url or url.endswith("/1?filename=DV%20x.xlsx") else files["https://example.test/bm"]

    params = cbam_client.load_parameters(CFG, get=get, today=date(2026, 10, 8))
    assert params["source"] == "live" and params["benchmarks"]["C"] == 1.779 and params["warnings"] == []


def _live_get():
    files = {"dv": _dv_workbook(), "bm": _bm_workbook()}

    def get(url, **_):
        if url == CFG["legislation_page"]:
            return b'<a href="https://example.test/document/download/1?filename=DV%20x.xlsx">d</a><a href="https://example.test/document/download/2?filename=Benchmarks.xlsx">b</a>'
        return files["dv"] if "filename=DV" in url else files["bm"]

    return get


def _down(url, **_):
    raise SourceError("blocked")


def test_a_later_outage_uses_the_last_successful_live_read_and_says_so():
    cbam_client.load_parameters(CFG, get=_live_get(), today=date(2026, 10, 8))
    cbam_client._cache.clear()  # a new process, the source is now down
    params = cbam_client.load_parameters(CFG, get=_down, today=date(2026, 10, 9))
    assert params["source"] == "stored" and params["benchmarks"]["C"] == 1.779
    assert "last successful live read, from 2026-10-08" in params["warnings"][0] and len(params["warnings"]) == 1


def test_an_old_stored_read_warns_about_its_age():
    cbam_client.load_parameters(CFG, get=_live_get(), today=date(2026, 10, 8))
    cbam_client._cache.clear()
    params = cbam_client.load_parameters(CFG, get=_down, today=date(2027, 6, 1))
    assert any("days old" in w for w in params["warnings"])


def test_without_a_stored_read_an_outage_is_an_error_not_a_frozen_table():
    with pytest.raises(SourceError, match="no earlier successful read"):
        cbam_client.load_parameters(CFG, get=_down, today=date(2026, 10, 9))


def _jsonstat(values, partners=("INT_EU27_2020", "JP"), months=("2026-05", "2026-06")):
    ids = ["freq", "reporter", "partner", "product", "flow", "indicators", "time"]
    products = ["72251100", "72261100"]
    inds = ["VALUE_IN_EUROS", "QUANTITY_IN_100KG"]
    size = [1, 1, len(partners), len(products), 1, 2, len(months)]
    cat = lambda xs: {"category": {"index": {x: i for i, x in enumerate(xs)}, "label": {x: x for x in xs}}}
    dim = {"freq": cat(["M"]), "reporter": cat(["EU27_2020"]), "partner": {"category": {"index": {p: i for i, p in enumerate(partners)}, "label": {p: p.title() for p in partners}}},
           "product": cat(products), "flow": cat(["1"]), "indicators": cat(inds), "time": cat(list(months))}
    return {"id": ids, "size": size, "dimension": dim, "value": values}


def _flat(partner_i, product_i, ind_i, time_i, n_products=2, n_months=2):
    return ((partner_i * n_products + product_i) * 2 + ind_i) * n_months + time_i


def test_jsonstat_decoded_to_rows():
    doc = _jsonstat({str(_flat(1, 0, 0, 1)): 1000.0, str(_flat(1, 0, 1, 1)): 5.0})
    out = comext_client.parse_jsonstat(doc)
    assert out["rows"] == [{"partner": "JP", "month": "2026-06", "product": "72251100", "value_eur": 1000.0, "quantity_100kg": 5.0}]
    assert out["labels"]["JP"] == "Jp"


def test_jsonstat_error_and_empty_and_odd_layout_fail_loudly():
    with pytest.raises(SourceError):
        comext_client.parse_jsonstat({"error": [{"status": 413}]})
    with pytest.raises(SourceError):
        comext_client.parse_jsonstat(_jsonstat({}))
    with pytest.raises(SourceError):
        comext_client.parse_jsonstat({"id": ["x"], "size": [1]})


def test_fetch_rows_url_and_non_json():
    seen = {}

    def get(url, **_):
        seen["url"] = url
        return b"<html>not json</html>"

    with pytest.raises(SourceError):
        comext_client.fetch_rows({"reporter": "EU27_2020", "cn_codes": ["72251100", "72261100"]}, today=date(2026, 10, 8), get=get)
    assert "sinceTimePeriod=2025-10" in seen["url"] and "reporter=EU27_2020" in seen["url"] and seen["url"].count("product=") == 2


def test_months_ago_crosses_year_boundary():
    assert comext_client.months_ago(date(2026, 2, 15), 12) == "2025-02"
    assert comext_client.months_ago(date(2026, 1, 1), 1) == "2025-12"


ECB = {"dataSets": [{"series": {"0:0:0:0:0": {"observations": {"0": [1.1269, 0], "1": [1.1177, 0]}}}}],
       "structure": {"dimensions": {"observation": [{"values": [{"id": "2026-10-06"}, {"id": "2026-10-07"}]}]}}}


def test_ecb_rate_parsed_and_frankfurter_fallback():
    assert fx_client.parse_ecb(ECB) == {"eur_usd": 1.1177, "date": "2026-10-07", "source": "ECB"}

    def get(url, **_):
        if "ecb.europa.eu" in url:
            raise SourceError("down")
        return json.dumps({"amount": 1.0, "base": "EUR", "date": "2026-10-07", "rates": {"USD": 1.1177}}).encode()

    assert fx_client.fetch_eur_usd(get=get)["source"].startswith("Frankfurter")


def test_ecb_garbage_fails_loudly():
    with pytest.raises(SourceError):
        fx_client.parse_ecb({"nope": 1})
