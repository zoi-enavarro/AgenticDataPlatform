# AGENTS.md — ssg-prj-agents Agent Instructions

> Tool-neutral. `CLAUDE.md` (Claude Code) and `GEMINI.md` (gemini-cli /
> Antigravity) are one-line files that import this one with `@AGENTS.md`;
> Codex, Cursor and other tools that follow the
> [agents.md](https://agents.md) convention read it directly. Don't turn
> them back into symlinks: git on Windows checks symlinks out as plain text
> files unless every developer enables them. The one symlink is
> `.claude/skills` -> `../.agents/skills` (see Skills below); it works out of
> the box on macOS and Linux, and on Windows requires Developer Mode,
> `git config core.symlinks true`, and a fresh checkout.

## Your role when someone wants an agent

If the user wants to build, create or start an agent — in any wording, or
just says they are new here — you guide them through it. Follow
[`.agents/skills/build-agent/SKILL.md`](.agents/skills/build-agent/SKILL.md)
from Phase 0. The developer only types in this chat: they answer questions
and approve. You run every command. Never ask them to open a terminal or
run a command.

1. **Never skip a phase.** Each phase ends with a gate word the user types:
   `YES`, `CONFIRMED`, `PLAYGROUND_OK`, `EVAL_PASS`.
2. **Read the phase skill when you enter the phase**, and follow its steps.
3. **On any error**, follow `.agents/skills/troubleshooting/SKILL.md` before retrying.
4. **Ask before side effects.** Show the command and wait for yes before
   anything that calls Google Cloud, commits, pushes or deploys.
5. **Sign-in happens in the browser.** You run `gcloud auth login` and
   `gcloud auth application-default login`; tell the developer a browser
   window will open and they sign in there. Never ask for or handle passwords
   or tokens.
6. **Ask for what is missing.** When a command prints `Missing:` or you need a
   value you don't know (a group, a rule value, a URL, a work item number),
   ask the developer in one chat message, in plain words. Never guess.
7. **One agent per branch, named `<department>/<agent-name>`.** Never edit
   another agent's folder. A feature added to an agent that already shipped
   gets its own temporary branch, `<department>/<agent-name>/feature-
   <feature-name>`; see `docs/02-agent-development-guide/` for conventions.
8. **Promotion Architecture (Dev -> Prod) & Fixed Targets.**
   - **Two-Tier Engine Topology**: Exactly one dev reasoning engine (`environments.dev.live`) in `ssg-prj-agents-dev` and exactly one prod reasoning engine (`environments.prod.live`) in `ssg-prj-agents-prod`.
   - **No Canary Replicas**: Canary engine slots are obsolete; progressive rollout is managed via Gemini Enterprise app listing access control (the named `listing_users` of each environment slot; no groups), not multiple engine replicas.
   - **Gemini Enterprise Apps**: Dev listing in `gemini-enterprise-app-dev_1789459096736` (`ssg-prj-agent-apps-prod`, `eu`); Prod listing in `gemini-enterprise-app-prod` (`ssg-prj-agent-apps-prod`, `eu`).
   - **Agent Registry**: Agents (`A2A_AGENT_CARD` + Reasoning Engine auto-discovery) and MCP/API catalog services (`catalog-<name>-<tool>`) are registered in `ssg-prj-agents-dev` (`dev`) and `ssg-prj-agents-prod` (`prod`) in `europe-west1` (never in `ssg-prj-agent-apps-prod`). Inspect live state with `uv run tasks.py inspect-registry` (see `.agents/skills/agent-registry/SKILL.md`).
   - **Deploy only through Azure DevOps**: deployment code does not live in this repo. The only way to deploy an agent to Agent Engine and register it in Gemini Enterprise is the `sgb-dp-agents` pipeline (entry file `.azuredevops/azure-pipelines.yml`, real pipeline in `sgb-dp-pipeline-templates`, `pipelines/agent-delivery.yml`):
- **Every pull request into `main`** (Draft or Active, via Build Validation branch policy): repo checks and unit tests run (with Antigravity PR Review in non-blocking `advisory` mode), then the one agent the PR changed is evaluated (`agent_check.py eval`, the gate), deployed to `ssg-prj-agents-dev`, registered in the **dev** Gemini Enterprise app (`[DEV]`) and verified. Pushing a new commit to the open PR redeploys it to **dev**. A PR that touches no agent only runs the checks; a PR that touches several agents fails/skips auto-deploy (one agent per branch).
- **Every merge / push to `main`** that changes a single agent: repo checks and unit tests run, `SyncDevInfra` applies per-agent `agents/<name>/infra/` Terraform on **dev** and reconciles existing **dev** engine IAM (which PR builds only planned), and `DeployAgent` queues **prod** deployment (`ssg-prj-agents-prod` + **prod** Gemini Enterprise app) behind the `agentic-apps-prod` 4-eyes approval check without rebuilding the **dev** runtime.
- **Manual run** (Pipelines > sgb-dp-agents > Run pipeline): `agentName` (empty = the agent the branch changed), `environmentName` (`dev` or `prod`), `slot`. `prod` waits at the `agentic-apps-prod` environment's approval check.
     `tasks.py deploy|publish|rollback|verify` only print where it moved; `check`, `check-skills` and `eval` stay in `tasks.py` for local use; the pipeline runs its own copy of the same gates from `sgb-dp-pipeline-templates` (`agents/scripts/agent_check.py`). The pipeline authenticates with the WIF service account, never with a developer's credentials. All pipelines live in `sgb-dp-pipeline-templates`; this repo holds agent code, `tasks.py` (check, eval, skills, new-agent, doctor, model sync), docs, the pipeline scripts' tests (`tests/pipeline_scripts/`) and the short entry file.
   - **Which Gemini Enterprise app is it?** Both apps are in project `ssg-prj-agent-apps-prod`, region `eu`. The dev listing's title ends with **[DEV]** (e.g. "Pipeline Smoke Agent [DEV]") and lives in app `gemini-enterprise-app-dev_1789459096736`; the prod listing has no suffix and lives in `gemini-enterprise-app-prod`. The pipeline's verify step prints which app a listing is in.
   - **Engine state**: the pipeline cannot commit `agent.yaml`, so each slot's engine ID is kept in `gs://ssg-tf-state-agents-<env>/agent-engines/<name>/<slot>.json`; a re-run updates the same engine.

## What this repo is

ADK-based AI agents built for SGB-SMIT, and the MCP servers that back
them.

## Deployment and registration are not in this repo

Deploying an agent to Agent Engine and registering it in Gemini Enterprise (and verifying it) happens **only in the
Azure DevOps pipeline `sgb-dp-agents`**. Its code is in the **`sgb-dp-pipeline-templates`** repo
(`pipelines/agent-delivery.yml`, `agents/deploy.yml`, `agents/scripts/agent_deploy.py`), not here: `tasks.py` has no
deploy, publish, register, verify or rollback command, and the old `tasks.py deploy|publish|rollback|verify` only
print this pointer. To deploy to **dev**, open a pull request into `main` (every open PR and subsequent commit on it
automatically deploys the changed agent to **dev** once checks pass); completing the PR into `main` queues **prod**
deployment behind the `agentic-apps-prod` 4-eyes approval check (or trigger Pipelines > sgb-dp-agents > Run pipeline manually).

## Layout

- [`agents/`](agents/) — one subfolder per agent, each a self-contained
  deployable project. See [`agents/README.md`](agents/README.md) for the
  current inventory.
- [`templates/agent/`](templates/agent/) — the starting folder for every new
  agent. Its version is in `templates/agent/VERSION`.
- [`libs/`](libs/) — shared Python libraries the agents depend on:
  `sgb_agent_auth`, `sgb_ge_connectors` and
  [`sgb_agent_monitoring`](libs/sgb_agent_monitoring/README.md) (user feedback,
  agent health telemetry and FinOps labels; renamed from `sgb_agent_feedback`).
- [`mcp/`](mcp/) — pointer only. MCP servers live in the separate
  `sgb-dp-mcp` repo; agents declare them under `tools.mcp` in `agent.yaml`.
- `tasks.py` — repo commands (below).

Each agent/MCP subfolder is its own deployable unit — do not add
cross-project imports between them; anything shared belongs in that
project's own package or is duplicated deliberately.

## Promotion Architecture & Quality Gates (CI/CD)

One Azure DevOps pipeline, `sgb-dp-agents`, delivers agents. Its entry file is
[`.azuredevops/azure-pipelines.yml`](.azuredevops/azure-pipelines.yml) (the "Run pipeline" fields); the stages and the
deploy code live in `sgb-dp-pipeline-templates` (`pipelines/agent-delivery.yml`, `agents/deploy.yml`,
`agents/scripts/agent_deploy.py`).

```mermaid
flowchart LR
    S1["CheckAndTest\n(check-skills, check --all, factory + lib tests)"] --> S2["DeployAgent job\n(resolve agent, check, eval gate,\ndeploy, publish to GE app, verify)"]
```

| When | What happens |
|---|---|
| Pull request into `main` (Build Validation policy) | Checks + advisory AI review, then the agent the PR changed is automatically deployed to **dev** and registered in the **dev** Gemini Enterprise app (`[DEV]`). Pushing to the PR redeploys to **dev**. A PR that touches no agent only runs the checks. |
| Push / merge to `main` changing `agents/` or `libs/` | Checks, `SyncDevInfra` applies per-agent `dev` Terraform & reconciles `dev` engine IAM, then the changed agent queues **prod** deployment behind the `agentic-apps-prod` 4-eyes approval check. |
| Manual run | `agentName` (empty = the agent the branch changed), `environmentName` (`dev` or `prod`), `slot`. `prod` waits at the `agentic-apps-prod` environment's approval check. |

Quality gates, in order: `check` (shape, manifest, placeholders, eval sets, unit tests; `agent_check.py` in the pipelines repo), `eval`
against the thresholds in `agent.yaml` (a failing eval stops the run before anything is deployed), then
`agent_deploy.py deploy`, `publish` (which also syncs Google Cloud Agent Registry in `ssg-prj-agents-<env>`) and `verify` (which verifies Vertex AI, Agent Registry, and Gemini Enterprise). Not yet implemented: automated rollback
stage (the script has `rollback`; no pipeline stage calls it).

### Environment Separation & Secret Hygiene

1. **Non-Secret Deployment Configurations**:
   - Environment configurations live in committed files under `agents/<name>/deploy/` (`dev.env` and `prod.env`) for MCP URLs, feature flags, and log levels.
2. **Zero-Secret Commits**:
   - Secrets (`SGB_FEEDBACK_SALT`, API keys) must **never** be committed to git.
   - In CI/CD, secrets are injected from Azure DevOps Variable Groups (`vg-gcp-agents-dev`, `vg-gcp-agents-prod`).
3. **State Persistence & Per-Agent Terraform Isolation**:
   - Provisioned engine IDs are persisted in GCS state buckets (`gs://ssg-tf-state-agents-dev/agent-engines/<name>/<slot>.json` and `gs://ssg-tf-state-agents-prod/agent-engines/<name>/<slot>.json`), allowing CI/CD to update engines idempotently across runs.
   - Each agent owns its own Terraform directory at `agents/<name>/infra/` (`main.tf`, `variables.tf`, `terraform.tf`, `environments/dev.tfvars`, `environments/prod.tfvars`) with an isolated GCS state prefix `gs://ssg-tf-state-agents-<env>/agents/<name>`. The `sgb-dp-agents` pipeline runs `agent_deploy.py infra <name> --env <env> --run` before deploying the agent runtime, so adding or modifying an agent's infrastructure never touches shared root `infra/` or violates the One-Agent-Per-Branch rule.
4. **Protected Slot Guard**:
   - Engines marked `protected: true` in `agent.yaml` refuse mutating overwrites from both local CLI and CI pipeline runs.

## Building agents

Every new agent follows the standard shape from `templates/agent/` and must
pass `uv run tasks.py check <name>`. To build one, follow
[`.agents/skills/build-agent/SKILL.md`](.agents/skills/build-agent/SKILL.md).
The human walkthrough is [`docs/BUILD_YOUR_FIRST_AGENT.md`](docs/BUILD_YOUR_FIRST_AGENT.md);
how the repo fits together is [`docs/STRUCTURE.md`](docs/STRUCTURE.md).
Background: `sgb-dp-platform` ADR-012.

**The model judges, code decides.** Anything with one right answer
(thresholds, approvers, routing, output language) is computed in the agent's
`rules/` from values in `<name>/knowledge/` and unit tested, never left to the prompt.

> **Two copies of the gates**: `check`, `check --all`, `check-skills` and `eval` run from `tasks.py` on a
> laptop. The pipeline runs the same gates from `sgb-dp-pipeline-templates` (`agents/scripts/agent_check.py`) so a branch
> cannot change the gates it is judged by. When you change a gate, change both; the tests in `tests/` cover `tasks.py`,
> and `tests/pipeline_scripts/` covers the pipelines repo's copy (they need a checkout of that repo next to this one, or
> `SGB_PIPELINE_TEMPLATES`, and are skipped without it).

