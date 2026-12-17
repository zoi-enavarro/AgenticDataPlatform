"""Inflation client: parsers use the real response layouts (IMF SDMX 3.0, OECD SDMX 2.0, Eurostat JSON-stat) in small
inline fixtures; no network. Layouts were checked against live calls on 2026-11-23."""

from __future__ import annotations

import json
from datetime import date

import pytest

from sgb_deal_desk_agent.tools import inflation_client as ic
from sgb_deal_desk_agent.tools._http import SourceError

TODAY = date(2026, 11, 23)  # window: 2024-11 .. 2026-11


def months(start: str, end: str) -> list[str]:
    return ic._months_between(start, end)


def imf_doc(data: dict[str, dict[str, float | None]]) -> bytes:
    countries = list(data)
    times = sorted({m for by in data.values() for m in by})
    series = {}
    for i, c in enumerate(countries):
        obs = {str(times.index(m)): [None if v is None else str(v), None, 0, None, None] for m, v in data[c].items()}
        series[f"{i}:0:0:0:0"] = {"attributes": [], "observations": obs}
    return json.dumps({"data": {
        "dataSets": [{"structure": 0, "series": series}],
        "structures": [{"dimensions": {
            "series": [{"id": "COUNTRY", "values": [{"id": c} for c in countries]}, {"id": "INDEX_TYPE", "values": [{"id": "CPI"}]},
                       {"id": "COICOP_1999", "values": [{"id": "_T"}]}, {"id": "TYPE_OF_TRANSFORMATION", "values": [{"id": "YOY_PCH_PA_PT"}]},
                       {"id": "FREQUENCY", "values": [{"id": "M"}]}],
            "observation": [{"id": "TIME_PERIOD", "values": [{"value": m.replace("-", "-M")} for m in times]}]}}]}}).encode()


def oecd_doc(data: dict[str, dict[str, float | None]]) -> bytes:
    areas = list(data)
    times = sorted({m for by in data.values() for m in by})
    ids = ["REF_AREA", "FREQ", "METHODOLOGY", "MEASURE", "UNIT_MEASURE", "EXPENDITURE", "ADJUSTMENT", "TRANSFORMATION", "TIME_PERIOD"]
    dims = [{"id": "REF_AREA", "values": [{"id": a} for a in areas]}] + [{"id": i, "values": [{"id": "x"}]} for i in ids[1:8]] \
        + [{"id": "TIME_PERIOD", "values": [{"id": m} for m in times]}]
    obs = {f"{areas.index(a)}:0:0:0:0:0:0:0:{times.index(m)}": [v, 0, 0] for a, by in data.items() for m, v in by.items()}
    return json.dumps({"data": {"dataSets": [{"structure": 0, "observations": obs}],
                                "structures": [{"dimensions": {"observation": dims}}]}}).encode()


def eurostat_doc(data: dict[str, dict[str, float | None]]) -> bytes:
    geos = list(data)
    times = sorted({m for by in data.values() for m in by})
    value = {str(g * len(times) + t): data[geo][m] for g, geo in enumerate(geos) for t, m in enumerate(times)
             if data[geo].get(m) is not None}
    return json.dumps({"version": "2.0", "class": "dataset", "id": ["freq", "unit", "coicop18", "geo", "time"],
                       "size": [1, 1, 1, len(geos), len(times)], "value": value,
                       "dimension": {"geo": {"category": {"index": {g: i for i, g in enumerate(geos)}}},
                                     "time": {"category": {"index": {m: i for i, m in enumerate(times)}}}}}).encode()


def series(start: str, end: str, first: float, step: float = 0.1) -> dict[str, float]:
    return {m: round(first + i * step, 4) for i, m in enumerate(months(start, end))}


# Realistic shape of today's data: IMF has IT/SK/TR to 2026-09 and CN to 2026-10; Eurostat IT/SK to 2026-10 (slightly
# different level for SK); OECD has CN to 2026-10 and TR/IT/SK only to 2025-12.
IMF = {"CHN": series("2024-10", "2026-10", 0.0), "ITA": series("2024-10", "2026-09", 1.0, 0.2),
       "SVK": series("2024-10", "2026-09", 3.0, -0.05), "TUR": series("2024-10", "2026-09", 40.0, -0.4)}
OECD = {"CHN": dict(IMF["CHN"]), "TUR": {m: v for m, v in IMF["TUR"].items() if m <= "2025-12"},
        "ITA": {m: v for m, v in IMF["ITA"].items() if m <= "2025-12"}, "SVK": {m: v for m, v in IMF["SVK"].items() if m <= "2025-12"}}
EUROSTAT = {"IT": {**{m: v + 0.1 for m, v in IMF["ITA"].items()}, "2026-10": 6.0},
            "SK": {**{m: v + 0.5 for m, v in IMF["SVK"].items()}, "2026-10": 2.0}}


