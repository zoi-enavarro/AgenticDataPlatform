"""Drewry WCI client. The fixture is the real wording of the page's weekly assessment (2026-11-19), shortened; no network."""

from datetime import date

import pytest

from sgb_deal_desk_agent.tools import drewry_client as dw
from sgb_deal_desk_agent.tools._http import SourceError

PAGE = """<html><body><h3>Drewry World Container Index (US$/40ft)</h3><iframe src="https://www.canva.com/design/x/view?embed"></iframe>
<h4>Our detailed assessment for Thursday, 19 Nov 2026</h4><ul>
<li>The Drewry World Container Index (WCI), the benchmark widely referenced by procurement teams, decreased 3% to $4,176 per 40ft
container this week due to declining rates on the Transpacific trade route. Despite the decline, the WCI remains 126% higher YoY.</li>
<li>On the Transpacific trade route, rates continued their downwards trend. Rates from Shanghai to New York decreased 9% to $8,194
per 40ft container, the lowest in 15 weeks, and those from Shanghai to Los Angeles fell 5% to $7,026 per 40ft container. In
response to the weak demand, carriers are reducing capacity. According to Drewry's <a href="/cci">Container Capacity Insight</a>, ten
blank sailings are announced.</li>
<li>On the Asia-Europe/Med trade route, rates from Shanghai to Genoa increased 6% to $4,436 per 40ft container after remaining
stable for three consecutive weeks, while Shanghai to Rotterdam rates remained unchanged at $3,496 per 40ft container.</li></ul>
<script>var x = "Shanghai to Rotterdam decreased 99% to $1 per 40ft";</script></body></html>"""

TODAY = date(2026, 11, 23)


def week(day, composite, base=1000.0):
    return {"date": day, "composite": composite, "routes": {"Rotterdam": base, "Genoa": base + 1, "Los Angeles": base + 2, "New York": base + 3}}


def test_the_newest_assessment_is_parsed_with_values_and_changes():
    got = dw.parse_page(PAGE)
    assert got["date"] == date(2026, 11, 19)
    assert got["composite"] == {"value": 4176, "change_pct": -3.0, "yoy_pct": 126.0}
    assert got["routes"]["New York"] == {"value": 8194, "change_pct": -9.0}
    assert got["routes"]["Los Angeles"] == {"value": 7026, "change_pct": -5.0}
    assert got["routes"]["Genoa"] == {"value": 4436, "change_pct": 6.0}
    assert got["routes"]["Rotterdam"] == {"value": 3496, "change_pct": 0.0}


def test_script_text_is_not_read_as_data():
    assert dw.parse_page(PAGE)["routes"]["Rotterdam"]["value"] == 3496


def test_other_verbs_and_a_move_without_percentage_are_understood():
    page = PAGE.replace("decreased 3% to $4,176", "rose to $4,176").replace("fell 5% to", "dropped 5.5% to")
    got = dw.parse_page(page)
    assert got["composite"]["change_pct"] is None  # a move without a stated percentage is not guessed
    assert got["routes"]["Los Angeles"]["change_pct"] == -5.5


def test_a_year_on_year_fall_is_negative():
    assert dw.parse_page(PAGE.replace("126% higher YoY", "12% lower YoY"))["composite"]["yoy_pct"] == -12.0
    assert dw.parse_page(PAGE.replace(" Despite the decline, the WCI remains 126% higher YoY.", ""))["composite"]["yoy_pct"] is None


@pytest.mark.parametrize("broken", [
    PAGE.replace("assessment for Thursday, 19 Nov 2026", "assessment"),
    PAGE.replace("Drewry World Container Index (WCI)", "Drewry index"),
    PAGE.replace("Shanghai to Genoa", "Shanghai to Valencia"),
    PAGE.replace("$8,194", "n/a"),
    "<html><body>Please log in</body></html>",
    "",
])
def test_a_changed_layout_raises_source_error_instead_of_returning_partial_numbers(broken):
    with pytest.raises(SourceError, match="Drewry"):
        dw.parse_page(broken)


def test_an_impossible_date_raises():
    with pytest.raises(SourceError, match="not valid"):
        dw.parse_page(PAGE.replace("19 Nov 2026", "31 Feb 2026"))


