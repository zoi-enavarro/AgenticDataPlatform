"""T&D Europe transformer commodity indices (GOES Conventional and Super High Grade), read from the monthly PDF.

T&D Europe publishes one PDF per month on https://tdeurope.eu/en/commodity-indices/ and nothing else (no API). Each PDF is
a print of a spreadsheet with the whole history (January 2009 up to the latest month), so ONE download per run is enough:
the newest file. The table has month rows without years ("SEP 200,997 n/a !! 164,177 ..."); the year of a row is its
position counted from the first row, and that is checked against the period printed on page 1. A layout change, a scan
without text, or a number that does not look like an index raises SourceError instead of returning a wrong figure.

Columns of the table (base April 2017 = 100 for the GOES and oil columns): GOES CONV., GOES HIGH GRADE, GOES SUPER HIGH
GRADE, MIN. OIL, PAPER, COLD STEEL, HOT STEEL. A blank trailing column means "not published yet" (paper and steel lag one
month behind), so the values of a row belong to the first columns; High Grade is "n/a" while T&D Europe suspends it.
"""

from __future__ import annotations

import io
import re
import time
from datetime import date
from urllib.parse import urljoin

from ..rules import trend
from ._http import SourceError, fetch

INDEX_PAGE = "https://tdeurope.eu/en/commodity-indices/"
_CACHE_SECONDS = 24 * 3600
_cache: dict[str, tuple[float, object]] = {}

_MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
_MONTH_WORDS = {
    "JAN": 1, "JANUARY": 1, "FEB": 2, "FEBRUARY": 2, "MAR": 3, "MARCH": 3, "APR": 4, "APRIL": 4, "MAY": 5,
    "JUN": 6, "JUNE": 6, "JUL": 7, "JULY": 7, "AUG": 8, "AUGUST": 8, "SEP": 9, "SEPT": 9, "SEPTEMBER": 9,
    "OCT": 10, "OCTOBER": 10, "NOV": 11, "NOVEMBER": 11, "DEC": 12, "DECEMBER": 12,
}
_CORRECTED = {"CORRECTED", "CORRECTION", "REV", "REVISED"}
_COL_CONV, _COL_HIGH, _COL_SUPER = 0, 1, 2
_PLAUSIBLE = (20.0, 1000.0)  # an index near 100 (base April 2017); anything else is a misread cell


def _cached(key: str, loader):
    now = time.time()
    if key in _cache and now - _cache[key][0] < _CACHE_SECONDS:
        return _cache[key][1]
    value = loader()
    _cache[key] = (now, value)
    return value


# --- discovering the newest PDF -------------------------------------------------------------------------------------


def _file_month(name: str) -> tuple[tuple[int, int], bool] | None:
    """((year, month), corrected) from a name like CORRECTED-TDE-INDICES-AUG-2026.pdf; the last month of a combined file."""
    stem = re.sub(r"\.pdf$", "", name, flags=re.I).upper()
    tokens = stem.split("-")
    years = [int(t) for t in tokens if re.fullmatch(r"(19|20)\d\d", t)]
    months = [_MONTH_WORDS[t] for t in tokens if t in _MONTH_WORDS]
    if not years or not months:
        return None
    return (years[-1], months[-1]), any(t in _CORRECTED for t in tokens)


def find_pdf_links(page: str, base: str = INDEX_PAGE) -> list[dict]:
    """PDF links of the index page, newest month first; a corrected or revised file wins over the original of its month."""
    found: dict[tuple[int, int], dict] = {}
    for href in dict.fromkeys(re.findall(r'href="([^"]+?\.pdf)"', page, flags=re.I)):
        url = urljoin(base, href)
        parsed = _file_month(url.rsplit("/", 1)[-1])
        if parsed is None:
            continue
        month, corrected = parsed
        current = found.get(month)
        if current is None or (corrected and not current["corrected"]):
            found[month] = {"url": url, "year": month[0], "month": month[1], "corrected": corrected}
    return [found[m] for m in sorted(found, reverse=True)]


