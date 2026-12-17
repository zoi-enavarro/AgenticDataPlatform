"""Builds the EU and non-EU price ranges for a buyer's request. Pure arithmetic over data already fetched."""

from __future__ import annotations

from . import cbam, pricing


def _round(rng: dict | None, digits: int = 2) -> dict | None:
    return None if rng is None else {k: round(v, digits) for k, v in rng.items() if k != "months"}


def build_price_ranges(
    tons: float,
    delivery_start: str,
    comext: dict,
    price: dict | None,
    params: dict | None,
    pricing_cfg: dict,
    cbam_cfg: dict,
    country_sheets: dict[str, str] | None = None,
    unavailable_reason: str | None = None,
) -> dict:
    """EU-sourced range (no CBAM) and a per-origin list of non-EU ranges including the CBAM add-on.

    comext: {'rows': [{partner, month, product, value_eur, quantity_100kg}], 'labels': {code: name}}
    price: result of cbam.select_price, or None when it could not be read. params: {'countries': {...},
    'benchmarks': {...}}, or None. With no price or no parameters the EU range is still returned and the non-EU
    side says why it is unavailable (`unavailable_reason`), because the CBAM cost cannot be computed without them.
    country_sheets: Comext code -> Commission sheet name (knowledge/country_sheets.yaml).
    """
    year = cbam.delivery_year(delivery_start)
    code_map = cbam.load_country_sheets() if country_sheets is None else country_sheets
    rows = comext["rows"]
    eu_rows = [r for r in rows if r["partner"] == pricing_cfg["eu_partner_aggregate"]]
    eu_series = pricing.trailing(pricing.monthly_unit_values(eu_rows), pricing_cfg["window_months"])
    if not eu_series:
        raise ValueError("no EU-sourced import data in the window")
    months = {m for m, _ in eu_series}
    ignored_rows = pricing.rows_without_quantity([r for r in eu_rows if r["month"] in months])

    eu_range = pricing.price_range(eu_series)
    eu = {
        "eur_per_t": _round(eu_range),
        "total_eur": _round(pricing.scale(eu_range, tons), 0),
        "months": eu_range["months"],
        "cbam": "not applicable (EU-sourced)",
    }

    if price is None or params is None:
        non_eu = {
            "countries": [],
            "unavailable_reason": unavailable_reason or "the CBAM price or default values are not available",
        }
        return {
            "delivery_year": year,
            "eu_sourced": eu,
            "non_eu_sourced": non_eu,
            "months_used": sorted(months),
            "data_quality": {"rows_without_quantity": ignored_rows},
        }

    by_origin: dict[str, list[dict]] = {}
    for row in rows:
        if row["month"] in months and pricing.is_non_eu_country(row["partner"], pricing_cfg):
            by_origin.setdefault(row["partner"], []).append(row)
    quantity = {o: sum(r.get("quantity_100kg") or 0.0 for r in rs if pricing._usable(r)) for o, rs in by_origin.items()}
    listed, other_share = pricing.select_origins(quantity, pricing_cfg["min_origin_share"])

    sheets = list(params["countries"])
    countries, skipped = [], []
    for origin, share in listed:
        ignored_rows += pricing.rows_without_quantity(by_origin[origin])
        series = pricing.monthly_unit_values(by_origin[origin])
        unit = pricing.price_range(series)
        if unit is None:
            continue
        label = comext["labels"].get(origin, origin)
        sheet, listed_in_file = cbam.sheet_for_origin(origin, label, sheets, cbam_cfg, code_map)
        default = params["countries"].get(sheet)
        if default is None:
            skipped.append({"country": label, "reason": "the Commission default-values file has neither a sheet for it nor the 'other countries' sheet"})
            continue
        addon = cbam.addon_eur_per_t(
            default["total_tco2e_per_t"], default["route"], year, price["price"], params["benchmarks"], cbam_cfg
        )
        with_cbam = {"low": unit["low"] + addon["eur_per_t"], "high": unit["high"] + addon["eur_per_t"]}
        countries.append(
            {
                "country": label,
                "code": origin,
                "share_of_non_eu_volume_pct": round(share * 100, 1),
                "unit_value_eur_per_t": _round(unit),
                "cbam_addon_eur_per_t": round(addon["eur_per_t"], 2),
                "eur_per_t_incl_cbam": _round(with_cbam),
                "total_eur_incl_cbam": _round(pricing.scale(with_cbam, tons), 0),
                "months": unit["months"],
                "cbam_basis": {
                    "default_emissions_tco2e_per_t": default["total_tco2e_per_t"],
                    "markup": addon["markup"],
                    "production_route": default["route"],
                    "benchmark_tco2e_per_t": addon["benchmark"],
                    "free_share": addon["free_share"],
                    "chargeable_tco2e_per_t": round(addon["chargeable"], 3),
                    "country_listed_in_commission_file": listed_in_file,
                },
            }
        )
    non_eu = {
        "countries": countries,
        "other_origins_share_pct": round(other_share * 100, 1),
        "overall_eur_per_t_incl_cbam": (
            {
                "low": round(min(c["eur_per_t_incl_cbam"]["low"] for c in countries), 2),
                "high": round(max(c["eur_per_t_incl_cbam"]["high"] for c in countries), 2),
            }
            if countries
            else None
        ),
    }
    if skipped:
        non_eu["skipped_origins"] = skipped
    return {
        "delivery_year": year,
        "eu_sourced": eu,
        "non_eu_sourced": non_eu,
        "months_used": sorted(months),
        "data_quality": {"rows_without_quantity": ignored_rows},
    }
