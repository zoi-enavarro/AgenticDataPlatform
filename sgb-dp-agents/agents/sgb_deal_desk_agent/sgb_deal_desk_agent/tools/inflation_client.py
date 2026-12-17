"""Consumer-price inflation (annual rate, % year on year) per supplier country, cross-checked between public sources.

Sources, all public and without a key (verified with live calls on 2026-11-23):
  - IMF CPI dataset, SDMX 3.0 API (api.imf.org): all countries, monthly, about one month behind.
  - Eurostat HICP, dataset prc_hicp_minr (ECOICOP v2), annual rate of change: EU countries, monthly, about three weeks behind.
  - OECD "Consumer price indices" (sdmx.oecd.org), growth rate on the same period of the previous year.

For each country the primary source is the one with the newest month (ties: IMF, then Eurostat, then OECD); the next
source that overlaps with it is the cross-check. A country that no source can read is named in the note and the others
still come back. The IMF and the OECD republish numbers of the same national statistics offices (for example NBS China
and TurkStat), so for countries outside the EU the cross-check shows that the figures were transferred correctly, not
that two statisticians measured the same thing independently. The note says so.
"""

from __future__ import annotations

import json
import math
from datetime import date

from ..rules import trend
from ._http import SourceError, fetch

_IMF_URL = (
    "https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.STA/CPI/+/{key}"
    "?c%5BTIME_PERIOD%5D=ge:{start}&dimensionAtObservation=TIME_PERIOD"
)
_OECD_URL = (
    "https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,1.0/"
    "{areas}.M.N.CPI.PA._T.N.GY?startPeriod={start}&dimensionAtObservation=AllDimensions"
)
_EUROSTAT_URL = (
    "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_minr"
    "?format=JSON&unit=RCH_A&coicop18=TOTAL&{geos}&sinceTimePeriod={start}"
)
_OECD_ACCEPT = "application/vnd.sdmx.data+json; charset=utf-8; version=2"

IMF, EUROSTAT, OECD = "IMF", "Eurostat HICP", "OECD"
_PRIORITY = [IMF, EUROSTAT, OECD]  # tie-break when two sources have the same newest month
DIFF_THRESHOLD = 0.3  # percentage points; above it the note warns
MIN_OVERLAP = 3  # months two sources must share to count as a cross-check

ISO3 = {
    "AT": "AUT", "BE": "BEL", "BG": "BGR", "CN": "CHN", "CZ": "CZE", "DE": "DEU", "DK": "DNK", "ES": "ESP", "FI": "FIN",
    "FR": "FRA", "GB": "GBR", "GR": "GRC", "HR": "HRV", "HU": "HUN", "IE": "IRL", "IN": "IND", "IT": "ITA", "JP": "JPN",
    "KR": "KOR", "MY": "MYS", "NL": "NLD", "PL": "POL", "PT": "PRT", "RO": "ROU", "SE": "SWE", "SI": "SVN", "SK": "SVK",
    "TR": "TUR", "TW": "TWN", "US": "USA", "UA": "UKR", "CH": "CHE", "NO": "NOR", "EE": "EST", "LT": "LTU", "LV": "LVA",
    "LU": "LUX", "CY": "CYP", "MT": "MLT",
}
_EU27 = {"AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU", "IE", "IT", "LT", "LU", "LV",
         "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"}
NAMES = {"IT": "Italy", "SK": "Slovakia", "CN": "China", "TR": "Türkiye", "DE": "Germany", "FR": "France", "ES": "Spain",
         "PL": "Poland", "CZ": "Czechia", "AT": "Austria", "NL": "Netherlands", "BE": "Belgium", "PT": "Portugal",
         "RO": "Romania", "HU": "Hungary", "SI": "Slovenia", "US": "United States", "JP": "Japan", "KR": "South Korea",
         "IN": "India", "TW": "Taiwan", "MY": "Malaysia", "GB": "United Kingdom"}


def _eurostat_geo(iso2: str) -> str:
    return "EL" if iso2 == "GR" else iso2


def _json(raw: bytes, source: str) -> dict:
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise SourceError(f"{source}: the response is not JSON ({exc})") from exc


