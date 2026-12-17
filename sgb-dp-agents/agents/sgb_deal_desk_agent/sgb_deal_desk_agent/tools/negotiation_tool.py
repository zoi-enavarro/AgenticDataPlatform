"""Tools of the negotiation view: analyze_rfq, calculate_cbam_scenario, build_negotiation_view.

The heavy results (every series behind every chart) stay in the session state, and the model gets only a compact
summary with ready-made sentences. build_negotiation_view reads the state, so the model never passes data between tools.
"""

from __future__ import annotations

import logging
import os
import tempfile
from datetime import date
from pathlib import Path

from google.adk.tools.tool_context import ToolContext

from ..rules import cbam, cbam_scenario, periods, rfq_analysis
from ..view import a2ui, negotiation_view, preview
from ..view.store import chart_store_from_env
from . import cbam_client, drewry_client, fx_client, goes_price_client, history_store, inflation_client, rfq_source, tde_client
from ._http import SourceError

logger = logging.getLogger("sgb_deal_desk")

RESULTS_KEY = "dd_results"
MESSAGES_KEY = "dd_a2ui_messages"
RFQ_KEY = "dd_rfq_id"
RISK_KEY = "dd_risk"
PREVIEW_ENV = "SGB_PREVIEW_DIR"
CHART_ENV = "SGB_CHART_DIR"
# Where the finished screen goes. None: the session state (MESSAGES_KEY), for `adk web` and tests. The A2A server sets a
# sink (tool_context, messages) that keeps the screen outside the session, so chart images do not pile up there.
SCREEN_SINK = None

_LIMITS = [
    "Prices are the final prices per kg from the RFQ workbook copy; averages are simple means of the suppliers that have a price in each period, so the mix of suppliers changes from period to period.",
    "Delivery periods are shifted by one month (Q1 = February to April).",
    "Allocated volumes add up the plants named under the volume chart. Delivered volumes (Power BI) are not part of this answer yet: the source and the unit are still open. OTD follows after the pilot.",
    "SGB-SMIT GOES prices come from the GOES master file copy; the date it was saved is shown with the chart, and prices without booked tonnes are marked.",
    "CBAM values from supplier-reported emissions are not verified by an accredited body, which the regulation requires before they can be used; until then the EU standard (default) values apply.",
    "The CBAM correction factor of 1.0 is procurement's understanding. The index grade mapping (Conventional to M080, Super High Grade to M120) is a proposal.",
]


def _results(tool_context: ToolContext) -> dict:
    return dict(tool_context.state.get(RESULTS_KEY) or {})


def analyze_rfq(rfq_id: str, tool_context: ToolContext) -> dict:
    """Analyse price and allocated-volume development of one RFQ over the last two years.

    Reads the RFQ workbook and returns ready-made sentences about the price movement per grade (all suppliers, EU
    and China averages, most competitive supplier) and about the allocated
    volume per supplier. Everything is computed in code; the full series are kept for build_negotiation_view.

    Args:
        rfq_id: The RFQ to analyse, as the buyer wrote it: the ID (DRY-SGB-DE) or the business name
            ("SSG-RFQ: EU / BU DRY & DT: Cores & Laminations"). The pilot covers this one RFQ only.

    CRITICAL: Never use this tool if the user has not given an RFQ ID. Never invent or round a number yourself.
    """
    cfg = rfq_source.load_rfq_config()
    found = rfq_source.resolve_rfq(cfg, rfq_id)
    if found is None:
        return {"error": "rfq_not_in_pilot", "detail": f"The pilot covers {', '.join(cfg['rfqs'])} only; {rfq_id!r} is not available yet."}
    key, rfq = found
    try:
        rows = rfq_source.read_rows(rfq_source.configured_path(cfg), cfg)
    except SourceError as exc:
        logger.error("RFQ data unavailable: %s", exc)
        results = _results(tool_context)
        results["prices"] = results["allocations"] = {"error": str(exc)}
        tool_context.state[RESULTS_KEY] = results
        return {"error": "source_unavailable", "detail": str(exc)}
    analysis_cfg, today = periods.load_analysis(), date.today()
    prices = rfq_analysis.analyze_prices(rows, rfq, analysis_cfg, today)
    allocations = rfq_analysis.analyze_allocations(rows, rfq, analysis_cfg, today)
    results = _results(tool_context)
    results["prices"], results["allocations"] = prices, allocations
    results["limits"] = _LIMITS
    tool_context.state[RESULTS_KEY] = results
    tool_context.state[RFQ_KEY] = key
    return {
        "rfq_id": key,
        "review_window_periods": prices["periods"],
        "price_facts": negotiation_view.price_facts(prices),
        "volume_facts": negotiation_view.volume_facts(allocations),
        "supplier_countries": sorted({rfq_analysis.supplier_country(s) for g in prices["grades"].values() for s in g["suppliers"]} - {""}),
        "limits": _LIMITS,
    }


