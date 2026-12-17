"""CBAM add-on per ton for non-EU origins (free-allocation model). Values come from knowledge/cbam.yaml."""

from __future__ import annotations

import math
import re
from pathlib import Path

import yaml

_CBAM_PATH = Path(__file__).resolve().parents[1] / "knowledge" / "cbam.yaml"
_COUNTRY_SHEETS_PATH = Path(__file__).resolve().parents[1] / "knowledge" / "country_sheets.yaml"


def load_cbam(path: Path = _CBAM_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def year_value(table: dict, year: int) -> float:
    """Value for `year`; a year after the last key (or in a gap) uses the latest earlier year."""
    earlier = [y for y in table if y <= year]
    if not earlier:
        raise ValueError(f"no value for {year}; the table starts in {min(table)}")
    return table[max(earlier)]


def delivery_year(start: str) -> int:
    """Year of a delivery window start given as YYYY-MM or YYYY-MM-DD."""
    match = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])(-\d{2})?", (start or "").strip())
    if not match:
        raise ValueError("delivery window start must look like 2026-11 or 2026-11-15")
    return int(match.group(1))


def addon_eur_per_t(
    default_total: float, route: str, year: int, certificate_price: float, benchmarks: dict, cfg: dict
) -> dict:
    """CBAM cost per ton: max(0, default * (1 + markup) - benchmark * free_share * correction) * price."""
    if certificate_price is None or math.isnan(certificate_price) or certificate_price < 0:
        raise ValueError("CBAM certificate price must be a non-negative number")
    if route not in benchmarks:
        raise ValueError(f"unknown production route '{route}'; known: {', '.join(sorted(benchmarks))}")
    markup = year_value(cfg["default_markup_by_year"], year)
    free_share = year_value(cfg["free_share_by_year"], year)
    correction = cfg["cross_sectoral_correction_factor"]
    emissions = default_total * (1 + markup)
    free_allocation = benchmarks[route] * free_share * correction
    chargeable = max(0.0, emissions - free_allocation)
    return {
        "emissions_with_markup": emissions,
        "markup": markup,
        "free_share": free_share,
        "benchmark": benchmarks[route],
        "free_allocation": free_allocation,
        "chargeable": chargeable,
        "eur_per_t": chargeable * certificate_price,
    }


def match_country_sheet(label: str, sheets: list[str], cfg: dict) -> tuple[str, bool]:
    """Find the Commission default-values sheet for a Comext country label.

    Excel cuts sheet names at 31 characters. Returns (sheet, listed): `listed` is False when
    the country has no sheet and the 'other countries' default is used.
    """
    wanted = (label or "").strip()
    for sheet in sheets:
        if sheet == wanted or sheet == wanted[:31]:
            return sheet, True
    return cfg["unlisted_origin_sheet"], False


_QUARTER = re.compile(r"^Q([1-4])\s+(\d{4})$")


def select_price(table: list[dict], start: str) -> dict:
    """CBAM certificate price for the quarter of a delivery start; else the latest published quarterly price.

    Rows are chosen by their period ("Q3 2026"), never by their position on the page. A row whose period is
    not a quarter (for example weekly prices from 2027) is left out and listed in `ignored_periods`.
    `exact` is False when the delivery quarter has no published price, so the answer must say which price was used.
    """
    year = delivery_year(start)
    wanted = ((int(start.strip()[5:7]) - 1) // 3 + 1, year)
    quarterly, ignored = {}, []
    for row in table:
        if row.get("price") is None:
            continue
        match = _QUARTER.match(row["period"].strip())
        if match:
            quarterly[(int(match.group(2)), int(match.group(1)))] = row
        else:
            ignored.append(row["period"].strip())
    if not quarterly:
        raise ValueError("no published CBAM certificate price in a period format I can read (expected like Q1 2026)")
    key = (wanted[1], wanted[0])
    exact = key in quarterly
    row = quarterly[key] if exact else quarterly[max(quarterly)]
    return {"price": row["price"], "period": row["period"], "published": row["published"], "exact": exact, "ignored_periods": ignored}


def load_country_sheets(path: Path = _COUNTRY_SHEETS_PATH) -> dict[str, str]:
    """Comext partner code -> Commission default-values sheet name (knowledge/country_sheets.yaml)."""
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def sheet_for_origin(code: str, label: str, sheets: list[str], cfg: dict, code_map: dict[str, str]) -> tuple[str, bool]:
    """The Commission sheet for an origin: by its country code first, then by its label, else the generic default.

    Returns (sheet, listed); `listed` is False when the 'other countries' default is used.
    """
    mapped = code_map.get((code or "").upper())
    if mapped in sheets:
        return mapped, True
    return match_country_sheet(label, sheets, cfg)