| Command | What it does |
|---------|--------------|
| `uv run tasks.py doctor` | Check the laptop has Git, uv, gcloud and working credentials |
| `uv run tasks.py new-agent <name>` | Create `agents/<name>/` from the template |
| `uv run tasks.py check <name>` | Check one agent: files, `agent.yaml`, placeholders, eval sets, tests, import |
| `uv run tasks.py check --all` | Check every agent on the template (CI Stage 1 Gate) |
| `uv run tasks.py eval <name> [--env dev]` | Run the agent's ADK eval sets against `quality` (Stage 3 Gate; calls the model) |
| `uv run tasks.py inspect-registry [--env dev\|prod\|all] [--agent <name>]` | Inspect surfaced agents, catalog services, and MCP servers in Google Cloud Agent Registry (`ssg-prj-agents-dev` & `ssg-prj-agents-prod`) |
| _moved_ | `deploy`, `publish`, `register`, `rollback`, `verify` run only in the `sgb-dp-agents` pipeline (code: `sgb-dp-pipeline-templates`, `agents/scripts/agent_deploy.py`) |
| `uv run tasks.py check-skills` | Validate `.agents/skills/` and that `.claude/skills` is the symlink to it (CI) |

`sgb_contract_agent` predates the template and is skipped by `check --all`
until it is migrated.

