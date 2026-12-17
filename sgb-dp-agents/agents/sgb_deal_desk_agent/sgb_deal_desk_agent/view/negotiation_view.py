"""Builds the negotiation view: key messages, tables and charts for one RFQ, as an A2UI surface.

All sentences with numbers are written here from the analysis results, so the buyer never depends on the model to quote
a figure correctly. The model adds a short commentary; it does not replace these facts. Nothing here recommends a price.

Layout rules, so the screen reads easily: every tab starts with a few short bullets (the takeaway), then the charts,
then real tables (`DataTable`, numbers right-aligned), and the long print (sources, notes, calculation steps) sits in
collapsible panels. Charts are interactive Vega-Lite charts; SGB_CHART_MODE=png switches back to images.
"""

from __future__ import annotations

import os
import re
import uuid
from datetime import date

from ..rules.rfq_analysis import supplier_country
from ..rules.trend import readable
from . import a2ui, charts, vega

_COUNTRY_NAMES = {"CN": "China", "KR": "South Korea", "JP": "Japan"}
_SECTIONS = ("Key messages", "Prices", "Volumes", "Price drivers", "CBAM", "Risk")
CHART_MODE_ENV = "SGB_CHART_MODE"
# An en dash: Gemini Enterprise renders text as Markdown, where a lone "-" becomes a list bullet.
_MISSING = "–"
_LEFT, _RIGHT = "start", "end"


def _fmt(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:,.{digits}f}"


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:+.1f}%"


def _verb(pct: float | None) -> str:
    """'rose 6.0%', 'fell 10.6%', 'stayed the same': never a minus sign after a verb."""
    if pct is None:
        return "changed by an unknown amount"
    if round(pct, 1) == 0:
        return "stayed the same"
    return f"{'rose' if pct > 0 else 'fell'} {abs(pct):.1f}%"


_IMPACT_WORDS = {"raises_price": "could raise prices", "lowers_price": "could lower prices"}


def _risk_reason(item: dict) -> str:
    """What a news item is about when the news agent gave no sentence: its topic and price impact, as the agent stated them."""
    topic = str(item.get("topic") or "").replace("_", " ")
    impact = _IMPACT_WORDS.get(item.get("impact"), "")
    return f"Topic: {topic}" + (f"; {impact}" if impact else "") if topic else impact.capitalize()


def bullets(lines: list[str]) -> str:
    """Markdown bullet list for a Text component (Gemini Enterprise renders simple Markdown)."""
    return "\n".join(f"- {line}" for line in lines if line)


def sentences(note: str) -> list[str]:
    """A long note as separate sentences, so it can be shown as a list."""
    return [part.strip() for part in re.split(r"(?<=[.])\s+(?=[A-Z(])", note or "") if part.strip()]


# ── sentences ────────────────────────────────────────────────────────────────────────────────────────────
def grade_points(g: dict, cur: str) -> list[str]:
    """The takeaway for one grade, one fact per line."""
    mv = g["movement"]
    if not mv["first_period"]:
        return ["No price data in the review window."]
    points = [
        f"Over two years ({mv['first_period']} to {mv['last_period']}) the average of all suppliers "
        f"{_verb(mv['change_pct_window'])}, from {_fmt(mv['first_avg'])} to {_fmt(mv['last_avg'])} {cur}/kg."
    ]
    recent = mv["change_pct_key_message_window"]
    if recent is not None:
        points.append(f"Over the last six months ({mv.get('key_message_base_period')} to {mv['last_period']}) the average {_verb(recent)}.")
    best = g["most_competitive_latest"]
    if best:
        points.append(f"Lowest price in {g['latest_period']}: {best['supplier']} at {_fmt(best['price'])} {cur}/kg.")
    gap = g["eu_vs_china_latest"]
    if gap and gap.get("china_vs_eu_pct") is not None:
        side = "below" if gap["china_vs_eu_pct"] < 0 else "above"
        points.append(
            f"In {gap['period']} China suppliers average {_fmt(gap['china_avg'])} {cur}/kg, {abs(gap['china_vs_eu_pct']):.1f}% "
            f"{side} EU suppliers ({_fmt(gap['eu_avg'])} {cur}/kg)."
        )
    return points


def price_facts(prices: dict) -> list[str]:
    """The same takeaways for the model, each line starting with its grade."""
    cur = prices.get("currency", "")
    return [f"{grade}: {point}" for grade, g in prices["grades"].items() for point in grade_points(g, cur)]


