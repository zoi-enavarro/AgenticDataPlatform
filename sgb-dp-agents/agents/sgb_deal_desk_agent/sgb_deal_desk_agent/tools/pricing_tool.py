"""Tool: calculate_price_ranges. Fetches the public sources in code and returns the ranges."""

from __future__ import annotations

import logging

from ..rules import cbam, pricing, ranges
from . import cbam_client, comext_client, fx_client
from ._http import SourceError

logger = logging.getLogger("sgb_deal_desk")


def _latest_month(rows: list[dict], partner: str) -> str:
    return max((r["month"] for r in rows if r["partner"] == partner and r.get("quantity_100kg")), default="")


def calculate_price_ranges(tons: float, delivery_start: str, delivery_end: str = "") -> dict:
    """Return the GOES price range for EU-sourced material and a list of ranges per non-EU origin country.

    Reads public data only (Eurostat Comext import unit values, the EU Commission CBAM certificate price
    and default values, the ECB exchange rate). The CBAM cost is added for non-EU origins only. If the CBAM
    price cannot be read, the EU-sourced range is still returned and the non-EU side says why it is unavailable.

    Args:
        tons: Requested volume in tons of GOES (grain oriented electrical steel). Must be above zero.
        delivery_start: First month of the delivery window, as YYYY-MM or YYYY-MM-DD.
        delivery_end: Last month of the delivery window, same format. Optional.

    CRITICAL: Never use this tool if the volume or the delivery start is missing, or if the material is not
    grain oriented electrical steel; ask the user for the missing input instead.
    """
    pricing_cfg, cbam_cfg = pricing.load_pricing(), cbam.load_cbam()
    warnings: list[str] = []
    try:
        if not tons or tons <= 0:
            raise ValueError("tons must be greater than zero")
        year = cbam.delivery_year(delivery_start)
        if delivery_end and cbam.delivery_year(delivery_end) != year:
            warnings.append(
                f"The delivery window spans more than one year; CBAM parameters of {year} (start year) are used."
            )
    except ValueError as exc:
        return {"error": "invalid_request_or_data", "detail": str(exc)}

    # Eurostat is the core: without it there is no price at all, EU or non-EU.
    try:
        comext = comext_client.fetch_rows(pricing_cfg)
    except SourceError as exc:
        logger.error("Eurostat Comext unavailable: %s", exc)
        return {"error": "source_unavailable", "detail": str(exc)}

    # Everything the non-EU side needs is read on its own: a failure here must not take the EU range away.
    price, params, non_eu_problem = None, None, None
    try:
        price = cbam.select_price(cbam_client.load_price_table(cbam_cfg), delivery_start)
    except (SourceError, ValueError) as exc:
        non_eu_problem = f"CBAM certificate price: {exc}"
        logger.warning("CBAM certificate price unavailable: %s", exc)
    if price is not None:
        try:
            params = cbam_client.load_parameters(cbam_cfg)
        except (SourceError, ValueError, KeyError) as exc:
            non_eu_problem = f"CBAM default values: {exc}"
            logger.warning("CBAM default values unavailable: %s", exc)

    try:
        result = ranges.build_price_ranges(
            tons, delivery_start, comext, price, params, pricing_cfg, cbam_cfg, unavailable_reason=non_eu_problem
        )
    except ValueError as exc:
        logger.error("Eurostat data not usable: %s", exc)
        return {"error": "source_unavailable", "detail": str(exc)}

    if params is not None:
        warnings += params["warnings"]
    if price is not None:
        if not price["exact"]:
            warnings.append(
                f"No CBAM certificate price is published yet for the delivery quarter; the latest published price "
                f"({price['period']}) is used."
            )
        if price["ignored_periods"]:
            warnings.append(
                f"CBAM price rows in a period format I cannot read were ignored: {', '.join(price['ignored_periods'])}."
            )
    non_eu = result["non_eu_sourced"]
    if non_eu.get("unavailable_reason"):
        warnings.append(
            f"The non-EU ranges are not available because the CBAM cost could not be computed "
            f"({non_eu['unavailable_reason']}). The EU-sourced range does not depend on it."
        )
    unlisted = [c["country"] for c in non_eu["countries"] if not c["cbam_basis"]["country_listed_in_commission_file"]]
    if unlisted:
        warnings.append(f"No Commission default value for {', '.join(unlisted)}; the 'other countries' default is used.")
    for skipped in non_eu.get("skipped_origins", []):
        warnings.append(f"{skipped['country']} is not listed in the ranges: {skipped['reason']}.")
    ignored = result["data_quality"]["rows_without_quantity"]
    if ignored:
        message = (
            f"{ignored} monthly value(s) in Eurostat had no quantity and were ignored; "
            f"the ranges use only months where both are present."
        )
        warnings.append(message)
        logger.warning("%d monthly value(s) had no quantity and were ignored", ignored)
    last_eu = _latest_month(comext["rows"], pricing_cfg["eu_partner_aggregate"])
    try:
        fx = fx_client.fetch_eur_usd()
    except SourceError as exc:
        fx = None
        warnings.append(f"EUR/USD could not be read ({exc}).")
        logger.warning("EUR/USD unavailable: %s", exc)

    assumptions = [
        "Ranges are Eurostat import unit values (trade value divided by quantity, CIF, trade weighted), not supplier quotes.",
        "Eurostat data is about three months behind; market moves since the latest month are not included.",
    ]
    cbam_block = None
    if price is not None and params is not None:
        cbam_block = {
            "formula": "max(0, default emissions x (1 + mark-up) - benchmark x free share x correction factor) x certificate price",
            "certificate_price_eur_per_tco2": price["price"],
            "price_period": price["period"],
            "price_published": price["published"],
            "price_is_for_delivery_quarter": price["exact"],
            "correction_factor": cbam_cfg["cross_sectoral_correction_factor"],
            "default_values_source": params["source"],
            "default_values_as_of": params["as_of"],
        }
        assumptions += [
            "The CBAM figure is an estimate: the 2026 correction factor and the mark-up are still to be verified by the values owner.",
            "The buyer's actual CBAM cost depends on the supplier's verified emissions; defaults apply when none are available.",
        ]

    result.update(
        {
            "material": "GOES, grain oriented electrical steel (CN 7225 11 and 7226 11)",
            "tons": tons,
            "delivery_start": delivery_start,
            "delivery_end": delivery_end or None,
            "latest_eu_data_month": last_eu,
            "cbam": cbam_block,
            "eur_usd": fx,
            "assumptions": assumptions,
            "warnings": warnings,
        }
    )
    return result
