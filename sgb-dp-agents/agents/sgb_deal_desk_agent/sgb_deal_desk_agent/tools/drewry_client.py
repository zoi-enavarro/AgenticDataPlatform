"""Drewry World Container Index (container freight), read from Drewry's public WCI page.

What the page really offers (checked 2026-11-27): the two charts are Canva embeds that do hold about one year of weekly
values, but Canva forbids automated reading of /design/ pages (robots.txt) and answers scripts with "Unsupported client",
so the agent does not read them. There is no table and no JSON endpoint. What code may read is the weekly assessment written as text ("Our detailed
assessment for Thursday, 19 Nov 2026 ... decreased 3% to $4,176 per 40ft container ..."): the WCI composite and the four
Shanghai routes, each with the weekly change, and the composite's year-on-year change. So this client returns the newest
weekly assessment, and it can merge weeks the caller has kept from earlier runs (`history`) into a real time series.
It never invents a value; if the text no longer has the expected shape it raises SourceError.

Drewry's terms: content may be used for the user's personal, internal use; commercial use needs a licence; Drewry must be
acknowledged as the source. robots.txt allows the page (Crawl-delay 10): one request per run.
"""

from __future__ import annotations

import html
import re
from datetime import date, timedelta

from ..rules import trend
from ._http import SourceError, fetch

PAGE_URL = "https://www.drewry.co.uk/supply-chain-advisors/supply-chain-expertise/world-container-index-assessed-by-drewry"
ROUTES = ["Rotterdam", "Genoa", "Los Angeles", "New York"]
UNIT = "US$/40ft"
_SOURCE = "Drewry World Container Index (drewry.co.uk)"
_MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], start=1)}

_UP = ("increased", "rose", "gained", "climbed", "jumped", "grew")
_DOWN = ("decreased", "fell", "dropped", "declined", "slipped", "lost")
_FLAT = ("remained unchanged", "remained the same", "remained stable", "remained steady", "remained flat", "held steady",
         "stayed unchanged", "stayed flat", "were unchanged", "were stable", "was unchanged", "was stable", "unchanged")
# Drewry words the same facts differently from week to week ("remained unchanged", "remained the same for the second
# consecutive week at ..."), so a verb is followed by any short text without a dollar sign before the value.
_VERB = r"(?:" + "|".join(re.escape(v) for v in sorted(_FLAT + _UP + _DOWN, key=len, reverse=True)) + r")"
_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*%")

_DATE = re.compile(r"assessment for\s+(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,?\s+(\d{1,2})\s+([A-Za-z]{3})[a-z]*\s+(\d{4})")
_COMPOSITE = re.compile(
    r"World Container Index \(WCI\)[^$]{0,260}?(" + _VERB + r")([^$]{0,100}?)\$\s*([\d,]+)\s*per 40ft"
)
_YOY = re.compile(r"(\d+(?:\.\d+)?)\s*%\s*(higher|lower)\s*(?:YoY|year[- ]on[- ]year|y/y)", re.IGNORECASE)


def _text(page: str) -> str:
    page = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).strip()


def _signed(verb: str, filler: str | None) -> float | None:
    """Weekly change in percent with its sign; None when the text names no percentage for a move.

    `filler` is the text between the verb and the dollar value, for example " 8% to " or " for the second week at ".
    """
    found = _PCT.search(filler or "")
    pct = found.group(1) if found else None
    if verb in _FLAT:
        return 0.0
    if pct is None:
        return None
    value = float(pct)
    return value if verb in _UP else -value


def parse_page(page: str) -> dict:
    """The newest weekly assessment: {'date', 'composite': {...}, 'routes': {name: {...}}}. Raises SourceError."""
    text = _text(page)
    when = _DATE.search(text)
    if not when or when.group(2)[:3].title() not in _MONTHS:
        raise SourceError("Drewry: the weekly assessment date was not found; the page layout changed")
    try:
        day = date(int(when.group(3)), _MONTHS[when.group(2)[:3].title()], int(when.group(1)))
    except ValueError as exc:
        raise SourceError(f"Drewry: the assessment date is not valid ({exc})") from exc
    section = text[when.start():]

    comp = _COMPOSITE.search(section)
    if not comp:
        raise SourceError("Drewry: the WCI composite sentence was not found; the page layout changed")
    yoy = _YOY.search(section)
    composite = {
        "value": int(comp.group(3).replace(",", "")),
        "change_pct": _signed(comp.group(1), comp.group(2)),
        "yoy_pct": (float(yoy.group(1)) if yoy.group(2).lower() == "higher" else -float(yoy.group(1))) if yoy else None,
    }
    routes: dict[str, dict] = {}
    for name in ROUTES:
        # "Shanghai to New York decreased 9% to $8,194" and "Shanghai to Rotterdam rates remained unchanged at $3,496".
        found = re.search(r"Shanghai to " + re.escape(name) + r"\s+(?:rates?\s+)?(" + _VERB + r")([^$]{0,100}?)\$\s*([\d,]+)\s*per 40ft", section)
        if not found:
            raise SourceError(f"Drewry: the Shanghai to {name} rate was not found; the page layout changed")
        routes[name] = {"value": int(found.group(3).replace(",", "")), "change_pct": _signed(found.group(1), found.group(2))}
    return {"date": day, "composite": composite, "routes": routes}