def volume_facts(alloc: dict) -> list[str]:
    facts = []
    latest, top = alloc.get("latest_period"), alloc.get("largest_share_latest")
    if latest:
        with_volume = sum(1 for by in alloc["suppliers"].values() if by.get(latest))
        plants = " and ".join(alloc.get("plants") or [])
        scope = f" ({plants} combined)" if len(alloc.get("plants") or []) > 1 else (f" ({plants})" if plants else "")
        facts.append(f"Total allocated in {latest}{scope}: {_fmt(alloc['totals'][latest] / 1000, 0)} t across {with_volume} suppliers.")
    if top:
        facts.append(f"Largest share in {top['period']}: {top['supplier']} with {_fmt(top['share_pct'], 1)}%.")
    facts.append(alloc["delivered_vs_allocated"]["detail"])
    return facts


def volume_scope_note(alloc: dict) -> str:
    """Says that the volumes add up several plants while the prices come from fewer (the buyer must not compare them 1:1)."""
    plants, price_plants = alloc.get("plants") or [], alloc.get("price_plants") or []
    if len(plants) < 2:
        return ""
    note = f"Allocated volumes combine {' and '.join(plants)}."
    if price_plants and set(price_plants) != set(plants):
        note += f" Prices are for {' and '.join(price_plants)} only."
    return note


def _cbam_years(s: dict) -> list:
    """Years with a certificate cost (the years before the definitive period have none and are said in words instead)."""
    first = next(iter(s["countries"].values()))["by_year"]
    return [y for y in s["years"] if not first[y].get("no_certificate_cost")]


def cbam_points(s: dict) -> list[str]:
    years = _cbam_years(s)
    lines = [f"{_COUNTRY_NAMES.get(c, c)}: " + ", ".join(f"{_fmt(v['by_year'][y]['eu_standard'], 0)} EUR/t in {y}" for y in years)
             for c, v in s["countries"].items()]
    before = [str(y) for y in s["years"] if y not in years]
    if before:
        lines.append(f"{', '.join(before)}: no certificate cost.")
    return lines


# ── charts (Vega-Lite or PNG, same content) ──────────────────────────────────────────────────────────────
def _price_series(g: dict, labels: list[str]) -> list[dict]:
    series = [{"name": s, "values": [by.get(p) for p in labels], "markers": True} for s, by in g["suppliers"].items()]
    china = [s for s in g["suppliers"] if supplier_country(s) == "CN"]
    # The averages get their own fixed colours so they never share one with a supplier line. A region with a single
    # supplier says so, because its average is then that supplier's price (the two lines lie on top of each other).
    for key, name, color in (("all", "Average, all suppliers", "#5f6368"), ("eu", "Average, EU suppliers", "#1a73e8"),
                             ("china", "Average, China suppliers" + (f" (= {china[0]}, the only one)" if len(china) == 1 else ""), "#e8710a")):
        if g["averages"][key]:
            series.append({"name": name, "values": [g["averages"][key].get(p) for p in labels], "emphasis": True, "color": color})
    return series


_PRICE_SUBTITLE = "Quarters are delivery periods shifted by one month (Q1 = Feb–Apr). Türkiye is left out of the EU and China averages. A gap = no final price that quarter."


# ── tables ───────────────────────────────────────────────────────────────────────────────────────────────
def _field(i: int) -> str:
    return f"c{i}"


def _price_table(s, g: dict, periods: list[str], cur: str = "EUR") -> str:
    """Every supplier's price in every quarter of the window, then the three averages (the numbers behind the chart)."""
    cols = [p for p in periods if any(p in by for by in g["suppliers"].values())]
    rows = [{"name": sup, **{_field(i): _fmt(by[p]) if by.get(p) is not None else _MISSING for i, p in enumerate(cols)}}
            for sup, by in g["suppliers"].items()]
    for key, label in (("all", "Average, all suppliers"), ("eu", "Average, EU suppliers"), ("china", "Average, China suppliers")):
        avg = g["averages"].get(key, {})
        if any(avg.get(p) is not None for p in cols):
            rows.append({"name": label, **{_field(i): _fmt(avg[p]) if avg.get(p) is not None else _MISSING for i, p in enumerate(cols)}})
    columns = [("Supplier", "name", _LEFT)] + [(p, _field(i), _RIGHT) for i, p in enumerate(cols)]
    return s.data_table(columns, rows, caption=f"Price per supplier and quarter ({cur}/kg)")


