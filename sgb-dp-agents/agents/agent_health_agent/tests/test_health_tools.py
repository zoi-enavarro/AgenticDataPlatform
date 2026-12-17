import inspect
import json
import re
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from agent_health_agent.rules import queries
from agent_health_agent.tools import health_tools


REAL_USER_TOKEN = health_tools._user_token


@pytest.fixture(autouse=True)
def local_run(monkeypatch):
    """Most tests run as a local run (ambient credentials); the tests about the user's token undo this."""

    def local(credential):
        return REAL_USER_TOKEN(health_tools.LOCAL_RUN if credential is None else credential)

    monkeypatch.setattr(health_tools, "_user_token", local)


class Calls(list):
    def __init__(self):
        super().__init__()
        self.projects = []


@pytest.fixture
def captured(monkeypatch):
    calls = Calls()

    def fake(sql, params, token=None, project=None):
        calls.append((sql, params))
        calls.projects.append(project)
        return [
            {
                "agent_name": "a_agent",
                "total": 3,
                "positive": 1,
                "neutral": 1,
                "negative": 1,
                "last_feedback_at": datetime(2026, 10, 20, tzinfo=timezone.utc),
            }
        ]

    monkeypatch.setattr(health_tools, "run_query", fake)
    return calls


@pytest.mark.parametrize("name", list(queries.ALL_QUERIES))
def test_no_query_ever_names_a_private_feedback_column(name):
    sql = queries.ALL_QUERIES[name].lower()
    for col in queries.PRIVATE_COLUMNS:
        assert not re.search(rf"\b{col}\b", sql), (name, col)


def test_only_the_comments_query_reads_the_comment_text():
    for name, sql in queries.ALL_QUERIES.items():
        assert ("$.comment" in sql) == (name == "comments"), name


def test_comments_query_returns_text_but_not_who_or_when_exactly():
    select = queries.COMMENTS.split("FROM")[0].lower()
    assert "$.comment" in select
    for col in ("user_hash", "session_hash", "event_id"):
        assert col not in select, col
    # the time is only reduced to a day
    assert select.count("event_time") == select.count("date(safe.timestamp(event_time))")


@pytest.mark.parametrize("name", list(queries.ALL_QUERIES))
def test_queries_are_read_only_selects(name):
    sql = queries.ALL_QUERIES[name].strip().upper()
    assert sql.startswith("SELECT")
    assert not re.search(r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|CREATE|ALTER|TRUNCATE)\b", sql)
    assert "SELECT *" not in sql


@pytest.mark.parametrize("name", list(queries.ALL_QUERIES))
def test_queries_read_the_serving_view_not_the_events_table(name):
    sql = queries.ALL_QUERIES[name]
    assert "agent_feedback.v_feedback" in sql
    assert "sgb_agent_feedback" not in sql


@pytest.mark.parametrize("name", list(queries.ALL_QUERIES))
def test_feedback_column_is_a_json_string_in_the_view_so_values_come_from_json_value(name):
    sql = queries.ALL_QUERIES[name]
    assert "JSON_VALUE(feedback, '$.rating')" in sql
    assert "feedback.rating" not in sql and "feedback.category" not in sql
    assert "feedback.comment" not in sql


def test_overview_returns_json_safe_rows_and_a_total(captured):
    out = health_tools.get_feedback_overview()
    dev = out["environments"]["dev"]
    assert dev["environment"] == "dev"
    assert dev["agents"][0]["last_feedback_at"].startswith("2026-10-20")
    assert dev["total"] == 3 and out["total"] == 6
    assert captured[0][1] == {"env": "dev", "days": 30}
    assert "note" not in dev


def test_an_empty_overview_says_why_it_may_be_empty(monkeypatch):
    monkeypatch.setattr(health_tools, "run_query", lambda sql, params, token=None, project=None: [])
    out = health_tools.get_feedback_overview()
    assert out["total"] == 0
    for env in ("dev", "prod"):
        assert out["environments"][env]["agents"] == []
        assert "feedback readers" in out["environments"][env]["note"]


def test_an_empty_summary_says_why_it_may_be_empty(monkeypatch):
    monkeypatch.setattr(health_tools, "run_query", lambda sql, params, token=None, project=None: [])
    out = health_tools.get_feedback_summary("a_agent")
    assert out["environments"]["dev"]["feedback"] == []
    assert "feedback readers" in out["environments"]["prod"]["note"]


