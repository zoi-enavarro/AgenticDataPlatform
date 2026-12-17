---
type: ArchitectureDecision
title: "ADR-011: Standard Agent Feedback and Telemetry"
status: stable
---

# ADR-011: Standard Agent Feedback and Telemetry

## Status
Accepted - 2026-10

## Deciders
Nithin Kumara Narayanaswamy Teekaramanaa, Emerson Navarro, Oliver Annau, Daniel Rauser (author)

## Category
Architecture & Governance / Agent Platform / Telemetry

## Context

The OKF governance policy [User Interaction Tracking and Adoption Metrics](../02-architecture/concepts/user-interaction-tracking.md) requires GDPR-compliant, pseudonymized telemetry for every agent interaction, stored in BigQuery, to measure agent efficacy, platform adoption and Gemini Enterprise license use. Today no agent collects interaction telemetry or user feedback.

Forces shaping the decision:

1. **Every pro-code agent needs the same capability**: Implementing telemetry per agent leads to divergent schemas and gaps. The capability must be one shared component with one schema.
2. **Business testers already use dev**: The legal testers work against the dev environment (see [ADR-009](ADR-009-agent-platform-environments-isolation-and-promotion.md)), so dev feedback is real feedback from the first day and must meet the same privacy standard as prod.
3. **Egress is restricted**: Agents run with a registry egress allowlist (and, once re-attached, behind the Agent Gateway). `logging.googleapis.com` is already in the baseline allowlist; BigQuery and Secret Manager endpoints are not required by agents today.
4. **Feedback must never break a user turn**: Telemetry is secondary to the user's task.
5. **Gemini Enterprise native feedback is unverified**: Gemini Enterprise shows thumbs up / down, but it is not verified whether per-agent feedback for custom agents can be exported (open point O2).
6. **Department code unavailable**: The OKF concept lists a department code; it is not available from the ADK context today.

## Decision

### 1. Shared Library `libs/sgb_agent_monitoring`

Every pro-code agent in `sgb-dp-agents` uses the library with one call:

```python
root_agent = with_feedback(root_agent, agent_name="sgb_contract_agent", agent_version="0.1.0")
```

It adds:

- **`FeedbackPlugin`** (ADK plugin, `BasePlugin`): Emits one `agent_interaction` event per turn with `schema_version`, agent name, agent version, environment, `session_hash`, `user_hash`, timestamp, latency, tool calls (name, success, duration), input and output tokens, model and error flag. No prompt or response content.
- **`submit_feedback` tool**: `rating` (`positive` | `negative` | `neutral`), `category` (`wrong_answer` | `missing_info` | `formatting` | `slow` | `other`), `comment` (PII-scrubbed, maximum 1000 characters). Emits an `agent_feedback` event.
- **In-chat `/feedback` command**: A `before_model_callback` answers `/feedback` itself, asks what went wrong and stores the next user message as the comment of an `agent_feedback` event. The user does not choose a rating or category, so this path always stores the defaults `neutral` and `other`; real ratings and categories only come from `submit_feedback`.
- **Instruction snippet** (in the starter template `agent.md`): Call `submit_feedback` only when the user themselves says, in their own words, that they are satisfied or frustrated with the answer. Never call it to rate the agent's own work, after a routine task, or ask the user to rate.

The library contains no business logic; it only records events.

### 2. Event Schema

Log name `sgb-agent-feedback`; each entry is a structured Cloud Logging entry with `jsonPayload`:

```json
{
  "schema_version": 1,
  "event_type": "agent_interaction | agent_feedback",
  "event_id": "uuid4",
  "event_time": "RFC3339 UTC",
  "agent_name": "sgb_contract_agent",
  "agent_version": "0.1.0",
  "environment": "dev",
  "session_hash": "hex(hmac_sha256(salt, session_id))",
  "user_hash": "hex(hmac_sha256(salt, user_id))",
  "interaction": {
    "latency_ms": 0,
    "model": "<model id>",
    "input_tokens": 0,
    "output_tokens": 0,
    "error": false,
    "tool_calls": [{"name": "str", "success": true, "duration_ms": 0}]
  },
  "feedback": {
    "rating": "positive | negative | neutral",
    "category": "wrong_answer | missing_info | formatting | slow | other",
    "comment": "str, PII-scrubbed, max 1000 chars"
  }
}
```

`interaction` is present only for `agent_interaction`, `feedback` only for `agent_feedback`. Schema changes increment `schema_version`.

