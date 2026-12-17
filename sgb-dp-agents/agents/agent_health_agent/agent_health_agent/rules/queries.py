"""The only SQL this agent runs: fixed, parameterised, read-only. The model never writes SQL.

All queries read the serving view `agent_feedback.v_feedback` as the signed-in user. The view sits on the one shared
feedback table, where a row access policy per agent limits each reader to the agents they are `feedback_readers` of
(ADR-011). The agent runs each query once per environment, in that environment's project
(`PROJECTS`), with the user's own token, and labels every result with its environment. So the same question gives two developers different rows, and a developer who reads
no agent gets none.

The counts queries select aggregates only. The comments query returns the text people typed (day, rating, category,
comment) so developers can read and analyse it, but never who wrote it: `user_hash`, `session_hash` and `event_id`
must never appear in any query here (a unit test enforces it), and the comments query returns the day, not the exact time. A comment is
read as typed (the writer already removes emails and long digit runs), so a comment can still name a person: the
agent shows it as data and never uses it to say who the author is.
"""

from __future__ import annotations

import re

PRIVATE_COLUMNS = ("user_hash", "session_hash", "event_id")
RATINGS = ("positive", "neutral", "negative")
CATEGORIES = ("wrong_answer", "missing_info", "formatting", "slow", "other")
MAX_COMMENTS = 200
AGENT_NAME = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")
# One agent reads both environments (decision in AB#55903; an exception to dev->dev / prod->prod, read-only, as the
# signed-in user). Each environment's feedback lives in that environment's own project.
PROJECTS = {"dev": "ssg-prj-agents-dev", "prod": "ssg-prj-agents-prod"}
ENVIRONMENTS = tuple(PROJECTS)
ALL = "all"
MAX_DAYS = 90

# `feedback` is a JSON string in the view; the counts queries read only rating and category.
OVERVIEW = """
SELECT agent_name,
       COUNT(*) AS total,
       COUNTIF(JSON_VALUE(feedback, '$.rating') = 'positive') AS positive,
       COUNTIF(JSON_VALUE(feedback, '$.rating') = 'neutral') AS neutral,
       COUNTIF(JSON_VALUE(feedback, '$.rating') = 'negative') AS negative,
       MAX(SAFE.TIMESTAMP(event_time)) AS last_feedback_at
FROM `{project}.agent_feedback.v_feedback`
WHERE environment = @env
  AND SAFE.TIMESTAMP(event_time) >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL @days DAY)
GROUP BY agent_name
ORDER BY total DESC, agent_name
"""

FEEDBACK = """
SELECT DATE(SAFE.TIMESTAMP(event_time)) AS day, JSON_VALUE(feedback, '$.rating') AS rating,
       JSON_VALUE(feedback, '$.category') AS category, COUNT(*) AS n
FROM `{project}.agent_feedback.v_feedback`
WHERE agent_name = @agent AND environment = @env
  AND SAFE.TIMESTAMP(event_time) >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL @days DAY)
GROUP BY day, rating, category
ORDER BY day DESC
"""

# Empty @rating / @category mean "any". Newest first; only the day is returned, not the exact time.
COMMENTS = """
SELECT DATE(SAFE.TIMESTAMP(event_time)) AS day, JSON_VALUE(feedback, '$.rating') AS rating,
       JSON_VALUE(feedback, '$.category') AS category, JSON_VALUE(feedback, '$.comment') AS comment
FROM `{project}.agent_feedback.v_feedback`
WHERE agent_name = @agent AND environment = @env
  AND SAFE.TIMESTAMP(event_time) >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL @days DAY)
  AND (@rating = '' OR JSON_VALUE(feedback, '$.rating') = @rating)
  AND (@category = '' OR JSON_VALUE(feedback, '$.category') = @category)
  AND COALESCE(JSON_VALUE(feedback, '$.comment'), '') != ''
ORDER BY SAFE.TIMESTAMP(event_time) DESC
LIMIT @max_rows
"""

ALL_QUERIES = {"overview": OVERVIEW, "feedback": FEEDBACK, "comments": COMMENTS}

# --- Usage: tokens, turns, tool calls, errors, activity (AB#56018) -------------------------------------------------
# Read from the two reporting views on `v_interactions`. They run as the reader, so the same row access policies
# apply: a user only sees the agents they are `feedback_readers` of. The views hold counts only, and these queries
# never name user, session or event ids. Tokens only, no cost.
GROUP_BY = ("agent", "day", "model")
MAX_ROWS = 200
# Returned with every usage result, so the answer states them (the model does not have to remember them).
USAGE_LIMITS = (
    "Output tokens do not include reasoning (thinking) tokens.",
    "Tool calls made inside MCP servers are not in this data, only the agent's own tool calls.",
    "Data is kept for 90 days; days are UTC dates.",
    "Tokens only: money is a separate tool (get_agent_cost).",
)

# Same measures in every grouping. Sums over days are exact; the average latency is weighted by turns.
_MEASURES = """COALESCE(SUM(turns), 0) AS turns,
       COALESCE(SUM(input_tokens), 0) AS input_tokens,
       COALESCE(SUM(output_tokens), 0) AS output_tokens,
       COALESCE(SUM(input_tokens), 0) + COALESCE(SUM(output_tokens), 0) AS total_tokens,
       COALESCE(SUM(tool_calls), 0) AS tool_calls,
       COALESCE(SUM(tool_call_failures), 0) AS tool_call_failures,
       COALESCE(SUM(errors), 0) AS errors,
       ROUND(SAFE_DIVIDE(SUM(avg_latency_ms * turns), SUM(turns))) AS avg_latency_ms"""
