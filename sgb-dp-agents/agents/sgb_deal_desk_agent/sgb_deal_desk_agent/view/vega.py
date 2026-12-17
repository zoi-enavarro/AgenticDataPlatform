"""Interactive charts as Vega-Lite specs for the Gemini Enterprise `VegaChart` component.

Same content as the PNG charts in charts.py (same series, colours and subtitles), but drawn by Gemini Enterprise: the
buyer can hover a point to read its value, the chart follows the light or dark theme, and the spec is a few kilobytes
instead of an image. Values are rounded only for display (tooltips); the data itself is passed as calculated.
"""

from __future__ import annotations

from .charts import PALETTE

_GREY = "#8a8f98"  # readable on the light and the dark theme
_SCHEMA = "https://vega.github.io/schema/vega-lite/v5.json"


def _base(title: str, subtitle: str, rows: list[dict]) -> dict:
    return {
        "$schema": _SCHEMA,
        "title": {"text": title, "subtitle": subtitle, "anchor": "start", "color": _GREY, "subtitleColor": _GREY, "fontSize": 14},
        "width": "container",
        "height": 260,
        "autosize": {"type": "fit-x", "contains": "padding"},
        "background": None,
        "data": {"values": rows},
        "config": {
            "view": {"stroke": None},
            "axis": {"labelColor": _GREY, "titleColor": _GREY, "gridColor": "#8a8f9833", "domainColor": _GREY, "tickColor": _GREY},
            "legend": {"labelColor": _GREY, "titleColor": _GREY, "orient": "bottom", "columns": 3, "labelLimit": 260},
        },
    }


def _colours(series: list[dict]) -> tuple[list[str], list[str]]:
    """Domain and range: fixed colours where a series has one, the palette in order for the rest."""
    domain, colours, plain = [], [], 0
    for item in series:
        domain.append(item["name"])
        if item.get("color"):
            colours.append(item["color"])
        else:
            colours.append(PALETTE[plain % len(PALETTE)])
            plain += 1
    return domain, colours


def line_chart(title: str, unit: str, labels: list[str], series: list[dict], subtitle: str = "", digits: int = 2) -> dict:
    """One line per series over `labels` (kept in order); emphasised series (averages) are drawn thicker."""
    rows = [
        {"period": label, "series": item["name"], "value": value, "strong": bool(item.get("emphasis"))}
        for item in series for label, value in zip(labels, item["values"]) if value is not None
    ]
    domain, colours = _colours(series)
    spec = _base(title, subtitle, rows)
    spec["mark"] = {"type": "line", "point": {"filled": True, "size": 40}, "interpolate": "linear"}
    spec["encoding"] = {
        "x": {"field": "period", "type": "ordinal", "sort": labels, "title": None, "axis": {"labelAngle": -40}},
        "y": {"field": "value", "type": "quantitative", "title": unit, "scale": {"zero": False}},
        "color": {"field": "series", "type": "nominal", "title": None, "scale": {"domain": domain, "range": colours}},
        "strokeWidth": {"condition": {"test": "datum.strong", "value": 3.5}, "value": 1.6},
        "tooltip": [
            {"field": "series", "title": "Series"},
            {"field": "period", "title": "Period"},
            {"field": "value", "type": "quantitative", "title": unit, "format": f",.{digits}f"},
        ],
    }
    return spec


def stacked_bar_chart(title: str, unit: str, labels: list[str], series: list[dict], subtitle: str = "", digits: int = 0) -> dict:
    rows = [
        {"period": label, "series": item["name"], "value": value}
        for item in series for label, value in zip(labels, item["values"]) if value
    ]
    domain, colours = _colours(series)
    spec = _base(title, subtitle, rows)
    spec["mark"] = {"type": "bar"}
    spec["encoding"] = {
        "x": {"field": "period", "type": "ordinal", "sort": labels, "title": None, "axis": {"labelAngle": -40}},
        "y": {"field": "value", "type": "quantitative", "title": unit, "stack": "zero"},
        "color": {"field": "series", "type": "nominal", "title": None, "scale": {"domain": domain, "range": colours}},
        "tooltip": [
            {"field": "series", "title": "Supplier"},
            {"field": "period", "title": "Period"},
            {"field": "value", "type": "quantitative", "title": unit, "format": f",.{digits}f"},
        ],
    }
    return spec


def grouped_bar_chart(title: str, unit: str, groups: list[str], series: list[dict], subtitle: str = "", digits: int = 2) -> dict:
    """Bars per group (country), one bar per series (year) side by side."""
    rows = [
        {"group": group, "series": item["name"], "value": value}
        for item in series for group, value in zip(groups, item["values"]) if value is not None
    ]
    domain, colours = _colours(series)
    spec = _base(title, subtitle, rows)
    spec["mark"] = {"type": "bar"}
    spec["encoding"] = {
        "x": {"field": "group", "type": "nominal", "sort": groups, "title": None, "axis": {"labelAngle": 0}},
        "xOffset": {"field": "series", "type": "nominal", "sort": domain},
        "y": {"field": "value", "type": "quantitative", "title": unit},
        "color": {"field": "series", "type": "nominal", "title": None, "scale": {"domain": domain, "range": colours}},
        "tooltip": [
            {"field": "group", "title": "Country"},
            {"field": "series", "title": "Year"},
            {"field": "value", "type": "quantitative", "title": unit, "format": f",.{digits}f"},
        ],
    }
    return spec