### 3. Privacy

- **Pseudonymization**: `user_hash = HMAC-SHA256(salt, adk_user_id)`; `session_hash` is derived the same way from the session identifier.
- **Salt handling**: The salt is stored in Secret Manager (`sgb-agent-feedback-salt`, dependency D6) and injected as a deploy-time secret environment variable (`SGB_FEEDBACK_SALT`). There is no runtime Secret Manager call and no extra egress allowlist entry. Rotation requires a redeploy.
- **No content capture**: `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` is set to `false`. Prompt and response text never enter an event.
- **Comment scrubbing**: Free-text comments pass through `scrub_pii` before emission and are truncated to 1000 characters.
- **Department code**: Omitted until it is available from the ADK context.

### 4. Dual-Tier Telemetry Architecture

To reconcile operational monitoring with deep offline model evaluation without incurring unsustainable Cloud Logging ingestion costs:

```mermaid
flowchart TD
  subgraph RUNTIME["Agent Runtime (Vertex AI Reasoning Engine)"]
    AG["ADK Agent"]
    FP["FeedbackPlugin (Operational)"]
    CO["Completions Offloader (Non-Prod Eval)"]
    AG --> FP
    AG --> CO
  end

  subgraph TIER1["Tier 1: Operational Event Stream (All Environments)"]
    FP -->|"structured entry (no prompt text)"| CL["Cloud Logging: sgb-agent-feedback"]
    CL -->|"log sink"| DS["BigQuery: agent_feedback.sgb_agent_feedback<br/>EU, partitioned, 90-day retention"]
    DS --> V1["v_interactions"]
    DS --> V2["v_feedback"]
  end

  subgraph TIER2["Tier 2: Full Completions Offload (Dev / Canary Eval)"]
    CO -->|"asynchronous JSONL dump"| GCS["Cloud Storage: gs://ssg-prj-agents-dev-completions"]
    GCS -->|"BigQuery External Table"| EXT["BigQuery: ext_completions"]
    EXT --> VCOMP["v_completions (joined on trace_id)"]
  end

  V1 --> USR["named agent developers (feedback_readers), rows filtered per agent"]
  V2 --> USR
  VCOMP --> USR
```

- **Tier 1: Lightweight Operational Metadata via Cloud Logging (All Environments)**:
  - Structured Cloud Logging entries to log name `sgb-agent-feedback`. Fire-and-forget: exceptions are caught and logged as warnings; feedback never fails a user turn. `SGB_FEEDBACK_DISABLED=true` disables emission for local tests.
  - BigQuery dataset `agent_feedback` in `ssg-prj-agents-<env>`, location `EU`, default partition expiration 90 days.
  - `google_logging_project_sink` filtered on the log name, with partitioned tables, writing every agent's events to one table. The sink writer identity receives `roles/bigquery.dataEditor` on this dataset only.
  - Standard operational views: `v_interactions` and `v_feedback`, both carrying `agent_name`.
  - Read access follows the named-user model (ADR-014): each agent declares `feedback_readers` in `agent.yaml`, a list of named `@sgb-smit.group` users (no groups). The pipeline turns each list into a BigQuery row access policy on the one feedback table `agent_feedback.sgb_agent_feedback` (`jsonPayload.agent_name = '<agent>'`) granted to exactly those users, and grants them `roles/bigquery.dataViewer` on the two views and on that table itself. The views are not authorized views, so they run as the reader: BigQuery checks the reader's access to the table too (a row access policy filters rows but grants no read permission), and the policies decide which rows are visible. An agent without `feedback_readers` has no readers; nobody gets dataset-level read.
  - **How it is applied**: the sink, the dataset settings, the policies and the grants are created by the Azure DevOps pipeline `sgb-dp-agents-infra` (`pipelines/infra.yml`, root `infra/`, `infra/environments/<env>.tfvars`), never from a laptop. Prod is applied behind the approval of `agentic-apps-prod`.
  - **Two-step first apply per environment**: the sink creates the table `agent_feedback.sgb_agent_feedback` only when the first event arrives, and BigQuery cannot define views or row access policies on a missing table. The first apply runs with `feedback_table_ready = false` and creates the sink, the dataset settings and the sink writer access. After one feedback event exists, a small change sets `feedback_table_ready = true` and the next apply adopts the views, creates one row access policy per agent and the reader grants.
  - **New agents**: the list of agents is read from `agents/*/agent.yaml`, so no Terraform change is needed for a new agent. `infra.yml` is triggered by changes under `infra/**` and by itself only, so a new agent or a changed `feedback_readers` list takes effect with the next run of `sgb-dp-agents-infra` (run it by hand after the agent is merged).