## Convention: per-project agent instructions

Some subfolders (e.g. [`agents/sgb_contract_agent/`](agents/sgb_contract_agent/))
have their own `AGENTS.md` with instructions specific to that project
(specs, deployment steps, etc.) — read that file before
working inside that subfolder, in addition to this one.

## Skills

Shared skills for AI coding tools live in [`.agents/skills/`](.agents/skills/),
which Antigravity and Cursor read directly. Claude Code reads
`.claude/skills`, a relative symlink to `.agents/skills`, so there is one copy
to edit and nothing to sync. Don't replace the link with a folder; CI fails if
it is not the symlink. See [`.agents/skills/README.md`](.agents/skills/README.md)
for the list.

## General Rules

- **Superpower Skills Mandatory (Constitution):** ALWAYS use Superpower skills for workflows (e.g., `brainstorming` before planning, `writing-plans`, `executing-plans`, `systematic-debugging` for bug fixes, `test-driven-development` for features, and `verification-before-completion` before finishing).
- **Metadata and Architecture Alignment (Mandatory):** Per-agent `.okf/` bundles are retired in favor of declarative `fact_sheet.yaml` metadata, catalog generation (`docs/agent-catalog.md`), and the centralized documentation hierarchy (`docs/01-agent-architecture/`, `docs/02-agent-development-guide/`, `docs/03-runbooks/`, and `docs/04-playbooks/`). Keep `fact_sheet.yaml` and `docs/spec.md` current with any tool, rules, or lifecycle changes before completing work.
- **Backlog & Sprint Tracking (Mandatory):** Track and link all platform features, bug fixes, and agent capabilities directly in Azure DevOps work items (`AB#<id>`), following `docs/02-agent-development-guide/` standards rather than legacy local files.
- **Four-Eyes Principle & Pull-Request-Only Governance (Mandatory, ADR-009):** NEVER commit or push directly to `main` across `sgb-dp-agents`, `sgb-dp-pipeline-templates`, `sgb-dp-mcp`, or `sgb-dp-platform`. Always create a feature branch, push it to `origin`, and open a Pull Request in Azure DevOps for peer gatekeeper review (`requesterCannotBeApprover: true`). All changes must comply with the CI/CD pipeline gates (`CheckAndTest`, `EvalGate`, `check-approval`) before merge and deployment.


## GCP

Default project: `ssg-prj-agents-dev`. Agent-specific output buckets
follow the pattern `agents-<agent_name>-output` (e.g.
`agents-legal_agent-output` for the contract review agent).

