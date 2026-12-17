"""RFQ price and volume analysis. Pure Python, no I/O: rows in, numbers out.

Every number the buyer sees is computed here, never by the model. The agent reports trends and facts; it does not
compute a price to pay.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date
from statistics import mean

from . import periods as per

Row = dict


def supplier_country(label: str) -> str:
    """'Enpay, SK' -> 'SK'. Empty when the label has no country."""
    parts = (label or "").rsplit(",", 1)
    return parts[1].strip().upper() if len(parts) == 2 else ""


def supplier_name(label: str) -> str:
    return (label or "").rsplit(",", 1)[0].strip()


def region_of(label: str, cfg: dict) -> str:
    """'EU', 'CN' or 'OTHER'. Countries listed in excluded_from_region_averages are always 'OTHER'."""
    regions = cfg["regions"]
    country = supplier_country(label)
    if country in regions.get("excluded_from_region_averages", []):
        return "OTHER"
    if country in regions["china_countries"]:
        return "CN"
    if country in regions["eu_countries"]:
        return "EU"
    return "OTHER"


def _positive(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if math.isnan(value) or value <= 0:
        return None
    return float(value)


def _round(value: float | None, digits: int = 4) -> float | None:
    return None if value is None else round(value, digits)


def pct_change(old: float | None, new: float | None) -> float | None:
    if old is None or new is None or old == 0:
        return None
    return round((new - old) / old * 100, 2)


def _average(prices: dict[str, float], wanted: str | None, cfg: dict) -> float | None:
    chosen = [p for label, p in prices.items() if wanted is None or region_of(label, cfg) == wanted]
    return mean(chosen) if chosen else None


def analyze_prices(rows: list[Row], rfq_cfg: dict, cfg: dict, today: date) -> dict:
    """Price development per grade for one RFQ over the review window.

    Returns, per grade: the final price per supplier and period, the simple averages of all suppliers, EU suppliers
    and China suppliers (Turkey is left out of the EU and China averages), the movement over the window and over the
    key-message window, and the most competitive supplier of the latest period.
    """
    plants, grades = set(rfq_cfg["price_plants"]), list(rfq_cfg["grades"])
    selected = [
        r
        for r in rows
        if r.get("bu") == rfq_cfg["bu"]
        and r.get("plant") in plants
        and r.get("core") == rfq_cfg["core"]
        and r.get("grade") in grades
        and _positive(r.get("price")) is not None
    ]
    valid = []
    for r in selected:
        try:
            per.parse_period(r["period"])
            valid.append(r)
        except ValueError:
            continue
    periods = per.periods_in_window([r["period"] for r in valid], today, cfg)
    in_window = [r for r in valid if r["period"] in periods]
    shift = int(cfg["quarter_shift_months"])
    focus = per.last_n_months_periods(periods, int(cfg["key_message_months"])) if periods else []

    out: dict = {
        "periods": periods,
        "period_labels": {p: per.delivery_label(p, shift) for p in periods},
        "key_message_periods": focus,
        "currency": rfq_cfg.get("currency", ""),
        "unit": "per kg",
        "grades": {},
    }
    for grade in grades:
        grade_rows = [r for r in in_window if r["grade"] == grade]
        prices: dict[str, dict[str, float]] = defaultdict(dict)
        bucket: dict[tuple[str, str], list[float]] = defaultdict(list)
        for r in grade_rows:
            bucket[(r["supplier"], r["period"])].append(_positive(r["price"]))
        for (supplier, period), values in bucket.items():
            prices[supplier][period] = round(mean(values), 4)

        averages: dict[str, dict[str, float]] = {"all": {}, "eu": {}, "china": {}}
        for period in periods:
            on_period = {s: by[period] for s, by in prices.items() if period in by}
            for key, wanted in (("all", None), ("eu", "EU"), ("china", "CN")):
                value = _average(on_period, wanted, cfg)
                if value is not None:
                    averages[key][period] = round(value, 4)

        latest = next((p for p in reversed(periods) if averages["all"].get(p) is not None), None)
        ranking = []
        if latest:
            ranking = sorted(
                ({"supplier": s, "price": by[latest]} for s, by in prices.items() if latest in by),
                key=lambda item: item["price"],
            )
        series = [p for p in periods if averages["all"].get(p) is not None]
        first_avg = averages["all"].get(series[0]) if series else None
        last_avg = averages["all"].get(series[-1]) if series else None
        back = len(focus)
        recent_base_period = series[-1 - back] if series and len(series) > back else None
        recent_base = averages["all"].get(recent_base_period) if recent_base_period else None

        gap = None
        if latest and latest in averages["eu"] and latest in averages["china"]:
            gap = {
                "period": latest,
                "eu_avg": averages["eu"][latest],
                "china_avg": averages["china"][latest],
                "difference": round(averages["eu"][latest] - averages["china"][latest], 4),
                "china_vs_eu_pct": pct_change(averages["eu"][latest], averages["china"][latest]),
            }

        out["grades"][grade] = {
            # The set of suppliers with a price changes from period to period, which moves the averages too.
            "supplier_counts": {p: sum(1 for by in prices.values() if p in by) for p in periods},
            "suppliers": {s: prices[s] for s in sorted(prices)},
            "averages": averages,
            "latest_period": latest,
            "most_competitive_latest": ranking[0] if ranking else None,
            "ranking_latest": ranking,
            "movement": {
                "first_period": series[0] if series else None,
                "last_period": series[-1] if series else None,
                "first_avg": _round(first_avg),
                "last_avg": _round(last_avg),
                "change_pct_window": pct_change(first_avg, last_avg),
                "change_pct_key_message_window": pct_change(recent_base, last_avg),
                # Six months = from the end of this period to the end of the latest one (two quarters back).
                "key_message_base_period": recent_base_period,
            },
            "eu_vs_china_latest": gap,
        }
    return out


def analyze_allocations(rows: list[Row], rfq_cfg: dict, cfg: dict, today: date) -> dict:
    """Allocated volume per supplier and period (all grades together) and each supplier's share of the period total."""
    plants = set(rfq_cfg["volume_plants"])
    selected = []
    for r in rows:
        if r.get("bu") != rfq_cfg["bu"] or r.get("plant") not in plants:
            continue
        if _positive(r.get("allocated")) is None:
            continue
        try:
            per.parse_period(r["period"])
        except ValueError:
            continue
        selected.append(r)
    periods = per.periods_in_window([r["period"] for r in selected], today, cfg)
    shift = int(cfg["quarter_shift_months"])
    kg: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in selected:
        if r["period"] in periods:
            kg[r["supplier"]][r["period"]] += _positive(r["allocated"])
    totals = {p: round(sum(by.get(p, 0.0) for by in kg.values()), 1) for p in periods}
    shares = {
        s: {p: round(by[p] / totals[p] * 100, 2) for p in periods if p in by and totals[p] > 0}
        for s, by in kg.items()
    }
    latest = next((p for p in reversed(periods) if totals.get(p)), None)
    top = None
    if latest:
        top_supplier = max(kg, key=lambda s: kg[s].get(latest, 0.0))
        top = {"supplier": top_supplier, "period": latest, "share_pct": shares[top_supplier].get(latest)}
    return {
        "periods": periods,
        "period_labels": {p: per.delivery_label(p, shift) for p in periods},
        "plants": sorted(plants),
        "price_plants": sorted(rfq_cfg["price_plants"]),
        "unit": "kg",
        "suppliers": {s: {p: round(v, 1) for p, v in sorted(by.items())} for s, by in sorted(kg.items())},
        "totals": totals,
        "shares_pct": {s: shares[s] for s in sorted(shares)},
        "latest_period": latest,
        "largest_share_latest": top,
        "delivered_vs_allocated": {
            "status": "source_pending",
            "detail": (
                "Delivered volumes come from the Power BI report 'SCM Cockpit Report: CORES'. The source and the unit "
                "(the table looks like EUR, not kg) are still being clarified, so no comparison is made yet."
            ),
        },
    }