def _pct(value: float | None) -> str:
    """'up 8%', 'down 3%', 'unchanged': the weekly change in words."""
    if value is None:
        return "no stated weekly change"
    return "unchanged" if value == 0 else f"{'up' if value > 0 else 'down'} {abs(value):.0f}%"


def _merge(latest: dict, history: list[dict] | None, today: date) -> dict[str, dict]:
    """Weeks by ISO date: kept weeks inside the two-year window plus the newest assessment (which wins)."""
    start = trend.window_start(today)
    weeks: dict[str, dict] = {}
    for record in history or []:
        try:
            day = date.fromisoformat(record["date"])
            composite = float(record["composite"])
            routes = {name: float(record["routes"][name]) for name in ROUTES}
        except (KeyError, TypeError, ValueError):
            continue  # a malformed stored record is skipped, never repaired
        if start <= day <= today:
            weeks[day.isoformat()] = {"composite": composite, "routes": routes}
    weeks[latest["date"].isoformat()] = {
        "composite": float(latest["composite"]["value"]),
        "routes": {name: float(latest["routes"][name]["value"]) for name in ROUTES},
    }
    return dict(sorted(weeks.items()))


def build_drivers(latest: dict, today: date, history: list[dict] | None = None) -> dict:
    """The two drivers for the negotiation view: 'composite' and 'shanghai'."""
    weeks = _merge(latest, history, today)
    labels = list(weeks)
    snapshot = len(labels) < 2
    comp, routes = latest["composite"], latest["routes"]
    day = latest["date"].isoformat()
    base_note = (
        f"Source: {_SOURCE}, assessed {trend.readable(day)}. Drewry's page gives only the newest week as text, so the "
        f"history builds up from the weeks the agent has kept (the charts on the page cannot be read automatically). "
        f"For internal use; cite Drewry."
    )
    if (today - latest["date"]) > timedelta(days=14):
        base_note += " The newest assessment is more than two weeks old."
    common = {"unit": UNIT, "source": f"{_SOURCE}, assessed Thursday {day}", "as_of": day, "snapshot": snapshot, "labels": labels,
              "note": base_note}

    comp_facts = [
        f"World Container Index (composite): {comp['value']:,} {UNIT} on {trend.readable(day)}, {_pct(comp['change_pct'])} on the previous week"
        + (f" and {_pct(comp['yoy_pct'])} on a year ago (Drewry)." if comp["yoy_pct"] is not None else " (Drewry).")
    ]
    composite_series = [{"name": "WCI composite", "values": [weeks[d]["composite"] for d in labels], "emphasis": True}]
    if not snapshot:
        comp_facts += trend.series_facts("WCI composite", labels, composite_series[0]["values"], UNIT, digits=0)
    route_series = [{"name": f"Shanghai to {n}", "values": [weeks[d]["routes"][n] for d in labels]} for n in ROUTES]
    route_facts = [
        f"From Shanghai on {trend.readable(day)} ({UNIT}, change on the previous week): "
        + "; ".join(f"{n} {routes[n]['value']:,} ({_pct(routes[n]['change_pct'])})" for n in ROUTES) + " (Drewry)."
    ]
    if not snapshot:
        for item in route_series:
            route_facts += trend.series_facts(item["name"], labels, item["values"], UNIT, digits=0)
    return {
        "composite": {**common, "series": composite_series, "facts": comp_facts, "weekly_change_pct": comp["change_pct"],
                      "yoy_pct": comp["yoy_pct"]},
        "shanghai": {**common, "series": route_series, "facts": route_facts,
                     "weekly_change_pct": {n: routes[n]["change_pct"] for n in ROUTES}},
    }


def fetch_wci(today: date, get=fetch, history: list[dict] | None = None) -> dict:
    """{'composite': driver, 'shanghai': driver} from the live Drewry page (newest week) plus any kept `history` weeks.

    history: [{'date': 'YYYY-MM-DD', 'composite': float, 'routes': {'Rotterdam': float, 'Genoa': float, 'Los Angeles': float,
    'New York': float}}], from earlier runs; optional.
    """
    page = get(PAGE_URL, accept="text/html").decode("utf-8", "replace")
    latest = parse_page(page)
    drivers = build_drivers(latest, today, history)
    # The newest week as a record the caller can keep for the next run (see tools/history_store.py).
    drivers["latest_record"] = {
        "date": latest["date"].isoformat(),
        "composite": float(latest["composite"]["value"]),
        "routes": {name: float(latest["routes"][name]["value"]) for name in ROUTES},
    }
    return drivers