def _volume_table(s, alloc: dict) -> str:
    """Allocated tonnes per supplier in every quarter of the window, and the quarter totals."""
    cols = list(alloc["totals"])
    rows = [{"name": sup, **{_field(i): _fmt(by[p] / 1000, 0) if by.get(p) else _MISSING for i, p in enumerate(cols)}}
            for sup, by in alloc["suppliers"].items()]
    rows.append({"name": "Total", **{_field(i): _fmt(alloc["totals"][p] / 1000, 0) for i, p in enumerate(cols)}})
    columns = [("Supplier", "name", _LEFT)] + [(p, _field(i), _RIGHT) for i, p in enumerate(cols)]
    return s.data_table(columns, rows, caption="Allocated tonnes per supplier and quarter (plants together, all grades)")


# ── the view ─────────────────────────────────────────────────────────────────────────────────────────────
def build_view(results: dict, store, rfq_id: str, chart_mode: str | None = None, today: date | None = None) -> dict:
    """results: prices, allocations, cbam, drivers, risk (any may be missing or an {'error': ...} dict).

    Returns {'messages': [...A2UI...], 'facts': [...], 'charts': [...], 'unavailable': {...}}.
    """
    mode = (chart_mode or os.environ.get(CHART_MODE_ENV, "") or "vega").strip().lower()
    s = a2ui.Surface(f"{a2ui.SURFACE_ID}_{uuid.uuid4().hex[:8]}")
    facts: list[str] = []
    unavailable: dict[str, str] = {}
    created: list[str] = []

    def chart(name: str, kind: str, *args, **kwargs) -> str:
        """kind: line, stacked or grouped; args as in charts.py / vega.py."""
        created.append(name)
        if mode == "png":
            png = {"line": charts.line_chart, "stacked": charts.stacked_bar_chart, "grouped": charts.grouped_bar_chart}[kind](*args, **kwargs)
            return s.image(store.save(name, png), description=name)
        spec = {"line": vega.line_chart, "stacked": vega.stacked_bar_chart, "grouped": vega.grouped_bar_chart}[kind](*args, **kwargs)
        return s.chart(spec)

    def text_list(lines: list[str], hint: str = "body") -> str:
        return s.text(bullets(lines), hint)

    def notes_panel(title: str, lines: list[str]) -> str:
        return s.panel(title, [text_list(lines, "body")])

    def missing(section: str, results_key: str) -> str | None:
        item = results.get(results_key)
        if item is None:
            unavailable[results_key] = "not loaded"
            return s.text(f"{section}: not loaded in this answer.", "caption")
        if "error" in item:
            unavailable[results_key] = item["error"]
            return s.text(f"{section} is not available: {item['error']}", "caption")
        return None

    key_children: list[str] = []

    # Prices
    price_children = []
    gap = missing("Prices", "prices")
    if gap:
        price_children.append(gap)
        key_children.append(gap)
    else:
        prices = results["prices"]
        cur = prices["currency"]
        facts += price_facts(prices)
        key_children.append(s.text("Prices", "h3"))
        for grade, g in prices["grades"].items():
            points = grade_points(g, cur)
            key_children.append(s.text(f"**{grade}**\n\n{bullets(points)}"))
            price_children.append(s.text(grade, "h2"))
            price_children.append(text_list(points))
            if not g["suppliers"]:
                continue
            price_children.append(chart(f"prices_{grade}", "line", f"{grade}: price per supplier ({cur}/kg)", f"{cur}/kg",
                                        prices["periods"], _price_series(g, prices["periods"]), subtitle=_PRICE_SUBTITLE))
            price_children.append(_price_table(s, g, prices["periods"], cur))
            price_children.append(s.data_table(
                [("Rank", "rank", _RIGHT), ("Supplier", "supplier", _LEFT), (f"{cur}/kg", "price", _RIGHT)],
                [{"rank": str(i + 1), "supplier": r["supplier"], "price": _fmt(r["price"])} for i, r in enumerate(g["ranking_latest"])],
                caption=f"Ranking in {g['latest_period']}, lowest first"))
            price_children.append(s.divider())

    # Volumes
    volume_children = []
    gap = missing("Volumes", "allocations")
    if gap:
        volume_children.append(gap)
        key_children.append(gap)
    else:
        alloc = results["allocations"]
        vfacts = volume_facts(alloc)
        facts += vfacts
        key_children += [s.text("Volumes", "h3"), text_list(vfacts[:-1])]
        volume_children.append(text_list(vfacts[:-1]))
        scope_note = volume_scope_note(alloc)
        if scope_note:
            volume_children.append(s.text(scope_note, "caption"))
            facts.append(scope_note)
        volume_children.append(chart("allocations", "stacked", "Allocated volume per supplier (t)", "tonnes", alloc["periods"],
                                     [{"name": sup, "values": [by.get(p, 0.0) / 1000 for p in alloc["periods"]]} for sup, by in alloc["suppliers"].items()],
                                     subtitle=f"Plants: {', '.join(alloc['plants'])}. All grades together."))
        volume_children.append(_volume_table(s, alloc))
        latest = alloc["latest_period"]
        if latest:
            ranked = sorted(((sup, by[latest], alloc["shares_pct"][sup].get(latest)) for sup, by in alloc["suppliers"].items() if latest in by),
                            key=lambda r: -r[1])
            volume_children.append(s.data_table(
                [("Supplier", "supplier", _LEFT), ("Tonnes", "t", _RIGHT), ("Share", "share", _RIGHT)],
                [{"supplier": r[0], "t": _fmt(r[1] / 1000, 0), "share": f"{_fmt(r[2], 1)}%"} for r in ranked],
                caption=f"Share per supplier in {latest}"))
        volume_children.append(s.text(alloc["delivered_vs_allocated"]["detail"], "caption"))

    # Price drivers
    driver_children = []
    drivers = results.get("drivers")
    if not drivers:
        unavailable["drivers"] = "not loaded"
        driver_children.append(s.text("Price drivers: not loaded in this answer.", "caption"))
    else:
        key_children.append(s.text("Price drivers", "h3"))
        for key, title in (("index", "T&D Europe GOES indices"), ("goes_prices", "SGB-SMIT GOES Prices (contract prices, DT Neumark)"),
                           ("fx", "USD/EUR exchange rate"),
                           ("freight", "Container freight (Drewry World Container Index)"),
                           ("freight_shanghai", "Container freight: routes from Shanghai"), ("inflation", "Inflation in supplier countries")):
            d = drivers.get(key)
            driver_children.append(s.text(title, "h2"))
            if d is None:
                unavailable[f"drivers.{key}"] = "not loaded"
                driver_children.append(s.text("Not loaded in this answer.", "caption"))
                continue
            if "error" in d:
                unavailable[f"drivers.{key}"] = d["error"]
                driver_children.append(s.text(f"Not available: {d['error']}", "caption"))
                key_children.append(s.text(f"**{title}**: not available ({d['error']})"))
                continue
            dfacts = d.get("facts", [])
            facts += dfacts
            key_children.append(s.text(f"**{title}**\n\n{bullets(dfacts)}"))
            driver_children.append(text_list(dfacts))
            if d.get("snapshot"):  # one value per series: a line chart would show only dots, so show a table
                driver_children.append(s.data_table([("Series", "name", _LEFT), (d.get("unit", ""), "value", _RIGHT)],
                                                     [{"name": x["name"], "value": _fmt(x["values"][-1], 0)} for x in d["series"]],
                                                     caption="Latest values"))
            else:
                driver_children.append(chart(f"driver_{key}", "line", title, d.get("unit", ""), d["labels"], d["series"],
                                             subtitle=d.get("source", "")))
            if d.get("table") and d["table"]["rows"]:  # contract-level detail behind a chart line (GOES prices)
                driver_children.append(s.data_table(d["table"]["columns"], d["table"]["rows"], caption=d["table"]["caption"]))
            if d.get("note"):
                driver_children.append(notes_panel("Source and notes", sentences(d["note"])))

    # CBAM
    cbam_children = []
    gap = missing("CBAM", "cbam")
    if gap:
        cbam_children.append(gap)
        key_children.append(gap)
    else:
        sc = results["cbam"]
        years, cost_years = sc["years"], _cbam_years(sc)
        validated = bool(sc.get("supplier_basis"))
        points = cbam_points(sc)
        key_children += [s.text("CBAM, EU standard values (the upper case)", "h3"), text_list(points)]
        cbam_children.append(s.text("EU standard values (the upper case)", "h3"))
        cbam_children.append(text_list(points))
        before = [str(y) for y in years if y not in cost_years]
        subtitle = (f"{', '.join(before)}: no certificate cost. " if before else "") + \
            f"{cost_years[0]} = mean of its published quarters; later years hold {sc['price_eur_per_tco2']:.2f} EUR/tCO2 flat (assumption)."
        groups = [_COUNTRY_NAMES.get(c, c) for c in sc["countries"]]
        cbam_children.append(chart("cbam", "grouped", "CBAM cost per ton of GOES, EU standard values (EUR/t)", "EUR per ton", groups,
                                   [{"name": str(y), "values": [c["by_year"][y]["eu_standard"] for c in sc["countries"].values()]} for y in cost_years],
                                   subtitle=subtitle))
        validated_series = [{"name": str(y), "values": [c["by_year"][y].get("supplier_specific") for c in sc["countries"].values()]} for y in cost_years]
        if any(v is not None for item in validated_series for v in item["values"]):
            cbam_children.append(s.text("Supplier-reported values (not externally verified)", "h3"))
            cbam_children.append(chart("cbam_validated", "grouped", "CBAM cost per ton of GOES, supplier-reported emissions (EUR/t)", "EUR per ton", groups,
                                       validated_series,
                                       subtitle=("Illustration only: reported by the suppliers, not verified by an accredited body, which the regulation "
                                                 "requires; until then the EU standard values apply." if validated else "Supplier-specific values from verified emissions.")))
        rows = []
        for c, v in sc["countries"].items():
            rows.append({"name": _COUNTRY_NAMES.get(c, c), "kind": "EU standard",
                         **{_field(i): _fmt(v["by_year"][y]["eu_standard"], 2) for i, y in enumerate(years)}})
            if validated:
                rows.append({"name": _COUNTRY_NAMES.get(c, c), "kind": "Supplier-reported (not verified)",
                             **{_field(i): _fmt(v["by_year"][y].get("supplier_specific"), 2) for i, y in enumerate(years)}})
        cbam_children.append(s.data_table([("Country", "name", _LEFT), ("Values", "kind", _LEFT)] + [(str(y), _field(i), _RIGHT) for i, y in enumerate(years)],
                                          rows, caption="Cost per ton of GOES by year (EUR/t)"))
        # The published quarters: one column per quarter, the certificate price as the first row.
        quarter_labels = []
        for cv in sc["countries"].values():
            for e in cv["by_year"].values():
                for q in e.get("by_quarter", {}):
                    if q not in quarter_labels:
                        quarter_labels.append(q)
        if quarter_labels:
            first = next(iter(sc["countries"].values()))
            prices_q = {q: x["price"] for e in first["by_year"].values() for q, x in e.get("by_quarter", {}).items()}
            qrows = [{"name": "Certificate price (EUR/tCO2)", **{_field(i): _fmt(prices_q.get(q), 2) for i, q in enumerate(quarter_labels)}}]
            for c, cv in sc["countries"].items():
                by_q = {q: x for e in cv["by_year"].values() for q, x in e.get("by_quarter", {}).items()}
                qrows.append({"name": f"{_COUNTRY_NAMES.get(c, c)}, EU standard", **{_field(i): _fmt(by_q[q]["eu_standard"], 2) for i, q in enumerate(quarter_labels) if q in by_q}})
                if validated:
                    qrows.append({"name": f"{_COUNTRY_NAMES.get(c, c)}, supplier-reported (not verified)",
                                  **{_field(i): _fmt(by_q[q].get("supplier_specific"), 2) for i, q in enumerate(quarter_labels) if q in by_q}})
            cbam_children.append(s.data_table([("", "name", _LEFT)] + [(q, _field(i), _RIGHT) for i, q in enumerate(quarter_labels)], qrows,
                                              caption="Published certificate prices, quarter by quarter (EUR per ton of GOES)"))
        # Every calculation step, per country, in a collapsible panel.
        step_tables = []
        for c, cv in sc["countries"].items():
            by_year = {y: e for y, e in cv["by_year"].items() if not e.get("no_certificate_cost")}
            ys = list(by_year)
            lines = [("Mark-up", lambda e: f"{e['markup'] * 100:.0f}%"), ("With mark-up (tCO2e/t)", lambda e: _fmt(e["emissions_with_markup"], 4)),
                     ("Free allocation (tCO2e/t)", lambda e: _fmt(e["free_allocation"], 4)),
                     ("Chargeable (tCO2e/t)", lambda e: _fmt(e["chargeable_tco2e_per_t"], 4)), ("Cost (EUR/t)", lambda e: _fmt(e["eu_standard"], 2))]
            step_tables.append(s.data_table(
                [("Step", "name", _LEFT)] + [(str(y), _field(i), _RIGHT) for i, y in enumerate(ys)],
                [{"name": label, **{_field(i): fn(by_year[y]) for i, y in enumerate(ys)}} for label, fn in lines],
                caption=f"{_COUNTRY_NAMES.get(c, c)}: default {_fmt(cv['default_tco2e_per_t'], 4)} tCO2e per ton"))
        if step_tables:
            cbam_children.append(s.panel(
                f"Calculation steps at {_fmt(sc['price_eur_per_tco2'], 2)} EUR per tCO2",
                [s.text("Four decimals shown; every step is calculated at full precision. Cost = (default × (1 + mark-up) − free "
                        "allocation) × certificate price, never below zero.", "caption")] + step_tables,
                description="China, South Korea, Japan"))
        cbam_children.append(notes_panel("Good to know: assumptions and sources", sc["notes"]))
        last = years[-1]
        facts.append("CBAM with EU standard values: " + "; ".join(
            f"{_COUNTRY_NAMES.get(c, c)} {_fmt(v['by_year'][last]['eu_standard'], 0)} EUR/t in {last}"
            + (f" ({_fmt(v['by_year'][last].get('supplier_specific'), 0)} with supplier-reported, unverified emissions)" if validated else "")
            for c, v in sc["countries"].items()) + ".")

    # Risk
    risk_children = []
    gap = missing("Risk", "risk")
    if gap:
        risk_children.append(gap)
        key_children.append(gap)
    else:
        risk = results["risk"]
        items = risk.get("items", [])
        level = str(risk.get("level", "n/a")).capitalize()
        headline = f"Risk level: {level}, {len(items)} relevant news item{'s' if len(items) != 1 else ''}"
        key_children += [s.text("Risk", "h3"), s.text(f"{headline}. Advisory only; it changes no number.")]
        risk_children.append(s.text(headline, "h3"))
        risk_children.append(s.text("Advisory: it does not change any number in the other tabs.", "caption"))
        if items:
            rows = []
            for item in items:
                why = item.get("why") or item.get("why_it_matters") or _risk_reason(item)
                rows.append({"date": readable(item.get("date", "")), "title": item.get("title", ""), "why": why,
                             "url": item.get("url", ""), "link": ""})
            # A column with a button shows only the button, so the text (title and reason) sits in its own column and
            # the source link in a third one; the long link itself is never shown.
            risk_children.append(s.data_table(
                [("Date", "date", _LEFT), ("News and why it matters", "title", _LEFT), ("Source", "link", _LEFT)], rows,
                caption="Relevant news", subtitles={"title": "why"},
                actions={"link": [{"label": "Open source", "leadingIcon": "open_in_new",
                                   "action": {"functionCall": {"call": "openUrl", "args": {"url": "$row.url"}}}}]}))
        if risk.get("other_items"):
            risk_children.append(s.text(f"{risk['other_items']} further news item(s) were found but have no price impact, so they are not listed.", "caption"))

    if not key_children:
        key_children.append(s.text("No figures available yet.", "caption"))
    key_children.append(s.divider())
    if results.get("limits"):
        key_children.append(notes_panel("Limits", results["limits"]))
    key_children.append(s.text("The agent shows trends and facts for your preparation. It does not calculate a price to pay.", "caption"))

    tab_children = [key_children, price_children, volume_children, driver_children, cbam_children, risk_children]
    tabs = s.tabs([(name, s.column(children)) for name, children in zip(_SECTIONS, tab_children)])
    as_of = readable((today or date.today()).isoformat())
    root = s.column([s.text(f"Negotiation view: {rfq_id}", "h1"), s.text(f"Prepared on {as_of}. Open a tab for charts and tables.", "caption"), tabs])
    messages = s.messages(root)
    a2ui.validate(messages)
    return {"messages": messages, "facts": facts, "charts": created, "unavailable": unavailable}
