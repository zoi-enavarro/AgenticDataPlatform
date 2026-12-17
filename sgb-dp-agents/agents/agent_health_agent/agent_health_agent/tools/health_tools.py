"""Read-only tools over the pseudonymised feedback view. No decisions here. Comments are readable, authors never.

BigQuery is always read as the signed-in user (their Gemini Enterprise OAuth token), never as the agent's own service
account: a user without access to the data gets "no access", not someone else's data. What a user sees in
`agent_feedback.v_feedback` is decided by the row access policies on the shared feedback table: only the agents they are
`feedback_readers` of. The agent reads dev (`ssg-prj-agents-dev`) and prod (`ssg-prj-agents-prod`) with the same
user token, each in its own project, and labels every result with its environment (AB#55903). The project list is
fixed in `rules/queries.py`; the model only picks "all", "dev" or "prod". Only the local tool variants (LOCAL_TOOLS, chosen once at import time in agent.py when
ADK_LOCAL_DEV=1: the developer's own gcloud login, or the pipeline's eval identity) may use ambient credentials. The
deployed tools never do (ADR-016).
"""

from __future__ import annotations

import functools
import inspect
from decimal import Decimal

from sgb_agent_auth import ge_authorized_tool

from ..rules import queries

def _project(environment: str) -> str:
    """The project that holds the feedback of this environment. Fixed in rules/queries.py, never chosen by the model."""
    return queries.PROJECTS[environment]


def _access_token(credential) -> str | None:
    """The user's OAuth access token from the credential that ge_authorized_tool injects."""
    if credential is None:
        return None
    oauth2 = getattr(credential, "oauth2", None)
    if oauth2 is not None:
        return getattr(oauth2, "access_token", None)
    if isinstance(credential, dict):
        return credential.get("access_token")
    return None


def run_query(sql: str, params: dict, access_token: str | None = None, project: str | None = None) -> list[dict]:
    """Run one fixed query with named parameters in `project` as the user. Replaced in tests."""
    from google.cloud import bigquery

    kinds = {int: "INT64", str: "STRING"}
    config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter(k, kinds[type(v)], v) for k, v in params.items()]
    )
    if access_token:
        from google.oauth2.credentials import Credentials

        client = bigquery.Client(project=project, credentials=Credentials(token=access_token))
    else:  # only reachable in a local run, see _user_token
        client = bigquery.Client(project=project)
    return [dict(row) for row in client.query(sql, job_config=config).result()]


def _jsonable_value(value):
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _jsonable(rows: list[dict]) -> list[dict]:
    return [{k: _jsonable_value(v) for k, v in row.items()} for row in rows]


def _bad(message: str) -> dict:
    return {"error": message}


_NO_ACCESS = (
    "You do not have access to this BigQuery data with your own account. "
    "Ask the platform team for viewer access on the dataset; this agent never reads it with its own identity."
)

_NO_ROWS = (
    "No feedback rows came back. That can mean nobody has given feedback in this period, or that you are not one of "
    "the named feedback readers of the agent (only readers see an agent's rows). It does not mean the feedback is good."
)


# Passed as `credential` only by the local tool variants (see _without_credential). The model never sees it and the
# deployed tools never receive it: ge_authorized_tool replaces `credential` with the signed-in user's token.
LOCAL_RUN = object()


def _user_token(credential) -> tuple[str | None, dict | None]:
    """(token, None) to run as the user; (None, None) for a local run; (None, error) when the user is not signed in."""
    if credential is LOCAL_RUN:
        return None, None
    token = _access_token(credential)
    if token:
        return token, None
    return None, {
        "error": "AuthenticationRequired",
        "message": "User authorization required: sign in to Gemini Enterprise and approve access, then ask again.",
    }


def _failure(exc: Exception, what: str) -> dict:
    if type(exc).__name__ in ("Forbidden", "Unauthorized"):
        return _bad(_NO_ACCESS)
    return _bad(f"could not read {what}: {type(exc).__name__}")


def _read_each(choice: str, query: str, params: dict, token, what: str, build, project: str | None = None) -> dict:
    """Run one query in every chosen environment. Returns {environment: section}; a failure in one environment (no
    view yet, no access) is reported for that environment only and never hides the other one. `project` is set only
    for data that lives in one fixed project for both environments (cost); otherwise each environment's own project."""
    sections = {}
    for env in queries.environments_for(choice):
        env_project = project or _project(env)
        try:
            rows = run_query(query.format(project=env_project), {**params, "env": env}, token, project=env_project)
        except Exception as exc:  # report it, do not crash the chat
            sections[env] = {"environment": env, **_failure(exc, f"{what} on {env}")}
            continue
        sections[env] = {"environment": env, **build(rows)}
    return sections