# --- reading the PDF ------------------------------------------------------------------------------------------------


def _pdf_pages_text(data: bytes) -> list[str]:
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:  # pypdf raises many types for damaged files
        raise SourceError(f"T&D Europe: the PDF cannot be read ({exc})") from exc


def _month_number(word: str) -> int | None:
    return _MONTH_WORDS.get(word.strip().upper())


def _period(first_page: str) -> tuple[tuple[int, int], tuple[int, int], date | None]:
    """((start year, month), (end year, month), publication date) from page 1."""
    flat = re.sub(r"\s+", " ", first_page)
    match = re.search(r"FOR THE PERIOD\s+([A-Za-z]+)\s+(\d{4})\s*[-–]\s*([A-Za-z]+)\s+(\d{4})", flat, flags=re.I)
    if not match or _month_number(match.group(1)) is None or _month_number(match.group(3)) is None:
        raise SourceError("T&D Europe: the period on page 1 was not found; layout changed?")
    start = (int(match.group(2)), _month_number(match.group(1)))
    end = (int(match.group(4)), _month_number(match.group(3)))
    published = None
    pub = re.search(r"PUBLICATION DATE:\s*(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\s+(\d{4})", flat, flags=re.I)
    if pub and _month_number(pub.group(2)):
        published = date(int(pub.group(3)), _month_number(pub.group(2)), int(pub.group(1)))
    return start, end, published


def _month_rows(pages: list[str]) -> list[tuple[str, list[float | None]]]:
    """All month rows of the table pages (pages with at least 12 of them), in order: (MON, values as published)."""
    rows: list[tuple[str, list[float | None]]] = []
    for text in pages:
        page_rows = []
        for line in text.splitlines():
            match = re.match(r"^([A-Z]{3})!*\s+(.+)$", line.strip())
            if not match or match.group(1) not in _MONTHS or not re.search(r"\d|n/a", match.group(2)):
                continue
            page_rows.append((match.group(1), _values(match.group(2))))
        if len(page_rows) >= 12:
            rows += page_rows
    return rows


def _values(rest: str) -> list[float | None]:
    """'233,047 n/a !! 158,039 187,51' -> [233.047, None, 158.039, 187.51]. The decimal separator is a comma."""
    tokens = re.findall(r"n/a|\d+,\d+|\d+", rest.replace("!", " "))
    return [None if t == "n/a" else float(t.replace(",", ".")) for t in tokens]


def parse_history(pages: list[str]) -> dict:
    """{'start': (y, m), 'end': (y, m), 'published': date | None, 'rows': {(y, m): [values...]}} up to the last month."""
    if not pages:
        raise SourceError("T&D Europe: the PDF has no pages")
    start, end, published = _period(pages[0])
    rows = _month_rows(pages)
    if not rows:
        raise SourceError("T&D Europe: no table text in the PDF (a scan, or the layout changed)")
    if rows[0][0] != _MONTHS[start[1] - 1]:
        raise SourceError(f"T&D Europe: the first row is {rows[0][0]}, expected {_MONTHS[start[1] - 1]}; layout changed?")
    last_index = (end[0] - start[0]) * 12 + (end[1] - start[1])
    if len(rows) <= last_index:
        raise SourceError(f"T&D Europe: the table has {len(rows)} rows but the period needs {last_index + 1}")
    out: dict[tuple[int, int], list[float | None]] = {}
    for i in range(last_index + 1):
        month, values = rows[i]
        year, number = start[0] + (start[1] - 1 + i) // 12, (start[1] - 1 + i) % 12 + 1
        if month != _MONTHS[number - 1]:
            raise SourceError(f"T&D Europe: row {i + 1} is {month}, expected {_MONTHS[number - 1]}; the row order is broken")
        out[(year, number)] = values
    newest = out[end]
    if not any(len(newest) > c and newest[c] is not None for c in (_COL_CONV, _COL_SUPER)):
        raise SourceError(f"T&D Europe: no index value for {end[0]}-{end[1]:02d}, the month the PDF says it ends with")
    return {"start": start, "end": end, "published": published, "rows": out}