def _number(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else round(number, 4)


# --- parsers: bytes -> {iso code: {"YYYY-MM": percent}} ------------------------------------------------------------------


def parse_imf(raw: bytes) -> dict[str, dict[str, float]]:
    """IMF SDMX-JSON: series keyed 'i:j:k:l:m' (i = country position), observations keyed by time position."""
    doc = _json(raw, "IMF")
    try:
        data = doc["data"]
        dims = data["structures"][0]["dimensions"]
        series_dims = [d["id"] for d in dims["series"]]
        countries = [v["id"] for v in dims["series"][series_dims.index("COUNTRY")]["values"]]
        times = [v["value"] for v in dims["observation"][0]["values"]]  # {'value': '2026-M10'} per time position
        position = series_dims.index("COUNTRY")
        out: dict[str, dict[str, float]] = {}
        for key, series in data["dataSets"][0]["series"].items():
            country = countries[int(key.split(":")[position])]
            months: dict[str, float] = {}
            for index, obs in series["observations"].items():
                value = _number(obs[0])
                if value is None:
                    continue
                months[times[int(index)].replace("-M", "-")] = value  # '2026-M10' -> '2026-10'
            out[country] = months
    except (KeyError, IndexError, ValueError, TypeError, AttributeError) as exc:
        raise SourceError(f"IMF: unexpected layout ({exc})") from exc
    return out


def parse_oecd(raw: bytes) -> dict[str, dict[str, float]]:
    """OECD SDMX-JSON 2.0 with all dimensions at observation level: keys 'a:b:c:...' of dimension positions."""
    doc = _json(raw, "OECD")
    try:
        data = doc["data"]
        dims = data["structures"][0]["dimensions"]["observation"]
        ids = [d["id"] for d in dims]
        area_pos, time_pos = ids.index("REF_AREA"), ids.index("TIME_PERIOD")
        areas = [v["id"] for v in dims[area_pos]["values"]]
        times = [v["id"] for v in dims[time_pos]["values"]]
        out: dict[str, dict[str, float]] = {}
        for key, obs in data["dataSets"][0]["observations"].items():
            parts = [int(p) for p in key.split(":")]
            value = _number(obs[0])
            if value is not None:
                out.setdefault(areas[parts[area_pos]], {})[times[parts[time_pos]]] = value
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise SourceError(f"OECD: unexpected layout ({exc})") from exc
    return out


def parse_eurostat(raw: bytes) -> dict[str, dict[str, float]]:
    """Eurostat JSON-stat 2.0: a flat 'value' map indexed in row-major order over the dimensions in 'id'."""
    doc = _json(raw, "Eurostat")
    try:
        if "error" in doc:
            raise SourceError(f"Eurostat: {doc['error']}")
        ids, sizes = doc["id"], doc["size"]
        geo_pos, time_pos = ids.index("geo"), ids.index("time")
        geo = doc["dimension"]["geo"]["category"]["index"]
        time = doc["dimension"]["time"]["category"]["index"]
        values = doc["value"]
        strides = [1] * len(sizes)
        for i in range(len(sizes) - 2, -1, -1):
            strides[i] = strides[i + 1] * sizes[i + 1]
        out: dict[str, dict[str, float]] = {}
        for code, g in geo.items():
            months: dict[str, float] = {}
            for month, t in time.items():
                flat = g * strides[geo_pos] + t * strides[time_pos]
                raw_value = values.get(str(flat)) if isinstance(values, dict) else (values[flat] if flat < len(values) else None)
                value = _number(raw_value)
                if value is not None:
                    months[month] = value
            out[code] = months
    except (KeyError, IndexError, ValueError, TypeError, AttributeError) as exc:
        raise SourceError(f"Eurostat: unexpected layout ({exc})") from exc
    return out


# --- selection and cross-check -------------------------------------------------------------------------------------------


def _month_key(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def _in_window(series: dict[str, float], start: str, end: str) -> dict[str, float]:
    return {m: v for m, v in series.items() if start <= m <= end}


def _choose(options: dict[str, dict[str, float]]) -> tuple[str, str | None]:
    """Primary = newest month (ties by priority); secondary = next source that shares enough months with it."""
    ranked = sorted(options, key=_PRIORITY.index)
    primary = max(ranked, key=lambda s: (max(options[s]), -_PRIORITY.index(s)))
    others = [s for s in ranked if s != primary and len(set(options[s]) & set(options[primary])) >= MIN_OVERLAP]
    return primary, (others[0] if others else None)


def _cross_check(primary: dict[str, float], secondary: dict[str, float]) -> dict:
    shared = sorted(set(primary) & set(secondary))
    diffs = [abs(primary[m] - secondary[m]) for m in shared]
    return {
        "max_abs_diff_points": round(max(diffs), 3),
        "mean_abs_diff_points": round(sum(diffs) / len(diffs), 3),
        "months_compared": len(shared),
    }


def _month_gap(older: str, newer: str) -> int:
    return (int(newer[:4]) - int(older[:4])) * 12 + int(newer[5:7]) - int(older[5:7])


def _months_between(start: str, end: str) -> list[str]:
    year, month = int(start[:4]), int(start[5:7])
    out = []
    while f"{year:04d}-{month:02d}" <= end:
        out.append(f"{year:04d}-{month:02d}")
        month += 1
        if month > 12:
            year, month = year + 1, 1
    return out


def fetch_inflation(countries: list[str], today: date, get=fetch) -> dict:
    """Annual inflation per country over the review window as a "driver" dict (see rules/trend.py)."""
    wanted = list(dict.fromkeys(c.strip().upper() for c in countries if c and c.strip()))
    start, end = _month_key(trend.window_start(today)), _month_key(today)
    notes: list[str] = []
    raw: dict[str, dict[str, dict[str, float]]] = {}  # source -> iso2 -> months

    mapped = {c: ISO3[c] for c in wanted if c in ISO3}
    for c in wanted:
        if c not in ISO3:
            notes.append(f"{c}: no data source is configured for this country code.")
    iso2_of = {v: k for k, v in mapped.items()}

    def run(source: str, url: str, parser, accept: str, mapping: dict[str, str]) -> None:
        if not mapping:
            return
        try:
            parsed = parser(get(url, accept=accept))
        except SourceError as exc:
            notes.append(f"{source} could not be read: {exc}")
            return
        raw[source] = {iso2: _in_window(parsed.get(code, {}), start, end) for iso2, code in mapping.items()}

    run(IMF, _IMF_URL.format(key="+".join(mapped.values()) + ".CPI._T.YOY_PCH_PA_PT.M", start=start), parse_imf,
        "application/json", mapped)
    run(OECD, _OECD_URL.format(areas="+".join(mapped.values()), start=start), parse_oecd, _OECD_ACCEPT, mapped)
    eu = {c: _eurostat_geo(c) for c in wanted if c in _EU27}
    run(EUROSTAT, _EUROSTAT_URL.format(geos="&".join(f"geo={g}" for g in eu.values()), start=start), parse_eurostat,
        "application/json", eu)

    primary_of: dict[str, str] = {}
    chosen: dict[str, dict[str, float]] = {}
    cross: dict[str, dict] = {}
    for c in wanted:
        options = {s: by[c] for s, by in raw.items() if by.get(c)}
        if not options:
            if c in ISO3:
                notes.append(f"{c}: no source returned inflation data.")
            continue
        primary, secondary = _choose(options)
        primary_of[c], chosen[c] = primary, options[primary]
        if secondary:
            cross[c] = {
                "sources": [primary, secondary],
                **_cross_check(options[primary], options[secondary]),
                "secondary_newest_month": max(options[secondary]),
            }
    if not chosen:
        raise SourceError("inflation: no source returned data" + (f" ({'; '.join(notes)})" if notes else ""))

    newest = {c: max(series) for c, series in chosen.items()}
    labels = _months_between(start, min(max(newest.values()), end))
    series = [{"name": NAMES.get(c, c), "values": [chosen[c].get(m) for m in labels]} for c in chosen]
    facts = []
    for c in chosen:
        fact = trend.series_facts(f"{NAMES.get(c, c)} inflation", labels, [chosen[c].get(m) for m in labels], "% y/y",
                                  percent_points=True, since_start=False, extra_months=(12,))[0]
        facts.append(f"{fact[:-1]} (source: {primary_of[c]}).")

    notes.insert(0, "Annual inflation (% year on year) per supplier country. Primary source per country: "
                 + ", ".join(f"{NAMES.get(c, c)} {primary_of[c]}" for c in chosen)
                 + ". Newest month: " + ", ".join(f"{NAMES.get(c, c)} {newest[c]}" for c in chosen) + ".")
    for c, check in cross.items():
        a, b = check["sources"]
        verdict = ("more than 0.3 points apart, so the two measure the index a little differently; read the level with care"
                   if check["max_abs_diff_points"] > DIFF_THRESHOLD else "within 0.3 points")
        notes.append(f"Cross-check {NAMES.get(c, c)}: {a} and {b} over {check['months_compared']} months, "
                     f"largest gap {check['max_abs_diff_points']:.2f} points, {verdict}.")
    for c in chosen:
        if c not in cross:
            notes.append(f"{NAMES.get(c, c)}: no second source overlaps enough months, so this series is not cross-checked.")
    for c, check in cross.items():
        lag = _month_gap(check["secondary_newest_month"], newest[c])
        if lag >= 3:
            notes.append(f"{NAMES.get(c, c)}: {check['sources'][1]} ends in {check['secondary_newest_month']}, {lag} months before "
                         f"{check['sources'][0]}, so the cross-check does not cover the latest months.")
    if any(c in cross and c not in _EU27 for c in cross):
        notes.append("IMF and OECD republish figures from the same national statistics offices, so for countries outside the EU "
                     "the cross-check confirms the transfer of the figures, not an independent measurement.")
    return {
        "labels": labels,
        "series": series,
        "unit": "% y/y",
        "source": "IMF CPI, Eurostat HICP, OECD consumer prices",
        "as_of": today.isoformat(),
        "note": " ".join(notes),
        "facts": facts,
        "cross_check": cross,
        "primary_source": primary_of,
        "newest_month": newest,
    }