_BAD_ENVIRONMENT = "environment must be one of: all, " + ", ".join(queries.ENVIRONMENTS)


def get_feedback_overview(days: int = 30, environment: str = "", credential=None) -> dict:
    """How much feedback each agent has, and its status: totals and positive, neutral and negative counts.

    Results are grouped by environment (dev and prod); every section says which environment it is. Only agents the
    signed-in user is a named feedback reader of are included. No users. Reads BigQuery as the signed-in user.

    CRITICAL: Never use this tool if the user asks about tokens, usage, users or errors (use get_token_usage or get_agent_activity), or about one agent's comments.

    Args:
        days: How far back to look, 1 to 90.
        environment: Leave empty for both dev and prod (normal case). Only set "dev" or "prod" to read one.

    Returns:
        {"environments": {"dev": {environment, agents: [{agent_name, total, positive, neutral, negative,
        last_feedback_at}], total}, "prod": {...}}, "total": int}. A section can hold an error instead.
    """
    if queries.environments_for(environment) is None:
        return _bad(_BAD_ENVIRONMENT)
    days = queries.clamp(days, 1, queries.MAX_DAYS, 30)
    token, auth_error = _user_token(credential)
    if auth_error:
        return auth_error

    def build(rows):
        out = {"agents": _jsonable(rows), "total": sum(int(r.get("total") or 0) for r in rows)}
        if not rows:
            out["note"] = _NO_ROWS
        return out

    sections = _read_each(environment, queries.OVERVIEW, {"days": days}, token, "feedback overview", build)
    return {"days": days, "environments": sections, "total": sum(s.get("total", 0) for s in sections.values())}


def get_feedback_summary(agent_name: str, days: int = 7, environment: str = "", credential=None) -> dict:
    """Counts of user feedback for one agent per day, rating and category, per environment. No users.

    Results are grouped by environment (dev and prod); every section says which environment it is.
    Reads BigQuery as the signed-in user.

    CRITICAL: Never use this tool if the user asks about tokens, usage or users, or wants the comment text (use get_feedback_comments).

    Args:
        agent_name: Agent folder name in snake_case.
        days: How far back to look, 1 to 90.
        environment: Leave empty for both dev and prod (normal case). Only set "dev" or "prod" to read one.
    """
    if not queries.valid_agent_name(agent_name):
        return _bad("agent_name must be a snake_case agent name")
    if queries.environments_for(environment) is None:
        return _bad(_BAD_ENVIRONMENT)
    days = queries.clamp(days, 1, queries.MAX_DAYS, 7)
    token, auth_error = _user_token(credential)
    if auth_error:
        return auth_error

    def build(rows):
        out = {"feedback": _jsonable(rows)}
        if not rows:
            out["note"] = _NO_ROWS
        return out

    params = {"agent": agent_name, "days": days}
    sections = _read_each(environment, queries.FEEDBACK, params, token, "feedback summary", build)
    return {"agent_name": agent_name, "days": days, "environments": sections}


def get_feedback_comments(
    agent_name: str,
    days: int = 30,
    rating: str = "",
    category: str = "",
    limit: int = 100,
    environment: str = "",
    credential=None,
) -> dict:
    """The comments users typed as feedback for one agent, newest first, per environment, without any information
    about who wrote them.

    Results are grouped by environment (dev and prod); every section says which environment it is. Each comment has
    the day, rating, category and comment. Use it to read, group and summarise what users say. Never tries to find out
    who wrote a comment. Reads BigQuery as the signed-in user.

    CRITICAL: Never use this tool if the user only wants counts, tokens or usage, or asks who wrote a comment.

    Args:
        agent_name: Agent folder name in snake_case.
        days: How far back to look, 1 to 90.
        rating: Only this rating: positive, neutral or negative. Empty for all.
        category: Only this category: wrong_answer, missing_info, formatting, slow or other. Empty for all.
        limit: Maximum number of comments per environment, 1 to 200.
        environment: Leave empty for both dev and prod (normal case). Only set "dev" or "prod" to read one.
    """
    if not queries.valid_agent_name(agent_name):
        return _bad("agent_name must be a snake_case agent name")
    if rating and rating not in queries.RATINGS:
        return _bad(f"rating must be one of {', '.join(queries.RATINGS)}")
    if category and category not in queries.CATEGORIES:
        return _bad(f"category must be one of {', '.join(queries.CATEGORIES)}")
    if queries.environments_for(environment) is None:
        return _bad(_BAD_ENVIRONMENT)
    days = queries.clamp(days, 1, queries.MAX_DAYS, 30)
    limit = queries.clamp(limit, 1, queries.MAX_COMMENTS, 100)
    token, auth_error = _user_token(credential)
    if auth_error:
        return auth_error

    def build(rows):
        out = {"count": len(rows), "comments": _jsonable(rows)}
        if len(rows) >= limit:
            out["note"] = f"Showing the newest {limit} comments; there may be more in this period."
        if not rows:
            out["note"] = _NO_ROWS
        return out

    params = {"agent": agent_name, "days": days, "rating": rating or "", "category": category or "", "max_rows": limit}
    sections = _read_each(environment, queries.COMMENTS, params, token, "feedback comments", build)
    return {"agent_name": agent_name, "days": days, "environments": sections}


