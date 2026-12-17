# Agent Health Agent — Spec

One page.

| | |
|---|---|
| **Agent** | `agent_health_agent` |
| **Business owner** | Omar Safi (platform pilot) |
| **Business units** | none (internal developer tool) |
| **Engineering owner** | Omar Safi |
| **Status** | Approved on the design note by Omar Safi, 2026-10-20 (no separate spec interview) |
| **Approved by / date** | Omar Safi / 2026-10-20 |

## 1. Problem

Developers do not know how users rate the agents without writing BigQuery queries. They need to ask in chat how much
feedback there is, how it splits into positive, neutral and negative, and how one agent is doing. Health probing (does
the agent still answer) is a separate, later step and is not part of this agent yet.

## 2. Users and entry point

Developers of SGB agents, in the Gemini Enterprise dev app. Access is the named `listing_users` of the dev slot (no
groups). The agent reads feedback of dev and prod (a deliberate exception to dev->dev / prod->prod, AB#55903: read-only,
as the signed-in user, each environment in its own project, no extra identity). What a user sees is limited again by the feedback row access policies: only the agents they are named
`feedback_readers` of. They start with a question such as "how many feedbacks do we have?". When they ask about one agent without a narrow question, the agent answers with the full picture: feedback and themes, usage, users and activity, and cost, per environment. Cost is read from the FinOps view in the data project as the signed-in user, so only platform-team members get cost rows (a second deliberate exception to dev->dev / prod->prod: prod cost is billed data held in data-dev, read-only).

## 3. Output

A short answer in the user's language (German or English), quoting the stored counts and times exactly.

## 4. Decisions made in code

| Decision | Rule | Source of the values | Owner of the values |
|----------|------|----------------------|---------------------|
| Output language | Requested language if supported, else default | `agent_health_agent/knowledge/output_languages.yaml` | Omar Safi |
| Which SQL runs | Three fixed, parameterised, read-only queries on `agent_feedback.v_feedback`; the model never writes SQL | `agent_health_agent/rules/queries.py` | Omar Safi |
| Valid agent name, environment, time window | snake_case name; `dev` and `prod` (both read by default, each in its own project, labelled in every result); days 1 to 90 (clamped) | `agent_health_agent/rules/queries.py` | Omar Safi |
| What feedback data is readable | Counts per agent, day, rating and category, and the comment text (day, rating, category, comment); never `user_hash`, `session_hash` or `event_id`, and never the exact time (unit test) | `agent_health_agent/rules/queries.py` | Omar Safi |
| Usage numbers | Four fixed, parameterised, read-only queries on `agent_feedback.agent_token_usage` and `agent_active_users`; grouping (`agent`, `day`, `model`) picked from a fixed list; counts only, no user, session or event id; the known limits (no reasoning tokens, no MCP-side tool calls, 90 days, UTC, tokens only) are returned by the tool with every result | `agent_health_agent/rules/queries.py` | Omar Safi |
| Cost numbers | Three fixed, parameterised, read-only queries on `serving.finops_agent_costs` in the data project (`ssg-prj-data-dev`, built on the billing export, AB#56054); one query per environment, filtered to the last 1 to 90 days; grouping (`agent`, `day`, `model`) picked from a fixed list; net cost after credits in EUR; shared cost without an agent label stays its own line; the known limits are returned by the tool with every result | `agent_health_agent/rules/queries.py` | Omar Safi |
| FinOps billing attribution | Vertex AI inference calls carry billing labels (`adk_agent_name`, `environment`, `workload` across `development`, `evaluation`, `production`, `team`, `cost_center`) attached via `sgb_agent_monitoring.with_feedback` before every model call; `adk eval` invocations set `workload=evaluation` and `adk_agent_name=agent_health_agent_eval` via `configure_eval_finops_env` | `agent_health_agent/agent.py`, `.env.example`, `deploy/{dev,prod}.env` | Omar Safi |
| Which agents a user sees | Row access policy per agent on the shared table, from `feedback_readers` in each `agent.yaml` | `infra/terraform/modules/feedback-sink` | Omar Safi |

## 5. Judgement left to the model

Phrasing and summarising the tool results. Never causes and never a verdict on quality: it only reports what the
tools return.

## 6. Tools

| Type | Name | Why | Data it touches |
|------|------|-----|-----------------|
| own | `select_output_language` | Answer language | none |
| own | `get_feedback_overview` | Feedback totals and rating split per agent | `agent_feedback.v_feedback`, aggregates only (read) |
| own | `get_feedback_summary` | Feedback counts of one agent per day, rating and category | `agent_feedback.v_feedback`, aggregates only (read) |
| own | `get_token_usage` | Tokens (input, output, total), turns, tool calls and errors per agent and environment, by agent, day or model | `agent_feedback.agent_token_usage`, aggregates only (read) |
| own | `get_agent_activity` | Unique users (1, 7, 30 days, all time) and last activity per agent and environment | `agent_feedback.agent_active_users`, counts only (read) |
| own | `get_agent_cost` | Cost in EUR (net after credits, gross, credits) per agent and environment, by agent, day or LLM model family | `serving.finops_agent_costs` in `ssg-prj-data-dev`, aggregates only (read), as the signed-in user; limited to the platform team by the view's own row filter |
| own | `get_feedback_comments` | Comment text of one agent for themes and insights, no author | `agent_feedback.v_feedback`: day, rating, category, comment (read) |

Deliberate exception to the repo's "BigQuery only through a Data Agent" rule: fixed queries inside own tools, no
model-written SQL. Recorded here in this spec; a Data Agent can replace it later. The queries run as the signed-in user
(Gemini Enterprise OAuth token, ADR-016), never as the engine's identity.

## 7. Data and privacy

Reads pseudonymised feedback: counts and comment text. Writes nothing. Who wrote it stays hidden: no `user_hash`,
`session_hash`, event id or exact time is read, by design and by test. Comments are read as typed (the writer removes
emails and long digit runs only), so a comment may name a person; the agent shows it as data and never uses it to say
who the author is. Readers are only the named `feedback_readers` of each agent.

## 8. Quality

Eval cases in `tests/eval/`: overview of all feedback; counts of one agent; comments and themes of one agent; refuses "who gave it";
does not claim anything about whether an agent is up; token usage per agent, daily trend of one agent, users and last activity, cost per agent and environment, cost trend, and a full-picture question about one agent that calls every tool. The first case is a simple single-turn question.

## 9. Out of scope

Other environments than dev and prod. Health probing of agents and alerting (planned as a separate
scheduled job, not part of this agent). Correctness, tool-use or groundedness checks (T28). Per-user feedback detail.