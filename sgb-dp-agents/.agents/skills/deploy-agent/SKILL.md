---
name: deploy-agent
description: Phase 6 of building an agent - deploy it to Vertex AI Agent Engine (Agent Runtime) in ssg-prj-agents-dev with tasks.py deploy, register in Agent Registry, then register it in the Gemini Enterprise dev app in ssg-prj-agent-apps-prod and share it with its user group with tasks.py publish. Documents the Dev -> Prod promotion pipeline and quality gates. Not for manual prod deploy, which executes via CI/CD.
---

# Phase 6 — Deploy to dev and publish in Gemini Enterprise

Where things go is fixed by the platform, not chosen per agent:

| What | Where (Dev) | Where (Prod Promotion) |
|------|-------------|-------------------------|
| Per-agent Terraform (`agents/<name>/infra/`) | state `gs://ssg-tf-state-agents-dev/agents/<name>` (`environments/dev.tfvars`) | state `gs://ssg-tf-state-agents-prod/agents/<name>` (`environments/prod.tfvars`) |
| The ADK agent (Agent Engine) | project `ssg-prj-agents-dev`, slot `live` | project `ssg-prj-agents-prod`, slot `live` |
| Google Cloud Agent Registry (`agents`, `services`, `mcpServers`) | project `ssg-prj-agents-dev` (`europe-west1`) | project `ssg-prj-agents-prod` (`europe-west1`) |
| The Gemini Enterprise listing | dev app `gemini-enterprise-app-dev_1789459096736` (`ssg-prj-agent-apps-prod`, `eu`) | prod app `gemini-enterprise-app-prod` (`ssg-prj-agent-apps-prod`, `eu`) |
| Who sees it | the named users in the slot's `listing_users` (`roles/discoveryengine.agentUser`) | the named users in the slot's `listing_users` (`roles/discoveryengine.agentUser`) |
| Tool for deployment & registry | `agents-cli` (pinned via `tasks.py`) | the `sgb-dp-agents` pipeline (`sgb-dp-pipeline-templates`) |

## Promotion Architecture & Quality Gates

The platform enforces a deterministic 5-stage promotion pipeline (ADR-010, ADR-011, ADR-012):
1. **Stage 1 (Checks & Tests)**: Automated linting, AST zero-data-role checks, manifest validation, per-agent `infra/` environment isolation checks, and unit tests (`tasks.py check --all`, `pytest`).
2. **Stage 2 (DeployDev)**: Automated per-agent Terraform apply (`agent_deploy.py infra <name> --env dev --run`), container build, Agent Runtime deploy to `ssg-prj-agents-dev` (`live` slot), Agent Registry registration, and dev GE app publishing.
3. **Stage 3 (EvalGate)**: Automated quality evaluation against golden datasets (`tasks.py eval <name> --env dev`). Must pass quality thresholds defined in `agent.yaml`.
4. **Stage 4 (ApproveProd)**: Manual approval gate on Azure DevOps environment `agentic-apps-prod` requiring sign-off from an authorized approver (`requesterCannotBeApprover: true`).
5. **Stage 5 (DeployProd)**: Production per-agent Terraform apply (`agent_deploy.py infra <name> --env prod --run`), deploy to `ssg-prj-agents-prod` (`live` slot), Agent Registry registration, prod GE app publishing, and automated verification (`tasks.py verify <name> --env prod --slot live`).

> **Note (pipeline-only)**: the deploy code is not in this repo any more. `tasks.py deploy|publish|rollback|verify` only print where it moved. Steps 7 and 8 below are done by the Azure DevOps pipeline `sgb-dp-agents` (defined in `sgb-dp-pipeline-templates`, `pipelines/agent-delivery.yml`, script `agents/scripts/agent_deploy.py`): push the branch and open a pull request, which deploys the changed agent to dev automatically; or run the pipeline by hand with `agentName`, `environmentName` and `slot` on your branch. Never try to deploy yourself; run `tasks.py check` and `tasks.py eval`, then tell the developer to start the pipeline. The dev listing title ends with `[DEV]` and lives in the dev app; prod has no suffix.
>
> (Historical note) Interactive deployment via this skill deployed to **Dev** for testing. Promotion to **Prod** occurs automatically via `pipelines/agent.yml` once changes are merged to `main` through PR and approved at the manual gate.

How `tasks.py deploy` uses `agents-cli`: it stages the agent folder (without
tests, docs or `.env` files) plus the `libs/` it uses into a temporary
folder, generates `agents-cli-manifest.yaml` from `agent.yaml`, sends the
`.env` values to the engine as environment variables, and pins the slot's
engine ID so `agents-cli` updates exactly that engine. `agents-cli` builds the
agent's Dockerfile into a container on Agent Runtime; the container serves
`<name>/fast_api_app.py`, which includes the routes Gemini Enterprise calls.
Agents without `<name>/fast_api_app.py` (created before template 1.3.0) still
deploy with `adk deploy agent_engine` until they are migrated.

The developer only types in the chat. You run every command.

## When to use

- After Phase 5, when the developer wants to try the agent in Gemini Enterprise dev.
- A change to an agent already in dev needs to go live there.

## Steps

1. Run:

       uv run tasks.py check <name>

   Deploy also needs a **current passing eval**: `uv run tasks.py eval <name>` records a pass, and any change
   to the agent (including the model in `.env`), its eval sets or the shared libs afterwards makes it stale. `deploy --run` is refused without
   it, with no override: run the eval again. (The dry run only says it would stop.)