def test_values_go_in_as_parameters_never_into_the_sql_text(captured):
    health_tools.get_feedback_summary("a_agent", days=12)
    for sql, params in captured:
        assert set(params) == {"agent", "env", "days"} and params["days"] == 12
        assert "a_agent" not in sql
    assert [p["env"] for _, p in captured] == ["dev", "prod"]


@pytest.mark.parametrize("bad", ["", "A_Agent", "a;drop table x", "a agent", "../x", "a'b"])
def test_bad_agent_names_are_refused_before_any_query(captured, bad):
    assert "error" in health_tools.get_feedback_summary(bad)
    assert captured == []


def test_by_default_both_environments_are_read_each_in_its_own_project_and_labelled(captured):
    out = health_tools.get_feedback_overview()
    assert list(out["environments"]) == ["dev", "prod"]
    assert [p["env"] for _, p in captured] == ["dev", "prod"]
    assert captured.projects == ["ssg-prj-agents-dev", "ssg-prj-agents-prod"]
    assert "ssg-prj-agents-dev.agent_feedback.v_feedback" in captured[0][0]
    assert "ssg-prj-agents-prod.agent_feedback.v_feedback" in captured[1][0]
    for env, section in out["environments"].items():
        assert section["environment"] == env


@pytest.mark.parametrize("env,project", [("dev", "ssg-prj-agents-dev"), ("prod", "ssg-prj-agents-prod")])
def test_one_environment_can_be_asked_for(captured, env, project):
    for call in (
        lambda: health_tools.get_feedback_overview(environment=env),
        lambda: health_tools.get_feedback_summary("a_agent", environment=env),
    ):
        captured.clear()
        captured.projects.clear()
        out = call()
        assert list(out["environments"]) == [env]
        assert [p["env"] for _, p in captured] == [env] and captured.projects == [project]


def test_the_environment_choice_is_checked_and_the_project_never_comes_from_the_model(captured):
    for bad in ("staging", "dev; drop", "ssg-prj-agents-prod"):
        assert "error" in health_tools.get_feedback_overview(environment=bad)
        assert "error" in health_tools.get_feedback_summary("a_agent", environment=bad)
        assert "error" in health_tools.get_feedback_comments("a_agent", environment=bad, credential=health_tools.LOCAL_RUN)
    assert captured == []
    for fn in (health_tools.get_feedback_overview, health_tools.get_feedback_summary, health_tools.get_feedback_comments):
        assert "project" not in inspect.signature(fn).parameters


def test_a_problem_in_prod_does_not_hide_dev(monkeypatch):
    def fake(sql, params, token=None, project=None):
        if project.endswith("prod"):
            raise RuntimeError("Not found: Table v_feedback")
        return [{"agent_name": "a_agent", "total": 2, "positive": 2, "neutral": 0, "negative": 0, "last_feedback_at": None}]

    monkeypatch.setattr(health_tools, "run_query", fake)
    out = health_tools.get_feedback_overview()
    assert out["environments"]["dev"]["total"] == 2 and out["total"] == 2
    assert out["environments"]["prod"] == {
        "environment": "prod",
        "error": "could not read feedback overview on prod: RuntimeError",
    }


def test_the_deployments_own_environment_no_longer_decides(captured, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "prod")
    health_tools.get_feedback_overview()
    assert [p["env"] for _, p in captured] == ["dev", "prod"]


@pytest.mark.parametrize("days,expected", [(0, 1), (-5, 1), (10_000, 90), ("x", 7), (None, 7)])
def test_summary_days_are_clamped(captured, days, expected):
    assert health_tools.get_feedback_summary("a_agent", days=days)["days"] == expected


@pytest.mark.parametrize("days,expected", [(0, 1), (10_000, 90), ("x", 30)])
def test_overview_days_are_clamped(captured, days, expected):
    assert health_tools.get_feedback_overview(days=days)["days"] == expected


def test_query_failure_becomes_an_error_message_not_a_crash(monkeypatch):
    def boom(sql, params, token=None, project=None):
        raise PermissionError("denied")

    monkeypatch.setattr(health_tools, "run_query", boom)
    overview = health_tools.get_feedback_overview()
    assert overview["environments"]["dev"] == {
        "environment": "dev",
        "error": "could not read feedback overview on dev: PermissionError",
    }
    assert overview["total"] == 0
    summary = health_tools.get_feedback_summary("a_agent", environment="prod")
    assert summary["environments"]["prod"]["error"] == "could not read feedback summary on prod: PermissionError"


