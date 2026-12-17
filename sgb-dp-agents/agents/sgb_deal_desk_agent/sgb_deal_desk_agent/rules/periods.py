"""RFQ period arithmetic: shifted delivery quarters and the review window. Values come from knowledge/analysis.yaml."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import yaml

_ANALYSIS_PATH = Path(__file__).resolve().parents[1] / "knowledge" / "analysis.yaml"
_PERIOD = re.compile(r"^(\d{4})\s*Q([1-4])$")


def load_analysis(path: Path = _ANALYSIS_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def parse_period(text: str) -> tuple[int, int]:
    """'2026Q1' -> (2026, 1). Raises ValueError for anything else."""
    match = _PERIOD.match((text or "").strip())
    if not match:
        raise ValueError(f"period must look like 2026Q1, got {text!r}")
    return int(match.group(1)), int(match.group(2))


def period_sort_key(text: str) -> tuple[int, int]:
    return parse_period(text)


def delivery_months(period: str, shift: int = 1) -> list[tuple[int, int]]:
    """The three delivery months of a period, shifted by `shift` months (2026Q1, shift 1 -> Feb, Mar, Apr 2026)."""
    year, quarter = parse_period(period)
    first = (quarter - 1) * 3 + 1 + shift  # month number, may run past 12
    months = []
    for offset in range(3):
        number = first + offset
        months.append((year + (number - 1) // 12, (number - 1) % 12 + 1))
    return months


def period_end(period: str, shift: int = 1) -> date:
    """Last day of the last delivery month of a period."""
    year, month = delivery_months(period, shift)[-1]
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    return date.fromordinal(date(next_year, next_month, 1).toordinal() - 1)


def delivery_label(period: str, shift: int = 1) -> str:
    """'2026Q1' -> '2026Q1 (Feb-Apr 2026)'; a period that runs into the next year shows both years."""
    months = delivery_months(period, shift)
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    (y1, m1), (y2, m2) = months[0], months[-1]
    first = f"{names[m1 - 1]} {y1}" if y1 != y2 else names[m1 - 1]
    return f"{period} ({first}-{names[m2 - 1]} {y2})"


def years_back(today: date, years: int) -> date:
    """`today` minus whole years; 29 February falls back to 28 February."""
    try:
        return today.replace(year=today.year - years)
    except ValueError:
        return today.replace(year=today.year - years, day=28)


def window_start(today: date, cfg: dict | None = None) -> date:
    cfg = cfg or load_analysis()
    return years_back(today, int(cfg["lookback_years"]))


def periods_in_window(periods: list[str], today: date, cfg: dict | None = None) -> list[str]:
    """Periods whose shifted delivery quarter ends on or after the window start, oldest first.

    Periods already negotiated for the future (for example 2026Q4 or 2027Q1 seen from November 2026) are kept:
    they are the freshest prices the buyer has.
    """
    cfg = cfg or load_analysis()
    start = window_start(today, cfg)
    shift = int(cfg["quarter_shift_months"])
    return sorted({p for p in periods if period_end(p, shift) >= start}, key=period_sort_key)


def last_n_months_periods(periods: list[str], months: int) -> list[str]:
    """The newest periods that together cover `months` months (three months per period, rounded up)."""
    count = max(1, -(-months // 3))
    return sorted(periods, key=period_sort_key)[-count:]
