"""CBAM cost per ton of GOES for a few origin countries and several years, with one certificate price held flat.

Reuses the free-allocation formula of rules/cbam.py. "EU standard values" means the Commission's default emissions
(plus the year's mark-up); "supplier specific" means verified emissions the business supplies, which carry no mark-up.
"""

from __future__ import annotations

import re
from datetime import date
from statistics import mean

from . import cbam

_QUARTER = re.compile(r"^Q([1-4])\s+(\d{4})$")


def actual_prices(table: list[dict]) -> dict[int, dict[int, float]]:
    """{year: {quarter: price}} of every published quarterly certificate price (rows are picked by their period text)."""
    quarterly: dict[int, dict[int, float]] = {}
    for row in table:
        match = _QUARTER.match((row.get("period") or "").strip())
        if match and row.get("price") is not None:
            quarterly.setdefault(int(match.group(2)), {})[int(match.group(1))] = float(row["price"])
    return quarterly


def scenario_price(table: list[dict], rule: str = "mean_of_latest_year") -> dict:
    """One certificate price for the whole scenario, from the published quarterly prices.

    mean_of_latest_year: the mean of the published quarterly prices of the latest year that has any (rows are picked by
    their period text, never by position).
    """
    if rule != "mean_of_latest_year":
        raise ValueError(f"unknown scenario price rule {rule!r}")
    quarterly = actual_prices(table)
    if not quarterly:
        raise ValueError("no published CBAM certificate price in a period format I can read (expected like Q1 2026)")
    year = max(quarterly)
    quarters = sorted(quarterly[year])
    label = f"Q{quarters[0]}" if len(quarters) == 1 else f"Q{quarters[0]}-Q{quarters[-1]}"
    return {
        "price": round(mean(quarterly[year][q] for q in quarters), 2),
        "basis": f"mean of the published {label} {year} certificate prices",
        "year": year,
        "quarters": quarters,
    }


def scenario_years(today: date, cfg: dict) -> list[int]:
    """The scenario years, derived from today: last full years, the current year and the forecast years."""
    s = cfg["scenario"]
    return list(range(today.year - int(s["years_back"]), today.year + int(s["years_forward"]) + 1))


def build_scenario(
    params: dict,
    code_map: dict[str, str],
    price: float,
    cfg: dict,
    years: list[int],
    supplier_emissions: dict[str, float] | None = None,
    actual: dict[int, dict[int, float]] | None = None,
) -> dict:
    """Per country and year: cost per ton with EU standard values and, where emissions are supplied, supplier specific.

    Years that have published certificate prices (`actual`: {year: {quarter: price}}) are calculated with those prices,
    quarter by quarter, and the year shows their mean. Other years use the flat `price`.
    """
    actual = actual or {}
    settings = cfg["scenario"]
    supplier_emissions = supplier_emissions if supplier_emissions is not None else settings.get("supplier_specific_emissions") or {}
    out: dict = {"price_eur_per_tco2": price, "years": list(years), "countries": {}, "notes": []}
    for code in settings["countries"]:
        sheet = code_map.get(code)
        default = params["countries"].get(sheet) if sheet else None
        if default is None:
            out["notes"].append(f"No Commission default value for {code}; the country is left out of the scenario.")
            continue
        by_year: dict[int, dict] = {}
        digits = int(settings.get("emission_digits", 4))
        first_year = min(cfg["free_share_by_year"])
        for year in years:
            if year < first_year:
                # Before the definitive period there are no certificates: no cost, not an estimate of one.
                by_year[year] = {"eu_standard": 0.0, "chargeable_tco2e_per_t": 0.0, "no_certificate_cost": True}
                if code in supplier_emissions:
                    by_year[year]["supplier_specific"] = 0.0
                continue
            standard = cbam.addon_eur_per_t(default["total_tco2e_per_t"], default["route"], year, price, params["benchmarks"], cfg)
            # Nothing is rounded before the final figure; the steps are rounded only for display.
            entry = {
                "eu_standard": round(standard["eur_per_t"], 2),
                "markup": standard["markup"],
                "free_share": standard["free_share"],
                "emissions_with_markup": round(standard["emissions_with_markup"], digits),
                "free_allocation": round(standard["free_allocation"], digits),
                "chargeable_tco2e_per_t": round(standard["chargeable"], digits),
            }
            chargeable_supplier = None
            if code in supplier_emissions:
                free = params["benchmarks"][default["route"]] * standard["free_share"] * cfg["cross_sectoral_correction_factor"]
                chargeable_supplier = max(0.0, supplier_emissions[code] - free)
            published = actual.get(year)
            if published:
                # Published prices: the cost of each quarter at its own price; the year is the mean of those quarters.
                used = mean(published.values())
                entry["price_used"], entry["price_basis"] = round(used, 2), "published quarterly prices"
                entry["eu_standard"] = round(standard["chargeable"] * used, 2)
                entry["by_quarter"] = {
                    f"Q{q} {year}": {"price": p, "eu_standard": round(standard["chargeable"] * p, 2)}
                    | ({"supplier_specific": round(chargeable_supplier * p, 2)} if chargeable_supplier is not None else {})
                    for q, p in sorted(published.items())
                }
                if chargeable_supplier is not None:
                    entry["supplier_specific"] = round(chargeable_supplier * used, 2)
            else:
                entry["price_used"], entry["price_basis"] = price, "flat scenario price"
                if chargeable_supplier is not None:
                    entry["supplier_specific"] = round(chargeable_supplier * price, 2)
            by_year[year] = entry
        out["countries"][code] = {
            "sheet": sheet,
            "default_tco2e_per_t": default["total_tco2e_per_t"],
            "route": default["route"],
            "by_year": by_year,
            "supplier_emissions_tco2e_per_t": supplier_emissions.get(code),
        }
    first_year = min(cfg["free_share_by_year"])
    if any(y < first_year for y in years):
        out["notes"].append(f"{', '.join(str(y) for y in years if y < first_year)}: no CBAM certificate cost, the definitive period starts in {first_year}.")
    else:
        out["notes"].append(f"CBAM certificate costs arise from {first_year} onwards; earlier years have none.")
    if supplier_emissions:
        out["supplier_basis"] = settings.get("supplier_specific_basis", "supplied by the business")
        out["notes"].append(
            f"Supplier-reported values use emissions that are {out['supplier_basis']}; they carry no mark-up. The regulation allows "
            "supplier-specific emissions only when an accredited body has verified them; otherwise the country default values apply.")
    else:
        out["notes"].append("Supplier-reported emissions have not been supplied, so only EU standard values are shown.")
    out["notes"].append(
        "Years with published certificate prices use them quarter by quarter (the year shows their mean); the cost of one import "
        "uses the price of its own quarter (see the quarterly table). The following years hold the latest year's mean price flat: "
        "that is an assumption, because the Commission publishes prices only for the past (from 2027 the price follows the weekly "
        "EU ETS auction average). "
        "Mark-up and free share for 2026 to 2028 are confirmed by procurement against the Dutch customs calculator; the correction "
        "factor of 1.0 is procurement's understanding. Every step is calculated at full precision and shown to 4 decimals, as in the official models."
    )
    out["notes"].append(
        "EU standard values use the Commission's default emissions (direct emissions; indirect ones do not count for steel) "
        "and are the upper case: verified actual emissions of a producer, or a carbon price already paid in the country of "
        "origin (CBAM Article 9), would lower the cost; neither is included."
    )
    return out
