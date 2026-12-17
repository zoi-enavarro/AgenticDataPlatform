"""T&D Europe client: fake index page and fake PDF text shaped like the real files (checked against the live site on
2026-11-23). No network. The real PDF is a print of a spreadsheet: month rows without years, decimal commas, "n/a !!"
for the suspended High Grade series, blank trailing columns for months that are not published yet."""

from __future__ import annotations

from datetime import date

import pytest

from sgb_deal_desk_agent.tools import tde_client as tde
from sgb_deal_desk_agent.tools._http import SourceError

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
BASE = "https://tdeurope.eu/wp-content/uploads/"


def comma(x: float) -> str:
    return str(x).replace(".", ",")


def conv(i: int) -> float:  # i = months since Jan 2009
    return round(100 + i * 0.5, 3)


def sup(i: int) -> float:
    return round(90 + i * 0.25, 3)


def table_pages(end=(2026, 9), n_a_conv=(), garble=None, drop_after=None):
    """Two table pages like the real file, plus chart pages that only carry stray 'JAN' axis labels."""
    rows = []
    total = (end[0] - 2009) * 12 + end[1]  # months with data
    for i in range(18 * 12):  # the table always runs to December of the end year (placeholders)
        mon = MONTHS[i % 12]
        year = 2009 + i // 12
        if i < (2017 - 2009) * 12 + 3:  # before April 2017 only paper, cold steel, hot steel exist: 3 values
            rows.append(f"{mon} 100 100 100")
        elif i < total:
            c = "n/a !!" if i in n_a_conv else comma(conv(i))
            line = f"{mon} {c} n/a !! {comma(sup(i))} {comma(105.5)} {comma(110.2)} {comma(120.1)} {comma(125.3)}"
            if i >= total - 1:
                line = f"{mon} {c} n/a !! {comma(sup(i))} {comma(105.5)}"  # lagging columns are blank
            if garble == i:
                line = f"{mon} 2026 n/a !! {comma(sup(i))}"
            rows.append(line)
        else:
            rows.append(f"{mon} n/a !!" if i < 18 * 12 - 1 else f"{mon} n/a !!2026")
    if drop_after is not None:
        rows = rows[:drop_after]
    head = "T&F EUROPE INDICES Page 3/13\nGOES CONV. GOES HIGH GRADE GOES SUPER HIGH GRADE MIN. OIL PAPER COLD STEEL HOT STEEL\n"
    return [head + "\n".join(rows[:116]), "T&D EUROPE\nTRANSFORMER COMMODITY INDICES\n" + "\n".join(rows[116:])]


def pdf_pages(end=(2026, 9), published="30th October 2026", **kw):
    month_name = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"][end[1] - 1]
    first = f"TRANSFORMER COMMODITIES INDICES\nMONTHLY\nSTATISTICS\nFOR THE PERIOD\nJanuary 2009 -{month_name} {end[0]}\nPUBLICATION DATE: {published}\n"
    chart = "T&F EUROPE INDICES\n 50,0\nJAN\nJUL\n2009 2010 2011\nGOES HG GOES SUPER HG GOES CONV. MIN. OIL"
    return [first, "IMPORTANT\nEach operator remains free"] + table_pages(end=end, **kw) + [chart] * 3


PAGE = f"""<html><body>
<a href="{BASE}TDE-INDICES-SEPT-2026.pdf">Download</a> <a href="{BASE}TDE-INDICES-SEPT-2026.pdf">Sept</a>
<a href="{BASE}CORRECTED-TDE-INDICES-AUG-2026.pdf">Download</a>
<a href="{BASE}TDE-INDICES-AUG-2026.pdf">Download</a>
<a href="{BASE}TDE-INDICES-JULY-2026.pdf">Download</a>
<a href="{BASE}TDE-INDICES-AUGUST-2025-1.pdf">Download</a>
<a href="{BASE}TDE-INDICES-JULY-REV-2024.pdf">Download</a>
<a href="{BASE}TDE-INDICES-MAY-JUNE-JULY-2021.pdf">Download</a>
<a href="{BASE}Internal-procedure-for-compilation-of-TD-Europe-Commodity-Indices.pdf">Procedure</a>
<a href="?ZXATCn_page=1#publication-ZXATCn">next</a></body></html>"""


@pytest.fixture(autouse=True)
def fresh_cache():
    tde._cache.clear()
    yield
    tde._cache.clear()


def fake_get(pages_by_name=None, page=PAGE, calls=None):
    pages_by_name = pages_by_name or {}

    def get(url, accept="*/*", **kw):
        if calls is not None:
            calls.append(url)
        if url == tde.INDEX_PAGE:
            return page.encode()
        name = url.rsplit("/", 1)[-1]
        if name not in pages_by_name:
            raise SourceError(f"could not read {url}")
        return name.encode()  # the "PDF" is its name; _pdf_pages_text is replaced below

    return get