def test_two_drivers_come_back_in_the_driver_shape():
    out = dw.fetch_wci(TODAY, get=lambda url, accept="*/*": PAGE.encode())
    assert set(out) == {"composite", "shanghai", "latest_record"}
    assert out["latest_record"] == {"date": "2026-11-19", "composite": 4176.0, "routes": {"Rotterdam": 3496.0, "Genoa": 4436.0, "Los Angeles": 7026.0, "New York": 8194.0}}
    comp, sh = out["composite"], out["shanghai"]
    assert comp["unit"] == "US$/40ft" and comp["as_of"] == "2026-11-19" and comp["labels"] == ["2026-11-19"]
    assert comp["series"] == [{"name": "WCI composite", "values": [4176.0], "emphasis": True}]
    assert [s["name"] for s in sh["series"]] == ["Shanghai to Rotterdam", "Shanghai to Genoa", "Shanghai to Los Angeles", "Shanghai to New York"]
    assert [s["values"] for s in sh["series"]] == [[3496.0], [4436.0], [7026.0], [8194.0]]
    assert comp["snapshot"] is True and "cannot be read automatically" in comp["note"] and "Drewry" in comp["source"]


def test_facts_are_sentences_with_the_numbers():
    out = dw.fetch_wci(TODAY, get=lambda url, accept="*/*": PAGE.encode())
    assert out["composite"]["facts"] == ["World Container Index (composite): 4,176 US$/40ft on 19 Nov 2026, down 3% on the previous week and up 126% on a year ago (Drewry)."]
    [fact] = out["shanghai"]["facts"]
    assert "Rotterdam 3,496 (unchanged)" in fact and "Genoa 4,436 (up 6%)" in fact and "New York 8,194 (down 9%)" in fact


def test_kept_weeks_make_a_series_and_the_window_cut_drops_old_ones():
    history = [
        week("2026-11-05", 4400.0), week("2026-11-12", 4300.0), week("2026-11-12", 4300.0),
        week("2024-01-04", 1500.0),                       # older than two years: dropped
        {"date": "2026-10-29", "composite": "oops"},       # malformed: skipped
        {"date": "2027-01-01", "composite": 1.0, "routes": {}},  # in the future: skipped
    ]
    got = dw.build_drivers(dw.parse_page(PAGE), TODAY, history)
    comp = got["composite"]
    assert comp["labels"] == ["2026-11-05", "2026-11-12", "2026-11-19"] and comp["snapshot"] is False
    assert comp["series"][0]["values"] == [4400.0, 4300.0, 4176.0]
    assert any(f.startswith("WCI composite: 4,176 US$/40ft on 19 Nov 2026") for f in comp["facts"])
    assert len(got["shanghai"]["series"][0]["values"]) == 3


def test_the_live_assessment_wins_over_a_kept_week_with_the_same_date():
    got = dw.build_drivers(dw.parse_page(PAGE), TODAY, [week("2026-11-19", 1.0)])
    assert got["composite"]["series"][0]["values"] == [4176.0]


def test_an_old_assessment_is_flagged_not_hidden():
    got = dw.build_drivers(dw.parse_page(PAGE), date(2026, 12, 20))
    assert "more than two weeks old" in got["composite"]["note"]


def test_a_failed_download_is_reported_with_the_url():
    def boom(url, accept="*/*"):
        raise SourceError(f"could not read {url}: timeout")

    with pytest.raises(SourceError, match="drewry.co.uk"):
        dw.fetch_wci(TODAY, get=boom)


# Wording of the assessment of 26 Nov 2026 (the parser failed on it: "remained the same for the second consecutive week").
NOV_26_PAGE = """<p>Our detailed assessment for Thursday, 26 Nov 2026</p><p>The Drewry World Container Index (WCI), the benchmark
widely referenced by procurement teams, decreased 3% to $4,032 per 40ft container this week. Spot rates from Shanghai to
New York decreased 7% to $7,615 per 40ft container, and those from Shanghai to Los Angeles fell 8% to $6,437 per 40ft
container. On the Asia-Europe/Med trade route, spot rates from Shanghai to Genoa increased 8% to $4,802 per 40ft
container, while Shanghai to Rotterdam rates remained the same for the second consecutive week at $3,485 per 40ft
container.</p>"""


def test_the_parser_reads_new_wordings_of_the_same_facts():
    from sgb_deal_desk_agent.tools import drewry_client as dc

    got = dc.parse_page(NOV_26_PAGE)
    assert str(got["date"]) == "2026-11-26" and got["composite"]["value"] == 4032 and got["composite"]["change_pct"] == -3.0
    assert got["routes"]["Rotterdam"] == {"value": 3485, "change_pct": 0.0}
    assert got["routes"]["Genoa"] == {"value": 4802, "change_pct": 8.0}
    assert got["routes"]["Los Angeles"] == {"value": 6437, "change_pct": -8.0}
    assert got["routes"]["New York"] == {"value": 7615, "change_pct": -7.0}