def fake_get(imf=IMF, oecd=OECD, eurostat=EUROSTAT, calls=None):
    def get(url, accept="*/*", **_):
        if calls is not None:
            calls.append(url)
        if "api.imf.org" in url:
            return imf_doc(imf)
        if "sdmx.oecd.org" in url:
            return oecd_doc(oecd)
        if "eurostat" in url:
            return eurostat_doc(eurostat)
        raise AssertionError(url)

    return get


# --- parsers -----------------------------------------------------------------------------------------------------------------


def test_imf_parser_reads_countries_and_converts_time_labels():
    out = ic.parse_imf(imf_doc({"CHN": {"2026-09": 0.9, "2026-10": 0.7}, "TUR": {"2026-09": 29.7}}))
    assert out == {"CHN": {"2026-09": 0.9, "2026-10": 0.7}, "TUR": {"2026-09": 29.7}}


def test_imf_parser_skips_missing_values():
    assert ic.parse_imf(imf_doc({"CHN": {"2026-09": None, "2026-10": 0.7}})) == {"CHN": {"2026-10": 0.7}}


def test_oecd_parser_reads_areas_and_months():
    assert ic.parse_oecd(oecd_doc({"CHN": {"2026-09": 0.9}, "ITA": {"2025-12": 1.16}})) == {"CHN": {"2026-09": 0.9}, "ITA": {"2025-12": 1.16}}


def test_eurostat_parser_uses_the_flat_row_major_index_and_skips_gaps():
    out = ic.parse_eurostat(eurostat_doc({"IT": {"2026-09": 4.2, "2026-10": 5.6}, "SK": {"2026-09": 3.0, "2026-10": None}}))
    assert out == {"IT": {"2026-09": 4.2, "2026-10": 5.6}, "SK": {"2026-09": 3.0}}


@pytest.mark.parametrize("parser", [ic.parse_imf, ic.parse_oecd, ic.parse_eurostat])
def test_parsers_reject_non_json_and_odd_layouts(parser):
    with pytest.raises(SourceError):
        parser(b"<html>not json</html>")
    with pytest.raises(SourceError):
        parser(b'{"unexpected": true}')


def test_eurostat_error_document_is_reported():
    with pytest.raises(SourceError, match="Eurostat"):
        ic.parse_eurostat(b'{"error": [{"status": 400, "label": "INVALID_QUERY"}]}')


# --- source choice and cross-check -----------------------------------------------------------------------------------------


def test_primary_is_the_newest_source_and_ties_go_to_imf():
    assert ic._choose({"IMF": {"2026-09": 1.0, "2026-08": 1.0, "2026-07": 1.0}, "Eurostat HICP": {"2026-10": 1.0, "2026-09": 1.0, "2026-08": 1.0, "2026-07": 1.0}}) == ("Eurostat HICP", "IMF")
    same = {"2026-10": 1.0, "2026-09": 1.0, "2026-08": 1.0}
    assert ic._choose({"OECD": same, "IMF": same}) == ("IMF", "OECD")


def test_a_source_that_shares_fewer_than_three_months_is_not_a_cross_check():
    assert ic._choose({"IMF": {"2026-10": 1.0, "2026-09": 1.0}, "OECD": {"2026-09": 1.0, "2025-01": 1.0}}) == ("IMF", None)


def test_cross_check_maths():
    c = ic._cross_check({"2026-01": 1.0, "2026-02": 2.0, "2026-03": 3.0}, {"2026-01": 1.1, "2026-02": 1.5, "2026-03": 3.0, "2025-12": 9.0})
    assert c == {"max_abs_diff_points": 0.5, "mean_abs_diff_points": 0.2, "months_compared": 3}


# --- fetch_inflation -------------------------------------------------------------------------------------------------------------


def test_primary_sources_per_country_follow_the_newest_month():
    d = ic.fetch_inflation(["IT", "SK", "CN", "TR"], TODAY, get=fake_get())
    assert d["primary_source"] == {"IT": "Eurostat HICP", "SK": "Eurostat HICP", "CN": "IMF", "TR": "IMF"}
    assert d["newest_month"] == {"IT": "2026-10", "SK": "2026-10", "CN": "2026-10", "TR": "2026-09"}
    assert d["labels"][0] == "2024-11" and d["labels"][-1] == "2026-10" and len(d["labels"]) == 24
    assert [s["name"] for s in d["series"]] == ["Italy", "Slovakia", "China", "Türkiye"]
    assert d["unit"] == "% y/y" and d["as_of"] == "2026-11-23"


def test_series_hold_none_where_a_country_has_no_month_yet():
    d = ic.fetch_inflation(["TR", "CN"], TODAY, get=fake_get())
    tr = next(s for s in d["series"] if s["name"] == "Türkiye")
    assert tr["values"][-1] is None and tr["values"][-2] is not None
    assert len(tr["values"]) == len(d["labels"])


