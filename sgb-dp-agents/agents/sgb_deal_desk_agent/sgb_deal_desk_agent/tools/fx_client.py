"""EUR/USD from the ECB, with Frankfurter (the same ECB data, plain JSON) as fallback. Display only."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date

from ..rules import trend
from ._http import SourceError, fetch

_ECB = "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?lastNObservations=1&format=jsondata"
_FRANKFURTER = "https://api.frankfurter.dev/v1/latest?base=EUR&symbols=USD"


def parse_ecb(doc: dict) -> dict:
    try:
        series = next(iter(doc["dataSets"][0]["series"].values()))
        index = max(series["observations"], key=int)
        rate = float(series["observations"][index][0])
        day = doc["structure"]["dimensions"]["observation"][0]["values"][int(index)]["id"]
    except (KeyError, IndexError, StopIteration, TypeError, ValueError) as exc:
        raise SourceError(f"ECB: unexpected layout ({exc})") from exc
    return {"eur_usd": rate, "date": day, "source": "ECB"}


def parse_frankfurter(doc: dict) -> dict:
    try:
        return {"eur_usd": float(doc["rates"]["USD"]), "date": doc["date"], "source": "Frankfurter (ECB data)"}
    except (KeyError, TypeError, ValueError) as exc:
        raise SourceError(f"Frankfurter: unexpected layout ({exc})") from exc


def _json(raw: bytes, source: str) -> dict:
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise SourceError(f"{source}: the response is not JSON ({exc})") from exc


def fetch_eur_usd(get=fetch) -> dict:
    try:
        return parse_ecb(_json(get(_ECB, accept="application/json"), "ECB"))
    except SourceError:
        return parse_frankfurter(_json(get(_FRANKFURTER, accept="application/json"), "Frankfurter"))


# --- History for the negotiation view -------------------------------------------------------------------------------

_ECB_HISTORY = "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?startPeriod={start}&format=jsondata"
_FRANKFURTER_HISTORY = "https://api.frankfurter.dev/v1/{start}..?base=EUR&symbols=USD"


def parse_ecb_history(doc: dict) -> list[tuple[str, float]]:
    """[(YYYY-MM-DD, USD per EUR)] oldest first, from an ECB SDMX-JSON time series."""
    try:
        series = next(iter(doc["dataSets"][0]["series"].values()))
        days = doc["structure"]["dimensions"]["observation"][0]["values"]
        points = [(days[int(i)]["id"], float(v[0])) for i, v in series["observations"].items() if v and v[0] is not None]
    except (KeyError, IndexError, StopIteration, TypeError, ValueError) as exc:
        raise SourceError(f"ECB: unexpected layout ({exc})") from exc
    if not points:
        raise SourceError("ECB: the time series is empty")
    return sorted(points)


def parse_frankfurter_history(doc: dict) -> list[tuple[str, float]]:
    try:
        points = sorted((day, float(rates["USD"])) for day, rates in doc["rates"].items())
    except (KeyError, AttributeError, TypeError, ValueError) as exc:
        raise SourceError(f"Frankfurter: unexpected layout ({exc})") from exc
    if not points:
        raise SourceError("Frankfurter: the time series is empty")
    return points


def monthly_means(points: list[tuple[str, float]]) -> tuple[list[str], list[float | None]]:
    """Mean per calendar month, one label per month between the first and the last observation (gaps are None)."""
    by_month: dict[str, list[float]] = defaultdict(list)
    for day, rate in points:
        by_month[day[:7]].append(rate)
    year, month = (int(x) for x in points[0][0][:7].split("-"))
    end_year, end_month = (int(x) for x in points[-1][0][:7].split("-"))
    labels: list[str] = []
    while (year, month) <= (end_year, end_month):
        labels.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return labels, [round(sum(by_month[m]) / len(by_month[m]), 4) if by_month.get(m) else None for m in labels]


def fetch_history(today: date, get=fetch) -> dict:
    """USD per EUR over the review window (monthly means up to today), as a price driver for the negotiation view."""
    start = trend.window_start(today).replace(day=1).isoformat()
    try:
        points, source = parse_ecb_history(_json(get(_ECB_HISTORY.format(start=start), accept="application/json"), "ECB")), "ECB"
    except SourceError:
        points = parse_frankfurter_history(_json(get(_FRANKFURTER_HISTORY.format(start=start), accept="application/json"), "Frankfurter"))
        source = "Frankfurter (ECB data)"
    labels, values = monthly_means(points)
    last_day, last_rate = points[-1]
    in_last_month = sum(1 for day, _ in points if day[:7] == last_day[:7])
    facts = trend.series_facts("USD per EUR (monthly average)", labels, values, "USD", digits=4, since_start=False)
    if last_day[:7] == today.isoformat()[:7]:  # the current month is not complete yet
        facts.append(f"The {trend.readable(last_day[:7])} value is the average of the {in_last_month} days published so far, so it can still move.")
    facts.append(f"Latest ECB reference rate: {last_rate:.4f} USD per EUR on {trend.readable(last_day)}. A higher value means a stronger euro against the dollar.")
    return {
        "labels": labels,
        "series": [{"name": "USD per EUR, monthly average", "values": values, "emphasis": True}],
        "unit": "USD per EUR",
        "source": f"{source}, daily reference rate, read live",
        "as_of": last_day,
        "note": f"The latest month is the average of the {in_last_month} days published so far (up to {trend.readable(last_day)}).",
        "facts": facts,
    }
