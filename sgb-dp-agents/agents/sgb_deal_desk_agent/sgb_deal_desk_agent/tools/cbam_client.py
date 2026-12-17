"""Reads the CBAM certificate price and the GOES default values and benchmarks from the Commission.

There is no API: the price is a table on a web page and the default values and benchmarks are
Excel files linked from the legislation page. Every parser raises SourceError when the layout
is not the expected one, so a change on the Commission side fails loudly instead of giving a
wrong number. If the live read fails, the last verified table in knowledge/ is used and labelled.
"""

from __future__ import annotations

import html as htmllib
import io
import logging
import re
import time
import urllib.parse
from datetime import date

from . import history_store
from ._http import SourceError, fetch

_GOES_CN = "72251100"
_CACHE_SECONDS = 24 * 3600
logger = logging.getLogger("sgb_deal_desk")
_cache: dict[str, tuple[float, object]] = {}


def _text(fragment: str) -> str:
    return htmllib.unescape(re.sub(r"<[^>]+>", "", fragment)).replace("\xa0", " ").strip()


def parse_price_table(page: str) -> list[dict]:
    """Rows {period, published, price} of the 'CBAM Certificate price' table; price is None until published."""
    table = re.search(r"<table[^>]*>\s*<caption>\s*CBAM Certificate price.*?</table>", page, re.S | re.I)
    if not table:
        raise SourceError("CBAM price page: the 'CBAM Certificate price' table was not found")
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", table.group(0), re.S):
        cells = [_text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) < 3:
            continue
        price_text = cells[2].replace(",", ".")
        try:
            price = float(price_text) if price_text else None
        except ValueError:
            price = None
        rows.append({"period": cells[0], "published": cells[1], "price": price})
    if not any(r["price"] is not None for r in rows):
        raise SourceError("CBAM price page: the table has no published price")
    return rows


def find_xlsx_links(page: str, base: str) -> dict[str, list[str]]:
    """Download links of the default-values and benchmarks files, found by the file name in the URL."""
    found: dict[str, list[str]] = {"default_values": [], "benchmarks": []}
    for href in re.findall(r'href="([^"]*/document/download/[^"]*)"', page):
        name = urllib.parse.unquote(href.split("filename=")[-1]).lower()
        if not name.endswith(".xlsx"):
            continue
        url = urllib.parse.urljoin(base, htmllib.unescape(href))
        if "benchmark" in name:
            found["benchmarks"].append(url)
        elif name.startswith("dv") or "default" in name:
            found["default_values"].append(url)
    return found


def _number(value) -> float:
    return float(str(value).replace(",", ".").strip())


def parse_default_values(data: bytes) -> dict:
    """{'version_date': 'YYYY-MM-DD', 'countries': {sheet: {'total_tco2e_per_t', 'route'}}} for CN 7225 11 00."""
    import openpyxl

    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # not an xlsx at all
        raise SourceError(f"default values file is not a readable Excel file: {exc}") from exc
    countries: dict[str, dict] = {}
    for ws in wb.worksheets:
        if ws.title in ("Overview", "Version History"):
            continue
        for row in ws.iter_rows(values_only=True):
            if str(row[0] or "").replace(" ", "") != _GOES_CN:
                continue
            if len(row) < 4:
                continue  # a short row cannot hold a default value
            total, route = (row[4], row[5]) if len(row) >= 6 else (row[2], row[3])
            try:
                countries[ws.title] = {"total_tco2e_per_t": _number(total), "route": str(route).strip("() ")}
            except ValueError:
                continue  # '-' or 'N/A': no default for this country
    if len(countries) < 10:
        raise SourceError(f"default values file: only {len(countries)} countries with CN {_GOES_CN}; layout changed?")
    version_date = ""
    if "Version History" in wb.sheetnames:
        dates = [r[1] for r in wb["Version History"].iter_rows(values_only=True) if hasattr(r[1], "date")]
        version_date = max(dates).date().isoformat() if dates else ""
    return {"version_date": version_date, "countries": countries}