# --- who reads the data: the signed-in user, never the agent's own identity ---------------------------------------


class Forbidden(Exception):  # same class name as google.api_core.exceptions.Forbidden
    pass


@pytest.fixture
def deployed(monkeypatch):
    """Not a local run: ambient credentials are not allowed."""
    monkeypatch.setattr(health_tools, "_user_token", REAL_USER_TOKEN)


@pytest.mark.parametrize(
    "call",
    [
        lambda: health_tools.get_feedback_overview(),
        lambda: health_tools.get_feedback_summary("a_agent"),
    ],
)
def test_without_the_users_token_nothing_is_queried(deployed, captured, call):
    assert call()["error"] == "AuthenticationRequired"
    assert captured == []


def test_the_users_token_is_what_reaches_bigquery(deployed, monkeypatch):
    seen = []
    monkeypatch.setattr(health_tools, "run_query", lambda sql, params, token=None, project=None: seen.append(token) or [])
    health_tools.get_feedback_summary("a_agent", credential={"access_token": "user-token"})
    health_tools.get_feedback_overview(credential={"access_token": "user-token"})
    assert seen == ["user-token"] * 4  # two calls, dev and prod each, always the user's own token


def test_a_user_without_access_gets_no_access_not_data(deployed, monkeypatch):
    def denied(sql, params, token=None, project=None):
        raise Forbidden("403")

    monkeypatch.setattr(health_tools, "run_query", denied)
    for out in (
        health_tools.get_feedback_summary("a_agent", credential={"access_token": "t"}),
        health_tools.get_feedback_overview(credential={"access_token": "t"}),
    ):
        for env in ("dev", "prod"):
            assert "do not have access" in out["environments"][env]["error"]


def test_the_local_tools_do_not_offer_credential_to_the_model():
    for tool in health_tools.LOCAL_TOOLS:
        assert "credential" not in inspect.signature(tool).parameters
    assert [t.__name__ for t in health_tools.LOCAL_TOOLS] == [
        "get_feedback_overview",
        "get_feedback_summary",
        "get_feedback_comments",
        "get_token_usage",
        "get_agent_activity",
        "get_agent_cost",
    ]


def test_a_local_tool_runs_without_a_token_but_the_deployed_one_never_does(monkeypatch, captured):
    local_overview = health_tools.LOCAL_TOOLS[0]
    assert "environments" in local_overview()  # local variant: ambient credentials allowed
    monkeypatch.setattr(health_tools, "_user_token", REAL_USER_TOKEN)
    assert health_tools.get_feedback_overview()["error"] == "AuthenticationRequired"  # same code path, no token


def test_comments_come_back_without_any_author_column(monkeypatch):
    def fake(sql, params, token=None, project=None):
        assert params["agent"] == "a_agent" and params["rating"] == "negative" and params["category"] == ""
        assert params["max_rows"] == 200
        return [{"day": datetime(2026, 10, 20).date(), "rating": "negative", "category": "slow", "comment": "too slow"}]

    monkeypatch.setattr(health_tools, "run_query", fake)
    out = health_tools.get_feedback_comments(
        "a_agent", rating="negative", limit=1000, environment="prod", credential=health_tools.LOCAL_RUN
    )
    prod = out["environments"]["prod"]
    assert prod["environment"] == "prod" and prod["count"] == 1
    assert set(prod["comments"][0]) == {"day", "rating", "category", "comment"}
    assert prod["comments"][0]["comment"] == "too slow"


@pytest.mark.parametrize("kwargs", [{"rating": "angry"}, {"category": "x"}, {"agent_name": "Bad Name"}])
def test_comments_bad_filters_are_refused_before_any_query(captured, kwargs):
    args = {"agent_name": "a_agent", **kwargs}
    assert "error" in health_tools.get_feedback_comments(**args, credential=health_tools.LOCAL_RUN)
    assert captured == []


def test_an_empty_comments_result_says_why_it_may_be_empty(monkeypatch):
    monkeypatch.setattr(health_tools, "run_query", lambda *a, **k: [])
    out = health_tools.get_feedback_comments("a_agent", credential=health_tools.LOCAL_RUN)
    assert all("note" in section for section in out["environments"].values())


# --- usage: tokens, turns, users, errors (AB#56018) ----------------------------------------------------------------

