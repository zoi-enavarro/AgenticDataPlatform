"""SGB-SMIT's own GOES contract prices, read from the GOES master file (tab "GOES Contract").

The master file lists every raw material contract: steel mill, destination, harmonized grade, mill grade (the steel
thickness), contracted tonnes and the price in EUR per tonne, by half-year. This client returns the series the business
asked for (knowledge/goes_prices.yaml) as a price driver the negotiation view can draw: one line per series with one
point per half-year. Where a half-year has several contracts (different mill grades), the line is the simple average of
their prices and every contract is listed in a table. It never invents a value; a missing file, sheet or column raises
SourceError.
"""

from __future__ import annotations

import os
import re
import shutil
from datetime import date
from pathlib import Path
from statistics import mean

import yaml

from ..rules import trend
from . import rfq_source
from ._http import SourceError

_CONFIG_PATH = Path(__file__).resolve().parents[1] / "knowledge" / "goes_prices.yaml"
SAMPLE_FILE = Path(__file__).resolve().parents[2] / "tests" / "eval" / "goes_sample.xlsx"
_HALF = re.compile(r"^(\d{4})H([12])$")
_FILE_DATE = re.compile(r"(\d{4})(\d{2})(\d{2})")
_SOURCE = "SGB-SMIT GOES master file (tab GOES Contract)"


