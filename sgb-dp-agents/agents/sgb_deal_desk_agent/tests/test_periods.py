from datetime import date

import pytest

from sgb_deal_desk_agent.rules import periods as per

CFG = {"lookback_years": 2, "key_message_months": 6, "quarter_shift_months": 1}


def test_q1_runs_february_to_april():
    assert per.delivery_months("2026Q1") == [(2026, 2), (2026, 3), (2026, 4)]


def test_q4_runs_into_the_next_year():
    assert per.delivery_months("2026Q4") == [(2026, 11), (2026, 12), (2027, 1)]


def test_labels_show_the_shifted_months():
    assert per.delivery_label("2026Q1") == "2026Q1 (Feb-Apr 2026)"
    assert per.delivery_label("2026Q4") == "2026Q4 (Nov 2026-Jan 2027)"


def test_shift_zero_is_the_calendar_quarter():
    assert per.delivery_months("2026Q1", shift=0) == [(2026, 1), (2026, 2), (2026, 3)]


def test_period_end_is_the_last_day_of_the_last_month():
    assert per.period_end("2026Q4") == date(2027, 1, 31)
    assert per.period_end("2026Q1") == date(2026, 4, 30)


@pytest.mark.parametrize("bad", ["", "2026", "Q1 2026", "2026Q5", "26Q1", None])
def test_bad_periods_are_rejected(bad):
    with pytest.raises(ValueError):
        per.parse_period(bad)


def test_years_back_handles_leap_day():
    assert per.years_back(date(2028, 2, 29), 2) == date(2026, 2, 28)
    assert per.years_back(date(2026, 11, 23), 2) == date(2024, 11, 23)


def test_window_keeps_a_period_that_still_delivers_inside_it():
    # From 2026-11-23 the window starts 2024-11-23. 2024Q4 delivers Nov 2024 to Jan 2025, so it is in;
    # 2024Q3 ended on 31 Oct 2024, so it is out. Future periods already negotiated stay in.
    every = ["2024Q3", "2024Q4", "2025Q1", "2026Q4", "2027Q1"]
    assert per.periods_in_window(every, date(2026, 11, 23), CFG) == ["2024Q4", "2025Q1", "2026Q4", "2027Q1"]


def test_window_is_sorted_and_unique():
    assert per.periods_in_window(["2026Q2", "2025Q4", "2026Q2"], date(2026, 11, 23), CFG) == ["2025Q4", "2026Q2"]


def test_last_six_months_are_the_two_newest_periods():
    assert per.last_n_months_periods(["2025Q4", "2026Q1", "2026Q2", "2026Q3"], 6) == ["2026Q2", "2026Q3"]
    assert per.last_n_months_periods(["2026Q3"], 6) == ["2026Q3"]