def test_months_before_the_window_are_cut():
    d = ic.fetch_inflation(["CN"], TODAY, get=fake_get())
    assert "2024-10" not in d["labels"]  # the IMF series starts there, the window starts 2024-11


def test_cross_check_results_and_the_warning_above_three_tenths():
    d = ic.fetch_inflation(["IT", "SK", "CN", "TR"], TODAY, get=fake_get())
    assert d["cross_check"]["IT"]["sources"] == ["Eurostat HICP", "IMF"]
    assert d["cross_check"]["IT"]["max_abs_diff_points"] == pytest.approx(0.1, abs=0.001)
    assert d["cross_check"]["SK"]["max_abs_diff_points"] == pytest.approx(0.5, abs=0.001)
    assert d["cross_check"]["CN"]["sources"] == ["IMF", "OECD"] and d["cross_check"]["CN"]["max_abs_diff_points"] == 0.0
    assert "Cross-check Slovakia" in d["note"] and "more than 0.3 points apart" in d["note"]
    assert "Cross-check Italy" in d["note"] and "within 0.3 points" in d["note"]


def test_a_stale_second_source_is_called_out():
    d = ic.fetch_inflation(["TR"], TODAY, get=fake_get())
    assert d["cross_check"]["TR"]["secondary_newest_month"] == "2025-12"
    assert "OECD ends in 2025-12, 9 months before IMF" in d["note"]


def test_non_eu_cross_checks_say_they_are_not_independent():
    assert "not an independent measurement" in ic.fetch_inflation(["CN"], TODAY, get=fake_get())["note"]
    assert "not an independent measurement" not in ic.fetch_inflation(["IT"], TODAY, get=fake_get())["note"]


def test_facts_are_one_sentence_per_country_with_the_source():
    d = ic.fetch_inflation(["IT", "CN"], TODAY, get=fake_get())
    assert len(d["facts"]) == 2
    assert d["facts"][0].startswith("Italy inflation: 6.00 % y/y in Oct 2026,") and d["facts"][0].endswith("(source: Eurostat HICP).")
    assert "points in the last 6 months" in d["facts"][0] and "points in the last 12 months" in d["facts"][0]
    assert "since" not in d["facts"][0]


def test_one_failing_source_does_not_stop_the_others():
    def get(url, accept="*/*", **_):
        if "api.imf.org" in url:
            raise SourceError("could not read IMF: timeout")
        return fake_get()(url, accept)

    d = ic.fetch_inflation(["IT", "CN", "TR"], TODAY, get=get)
    assert "IMF could not be read" in d["note"]
    assert d["primary_source"]["CN"] == "OECD" and d["primary_source"]["IT"] == "Eurostat HICP"
    assert d["primary_source"]["TR"] == "OECD"  # only OECD left, ending 2025-12
    assert d["newest_month"]["TR"] == "2025-12"


def test_a_country_without_data_is_named_and_the_rest_still_returns():
    d = ic.fetch_inflation(["CN", "TW"], TODAY, get=fake_get())
    assert [s["name"] for s in d["series"]] == ["China"]
    assert "TW: no source returned inflation data." in d["note"]


def test_an_unknown_country_code_is_named():
    d = ic.fetch_inflation(["CN", "XX"], TODAY, get=fake_get())
    assert "XX: no data source is configured" in d["note"]


def test_no_data_at_all_is_an_error_naming_the_failures():
    def get(url, accept="*/*", **_):
        raise SourceError(f"could not read {url}: offline")

    with pytest.raises(SourceError, match="no source returned data"):
        ic.fetch_inflation(["IT"], TODAY, get=get)


def test_requests_use_the_verified_endpoints_and_one_call_per_source():
    calls: list[str] = []
    ic.fetch_inflation(["IT", "SK", "CN", "TR", "GR"], TODAY, get=fake_get(calls=calls))
    imf = next(u for u in calls if "api.imf.org" in u)
    assert "dataflow/IMF.STA/CPI/+/ITA+SVK+CHN+TUR+GRC.CPI._T.YOY_PCH_PA_PT.M" in imf and "c%5BTIME_PERIOD%5D=ge:2024-11" in imf
    eurostat = next(u for u in calls if "eurostat" in u)
    assert "prc_hicp_minr" in eurostat and "unit=RCH_A" in eurostat and "coicop18=TOTAL" in eurostat
    assert "geo=IT&geo=SK&geo=EL" in eurostat  # Greece is EL in Eurostat
    oecd = next(u for u in calls if "sdmx.oecd.org" in u)
    assert "ITA+SVK+CHN+TUR+GRC.M.N.CPI.PA._T.N.GY" in oecd and "startPeriod=2024-11" in oecd
    assert len(calls) == 3


def test_duplicate_and_lowercase_codes_are_cleaned():
    d = ic.fetch_inflation(["cn", "CN", " cn "], TODAY, get=fake_get())
    assert [s["name"] for s in d["series"]] == ["China"]
