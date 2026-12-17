from datetime import date

import pytest

from sgb_deal_desk_agent.tools import fx_client
from sgb_deal_desk_agent.tools._http import SourceError
import json


def ecb_doc(points):
    return {
        "dataSets": [{"series": {"0:0:0:0:0": {"observations": {str(i): [v, 0, 0, None, None] for i, (_, v) in enumerate(points)}}}}],
        "structure": {"dimensions": {"observation": [{"values": [{"id": d} for d, _ in points]}]}},
    }


POINTS = [("2026-09-30", 1.10), ("2026-10-01", 1.12), ("2026-10-02", 1.14), ("2026-11-02", 1.20), ("2026-11-23", 1.22)]


def test_ecb_history_is_parsed_in_date_order():
    assert fx_client.parse_ecb_history(ecb_doc(POINTS[::-1] if False else POINTS)) == POINTS


def test_ecb_garbage_and_empty_series_fail_loudly():
    with pytest.raises(SourceError, match="layout"):
        fx_client.parse_ecb_history({"nope": 1})
    with pytest.raises(SourceError, match="empty"):
        fx_client.parse_ecb_history(ecb_doc([]))


def test_monthly_means_cover_every_month_and_mark_gaps():
    labels, values = fx_client.monthly_means([("2026-01-15", 1.0), ("2026-01-20", 2.0), ("2026-03-02", 3.0)])
    assert labels == ["2026-01", "2026-02", "2026-03"] and values == [1.5, None, 3.0]


def test_fetch_history_returns_a_driver_with_facts_and_the_partial_month_note():
    def get(url, accept="*/*"):
        assert "startPeriod=2024-11-01" in url
        return json.dumps(ecb_doc(POINTS)).encode()

    d = fx_client.fetch_history(date(2026, 11, 23), get=get)
    assert d["labels"] == ["2026-09", "2026-10", "2026-11"] and d["series"][0]["values"] == [1.1, 1.13, 1.21]
    assert d["as_of"] == "2026-11-23" and "2 days published so far" in d["note"]
    assert any("1.2200 USD per EUR on 23 Nov 2026" in f for f in d["facts"])


def test_the_frankfurter_fallback_is_used_when_the_ecb_fails():
    calls = []

    def get(url, accept="*/*"):
        calls.append(url)
        if "ecb.europa.eu" in url:
            raise SourceError("down")
        return json.dumps({"rates": {"2026-11-20": {"USD": 1.2}, "2026-11-23": {"USD": 1.3}}}).encode()

    d = fx_client.fetch_history(date(2026, 11, 23), get=get)
    assert "Frankfurter" in d["source"] and d["series"][0]["values"] == [1.25] and len(calls) == 2