_WINDOW = """FROM `{project}.agent_feedback.agent_token_usage`
WHERE environment = @env
  AND (@agent = '' OR agent_name = @agent)
  AND day >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL @days DAY)"""

USAGE_BY_AGENT = f"""
SELECT agent_name,
       {_MEASURES},
       MAX(day) AS last_day
{_WINDOW}
GROUP BY agent_name
ORDER BY total_tokens DESC, agent_name
LIMIT @max_rows
"""

USAGE_BY_DAY = f"""
SELECT day, agent_name,
       {_MEASURES}
{_WINDOW}
GROUP BY day, agent_name
ORDER BY day DESC, total_tokens DESC, agent_name
LIMIT @max_rows
"""

USAGE_BY_MODEL = f"""
SELECT agent_name, model,
       {_MEASURES}
{_WINDOW}
GROUP BY agent_name, model
ORDER BY total_tokens DESC, agent_name, model
LIMIT @max_rows
"""

# Distinct users cannot be added up over days, so they come from this view, per agent, over fixed windows.
ACTIVITY = """
SELECT agent_name, users_1d, users_7d, users_30d, users_all_time,
       last_event, hours_since_last_event
FROM `{project}.agent_feedback.agent_active_users`
WHERE environment = @env
  AND (@agent = '' OR agent_name = @agent)
ORDER BY last_event DESC, agent_name
LIMIT @max_rows
"""

USAGE_BY_GROUP = {"agent": USAGE_BY_AGENT, "day": USAGE_BY_DAY, "model": USAGE_BY_MODEL}
USAGE_QUERIES = {"usage_by_agent": USAGE_BY_AGENT, "usage_by_day": USAGE_BY_DAY, "usage_by_model": USAGE_BY_MODEL, "activity": ACTIVITY}

# --- Cost per agent and environment (AB#56018) ---------------------------------------------------------------------
# Read from the FinOps serving view built on the billing export (sgb-dp-data-modelling, AB#56054). The view lives in the
# data project and is limited to the platform team by its own row filter on the caller's identity, so the queries run as
# the signed-in user in that project: someone outside the platform team gets no rows, never someone else's data.
# The view carries the environment of the billing project; one query per environment, like the other tools.
FINOPS_PROJECT = "ssg-prj-data-dev"
COST_GROUP_BY = ("agent", "day", "model")
# Returned with every cost result, so the answer states them.
COST_LIMITS = (
    "Cost is net after credits, in EUR, from the Google Cloud billing export; it can lag by one to two days.",
    "Cost without an agent label is shown as unattributed_shared_agent_infra (is_attributed_agent false): it is shared "
    "agent infrastructure, not one agent.",
    "Only agents and services with a billing label appear; the name in billing can differ from the agent's folder name.",
    "Only members of the platform team can read cost: an empty result can mean no access, not zero cost.",
)

_COST_MEASURES = """ROUND(SUM(net_cost_eur), 2) AS net_cost_eur,
       ROUND(SUM(gross_cost_eur), 2) AS gross_cost_eur,
       ROUND(SUM(credits_amount_eur), 2) AS credits_eur"""
_COST_WINDOW = """FROM `{project}.serving.finops_agent_costs`
WHERE environment = @env
  AND usage_date >= DATE_SUB(CURRENT_DATE('Europe/Berlin'), INTERVAL @days DAY)
  AND (@agent = '' OR agent_or_service_name = @agent)"""

COST_BY_AGENT = f"""
SELECT agent_or_service_name AS agent_name,
       LOGICAL_OR(is_attributed_agent) AS is_attributed_agent,
       {_COST_MEASURES},
       MAX(IF(net_cost_eur != 0, usage_date, NULL)) AS last_cost_day
{_COST_WINDOW}
GROUP BY agent_name
ORDER BY net_cost_eur DESC, agent_name
LIMIT @max_rows
"""

COST_BY_DAY = f"""
SELECT usage_date AS day, agent_or_service_name AS agent_name,
       {_COST_MEASURES}
{_COST_WINDOW}
GROUP BY day, agent_name
ORDER BY day DESC, net_cost_eur DESC, agent_name
LIMIT @max_rows
"""

COST_BY_MODEL = f"""
SELECT agent_or_service_name AS agent_name, COALESCE(llm_model_family, 'not an LLM cost') AS model,
       {_COST_MEASURES}
{_COST_WINDOW}
GROUP BY agent_name, model
ORDER BY net_cost_eur DESC, agent_name, model
LIMIT @max_rows
"""

COST_BY_GROUP = {"agent": COST_BY_AGENT, "day": COST_BY_DAY, "model": COST_BY_MODEL}
COST_QUERIES = {"cost_by_agent": COST_BY_AGENT, "cost_by_day": COST_BY_DAY, "cost_by_model": COST_BY_MODEL}


def valid_agent_name(name: str) -> bool:
    return isinstance(name, str) and bool(AGENT_NAME.match(name)) and len(name) <= 60


def valid_group_by(value: str) -> bool:
    return value in GROUP_BY


def valid_cost_group_by(value: str) -> bool:
    return value in COST_GROUP_BY


def valid_environment(env: str) -> bool:
    return env in ENVIRONMENTS


def environments_for(choice: str) -> tuple[str, ...] | None:
    """The environments to read for what was asked: "all" (or empty) is both; None when it is not a known choice."""
    choice = (choice or ALL).strip().lower()
    if choice == ALL:
        return ENVIRONMENTS
    return (choice,) if valid_environment(choice) else None


def clamp(value, low: int, high: int, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))
