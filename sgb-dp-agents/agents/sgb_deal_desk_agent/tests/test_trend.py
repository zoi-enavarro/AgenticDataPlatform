from datetime import date

from sgb_deal_desk_agent.rules import trend


def test_price_series_reports_latest_total_and_recent_change():
    labels = ["2025-01", "2025-06", "2025-12", "2026-05", "2026-11"]
    values = [100.0, 110.0, 120.0, 130.0, 150.0]
    [fact] = trend.series_facts("Index", labels, values, "points")
    # Six months before 2026-11 is 2026-05 (130): 150 is 15.4% above it.
    assert fact == "Index: 150.00 points in Nov 2026, up 50.0% since Jan 2025 and up 15.4% in the last 6 months."


def test_percent_series_uses_percentage_points():
    labels = ["2025-01", "2026-05", "2026-11"]
    [fact] = trend.series_facts("Italy inflation", labels, [2.0, 1.5, 1.0], "%", percent_points=True)
    assert "down 1.00 points since Jan 2025" in fact and "down 0.50 points in the last 6 months" in fact


def test_gaps_are_skipped_and_the_latest_real_value_is_used():
    [fact] = trend.series_facts("X", ["2026-01", "2026-02", "2026-03"], [1.0, 2.0, None], "u")
    assert "2.00 u in Feb 2026" in fact


def test_empty_and_single_point_series_are_handled():
    assert trend.series_facts("X", ["2026-01"], [None], "u") == ["X: no data in the review window."]
    assert trend.series_facts("X", ["2026-01"], [3.0], "u") == ["X: 3.00 u in Jan 2026."]


def test_zero_start_does_not_divide_by_zero():
    [fact] = trend.series_facts("X", ["2026-01", "2026-11"], [0.0, 5.0], "u")
    assert "change n/a since Jan 2026" in fact


def test_window_start_is_two_years_back():
    assert trend.window_start(date(2026, 11, 23)) == date(2024, 11, 23)


def test_key_messages_can_lead_with_the_last_months_only_and_add_a_twelve_month_window():
    labels = [f"2025-{m:02d}" for m in range(1, 13)] + ["2026-01", "2026-02"]
    values = [float(i) for i in range(1, 15)]
    [fact] = trend.series_facts("X", labels, values, "u", since_start=False, extra_months=(12,))
    assert "since" not in fact and "in the last 6 months" in fact and "in the last 12 months" in fact
    assert fact.index("last 6 months") < fact.index("last 12 months")