USAGE_ROW = {
    "agent_name": "a_agent",
    "turns": 10,
    "input_tokens": 1000,
    "output_tokens": 200,
    "total_tokens": 1200,
    "tool_calls": 5,
    "tool_call_failures": 1,
    "errors": 0,
    "avg_latency_ms": 900.0,
    "last_day": datetime(2026, 11, 15).date(),
}


@pytest.fixture
def usage(monkeypatch):
    calls = Calls()

    def fake(sql, params, token=None, project=None):
        calls.append((sql, params))
        calls.projects.append(project)
        return [dict(USAGE_ROW)]

    monkeypatch.setattr(health_tools, "run_query", fake)
    return calls


@pytest.mark.parametrize("name", list(queries.USAGE_QUERIES))
def test_usage_queries_are_fixed_read_only_selects_on_the_reporting_views(name):
    sql = queries.USAGE_QUERIES[name]
    assert sql.strip().upper().startswith("SELECT") and "SELECT *" not in sql.upper()
    assert not re.search(r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|CREATE|ALTER|TRUNCATE)\b", sql.upper())
    assert ("agent_feedback.agent_active_users" in sql) == (name == "activity")
    assert ("agent_feedback.agent_token_usage" in sql) == (name != "activity")
    for col in queries.PRIVATE_COLUMNS + ("comment", "feedback"):
        assert not re.search(rf"\b{col}\b", sql.lower()), (name, col)
    assert sql.format(project="p")  # only {project} is a placeholder


def test_token_usage_runs_per_environment_as_the_user_with_values_as_parameters(usage):
    out = health_tools.get_token_usage(days=14)
    assert list(out["environments"]) == ["dev", "prod"]
    assert usage.projects == ["ssg-prj-agents-dev", "ssg-prj-agents-prod"]
    assert [p["env"] for _, p in usage] == ["dev", "prod"]
    for sql, params in usage:
        assert params["days"] == 14 and params["agent"] == ""
        assert "ssg-prj-agents" in sql and "a_agent" not in sql
    dev = out["environments"]["dev"]
    assert dev["environment"] == "dev" and dev["total_tokens"] == 1200 and out["total_tokens"] == 2400
    assert dev["rows"][0]["last_day"] == "2026-11-15"


def test_token_usage_always_carries_the_limits(usage):
    for out in (health_tools.get_token_usage(), health_tools.get_agent_activity()):
        text = " ".join(out["limits"]).lower()
        for part in ("reasoning", "mcp", "90 days", "utc", "get_agent_cost"):
            assert part in text


@pytest.mark.parametrize("group_by,table_part", [("agent", "GROUP BY agent_name\n"), ("day", "GROUP BY day, agent_name"), ("model", "GROUP BY agent_name, model")])
def test_group_by_picks_one_of_the_fixed_queries(usage, group_by, table_part):
    out = health_tools.get_token_usage("a_agent", group_by=group_by, environment="prod")
    assert out["group_by"] == group_by and list(out["environments"]) == ["prod"]
    assert table_part in usage[0][0] and usage[0][1]["agent"] == "a_agent"


@pytest.mark.parametrize(
    "kwargs",
    [{"agent_name": "Bad Name"}, {"agent_name": "a;drop"}, {"group_by": "user"}, {"group_by": "x; drop"}, {"environment": "staging"}],
)
def test_token_usage_bad_input_is_refused_before_any_query(usage, kwargs):
    assert "error" in health_tools.get_token_usage(**kwargs)
    assert usage == []


@pytest.mark.parametrize("days,expected", [(0, 1), (-3, 1), (10_000, 90), ("x", 7), (None, 7)])
def test_token_usage_days_are_clamped(usage, days, expected):
    assert health_tools.get_token_usage(days=days)["days"] == expected


def test_activity_returns_counts_and_times_only(monkeypatch):
    row = {
        "agent_name": "a_agent", "users_1d": 1, "users_7d": 2, "users_30d": 3, "users_all_time": 4,
        "last_event": datetime(2026, 11, 15, 8, tzinfo=timezone.utc), "hours_since_last_event": 20,
    }
    seen = []
    monkeypatch.setattr(health_tools, "run_query", lambda sql, params, token=None, project=None: seen.append(params) or [dict(row)])
    out = health_tools.get_agent_activity("a_agent")
    dev = out["environments"]["dev"]
    assert dev["agents"][0]["users_7d"] == 2 and dev["agents"][0]["last_event"].startswith("2026-11-15")
    assert set(dev["agents"][0]) == set(row)
    assert [p["env"] for p in seen] == ["dev", "prod"] and all(p["agent"] == "a_agent" for p in seen)