@pytest.fixture()
def patch_pdf(monkeypatch):
    def install(by_name):
        monkeypatch.setattr(tde, "_pdf_pages_text", lambda data: by_name[data.decode()])
        return fake_get(by_name)

    return install


# --- link discovery ---------------------------------------------------------------------------------------------------


def test_links_are_newest_first_and_a_corrected_file_wins_over_the_original():
    links = tde.find_pdf_links(PAGE)
    names = [link["url"].rsplit("/", 1)[-1] for link in links]
    assert names[:3] == ["TDE-INDICES-SEPT-2026.pdf", "CORRECTED-TDE-INDICES-AUG-2026.pdf", "TDE-INDICES-JULY-2026.pdf"]
    assert "TDE-INDICES-AUG-2026.pdf" not in names


def test_name_variants_are_understood():
    assert tde._file_month("TDE-INDICES-SEPT-2026.pdf") == ((2026, 9), False)
    assert tde._file_month("TDE-INDICES-AUGUST-2025-1.pdf") == ((2025, 8), False)
    assert tde._file_month("TDE-INDICES-JULY-REV-2024.pdf") == ((2024, 7), True)
    assert tde._file_month("TDE-INDICES-AUGUST-2024-CORRECTION.pdf") == ((2024, 8), True)
    assert tde._file_month("TDE-INDICES-MAY-JUNE-JULY-2021.pdf") == ((2021, 7), False)  # a combined file counts as its last month
    assert tde._file_month("Internal-procedure-for-compilation.pdf") is None


def test_relative_links_are_resolved_and_non_index_pdfs_are_ignored():
    links = tde.find_pdf_links('<a href="/wp-content/uploads/TDE-INDICES-OCT-2026.pdf">x</a><a href="/x/other.pdf">y</a>')
    assert [l["url"] for l in links] == ["https://tdeurope.eu/wp-content/uploads/TDE-INDICES-OCT-2026.pdf"]


# --- parsing ----------------------------------------------------------------------------------------------------------


def test_values_decimal_commas_na_markers_and_blank_trailing_columns():
    assert tde._values("233,047 n/a !! 158,039 187,51 151,827 176,189 180,2079") == [233.047, None, 158.039, 187.51, 151.827, 176.189, 180.2079]
    assert tde._values("200,997 n/a !! 164,177 187,948") == [200.997, None, 164.177, 187.948]
    assert tde._values("n/a !!") == [None]


def test_history_assigns_years_by_position_and_checks_them_against_the_stated_period():
    h = tde.parse_history(pdf_pages())
    assert h["end"] == (2026, 9) and h["start"] == (2009, 1) and h["published"] == date(2026, 10, 30)
    i = (2026 - 2009) * 12 + 8  # September 2026
    assert h["rows"][(2026, 9)][0] == conv(i) and h["rows"][(2026, 9)][2] == sup(i)
    assert h["rows"][(2024, 11)][0] == conv((2024 - 2009) * 12 + 10)
    assert (2026, 10) not in h["rows"]  # the placeholder rows after the last month are dropped


def test_a_pdf_that_ends_in_another_month_is_aligned_by_its_own_period():
    h = tde.parse_history(pdf_pages(end=(2025, 12), published="30th January 2026"))
    assert h["end"] == (2025, 12) and h["rows"][(2025, 12)][0] == conv((2025 - 2009) * 12 + 11)


# --- fetch_indices ----------------------------------------------------------------------------------------------------


def test_fetch_returns_the_two_series_for_the_last_two_years(patch_pdf):
    get = patch_pdf({"TDE-INDICES-SEPT-2026.pdf": pdf_pages()})
    d = tde.fetch_indices(date(2026, 11, 23), get=get)
    assert d["labels"][0] == "2024-11" and d["labels"][-1] == "2026-09" and len(d["labels"]) == 23
    assert [s["name"] for s in d["series"]] == ["GOES Conventional (M080)", "GOES Super High Grade (M120)"]
    assert d["series"][0]["values"][-1] == conv((2026 - 2009) * 12 + 8)
    assert d["series"][1]["values"][0] == sup((2024 - 2009) * 12 + 10)
    assert d["as_of"] == "2026-10-30" and d["unit"].startswith("index points") and "SEPT-2026" in d["source"]


def test_the_note_carries_licence_mapping_lag_and_the_high_grade_remark(patch_pdf):
    d = tde.fetch_indices(date(2026, 11, 23), get=patch_pdf({"TDE-INDICES-SEPT-2026.pdf": pdf_pages()}))
    for text in ("CC BY-NC-SA 4.0", "T&D Europe", "member", "proposal", "2026-09", "published on 2026-10-30", "High Grade is not published"):
        assert text in d["note"]