def _driver(name: str, load) -> dict:
    """Run one price-driver source on its own: a failing source is reported by name and never takes the others down."""
    try:
        return load()
    except SourceError as exc:
        logger.warning("%s unavailable: %s", name, exc)
        return {"error": str(exc)}
    except Exception as exc:  # a parser bug in one source must not blank the whole answer
        logger.exception("%s failed unexpectedly", name)
        return {"error": f"{name} could not be read ({type(exc).__name__}: {exc})"}


def analyze_price_drivers(tool_context: ToolContext) -> dict:
    """Read the price drivers live, up to today: T&D Europe GOES indices, SGB-SMIT's own GOES contract prices, USD/EUR,
    container freight and inflation.

    Fetches the sources every time it runs and returns ready-made sentences per driver. Inflation is read for the
    countries of the RFQ's suppliers and cross-checked against a second source. A source that cannot be read is
    reported by name; the others still return.

    CRITICAL: Never use this tool if the user has given no RFQ ID and asks for nothing about the market. Never estimate or recall a
    driver value yourself. If a source failed, say which one and why.
    """
    today = date.today()
    results = _results(tool_context)
    prices = results.get("prices") or {}
    countries = sorted({rfq_analysis.supplier_country(s) for g in prices.get("grades", {}).values() for s in g["suppliers"]} - {""})
    drivers: dict[str, dict] = {
        "fx": _driver("USD/EUR (ECB)", lambda: fx_client.fetch_history(today)),
        "index": _driver("T&D Europe indices", lambda: tde_client.fetch_indices(today)),
        "goes_prices": _driver("SGB-SMIT GOES prices", lambda: goes_price_client.fetch_goes_prices(today)),
        # The countries come from the suppliers of the analysed RFQ; nothing is assumed when there is none yet.
        "inflation": _driver("Inflation", lambda: inflation_client.fetch_inflation(countries, today))
        if countries
        else {"error": "inflation is shown for the supplier countries of an RFQ, so it needs an RFQ ID"},
    }
    wci = _driver("Drewry World Container Index", lambda: drewry_client.fetch_wci(today, history=history_store.load("drewry_wci")))
    if "error" in wci:
        drivers["freight"] = drivers["freight_shanghai"] = wci
    else:
        try:
            history_store.save("drewry_wci", [wci.pop("latest_record")])
        except (OSError, KeyError, ValueError) as exc:  # keeping the week is a bonus, never a reason to fail the answer
            logger.warning("Drewry history could not be kept: %s", exc)
        drivers["freight"], drivers["freight_shanghai"] = wci["composite"], wci["shanghai"]
    results["drivers"] = drivers
    tool_context.state[RESULTS_KEY] = results
    summary: dict = {"as_of": today.isoformat(), "inflation_countries": countries}
    for key, d in drivers.items():
        summary[key] = {"error": d["error"]} if "error" in d else {"facts": d["facts"], "note": d.get("note", ""), "source": d["source"], "as_of": d.get("as_of")}
    return summary


