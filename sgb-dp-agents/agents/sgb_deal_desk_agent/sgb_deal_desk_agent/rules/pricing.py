"""Price arithmetic for GOES import unit values. Code decides; the prompt never does."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import yaml

_PRICING_PATH = Path(__file__).resolve().parents[1] / "knowledge" / "pricing.yaml"


def load_pricing(path: Path = _PRICING_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def unit_value_eur_per_t(value_eur: float | None, quantity_100kg: float | None) -> float | None:
    """EUR per ton from Eurostat trade value (EUR) and quantity (100 kg). None without quantity."""
    if value_eur is None or not quantity_100kg or quantity_100kg <= 0:
        return None
    return value_eur / (quantity_100kg / 10.0)


def _usable(row: dict) -> bool:
    """A row counts only when it has both a trade value and a quantity above zero.

    Eurostat suppresses the quantity of small or confidential cells; adding such a row's value to the month
    while its tons are missing would inflate the unit price (and a quantity without a value would dilute it).
    """
    return row.get("value_eur") is not None and (row.get("quantity_100kg") or 0) > 0


def rows_without_quantity(rows: list[dict]) -> int:
    """How many rows carry a trade value above zero but no usable quantity (these are left out of the price)."""
    return sum(1 for row in rows if (row.get("value_eur") or 0) > 0 and not _usable(row))


def monthly_unit_values(rows: list[dict]) -> list[tuple[str, float]]:
    """Sum value and quantity per month (across CN codes, usable rows only), then divide. Sorted by month."""
    value: dict[str, float] = defaultdict(float)
    quantity: dict[str, float] = defaultdict(float)
    for row in rows:
        if not _usable(row):
            continue
        value[row["month"]] += row["value_eur"]
        quantity[row["month"]] += row["quantity_100kg"]
    out = []
    for month in sorted(value):
        unit = unit_value_eur_per_t(value[month], quantity[month])
        if unit is not None:
            out.append((month, unit))
    return out


def trailing(values: list[tuple[str, float]], months: int) -> list[tuple[str, float]]:
    """The latest `months` entries of a month-sorted series."""
    return values[-months:] if months > 0 else []


def price_range(values: list[tuple[str, float]]) -> dict | None:
    """Lowest and highest monthly EUR/t, with the months used. None for an empty series."""
    if not values:
        return None
    prices = [v for _, v in values]
    return {"low": min(prices), "high": max(prices), "months": [m for m, _ in values]}


def scale(rng: dict, tons: float) -> dict:
    """Multiply a per-ton {low, high} by the requested volume."""
    if not tons or tons <= 0:
        raise ValueError("tons must be greater than zero")
    return {"low": rng["low"] * tons, "high": rng["high"] * tons}


def is_non_eu_country(code: str, cfg: dict) -> bool:
    """A real country outside the EU27. Aggregates (INT_/EXT_), Q* special codes and EU members are not."""
    code = (code or "").strip().upper()
    return len(code) == 2 and not code.startswith("Q") and code not in set(cfg["eu_members"])


def select_origins(quantity_by_origin: dict[str, float], min_share: float) -> tuple[list[tuple[str, float]], float]:
    """Origins whose share of the total quantity is at least `min_share`, largest first.

    Returns ([(origin, share)], share of all the smaller origins together).
    """
    total = sum(q for q in quantity_by_origin.values() if q > 0)
    if total <= 0:
        return [], 0.0
    shares = sorted(((o, q / total) for o, q in quantity_by_origin.items() if q > 0), key=lambda x: -x[1])
    listed = [(o, s) for o, s in shares if s >= min_share]
    return listed, sum(s for o, s in shares if s < min_share)