def parse_benchmarks(data: bytes) -> dict[str, float]:
    """Benchmark (column B, per production route) for CN 7225 11 00."""
    import openpyxl

    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        rows = list(wb["Benchmarks"].iter_rows(values_only=True))
    except Exception as exc:
        raise SourceError(f"benchmarks file is not readable: {exc}") from exc
    for i, row in enumerate(rows):
        if str(row[0] or "").replace(" ", "") == _GOES_CN:
            routes = {}
            for j in range(i, min(i + 8, len(rows))):
                r = rows[j]
                if j > i and r[0] not in (None, ""):
                    break  # next CN code starts
                if r[5] and r[4] is not None:
                    try:
                        routes[str(r[5]).strip("() ")] = float(str(r[4]).replace(",", "."))
                    except ValueError as exc:
                        raise SourceError(f"benchmarks file: the benchmark of route {r[5]} is not a number ({r[4]!r})") from exc
            if routes:
                return routes
    raise SourceError(f"benchmarks file: CN {_GOES_CN} with route benchmarks not found; layout changed?")


def _cached(key: str, loader):
    now = time.time()
    if key in _cache and now - _cache[key][0] < _CACHE_SECONDS:
        return _cache[key][1]
    value = loader()
    _cache[key] = (now, value)
    return value


_FAILURES = (SourceError, ValueError, IndexError, KeyError, TypeError)  # a parser bug must not blame the buyer


def _kept(key: str, what: str, live, cfg: dict, today: date, force: bool = False) -> tuple[object, dict]:
    """(value, info): read live at most once per `refresh_after_days`, keep the read, and when the source is down fall
    back to the last read this agent kept itself. There is no table frozen in the repository: a reference table that
    is not refreshed goes stale, so it is fetched, stored with its date and refreshed on schedule.

    info = {"source": "live" | "kept" | "stored", "read_on": "YYYY-MM-DD", "warnings": [...]}.
    """
    stored = history_store.load_json(key)
    valid = isinstance(stored, dict) and "value" in stored and "read_on" in stored
    age = (today - date.fromisoformat(stored["read_on"])).days if valid else 0
    if valid and not force and age < cfg.get("refresh_after_days", 1):
        return stored["value"], {"source": "kept", "read_on": stored["read_on"], "warnings": []}
    try:
        value = live() if force else _cached(key, live)
    except _FAILURES as exc:
        if not valid:
            raise SourceError(f"{what} could not be read live ({exc}) and no earlier successful read is stored") from exc
        warnings = [f"{what} could not be read live ({exc}); using the last successful live read, from {stored['read_on']}."]
        logger.warning("%s: using the stored read from %s (live read failed: %s)", what, stored["read_on"], exc)
        if age > cfg.get("stored_max_age_days", 120):
            warnings.append(f"The stored read is {age} days old; the CBAM figures may be out of date.")
        return stored["value"], {"source": "stored", "read_on": stored["read_on"], "warnings": warnings}
    try:
        history_store.save_json(key, {"read_on": today.isoformat(), "value": value})
    except OSError as exc:  # keeping the read is a bonus, never a reason to fail the answer
        logger.warning("%s could not be stored: %s", what, exc)
    return value, {"source": "live", "read_on": today.isoformat(), "warnings": []}


def load_price_table_info(cfg: dict, get=fetch, today: date | None = None, force: bool = False) -> tuple[list[dict], dict]:
    """The published certificate prices and where this read came from (see _kept)."""
    today = today or date.today()
    return _kept("cbam_prices", "CBAM certificate prices",
                 lambda: parse_price_table(get(cfg["price_page"], accept="text/html").decode("utf-8", "replace")), cfg, today, force)


def load_price_table(cfg: dict, get=fetch) -> list[dict]:
    return load_price_table_info(cfg, get)[0]


def load_parameters(cfg: dict, get=fetch, today: date | None = None, force: bool = False) -> dict:
    """Default values per country and benchmarks per route: live from the Commission, kept once a day, and when the
    Commission is down the last read this agent kept (with a warning)."""
    today = today or date.today()

    def live() -> dict:
        page = get(cfg["legislation_page"], accept="text/html").decode("utf-8", "replace")
        links = find_xlsx_links(page, cfg["legislation_page"])
        if not links["default_values"] or not links["benchmarks"]:
            raise SourceError("legislation page: default values or benchmarks link not found")
        best = max((parse_default_values(get(u)) for u in links["default_values"]), key=lambda d: d["version_date"])
        return {"countries": best["countries"], "benchmarks": parse_benchmarks(get(links["benchmarks"][0])),
                "as_of": best["version_date"] or today.isoformat()}

    value, info = _kept("cbam_params", "CBAM default values", live, cfg, today, force)
    return {**value, "source": info["source"], "read_on": info["read_on"], "warnings": info["warnings"]}