- **Tier 2: Full Completions Offload to Cloud Storage & BigQuery External View (Dev / Canary)**:
  - For offline evaluation, model tuning, and prompt debugging, reasoning engines in non-prod environments offload complete turn payloads (system prompt, input messages, tool invocations, and raw outputs) to Cloud Storage (`gs://ssg-prj-agents-dev-completions/agent_completions/dt=YYYY-MM-DD/*.jsonl`).
  - BigQuery provides an External Table over this prefix (`ext_completions`), joined with `agent_feedback.sgb_agent_feedback` via `trace_id` in a deduplication view (`v_completions`).
  - This prevents high Cloud Logging streaming fees for large multi-turn conversational payloads while enabling automated ADK evaluation and prompt analysis.

### 5. Enforcement and Rollout

- **Starter template**: `templates/agent-starter` includes `with_feedback`.
- **Pipeline gate**: `agent.yml` runs a shared test that fails if the root agent has no `FeedbackPlugin`. The same test is step 1 of the dev to prod promotion gate in ADR-009.
- **Rollout order**: Library -> canary engine -> rows verified in BigQuery -> live legal redeploy via the `legal-live` approval -> default for all agents.
- **Gemini Enterprise native feedback**: During implementation it is verified whether per-agent thumbs up / down for custom agents is exportable (O2). If so, it is joined as a second source. The design does not depend on it.

### 6. Testing

| Layer | Checks |
| :--- | :--- |
| Library | Deterministic hashing; no content leakage (a canary string injected into prompts must never appear in any payload); emission failure does not raise |
| Terraform | fmt, validate, Checkov for `feedback-sink`; dataset location `EU` and partition expiration asserted in `terraform test` |
| Integration | Canary end to end: `submit_feedback` call, row visible in BigQuery within 5 minutes |
| Legal regression | Existing agent test suite; two-step live acceptance (Agent Runtime Playground, then Gemini Enterprise) after the live redeploy |

### 7. GDPR Alignment with OKF User Interaction Tracking

| OKF requirement | This decision | Status |
| :--- | :--- | :--- |
| Hash user ID: `SHA-256(email + salt)` | `HMAC-SHA256(salt, adk_user_id)` | Refinement: HMAC is the keyed construction for salted pseudonymization and avoids length-extension and concatenation ambiguity; the ADK user identifier is used because the email is not guaranteed in the ADK context. OKF concept to be aligned |
| Salt rotation managed via Secret Manager | Salt in Secret Manager, injected at deploy time; rotation by redeploy | Compliant. Rotation breaks linkability of hashes across rotation periods, which is intended |
| PII scrubbing (names, phone numbers) | `scrub_pii` on comments; no prompt or response content captured at all | Compliant, stricter than required |
| Strip session auth tokens | No tokens or headers in payloads; session identifier only as HMAC | Compliant |
| Zero plaintext PII in analytics tables | No email, name or IP address in any event | Compliant |
| Retention: 90-day partition TTL | Default partition expiration 90 days on `agent_feedback` | Compliant |
| Timestamp (UTC) and department code | `event_time` in UTC; department code omitted | Partial: department code unavailable in ADK context |
| Tool invocation success / failure, latency, token usage | `interaction.tool_calls`, `latency_ms`, `input_tokens`, `output_tokens`, `model` | Compliant |
| User rating (thumbs up / down) | `rating` with `positive`, `negative`, `neutral` plus `category` | Compliant, superset |
| Adoption dashboards in Data Studio | Views `v_interactions`, `v_feedback` as the source | Dashboard is a follow-up |

## Alternatives Considered

### Alternative 1: Direct BigQuery Writes from the Agent
- **Advantages**: No log sink; rows land in the final table immediately; full control over table schema.
- **Disadvantages**: Every agent identity needs BigQuery write permissions and an egress allowlist entry for BigQuery endpoints. Write latency and errors enter the user turn unless an asynchronous buffer is built into every agent. Schema evolution is coupled to agent deployments, and a new client library dependency is added to every agent.
- **Rejection Rationale**: Cloud Logging is already allowed in the egress baseline, decouples the user turn from storage, and moves permissions to one sink writer identity.

