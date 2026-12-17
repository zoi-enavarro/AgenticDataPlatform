"""Reads GOES import values and quantities by month and origin from Eurostat Comext (JSON-stat)."""

from __future__ import annotations

import json
from datetime import date

from ._http import SourceError, fetch

_BASE = "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/ds-045409"
_NEEDED = ("partner", "product", "indicators", "time")


def months_ago(today: date, months: int) -> str:
    """YYYY-MM for `months` before `today`."""
    index = today.year * 12 + today.month - 1 - months
    return f"{index // 12}-{index % 12 + 1:02d}"


def build_url(cfg: dict, since: str) -> str:
    parts = [
        "format=JSON",
        "lang=EN",
        f"reporter={cfg['reporter']}",
        *[f"product={cn}" for cn in cfg["cn_codes"]],
        "flow=1",
        "freq=M",
        "indicators=VALUE_IN_EUROS",
        "indicators=QUANTITY_IN_100KG",
        f"sinceTimePeriod={since}",
    ]
    return f"{_BASE}?" + "&".join(parts)


def parse_jsonstat(doc: dict) -> dict:
    """{'rows': [{partner, month, product, value_eur, quantity_100kg}], 'labels': {partner: label}}."""
    if "error" in doc:
        raise SourceError(f"Eurostat Comext error: {doc['error']}")
    try:
        ids, sizes, dims = doc["id"], doc["size"], doc["dimension"]
        if any(n not in ids for n in _NEEDED):
            raise KeyError("dimension")
        categories = {n: list(dims[n]["category"]["index"]) for n in ids}
        labels = dims["partner"]["category"]["label"]
        values = doc["value"]
    except (KeyError, TypeError) as exc:
        raise SourceError(f"Eurostat Comext: unexpected JSON-stat layout ({exc})") from exc
    if not values:
        raise SourceError("Eurostat Comext returned no values")
    merged: dict[tuple, dict] = {}
    for flat, value in values.items():
        k, position = int(flat), {}
        for name, size in zip(reversed(ids), reversed(sizes)):
            position[name] = categories[name][k % size]
            k //= size
        key = (position["partner"], position["time"], position["product"])
        row = merged.setdefault(
            key, {"partner": key[0], "month": key[1], "product": key[2], "value_eur": None, "quantity_100kg": None}
        )
        if position["indicators"] == "VALUE_IN_EUROS":
            row["value_eur"] = float(value)
        elif position["indicators"] == "QUANTITY_IN_100KG":
            row["quantity_100kg"] = float(value)
    return {"rows": list(merged.values()), "labels": dict(labels)}


def fetch_rows(cfg: dict, today: date | None = None, get=fetch) -> dict:
    """Monthly rows for the last ~12 months, all partners (aggregates and countries)."""
    since = months_ago(today or date.today(), 12)
    raw = get(build_url(cfg, since), accept="application/json", timeout=120)
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        raise SourceError(f"Eurostat Comext: response is not JSON ({exc})") from exc
    return parse_jsonstat(doc)