def load_config(path: Path = _CONFIG_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def configured_path(cfg: dict | None = None) -> str:
    """The master file path (local file or gs:// object) from the environment variable named in goes_prices.yaml."""
    cfg = cfg or load_config()
    env = cfg["source"]["file_env"]
    value = os.environ.get(env, "").strip()
    local = os.environ.get("ADK_LOCAL_DEV", "").strip() == "1"
    in_pipeline = bool(os.environ.get("TF_BUILD"))
    if local and (not value or in_pipeline) and SAMPLE_FILE.is_file():
        return str(SAMPLE_FILE)  # the made-up sample for the pipeline's eval and for `adk web` without the real file
    if not value:
        raise SourceError(f"GOES master file is not configured: set {env} to the path of the file")
    return value


def _read_local(path: Path, cfg: dict) -> tuple[list[dict], date | None]:
    """The data rows and the date the workbook was last saved (its own property, None when it has none)."""
    import openpyxl

    source = cfg["source"]
    if not path.is_file():
        raise SourceError(f"GOES master file not found: {path}")
    try:
        workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises several types for broken files
        raise SourceError(f"GOES master file cannot be opened: {exc}") from exc
    try:
        if source["sheet"] not in workbook.sheetnames:
            raise SourceError(f"GOES master file: sheet {source['sheet']!r} not found")
        iterator = workbook[source["sheet"]].iter_rows(values_only=True)
        header = None
        for number, values in enumerate(iterator, start=1):
            if number == int(source["header_row"]):
                header = list(values)
                break
        if header is None:
            raise SourceError(f"GOES master file: the sheet has fewer than {source['header_row']} rows")
        try:
            index = rfq_source._map_columns(header, cfg["columns"])
        except SourceError as exc:
            raise SourceError(str(exc).replace("RFQ workbook", "GOES master file")) from exc
        rows = []
        for values in iterator:
            row = {}
            for field, i in index.items():
                value = values[i] if i < len(values) else None
                row[field] = rfq_source._number(value) if field in ("contracted", "price_eur") else (rfq_source._norm(value) or None)
            rows.append(row)
        saved = getattr(workbook.properties, "modified", None)
        return rows, (saved.date() if saved else None)
    finally:
        workbook.close()


def read_file(path: str | Path, cfg: dict | None = None) -> tuple[list[dict], date | None]:
    """(rows, last-saved date) of the master file (local file or gs:// object); rows use the field names of goes_prices.yaml."""
    cfg = cfg or load_config()
    text = str(path)
    if text.startswith("gs://"):
        local = rfq_source._download(text)
        try:
            return _read_local(local, cfg)
        finally:
            shutil.rmtree(local.parent, ignore_errors=True)
    return _read_local(Path(path), cfg)


def read_rows(path: str | Path, cfg: dict | None = None) -> list[dict]:
    """All data rows of the master file as dicts with the field names from goes_prices.yaml."""
    return read_file(path, cfg)[0]


def _half_end(label: str) -> date:
    year, half = int(label[:4]), int(label[-1])
    return date(year, 6, 30) if half == 1 else date(year, 12, 31)


def _file_date(path: str | Path) -> date | None:
    found = _FILE_DATE.search(Path(str(path)).name)
    try:
        return date(int(found.group(1)), int(found.group(2)), int(found.group(3))) if found else None
    except ValueError:
        return None


def _wanted(row: dict, spec: dict, cfg: dict) -> bool:
    return (
        (row.get("mill") or "").casefold() == spec["mill"].casefold()
        and (row.get("grade") or "").casefold() == spec["grade"].casefold()
        and (row.get("destination") or "").casefold() == cfg["destination"].casefold()
        and row.get("price_eur") is not None
        and bool(_HALF.match(row.get("semester") or ""))
    )


def build_driver(rows: list[dict], cfg: dict, today: date, file_date: date | None = None, date_kind: str = "file dated") -> dict:
    """The "goes_prices" driver: labels are half-years ('2026H1'), one series per configured mill and grade."""
    start = trend.window_start(today)
    contracts: dict[str, dict[str, list[dict]]] = {}  # series name -> half-year -> contract rows
    for spec in cfg["series"]:
        for row in rows:
            if _wanted(row, spec, cfg) and _half_end(row["semester"]) >= start:
                contracts.setdefault(spec["name"], {}).setdefault(row["semester"], []).append(row)
    if not contracts:
        raise SourceError(
            f"GOES master file: no contract price for destination {cfg['destination']} in the last two years "
            f"for the requested mills and grades; layout changed?")
    found = sorted({half for by in contracts.values() for half in by})
    labels, (year, half) = [], (int(found[0][:4]), int(found[0][-1]))
    while f"{year}H{half}" <= found[-1]:  # every half-year between the first and the last, so a gap shows as a gap
        labels.append(f"{year}H{half}")
        year, half = (year, 2) if half == 1 else (year + 1, 1)
    unit = cfg["unit"]
    series, facts, table_rows = [], [], []
    for spec in cfg["series"]:
        by = contracts.get(spec["name"])
        if not by:
            facts.append(f"{spec['name']}: no contract price in the review window.")
            continue
        values = [round(mean(r["price_eur"] for r in by[h]), 2) if h in by else None for h in labels]
        series.append({"name": spec["name"], "values": values})
        points = [(h, v) for h, v in zip(labels, values) if v is not None]
        last_label, last = points[-1]
        text = f"{spec['name']}: {last:,.0f} {unit} in {last_label}"
        if len(points) > 1:
            prev_label, prev = points[-2]
            first_label, first = points[0]
            text += f", {trend.movement((last - prev) / prev * 100)} on {prev_label}"
            if first_label != prev_label:
                text += f" and {trend.movement((last - first) / first * 100)} since {first_label}"
        tonnes = [r["contracted"] for r in by[last_label]]
        if tonnes and all(t == 0 for t in tonnes):
            text += " (not yet contracted: no tonnes booked)"
        facts.append(text + ".")
        for half in labels[-2:]:
            for r in by.get(half, []):
                table_rows.append({"series": spec["name"], "period": half, "mill_grade": r.get("mill_grade") or "",
                                   "price": f"{r['price_eur']:,.0f}",
                                   "tonnes": "n/a" if r.get("contracted") is None else f"{r['contracted']:,.0f}"})
    when = trend.readable(file_date.isoformat()) if file_date else None
    note = (
        f"Source: {_SOURCE}" + (f", {date_kind} {when}" if when else "") + f". Contract prices in EUR per tonne for destination "
        f"{cfg['destination']}, by half-year. Where a half-year has several contracts (different steel thicknesses), the line "
        f"shows the simple average of their prices; each contract is listed in the table. Half-years can show prices that "
        f"are agreed but have no tonnes booked yet; those are marked."
    )
    return {
        "labels": labels,
        "series": series,
        "unit": unit,
        "source": _SOURCE,
        "as_of": file_date.isoformat() if file_date else None,
        "note": note,
        "facts": facts,
        "snapshot": False,
        "table": {
            "caption": f"Contract prices of the last two half-years ({labels[-2] if len(labels) > 1 else labels[-1]} to {labels[-1]})",
            "columns": [("Series", "series", "start"), ("Half-year", "period", "start"), ("Mill grade", "mill_grade", "start"),
                        (unit, "price", "end"), ("Tonnes", "tonnes", "end")],
            "rows": table_rows,
        },
    }


def fetch_goes_prices(today: date, path: str | Path | None = None) -> dict:
    """{'labels', 'series', 'facts', ...} for the price drivers tab, from the configured master file (or `path`)."""
    cfg = load_config()
    path = path or configured_path(cfg)
    rows, saved = read_file(path, cfg)
    named = _file_date(path)  # a date in the file name (GOES Master File-20260704.xlsx) is the snapshot date
    if named:
        return build_driver(rows, cfg, today, named)
    return build_driver(rows, cfg, today, saved, "file last saved on")