def test_empty_usage_says_why_it_may_be_empty(monkeypatch):
    monkeypatch.setattr(health_tools, "run_query", lambda *a, **k: [])
    for out in (health_tools.get_token_usage(), health_tools.get_agent_activity()):
        for section in out["environments"].values():
            assert "feedback readers" in section["note"]


def test_a_problem_in_prod_does_not_hide_dev_usage(monkeypatch):
    def fake(sql, params, token=None, project=None):
        if project.endswith("prod"):
            raise RuntimeError("Not found: view")
        return [dict(USAGE_ROW)]

    monkeypatch.setattr(health_tools, "run_query", fake)
    out = health_tools.get_token_usage()
    assert out["environments"]["dev"]["total_tokens"] == 1200 and out["total_tokens"] == 1200
    assert out["environments"]["prod"]["error"] == "could not read token usage on prod: RuntimeError"


@pytest.mark.parametrize("call", [lambda: health_tools.get_token_usage(), lambda: health_tools.get_agent_activity()])
def test_usage_without_the_users_token_queries_nothing(deployed, usage, call):
    assert call()["error"] == "AuthenticationRequired"
    assert usage == []


def test_usage_uses_the_users_token_and_maps_no_access(deployed, monkeypatch):
    seen = []
    monkeypatch.setattr(health_tools, "run_query", lambda sql, params, token=None, project=None: seen.append(token) or [])
    health_tools.get_token_usage(credential={"access_token": "user-token"})
    health_tools.get_agent_activity(credential={"access_token": "user-token"})
    assert seen == ["user-token"] * 4

    def denied(sql, params, token=None, project=None):
        raise Forbidden("403")

    monkeypatch.setattr(health_tools, "run_query", denied)
    out = health_tools.get_token_usage(credential={"access_token": "t"})
    assert all("do not have access" in s["error"] for s in out["environments"].values())


# --- cost per agent and environment (AB#56018) ---------------------------------------------------------------------

COST_ROW = {
    "agent_name": "a_agent",
    "is_attributed_agent": True,
    "net_cost_eur": Decimal("12.34"),
    "gross_cost_eur": Decimal("20.00"),
    "credits_eur": Decimal("-7.66"),
    "last_cost_day": datetime(2026, 11, 25).date(),
}


@pytest.fixture
def cost(monkeypatch):
    calls = Calls()

    def fake(sql, params, token=None, project=None):
        calls.append((sql, params))
        calls.projects.append(project)
        return [dict(COST_ROW)]

    monkeypatch.setattr(health_tools, "run_query", fake)
    return calls


@pytest.mark.parametrize("name", list(queries.COST_QUERIES))
def test_cost_queries_are_fixed_read_only_selects_on_the_finops_serving_view(name):
    sql = queries.COST_QUERIES[name]
    assert sql.strip().upper().startswith("SELECT") and "SELECT *" not in sql.upper()
    assert not re.search(r"(INSERT|UPDATE|DELETE|MERGE|DROP|CREATE|ALTER|TRUNCATE)", sql.upper())
    assert "serving.finops_agent_costs" in sql and "finops_daily_costs" not in sql
    assert "usage_date >=" in sql  # the date filter prunes the partitions underneath the view
    for col in queries.PRIVATE_COLUMNS + ("comment", "feedback"):
        assert not re.search(rf"{col}", sql.lower()), (name, col)
    assert sql.format(project="p")  # only {project} is a placeholder


def test_cost_runs_per_environment_in_the_finops_project_as_the_user(cost):
    out = health_tools.get_agent_cost(days=14)
    assert list(out["environments"]) == ["dev", "prod"]
    assert cost.projects == [queries.FINOPS_PROJECT, queries.FINOPS_PROJECT]  # not the env's own agents project
    assert [p["env"] for _, p in cost] == ["dev", "prod"]
    for sql, params in cost:
        assert params["days"] == 14 and params["agent"] == "" and queries.FINOPS_PROJECT in sql
    dev = out["environments"]["dev"]
    assert dev["environment"] == "dev" and dev["total_net_cost_eur"] == 12.34
    assert out["total_net_cost_eur"] == 24.68 and out["currency"] == "EUR"
    assert dev["rows"][0]["last_cost_day"] == "2026-11-25"