def test_a_month_without_a_value_is_a_gap_not_a_zero(patch_pdf):
    i = (2026 - 2009) * 12 + 6  # July 2026
    d = tde.fetch_indices(date(2026, 11, 23), get=patch_pdf({"TDE-INDICES-SEPT-2026.pdf": pdf_pages(n_a_conv=(i,))}))
    assert d["series"][0]["values"][d["labels"].index("2026-07")] is None
    assert d["series"][0]["values"][-1] is not None


def test_the_window_is_cut_at_two_years_before_today(patch_pdf):
    get = patch_pdf({"TDE-INDICES-SEPT-2026.pdf": pdf_pages()})
    assert tde.fetch_indices(date(2026, 11, 23), get=get)["labels"][0] == "2024-11"
    assert tde.fetch_indices(date(2026, 3, 5), get=get)["labels"][0] == "2024-03"


def test_facts_are_written_from_the_numbers(patch_pdf):
    d = tde.fetch_indices(date(2026, 11, 23), get=patch_pdf({"TDE-INDICES-SEPT-2026.pdf": pdf_pages()}))
    assert len(d["facts"]) == 2
    assert d["facts"][0].startswith("GOES Conventional (M080): ") and "index points in Sep 2026" in d["facts"][0]
    assert "in the last 6 months" in d["facts"][0] and "since" not in d["facts"][0]  # key messages: the last 6 months


def test_only_the_newest_pdf_is_downloaded_and_the_result_is_cached(patch_pdf):
    calls: list[str] = []
    by_name = {"TDE-INDICES-SEPT-2026.pdf": pdf_pages()}
    monkey_get = patch_pdf(by_name)

    def counting(url, **kw):
        calls.append(url)
        return monkey_get(url, **kw)

    tde.fetch_indices(date(2026, 11, 23), get=counting)
    tde.fetch_indices(date(2026, 11, 23), get=counting)
    pdfs = [c for c in calls if c.endswith(".pdf")]
    assert pdfs == [BASE + "TDE-INDICES-SEPT-2026.pdf"]  # one download for two runs; the index page is read each time


def test_if_the_newest_pdf_is_broken_the_one_before_is_used(patch_pdf):
    broken = pdf_pages()
    broken[2:4] = ["no table here", "none here either"]
    get = patch_pdf({"TDE-INDICES-SEPT-2026.pdf": broken, "CORRECTED-TDE-INDICES-AUG-2026.pdf": pdf_pages(end=(2026, 8), published="13th October 2026")})
    d = tde.fetch_indices(date(2026, 11, 23), get=get)
    assert d["labels"][-1] == "2026-08" and "AUG-2026" in d["source"]


# --- failure modes ----------------------------------------------------------------------------------------------------


def test_a_page_without_pdf_links_fails_loudly():
    with pytest.raises(SourceError, match="no PDF links"):
        tde.fetch_indices(date(2026, 11, 23), get=fake_get(page="<html>nothing</html>"))


def test_a_pdf_without_text_fails_loudly(patch_pdf):
    scan = [pdf_pages()[0], "", "", ""]
    get = patch_pdf({"TDE-INDICES-SEPT-2026.pdf": scan, "CORRECTED-TDE-INDICES-AUG-2026.pdf": scan})
    with pytest.raises(SourceError, match="no table text"):
        tde.fetch_indices(date(2026, 11, 23), get=get)


def test_a_missing_period_on_page_one_fails_loudly():
    with pytest.raises(SourceError, match="period"):
        tde.parse_history(["TRANSFORMER COMMODITIES INDICES", *pdf_pages()[1:]])


def test_a_garbled_number_in_the_window_fails_instead_of_showing_it(patch_pdf):
    i = (2026 - 2009) * 12 + 7  # August 2026: the cell reads 2026
    get = patch_pdf({"TDE-INDICES-SEPT-2026.pdf": pdf_pages(garble=i), "CORRECTED-TDE-INDICES-AUG-2026.pdf": pdf_pages(garble=i)})
    with pytest.raises(SourceError, match="does not look like an index"):
        tde.fetch_indices(date(2026, 11, 23), get=get)


def test_a_table_with_too_few_rows_fails_loudly():
    with pytest.raises(SourceError, match="rows"):
        tde.parse_history(pdf_pages(drop_after=150))


def test_a_broken_row_order_fails_loudly():
    pages = pdf_pages()
    pages[3] = pages[3].replace("\nMAR ", "\nAPR ", 1)
    with pytest.raises(SourceError, match="row order"):
        tde.parse_history(pages)


def test_a_last_month_without_any_value_fails_loudly():
    import re

    pages = pdf_pages(n_a_conv=((2026 - 2009) * 12 + 8,))
    pages[3] = re.sub(r"\nSEP n/a !! n/a !![^\n]*(?=\nOCT)", "\nSEP n/a !! n/a !!", pages[3])
    with pytest.raises(SourceError, match="no index value"):
        tde.parse_history(pages)


def test_an_unreadable_pdf_is_a_source_error():
    with pytest.raises(SourceError, match="cannot be read"):
        tde._pdf_pages_text(b"this is not a pdf")
