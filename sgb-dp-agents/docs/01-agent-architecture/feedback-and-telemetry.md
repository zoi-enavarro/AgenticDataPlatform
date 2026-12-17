---
type: TechnicalConcept
title: "Agent Feedback and Telemetry (ADR-011)"
status: stable
---

# Agent Feedback and Telemetry (ADR-011)

## 1. Overview

Every agent created from `templates/agent/` ships with a built-in `/feedback` capability and turn-level telemetry through the shared library `libs/sgb_agent_monitoring`, wired in `templates/agent/{{name}}/agent.py` with `with_feedback(root_agent, ...)`. It is a template default, not something `add-tool` adds. All events go to one shared Cloud Logging log, one BigQuery table and two serving views per environment, as ADR-011 in `sgb-dp-platform` specifies.

The library was called `sgb_agent_feedback` (distribution `sgb-agent-feedback`) until it also took over FinOps telemetry; it is now `sgb_agent_monitoring` (`sgb-agent-monitoring`). Only the Python package and distribution were renamed. The runtime names stay: log name `sgb-agent-feedback`, log sink, BigQuery dataset `agent_feedback`, table `agent_feedback.sgb_agent_feedback`, secret `sgb-agent-feedback-salt` and the Terraform module `feedback-sink`.

## 2. Two Entry Points, One Event Shape