2. **Collect what is missing.** Run both dry runs:

       uv run tasks.py deploy <name>
       uv run tasks.py publish <name>

   For a new agent `publish` reports the engine as missing; that is filled by
   the deploy. For every other `Missing:` line, ask the developer in **one**
   chat message, in plain words, for example:
   - "Which people should see this agent in Gemini Enterprise? Please give me
     their email addresses; they go into `listing_users` of the slot (no groups)."
   - one question per empty `.env` value, saying what it is for.

   Write the answers into `agents/<name>/agent.yaml` or
   `agents/<name>/<name>/.env` (create it from `.env.example`), then run the
   dry runs again until only the engine is missing.
3. **Feedback.** `.env.example` ships `SGB_FEEDBACK_DISABLED=true` — a
   deployed agent with that still set collects nothing, silently, with no
   `Missing:` line to catch it (it's not empty, just off). Ask: "Enable
   `/feedback` and `submit_feedback` for this deployment?" On yes, set
   `SGB_FEEDBACK_DISABLED=false` in `.env` and ask the developer for
   `SGB_FEEDBACK_SALT` (any non-empty string for now — this is an interim
   env-var placeholder for the real Secret-Manager-backed salt ADR-011
   specifies, see `docs/01-agent-architecture/feedback-and-telemetry.md`; don't invent
   a value yourself). On no, leave it disabled and say so plainly in the
   summary at step 5, not just silently.
4. **Platform prerequisites.** Ask whether the platform team has already set
   up this agent. If not, write the request in the chat, ready to send,
   listing from `agent.yaml`:
   - the `agents-dev-admin` PAM grant for the developer (needed to deploy),
   - `roles/run.invoker` on each server in `tools.mcp` for the Agent Identity,
   - each host in `egress_hostnames` on the Agent Registry allowlist,
   - access to the Data Agent (Conversational Analytics API) if `tools.google`
     lists `bigquery_data_agent`,
   - rights for the developer to register agents in the dev Gemini Enterprise app,
   - the agent's own Gemini Enterprise authorization, only if `user_authorization` is `true` in `agent.yaml`
     (ADR-016, every agent): nothing to request per agent, `publish` creates `sgb-ge-user-auth-<agent>` from the
     shared OAuth client (secret `ge-oauth-client`) with `scripts/ensure_ge_authorization.py`. Whoever publishes
     needs the right to create authorizations in the apps project and to read that secret; if `publish` stops
     with `Missing:` naming `ensure_ge_authorization.py` or an authorization it cannot read, ask the platform
     team for that right. Do not reuse another agent's authorization: it fails with "is used by another agent".
   Stop until the developer says it is done.
5. Summarise the deploy dry run in plain words: project
   `ssg-prj-agents-dev`, region, new engine or update of which engine; the
   listing in the dev app and the group that will see it; and whether
   `/feedback` is enabled or deliberately left off.
6. **Stop.** Ask: **"Reply YES to deploy and publish."** Continue only on YES.
7. Deploy:

       uv run tasks.py deploy <name> --run

   For a new engine, confirm the engine ID is now in `agent.yaml` under
   `environments.dev.live.engine`. If the command could not find it, copy it
   from the output into that field.

   If the dry run or deploy prints `Deploy refused`, don't work around it:
   - "already use the display name": an engine with this agent's
     `display_name` exists. Ask the developer whether it is this agent's
     engine; if yes, write its ID into the slot's `engine` in `agent.yaml`,
     otherwise change `display_name`.
   - "is protected": the slot points at an engine that serves live users.
     Stop and tell the developer.
   - "could not list engines": run `gcloud auth application-default login`
     (tell the developer a browser opens) and retry.
8. Publish:

       uv run tasks.py publish <name> --run

   If it says access could not be set, tell the developer exactly what it
   printed: who to share the agent with, and where in the console.
9. Note the engine ID, listing name, group, the output lines that confirm
   them, and whether feedback was enabled; they go into the pull request
   description.
10. Ask: **"Reply YES to commit and push the engine ID."** On YES, commit
    `agents/<name>/agent.yaml` and push the branch.
11. Verify the deployment:
    
       uv run tasks.py verify <name> --env dev --slot live

    Confirm engine is reachable, Agent Registry binding exists, and GE dev listing is active.
12. Tell the developer to open the Gemini Enterprise dev app and look for the
    agent; members of the group see it there.

## Check

- `deploy ... --run` ended with `Deploy finished.`
- `publish ... --run` ended with `Published as ..., visible to group:...`.
- `environments.dev.live.engine` holds the engine ID.
- `verify <name> --env dev --slot live` reports all health checks passed.

## Done

The agent runs in `ssg-prj-agents-dev`, is listed in the Gemini Enterprise dev
app for its group, and its engine ID and log entry are pushed. Promotion to prod will occur automatically via CI/CD upon pull request merge and gatekeeper approval.

## Never

- Don't deploy or publish without the dry runs and the developer's YES.
- Don't deploy to prod or to a slot with `protected: true`; `tasks.py` refuses both.
- Don't guess a missing value; ask the developer.
- Don't ask the developer to run a command.
- Don't commit `.env`, and don't put secrets in `.env.example`.
- Don't create IAM bindings or service accounts by hand in the console; they
  belong in the platform infrastructure under `infra/`.