### Alternative 2: Gemini Enterprise Native Feedback Only
- **Advantages**: No code in agents; feedback UI already exists for users.
- **Disadvantages**: Export of per-agent feedback for custom agents is unverified. It provides no tool-level telemetry, no latency or token data and no feedback category, and does not cover access paths outside Gemini Enterprise (Agent Runtime Playground, API). Schema and retention are controlled by the product, not by the platform.
- **Rejection Rationale**: Does not satisfy the OKF metric set. Retained as an optional second source if export is possible.

## Consequences

### Positive
- **One schema for all agents**: Adoption, efficacy, latency and FinOps metrics are comparable across agents from the first release.
- **Privacy by construction**: No content capture, keyed pseudonymization, 90-day retention and read access limited to the named developers of each agent.
- **No impact on user turns**: Fire-and-forget emission; storage failures surface as warnings only.
- **Minimal permissions**: Agents need no BigQuery or Secret Manager access at runtime.

### Negative
- **Redeploy for rotation**: Salt rotation requires redeploying every agent.
- **Missing dimension**: Department-level adoption metrics are unavailable until a department code can be obtained.
- **Soft enforcement outside the pipeline**: Agents deployed outside `agent.yml` bypass the feedback-installed test.
- **Legal redeploy required**: Enabling feedback on the live legal agent needs one approved redeploy of the protected engine.

### Neutral
- Logging ingestion and BigQuery storage costs are small at current volumes and are attributed through the FinOps labels on the sink and dataset.
- The legal basis and information duty for processing pseudonymized interaction data are not decided by this ADR; confirmation by SGB data protection is recommended before phase 1.

## Compliance with Platform Standards

| Source | Rule | How this decision complies |
| :--- | :--- | :--- |
| `architect-governance` | BigQuery in `EU` | Dataset `agent_feedback` in `EU` |
| `architect-governance` | Google-native only | Cloud Logging, log sink, BigQuery, Secret Manager |
| `architect-governance` | IAM only to named users, no groups (ADR-014) | View access only for the named `feedback_readers` of each agent, rows limited by row access policy |
| `architect-governance` | Zero static keys | Salt injected as secret environment variable; no keys |
| `analytics-engineer` guardrail 3 | Agents are thin orchestrators | Library records events only; no business logic |
| `infra-engineer` | Mandatory FinOps labels | Sink and dataset carry `environment`, `managed_by`, `cost_center`, `team` |
| OKF `user-interaction-tracking` | GDPR-compliant pseudonymized telemetry | See Decision 7 |

## Addendum (2026-12-02, AB#56906): library renamed to `sgb_agent_monitoring`

The library also carries FinOps telemetry (billing labels, completions), so the Python package `sgb_agent_feedback` is now `sgb_agent_monitoring` and the distribution `sgb-agent-feedback` is now `sgb-agent-monitoring` (`libs/sgb_agent_monitoring` in `sgb-dp-agents`). Only the code name changed. The runtime names of this ADR stay as decided: log name `sgb-agent-feedback`, the log sink, dataset `agent_feedback`, table `agent_feedback.sgb_agent_feedback`, secret `sgb-agent-feedback-salt`, the `feedback-sink` Terraform module and the public API (`with_feedback`). The pipeline check accepts both import names during the transition (legacy `sgb_agent_feedback` compatibility in `sgb-dp-pipeline-templates` is removed in a later release once all agent branches have migrated).

## Related Decisions

- **[ADR-009](ADR-009-agent-platform-environments-isolation-and-promotion.md)**: The feedback-installed test is part of the dev to prod promotion gate.
- **[ADR-010](ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md)**: Defines the library location, the `feedback-sink` module and the `agent.yml` pipeline that enforces the test.
- **[ADR-005](ADR-005-central-finops-dashboard-via-bigquery-billing-export.md)**: Token usage per agent complements billing-based cost attribution.
- **[ADR-006](ADR-006-pragmatic-greenfield-governance-and-access-control.md)**: Read access follows the named-user access model of ADR-014 (supersedes the group-based wording of ADR-006 for this telemetry).

## Addendum (2026-12, `AB#57242`)
- `/feedback` FSM (`fsm.py`) displays a GDPR pseudonymization notice and supports `/cancel`.
- `templates/agent/` replaces `templates/agent-starter`; `pipelines/agent-delivery.yml` replaces `agent.yml`; non-prod Tier 2 completions offload replaces `Dev / Canary` (`ADR-022`); department-code omission is aligned in [user-interaction-tracking.md](../02-architecture/concepts/user-interaction-tracking.md).