_NO_USAGE_ROWS = (
    "No usage rows came back. That can mean the agent had no traffic in this period, or that you are not one of the "
    "named feedback readers of the agent (only readers see an agent's rows). It does not mean nothing happened."
)

_BAD_AGENT = "agent_name must be a snake_case agent name, or empty for all agents"


def get_token_usage(
    agent_name: str = "",
    days: int = 7,
    group_by: str = "agent",
    environment: str = "",
    credential=None,
) -> dict:
    """How many tokens agents use, with turns, tool calls and errors, per environment. Tokens only, never money.

    Results are grouped by environment (dev and prod); every section says which environment it is. Only agents the
    signed-in user is a named feedback reader of are included. No users. Reads BigQuery as the signed-in user.
    The result carries `limits`, which must be stated with the numbers.

    CRITICAL: Never use this tool if the user asks about feedback, ratings or comments, about unique users or last activity (use get_agent_activity), or about cost in money (use get_agent_cost).

    Args:
        agent_name: One agent in snake_case. Empty for every agent the user may read.
        days: How far back to look, 1 to 90 (UTC days, today included).
        group_by: "agent" (one row per agent, normal case), "day" (per day and agent, for a trend) or "model"
            (per agent and model).
        environment: Leave empty for both dev and prod (normal case). Only set "dev" or "prod" to read one.

    Returns:
        {"environments": {"dev": {environment, rows: [{agent_name, turns, input_tokens, output_tokens, total_tokens,
        tool_calls, tool_call_failures, errors, avg_latency_ms, plus last_day, day or model}], total_tokens},
        "prod": {...}}, "total_tokens": int, "limits": [str]}. A section can hold an error instead.
    """
    if agent_name and not queries.valid_agent_name(agent_name):
        return _bad(_BAD_AGENT)
    if not queries.valid_group_by(group_by):
        return _bad("group_by must be one of: " + ", ".join(queries.GROUP_BY))
    if queries.environments_for(environment) is None:
        return _bad(_BAD_ENVIRONMENT)
    days = queries.clamp(days, 1, queries.MAX_DAYS, 7)
    token, auth_error = _user_token(credential)
    if auth_error:
        return auth_error

    def build(rows):
        out = {"rows": _jsonable(rows), "total_tokens": sum(int(r.get("total_tokens") or 0) for r in rows)}
        if len(rows) >= queries.MAX_ROWS:
            out["note"] = f"Showing the first {queries.MAX_ROWS} rows; there may be more in this period."
        if not rows:
            out["note"] = _NO_USAGE_ROWS
        return out

    params = {"agent": agent_name or "", "days": days, "max_rows": queries.MAX_ROWS}
    sections = _read_each(environment, queries.USAGE_BY_GROUP[group_by], params, token, "token usage", build)
    return {
        "agent_name": agent_name or "all",
        "days": days,
        "group_by": group_by,
        "environments": sections,
        "total_tokens": sum(s.get("total_tokens", 0) for s in sections.values()),
        "limits": list(queries.USAGE_LIMITS),
    }


def get_agent_activity(agent_name: str = "", environment: str = "", credential=None) -> dict:
    """Unique users and last activity per agent and environment: users in the last 1, 7 and 30 days and all time,
    when the agent was last used and how many hours ago. Counts only, never who the users are.

    Results are grouped by environment (dev and prod); every section says which environment it is. Only agents the
    signed-in user is a named feedback reader of are included. Reads BigQuery as the signed-in user.

    CRITICAL: Never use this tool if the user asks about tokens, turns or errors (use get_token_usage), or about feedback.

    Args:
        agent_name: One agent in snake_case. Empty for every agent the user may read.
        environment: Leave empty for both dev and prod (normal case). Only set "dev" or "prod" to read one.
    """
    if agent_name and not queries.valid_agent_name(agent_name):
        return _bad(_BAD_AGENT)
    if queries.environments_for(environment) is None:
        return _bad(_BAD_ENVIRONMENT)
    token, auth_error = _user_token(credential)
    if auth_error:
        return auth_error

    def build(rows):
        out = {"agents": _jsonable(rows)}
        if not rows:
            out["note"] = _NO_USAGE_ROWS
        return out

    params = {"agent": agent_name or "", "max_rows": queries.MAX_ROWS}
    sections = _read_each(environment, queries.ACTIVITY, params, token, "agent activity", build)
    return {"agent_name": agent_name or "all", "environments": sections, "limits": list(queries.USAGE_LIMITS)}


