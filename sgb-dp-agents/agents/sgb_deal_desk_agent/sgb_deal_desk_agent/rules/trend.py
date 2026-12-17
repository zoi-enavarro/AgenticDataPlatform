"""Plain-language facts about a time series (price driver), computed in code. Used by every price-driver client.

A "driver" is a dict the negotiation view can draw:
    {"labels": ["2025-01", ...], "series": [{"name": str, "values": [float | None per label], "emphasis": bool}],
     "unit": str, "source": str, "as_of": "YYYY-MM-DD", "note": str (optional), "facts": [str]}
Labels are "YYYY-MM" (monthly) or "YYYY-MM-DD" (daily or weekly), oldest first.
"""

from __future__ import annotations

from datetime import date

from .periods import years_back


def _to_date(label: str) -> date:
    parts = [int(p) for p in label.split("-")]
    return date(parts[0], parts[1], parts[2] if len(parts) > 2 else 1)


def _months_back(day: date, months: int) -> date:
    total = day.year * 12 + (day.month - 1) - months
    year, month = divmod(total, 12)
    return date(year, month + 1, 1)


def window_start(today: date, years: int = 2) -> date:
    """First day of the review window: `years` back from today."""
    return years_back(today, years)


_MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def readable(label: str) -> str:
    """'2026-09' -> 'Sep 2026', '2026-11-19' -> '19 Nov 2026'; anything else is returned unchanged."""
    try:
        parts = [int(p) for p in label.split("-")]
        month = _MONTH_NAMES[parts[1] - 1]
    except (ValueError, IndexError):
        return label
    return f"{month} {parts[0]}" if len(parts) == 2 else f"{parts[2]} {month} {parts[0]}"


def movement(pct: float | None) -> str:
    """A signed percentage as words: 'up 4.4%', 'down 10.6%', 'unchanged' (no minus sign after a verb)."""
    if pct is None:
        return "change n/a"
    if round(pct, 1) == 0:
        return "unchanged"
    return f"{'up' if pct > 0 else 'down'} {abs(pct):.1f}%"


def series_facts(
    name: str,
    labels: list[str],
    values: list[float | None],
    unit: str,
    key_months: int = 6,
    digits: int = 2,
    percent_points: bool = False,
    since_start: bool = True,
    extra_months: tuple[int, ...] = (),
) -> list[str]:
    """Sentences about the latest value, the change over the last `key_months` months (and over `extra_months` too)
    and, unless since_start is False, over the whole series.

    percent_points=True is for series that are already percentages (inflation): the change is then a difference in
    percentage points, not a percentage of a percentage.
    """
    points = [(_to_date(label), label, v) for label, v in zip(labels, values) if v is not None]
    if not points:
        return [f"{name}: no data in the review window."]
    last_day, last_label, last = points[-1]
    first_day, first_label, first = points[0]

    def base_for(months: int):
        cutoff = _months_back(last_day, months)
        return next(((d, lab, v) for d, lab, v in reversed(points) if d <= cutoff), None)

    def change(old: float, new: float) -> str:
        if percent_points:
            diff = new - old
            if round(diff, digits) == 0:
                return "unchanged"
            return f"{'up' if diff > 0 else 'down'} {abs(diff):.{digits}f} points"
        return "change n/a" if old == 0 else movement((new - old) / old * 100)

    # "Italy inflation: 5.60 % y/y in Oct 2026, up 4.20 points since Nov 2024 and up 2.80 points in the last 6 months."
    on = "on" if last_label.count("-") == 2 else "in"  # "on 19 Nov 2026" for a day, "in Sep 2026" for a month
    text = f"{name}: {last:,.{digits}f} {unit} {on} {readable(last_label)}"
    parts = []
    if since_start and len(points) > 1:
        parts.append(f"{change(first, last)} since {readable(first_label)}")
    for months in (key_months, *extra_months):
        base = base_for(months)
        if len(points) > 1 and base is not None and (not since_start or base[1] != first_label):
            parts.append(f"{change(base[2], last)} in the last {months} months")
    return [text + (", " + " and ".join(parts) if parts else "") + "."]