def _cell(values: list[float | None], column: int, label: str) -> float | None:
    if len(values) <= column or values[column] is None:
        return None
    value = values[column]
    if not _PLAUSIBLE[0] <= value <= _PLAUSIBLE[1]:
        raise SourceError(f"T&D Europe: {value} for {label} does not look like an index value; layout changed?")
    return value


# --- the driver -----------------------------------------------------------------------------------------------------


def _load_history(get) -> tuple[dict, str]:
    """The history from the newest PDF; if that one cannot be read, the one before it."""
    page = get(INDEX_PAGE, accept="text/html").decode("utf-8", "replace")
    links = find_pdf_links(page)
    if not links:
        raise SourceError("T&D Europe: no PDF links found on the index page; layout changed?")
    first_error: SourceError | None = None
    for link in links[:2]:
        try:
            history = _cached(link["url"], lambda url=link["url"]: parse_history(_pdf_pages_text(get(url, accept="application/pdf"))))
            return history, link["url"]
        except SourceError as exc:
            first_error = first_error or exc
    raise first_error  # type: ignore[misc]


def fetch_indices(today: date, get=fetch) -> dict:
    """GOES Conventional and Super High Grade index for the last two years, up to the newest published month."""
    history, url = _load_history(get)
    first_day = trend.window_start(today, 2)
    months = [m for m in sorted(history["rows"]) if m >= (first_day.year, first_day.month)]
    if not months:
        raise SourceError("T&D Europe: no index data in the review window")
    labels = [f"{y}-{m:02d}" for y, m in months]
    conv = [_cell(history["rows"][m], _COL_CONV, f"Conventional {m[0]}-{m[1]:02d}") for m in months]
    high = [_cell(history["rows"][m], _COL_HIGH, f"High Grade {m[0]}-{m[1]:02d}") for m in months]
    sup = [_cell(history["rows"][m], _COL_SUPER, f"Super High Grade {m[0]}-{m[1]:02d}") for m in months]
    series = [
        {"name": "GOES Conventional (M080)", "values": conv, "emphasis": True},
        {"name": "GOES Super High Grade (M120)", "values": sup, "emphasis": True},
    ]
    high_note = "GOES High Grade is not published at present (T&D Europe has too few reporting companies), so it is not shown."
    if any(v is not None for v in high):
        series.insert(1, {"name": "GOES High Grade", "values": high, "emphasis": False})
        high_note = "GOES High Grade is shown as published."
    end_label = f"{history['end'][0]}-{history['end'][1]:02d}"
    published = history["published"]
    note = (
        "Source: T&D Europe, Transformer Commodities Indices (licence CC BY-NC-SA 4.0); the data comes from reporting member "
        "companies. Index base April 2017 = 100. Conventional is shown next to M080 and Super High Grade next to M120: this "
        "mapping is a proposal that still has to be confirmed by the business. "
        f"The newest month is {end_label}"
        + (f", published on {published.isoformat()}" if published else "")
        + " (a month is published at the end of the following month, so the index is about one month old). "
        + high_note
    )
    facts = []
    for item in series:
        facts += trend.series_facts(item["name"], labels, item["values"], "index points", digits=1, since_start=False)
    return {
        "labels": labels,
        "series": series,
        "unit": "index points (Apr 2017 = 100)",
        "source": f"T&D Europe commodity indices ({url.rsplit('/', 1)[-1]})",
        "as_of": (published or date(history["end"][0], history["end"][1], 1)).isoformat(),
        "note": note,
        "facts": facts,
    }