def calculate_cbam_scenario(tool_context: ToolContext) -> dict:
    """Calculate the CBAM cost per ton of GOES for China, South Korea and Japan for 2026, 2027 and 2028.

    Uses the Commission's default emissions values and benchmarks and the published CBAM certificate prices, with one
    price held flat for all years. Returns EU standard values; supplier-specific values only when the business has
    supplied verified emissions.

    CRITICAL: Never use this tool if the request is about a material other than the cores and GOES of the RFQ. Never
    estimate a CBAM cost yourself. If this tool returns an error, say that the CBAM scenario is
    not available and why.
    """
    cfg = cbam.load_cbam()
    results = _results(tool_context)
    try:
        table, price_info = cbam_client.load_price_table_info(cfg)
        params = cbam_client.load_parameters(cfg)
        price = cbam_scenario.scenario_price(table, cfg["scenario"]["price_rule"])
        scenario = cbam_scenario.build_scenario(
            params, cbam.load_country_sheets(), price["price"], cfg, cbam_scenario.scenario_years(date.today(), cfg),
            actual=cbam_scenario.actual_prices(table),
        )
    except (SourceError, ValueError, KeyError) as exc:
        logger.warning("CBAM scenario unavailable: %s", exc)
        results["cbam"] = {"error": str(exc)}
        tool_context.state[RESULTS_KEY] = results
        return {"error": "source_unavailable", "detail": str(exc)}
    scenario["price_basis"] = price["basis"]
    scenario["default_values_source"] = f"{params['source']} (as of {params['as_of']})"
    scenario["notes"] += price_info["warnings"] + params.get("warnings", [])
    results["cbam"] = scenario
    tool_context.state[RESULTS_KEY] = results
    return {
        "certificate_price_eur_per_tco2": scenario["price_eur_per_tco2"],
        "price_basis": price["basis"],
        "default_values_source": scenario["default_values_source"],
        "eur_per_ton_eu_standard": {c: {y: v["by_year"][y]["eu_standard"] for y in scenario["years"]} for c, v in scenario["countries"].items()},
        "eur_per_ton_by_published_quarter": {
            c: {q: x["eu_standard"] for y in scenario["years"] for q, x in v["by_year"][y].get("by_quarter", {}).items()}
            for c, v in scenario["countries"].items()
        },
        "eur_per_ton_supplier_reported_unverified": {
            c: {y: v["by_year"][y].get("supplier_specific") for y in scenario["years"]} for c, v in scenario["countries"].items()
        } if scenario.get("supplier_basis") else None,
        # The sentence on supplier-specific values is fixed here, so the answer always says the same thing.
        "supplier_specific_status": (
            "Supplier-reported values are only an illustration: the suppliers report these emissions themselves and no "
            "accredited body has verified them, which the regulation requires before they can be used; until then the EU "
            f"standard values apply. The emissions shown are {scenario['supplier_basis']}."
            if scenario.get("supplier_basis")
            else "Supplier-reported values are not available: no supplier emissions have been supplied, and the regulation "
            "requires verification by an accredited body before they can be used."
        ),
        "notes": scenario["notes"],
    }


def build_negotiation_view(tool_context: ToolContext) -> dict:
    """Build the charts and tables of the negotiation view from everything analysed so far in this conversation.

    Call it last, after analyze_rfq, analyze_price_drivers, calculate_cbam_scenario and assess_risk_level. Sections that were not
    loaded or whose source failed are shown as unavailable in the view, never filled in.

    CRITICAL: Never use this tool if analyze_rfq has not returned yet.
    """
    results = _results(tool_context)
    if not results.get("prices"):
        return {"error": "nothing_to_show", "detail": "Run analyze_rfq first."}
    if tool_context.state.get(RISK_KEY):
        results["risk"] = tool_context.state[RISK_KEY]
    base = os.environ.get(PREVIEW_ENV) or os.environ.get(CHART_ENV) or str(Path(tempfile.gettempdir()) / "deal_desk_view")
    store = chart_store_from_env(base)
    try:
        view = negotiation_view.build_view(results, store, tool_context.state.get(RFQ_KEY, "RFQ"))
    except a2ui.A2uiError as exc:  # a bug in our own view code must be visible, not shown as a blank answer
        logger.error("negotiation view is not valid A2UI: %s", exc)
        return {"error": "view_invalid", "detail": str(exc)}
    if SCREEN_SINK is not None:
        SCREEN_SINK(tool_context, view["messages"])
    else:
        tool_context.state[MESSAGES_KEY] = view["messages"]
    page = preview.write_preview(view["messages"], base) if os.environ.get(PREVIEW_ENV) else None
    return {
        "status": "view_built",
        "charts": view["charts"],
        "not_available": view["unavailable"],
        "preview_page": str(page) if page else None,
        "delivery": "The A2UI messages are in the session state (dd_a2ui_messages); how they reach Gemini Enterprise is still being tested.",
    }