def test_cost_always_carries_the_limits(cost):
    text = " ".join(health_tools.get_agent_cost()["limits"]).lower()
    for part in ("net after credits", "eur", "unattributed_shared_agent_infra", "platform team"):
        assert part in text


@pytest.mark.parametrize("group_by,part", [("agent", "GROUP BY agent_name\n"), ("day", "GROUP BY day, agent_name"), ("model", "GROUP BY agent_name, model")])
def test_cost_group_by_picks_one_of_the_fixed_queries(cost, group_by, part):
    out = health_tools.get_agent_cost("a_agent", group_by=group_by, environment="prod")
    assert out["group_by"] == group_by and list(out["environments"]) == ["prod"]
    assert part in cost[0][0] and cost[0][1]["agent"] == "a_agent"


@pytest.mark.parametrize(
    "group_by,extra_fields",
    [
        ("agent", {"is_attributed_agent": True, "last_cost_day": datetime(2026, 11, 25).date()}),
        ("day", {"day": datetime(2026, 11, 25).date()}),
        ("model", {"model": "gemini-2.5-pro"}),
    ],
)
def test_cost_coerces_bigquery_decimal_and_serializes_to_json(monkeypatch, group_by, extra_fields):
    row = {
        "agent_name": "a_agent",
        **extra_fields,
        "net_cost_eur": Decimal("12.34"),
        "gross_cost_eur": Decimal("20.00"),
        "credits_eur": Decimal("-7.66"),
    }
    monkeypatch.setattr(health_tools, "run_query", lambda *a, **k: [dict(row)])
    out = health_tools.get_agent_cost("a_agent", group_by=group_by)

    for section in out["environments"].values():
        returned_row = section["rows"][0]
        assert not any(isinstance(v, Decimal) for v in returned_row.values())
        assert returned_row["net_cost_eur"] == 12.34
        assert returned_row["gross_cost_eur"] == 20.0
        assert returned_row["credits_eur"] == -7.66

    serialized = json.dumps(out)
    assert isinstance(serialized, str)


@pytest.mark.parametrize(
    "kwargs",
    [{"agent_name": "Bad Name"}, {"agent_name": "a;drop"}, {"group_by": "service"}, {"group_by": "x; drop"}, {"environment": "shared"}],
)
def test_cost_bad_input_is_refused_before_any_query(cost, kwargs):
    assert "error" in health_tools.get_agent_cost(**kwargs)
    assert cost == []


@pytest.mark.parametrize("days,expected", [(0, 1), (-3, 1), (10_000, 90), ("x", 7), (None, 7)])
def test_cost_days_are_clamped(cost, days, expected):
    assert health_tools.get_agent_cost(days=days)["days"] == expected


def test_empty_cost_says_it_is_not_zero(monkeypatch):
    monkeypatch.setattr(health_tools, "run_query", lambda *a, **k: [])
    out = health_tools.get_agent_cost()
    for section in out["environments"].values():
        assert "platform team" in section["note"] and "not mean the cost is zero" in section["note"]
    assert out["total_net_cost_eur"] == 0


def test_a_problem_in_one_environment_does_not_hide_the_other_cost(monkeypatch):
    def fake(sql, params, token=None, project=None):
        if params["env"] == "prod":
            raise RuntimeError("Not found: view")
        return [dict(COST_ROW)]

    monkeypatch.setattr(health_tools, "run_query", fake)
    out = health_tools.get_agent_cost()
    assert out["environments"]["dev"]["total_net_cost_eur"] == 12.34 and out["total_net_cost_eur"] == 12.34
    assert out["environments"]["prod"]["error"] == "could not read cost on prod: RuntimeError"


def test_cost_without_the_users_token_queries_nothing(deployed, cost):
    assert health_tools.get_agent_cost()["error"] == "AuthenticationRequired"
    assert cost == []


def test_cost_uses_the_users_token_and_maps_no_access(deployed, monkeypatch):
    seen = []
    monkeypatch.setattr(health_tools, "run_query", lambda sql, params, token=None, project=None: seen.append(token) or [])
    health_tools.get_agent_cost(credential={"access_token": "user-token"})
    assert seen == ["user-token"] * 2

    def denied(sql, params, token=None, project=None):
        raise Forbidden("403")

    monkeypatch.setattr(health_tools, "run_query", denied)
    out = health_tools.get_agent_cost(credential={"access_token": "t"})
    assert all("do not have access" in s["error"] for s in out["environments"].values())