- **Code-level `/feedback` intercept** (`fsm.py`, wired by `wrapper.py:with_feedback` onto the root agent's `before_model_callback`): detects `/feedback` before the model sees the turn, asks the fixed, non-overclaiming question ("What went wrong? Your account is pseudonymized before storage, not anonymous: platform administrators can technically link it back to you. Your next message is recorded as your feedback as typed; type /cancel to stop instead."), stores the next message as the comment, or aborts on `/cancel`. This is guaranteed behavior and not left to model judgment.
- **Model-invoked tool** (`tool.py`, `submit_feedback`): the model calls it when the user says in their own words that they are satisfied or frustrated. It must never record the agent's own work: not a task summary, not "after a completed task", not a self-rating. (In dev the Deal Desk agent once logged its own price-range summaries as neutral feedback because its instruction told it to offer feedback after a completed task; that wording is gone from `FEEDBACK_INSTRUCTION`, the tool docstring and the agent prompts.)
- Both call `emitter.py:emit_feedback_event`, which builds the payload with `schema.py:build_feedback_payload` (ADR-011's JSON shape: `schema_version`, `event_type`, `event_id`, `event_time`, `agent_name`, `agent_version`, `environment`, `session_hash`, `user_hash`, `feedback{rating, category, comment}`), pseudonymizes the session and user hashes with `pseudonymize.py:pseudonymize_hash`, and writes one structured Cloud Logging entry. It is fire-and-forget: any exception is logged as a warning and never raised into the user's turn. `SGB_FEEDBACK_DISABLED=true` turns it into a no-op (local runs, tests, `tasks.py eval`).
- Turn-by-turn operational telemetry (`event_type: "turn"`) comes from `FeedbackPlugin` (`plugin.py`), which hooks `before_run`, `after_run`, `before_tool` and `after_tool`.
- The salt for pseudonymization is the Secret Manager secret `sgb-agent-feedback-salt` (`SGB_FEEDBACK_SALT` as a local/test default).

## 3. One Log, One Table, Row Access per Agent

- One shared log name, `sgb-agent-feedback` (`_LOG_NAME` in `emitter.py`), one log sink, one BigQuery table `agent_feedback.sgb_agent_feedback` (created by the sink on the first event), with `agent_name` inside `jsonPayload`. `tasks.py check` (`_check_feedback_wired`) rejects an agent that sets its own log name. The manifest field `feedback.table` is retired and ignored.
- **Who reads which rows**: the top-level `feedback_readers` list in `agent.yaml` holds named `@sgb-smit.group` emails (no groups; `owner` is free text and drives nothing). The `feedback-sink` Terraform module (`infra/terraform/modules/feedback-sink`) turns each agent's list into a BigQuery row access policy on the one table (`jsonPayload.agent_name = '<agent>'`, grantees `user:<email>`) and grants those users `roles/bigquery.dataViewer` on `v_feedback`, `v_interactions`, the reporting views and the events table. `tasks.py check` validates the list (valid emails, no repeats; absent means `[]`).
- The views are not authorized views: they run as the reader, so BigQuery checks the reader's access to the table too. An agent without readers gets no policy, and once any policy exists, everybody outside all policies sees no rows. Nobody gets dataset-level read.
- **Apply order**: the sink creates the table on the first event, and the views and policies need the table. Apply with `feedback_table_ready = false` (dataset and sink), emit one event, set `feedback_table_ready = true` in the environment's tfvars, apply again. The flag also gates `v_completions` (`completions-storage`), which reads `v_interactions`. Both environments derive the agent list from `agents/*/agent.yaml`. The apply runs in the infra pipeline only. Dev has the flag on since 2026-10-30; prod since 2026-11-10.
- **Prod specifics**: the prod sink `sgb-agent-feedback` existed before Terraform managed it, so `infra/feedback.tf` imports it for `environment == "prod"`. Readers are not granted `roles/bigquery.jobUser`: the pipeline's service account got `403 Policy update access denied` setting it, and readers already run query jobs in both environments. The legacy per-agent sink `sgb-agent-feedback-sgb_contract_agent` in prod is not managed there.

## 4. Serving and Reporting Views

- `v_interactions`, `v_feedback`, `v_completions`: read the one table and take fields from the payload as JSON text (`TO_JSON_STRING(jsonPayload)`), so a field BigQuery typed differently over time cannot break them. `v_feedback.feedback` is JSON text; read it with `JSON_VALUE(feedback, '$.rating')`.
- `agent_token_usage`: per day, environment, agent, version and model: turns, unique users, sessions, input and output tokens, tool calls and failures, average latency, errors. Output tokens exclude reasoning tokens; MCP-side tool events are not in BigQuery; rows expire with the table's 90-day partition expiry.
- `agent_active_users`: per environment and agent: unique users over the last 1, 7 and 30 days and all time, last event, hours since the last event.
- The reporting views store no data (as fresh as the sink) and read `v_interactions`, so the row access policies apply to them.

## 5. Developer Chat over the Feedback View

`agents/agent_health_agent` answers feedback, token-usage and activity questions for developers over these views, as the signed-in user (ADR-016), so each person sees exactly the agents they are a `feedback_readers` entry of, in dev and prod. To let a developer see an agent's feedback, add them to that agent's `feedback_readers`. The agent's design, tools and privacy rules are in `agents/agent_health_agent/docs/spec.md`.

## 6. FinOps Billing Label Attribution

Vertex AI Generative AI inference calls (`generateContent` for input tokens, output tokens, and context caching) record GCP billing labels in GCP Billing Export only when passed in `GenerateContentConfig(labels={...})`.

The `libs/sgb_agent_monitoring` library provides standardized FinOps label generation and automatic wiring via `with_feedback(root_agent, ...)`:
- Standardized GCP billing labels:
  - `adk_agent_name`: canonical agent name (e.g. `sgb_contract_agent`).
  - `environment`: `prod` if `GOOGLE_CLOUD_PROJECT` ends with `-prod`, else `dev`.
  - `workload`: `evaluation` when running in eval/test harnesses (`SGB_WORKLOAD=evaluation` or `SGB_FEEDBACK_DISABLED=true`), `development` in local dev or dev environments, and `production` when deployed in production.
  - `team`: `agent-engineering`.
  - `cost_center`: `sgb-dp`.
- `with_feedback` automatically sets or merges these labels into `root_agent.generate_content_config.labels`, and its composed `before_model_callback` ensures labels are present on all outgoing `llm_request` objects.
- Sub-agents or direct SDK calls outside `root_agent` import `get_finops_labels` directly from `sgb_agent_monitoring`.
- Running `tasks.py eval` automatically sets `SGB_WORKLOAD=evaluation` so that all evaluation runs tag their model calls cleanly in GCP Billing Export.

## 7. Cross-References

- [Authentication and Token Delegation Interface](authentication-and-tokens.md)
- [Architecture Overview](overview.md)
- Agent health agent spec: `agents/agent_health_agent/docs/spec.md`
- ADR-011 in `sgb-dp-platform`