_NO_COST_ROWS = (
    "No cost rows came back. That can mean the agent has no billed cost with an agent label in this period, that the "
    "name in billing differs from the agent's name, or that you are not a member of the platform team (only they can "
    "read cost). It does not mean the cost is zero."
)


def get_agent_cost(
    agent_name: str = "",
    days: int = 7,
    group_by: str = "agent",
    environment: str = "",
    credential=None,
) -> dict:
    """What agents cost in money (EUR, net after credits), per agent and environment, from the billing export.

    Results are grouped by environment (dev and prod); every section says which environment it is. Cost that has no
    agent label is shown as `unattributed_shared_agent_infra`. Only members of the platform team can read cost.
    Reads BigQuery as the signed-in user. The result carries `limits`, which must be stated with the numbers.

    CRITICAL: Never use this tool if the user asks about tokens, turns, users or errors (use get_token_usage or
    get_agent_activity), or about feedback. Never convert tokens to money yourself.

    Args:
        agent_name: One agent or service name in snake_case as in billing. Empty for all.
        days: How far back to look, 1 to 90.
        group_by: "agent" (one row per agent, normal case), "day" (per day and agent, for a trend) or "model"
            (per agent and LLM model family).
        environment: Leave empty for both dev and prod (normal case). Only set "dev" or "prod" to read one.

    Returns:
        {"environments": {"dev": {environment, rows: [{agent_name, net_cost_eur, gross_cost_eur, credits_eur, plus
        is_attributed_agent and last_cost_day, day or model}], total_net_cost_eur}, "prod": {...}},
        "total_net_cost_eur": float, "currency": "EUR", "limits": [str]}. A section can hold an error instead.
    """
    if agent_name and not queries.valid_agent_name(agent_name):
        return _bad(_BAD_AGENT)
    if not queries.valid_cost_group_by(group_by):
        return _bad("group_by must be one of: " + ", ".join(queries.COST_GROUP_BY))
    if queries.environments_for(environment) is None:
        return _bad(_BAD_ENVIRONMENT)
    days = queries.clamp(days, 1, queries.MAX_DAYS, 7)
    token, auth_error = _user_token(credential)
    if auth_error:
        return auth_error

    def build(rows):
        out = {
            "rows": _jsonable(rows),
            "total_net_cost_eur": round(sum(float(r.get("net_cost_eur") or 0) for r in rows), 2),
        }
        if len(rows) >= queries.MAX_ROWS:
            out["note"] = f"Showing the first {queries.MAX_ROWS} rows; there may be more in this period."
        if not rows:
            out["note"] = _NO_COST_ROWS
        return out

    params = {"agent": agent_name or "", "days": days, "max_rows": queries.MAX_ROWS}
    sections = _read_each(
        environment, queries.COST_BY_GROUP[group_by], params, token, "cost", build, project=queries.FINOPS_PROJECT
    )
    return {
        "agent_name": agent_name or "all",
        "days": days,
        "group_by": group_by,
        "currency": "EUR",
        "environments": sections,
        "total_net_cost_eur": round(sum(s.get("total_net_cost_eur", 0) for s in sections.values()), 2),
        "limits": list(queries.COST_LIMITS),
    }


def _without_credential(fn):
    """The same tool for a local run: ADK must not offer `credential` to the model."""

    @functools.wraps(fn)
    def local(*args, **kwargs):
        return fn(*args, credential=LOCAL_RUN, **kwargs)

    sig = inspect.signature(fn)
    local.__signature__ = sig.replace(parameters=[p for p in sig.parameters.values() if p.name != "credential"])
    return local


_TOOLS = (
    get_feedback_overview,
    get_feedback_summary,
    get_feedback_comments,
    get_token_usage,
    get_agent_activity,
    get_agent_cost,
)

# Deployed in Gemini Enterprise: the user's token is injected as `credential` (AuthenticationRequired without it).
USER_TOOLS = [ge_authorized_tool(fn) for fn in _TOOLS]
# Local run and eval (ADK_LOCAL_DEV=1): the developer's or the pipeline's own credentials.
LOCAL_TOOLS = [_without_credential(fn) for fn in _TOOLS]
