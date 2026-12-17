"""CBAM reference data: read live at most once a day, kept in the store, and the last kept read covers an outage."""

from datetime import date

import pytest

from sgb_deal_desk_agent.tools import cbam_client, history_store
from sgb_deal_desk_agent.tools._http import SourceError

CFG = {"price_page": "https://example.test/price", "refresh_after_days": 1, "stored_max_age_days": 120}
PAGE = (
    '<html><body><table class="ecl-table"><caption>CBAM Certificate price</caption><thead><tr>'
    "<th>Quarter of application</th><th>Date of publication</th><th>Price (EUR)</th></tr></thead><tbody>"
    "<tr><td>Q1 2026</td><td>7 April 2026</td><td>75.36</td></tr>"
    "<tr><td>Q2 2026</td><td>6 July 2026</td><td>75.28</td></tr></tbody></table></body></html>"
).encode()


@pytest.fixture(autouse=True)
def _clear():
    cbam_client._cache.clear()
    yield
    cbam_client._cache.clear()


def counting_get(calls):
    def get(url, **_):
        calls.append(url)
        return PAGE

    return get


def test_a_fresh_kept_read_is_used_without_calling_the_commission_again():
    calls = []
    table, info = cbam_client.load_price_table_info(CFG, get=counting_get(calls), today=date(2026, 11, 23))
    assert info["source"] == "live" and [r["period"] for r in table] == ["Q1 2026", "Q2 2026"] and len(calls) == 1
    cbam_client._cache.clear()  # a new process the next hour
    again, info2 = cbam_client.load_price_table_info(CFG, get=counting_get(calls), today=date(2026, 11, 23))
    assert info2["source"] == "kept" and again == table and len(calls) == 1


def test_the_kept_read_is_refreshed_on_the_next_day():
    calls = []
    cbam_client.load_price_table_info(CFG, get=counting_get(calls), today=date(2026, 11, 23))
    cbam_client._cache.clear()
    _, info = cbam_client.load_price_table_info(CFG, get=counting_get(calls), today=date(2026, 11, 24))
    assert info["source"] == "live" and len(calls) == 2


def test_a_rate_limited_commission_site_falls_back_to_the_last_kept_read():
    cbam_client.load_price_table_info(CFG, get=counting_get([]), today=date(2026, 11, 20))
    cbam_client._cache.clear()

    def limited(url, **_):
        raise SourceError("HTTP Error 429: Too Many Requests")

    table, info = cbam_client.load_price_table_info(CFG, get=limited, today=date(2026, 11, 23))
    assert info["source"] == "stored" and "429" in info["warnings"][0] and "2026-11-20" in info["warnings"][0]
    assert table[0]["price"] == 75.36


def test_force_reads_live_even_when_the_kept_read_is_fresh():
    calls = []
    cbam_client.load_price_table_info(CFG, get=counting_get(calls), today=date(2026, 11, 23))
    _, info = cbam_client.load_price_table_info(CFG, get=counting_get(calls), today=date(2026, 11, 23), force=True)
    assert info["source"] == "live" and len(calls) == 2


def test_without_any_kept_read_an_outage_is_an_error():
    def down(url, **_):
        raise SourceError("blocked")

    with pytest.raises(SourceError, match="no earlier successful read"):
        cbam_client.load_price_table_info(CFG, get=down, today=date(2026, 11, 23))
    assert history_store.load_json("cbam_prices") is None
