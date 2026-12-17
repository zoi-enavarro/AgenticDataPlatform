---
type: Specification
title: "SGB Agent Platform Repository Structure"
status: stable
---

# How sgb-dp-agents is structured

What lives where, why, and how the pieces work together. For the guided
build, see [BUILD_YOUR_FIRST_AGENT.md](BUILD_YOUR_FIRST_AGENT.md). For the
decisions behind it, see `sgb-dp-platform` architecture documentation and
`docs/architecture/09_agent_factory.md`.

---

## 1. The big picture

**People**

| Who | What they do |
|-----|--------------|
| Agent developer | Describes the agent and approves each phase in the chat |
| Business user | Uses agents in Gemini Enterprise |
| Platform team | Owns infrastructure and MCP servers, reviews pull requests |

**Systems**

| System | Role |
|--------|------|
| **sgb-dp-agents** (this repo) | The agents, the agent template, the skills, `tasks.py`, and `infra/` (Terraform) |
| **sgb-dp-mcp** | Shared MCP tool servers on Cloud Run, for example `sgb-docx-templater-mcp` |
| Claude Code or Antigravity | The AI coding tool that guides the developer and runs the commands |
| Azure DevOps | Git repos, pull requests, CI |
| Google Cloud `ssg-prj-agents-dev` | Agent Engine, Gemini models, BigQuery |
| Gemini Enterprise | The only place business users talk to agents |

**How they connect**

- The developer chats with the AI tool; the tool works in this repo.
- Agents are deployed from this repo to Agent Engine in Google Cloud.
- Business users reach the agents through Gemini Enterprise.
- Agents call shared tools on the MCP servers from `sgb-dp-mcp`.
- Agents never import code from the other repos. They declare what they need
  in `agent.yaml`, and the platform team provides it through
  `infra/` (managed under the protected `infra` branch).

---

## 2. This repository

```text
sgb-dp-agents/
  AGENTS.md                  rules for AI coding tools; tells them to guide new developers
  CLAUDE.md, GEMINI.md       one line each: @AGENTS.md
  README.md                  short entry point
  tasks.py                   every repo command (standard library only)
  azure-pipelines.yml        CI: check-skills and check --all on PRs into main
  agents/                    one folder per agent (section 3)
  templates/agent/           the starting folder for every new agent
  .agents/skills/            skills for AI coding tools (section 4), the source
  .claude/skills             symlink to .agents/skills for Claude Code
  docs/                      developer portal, architecture, runbooks, and playbooks
  infra/                     platform & agent Terraform modules and deployment scripts
```

What runs where:

| Part | Runs | Purpose |
|------|------|---------|
| `AGENTS.md`, `.agents/skills/` | In the AI coding tool | Tell it how to guide the developer |
| `tasks.py` | On the laptop and in CI | Create, check, evaluate and deploy agents |
| `templates/agent/` | Copied by `tasks.py new-agent` | Starting point of every agent |
| `agents/<name>/` | Deployed to Agent Engine | The agent itself |
| `azure-pipelines.yml` | Azure DevOps | Checks every pull request |

Why the files are shaped this way:

- **`AGENTS.md` is the single instruction file.** Claude Code reads
  `CLAUDE.md`, Antigravity reads `GEMINI.md`; both contain only `@AGENTS.md`.
  They are not symlinks, because git on Windows checks symlinks out as text
  files. The exception is `.claude/skills`, a symlink to `.agents/skills`.
- **Skills are written once** in `.agents/skills/`, which Antigravity and
  Cursor read. Claude Code reads them through the symlink `.claude/skills`;
  there is nothing to sync. CI fails if the symlink is missing or points elsewhere.
- **`tasks.py` replaces `make` and shell scripts**, so everything runs on
  Windows (note that on Windows, checking out `.claude/skills` as a valid symlink
  requires Developer Mode and `git config core.symlinks true`).

---

## 3. One agent

Every agent is created from `templates/agent/` and must pass
`tasks.py check`.

```text
agents/<name>/
  agent.yaml               the manifest (section 5)
  AGENTS.md                instructions for AI tools working on this agent
  CLAUDE.md, GEMINI.md     @AGENTS.md
  docs/                    agent specifications and design docs (e.g. docs/spec.md)
  <name>/                  the Python package that gets deployed
    __init__.py            exposes app and root_agent
    agent.py               wiring only: model, prompt, tool list, ADK App
    fast_api_app.py        the server the deployed container runs
    app_utils/             server plumbing: sessions, Memory Bank, Gemini Enterprise routes
    instructions/agent.md  the prompt
    rules/                 decisions with one right answer, plain Python
    knowledge/             the values the rules read (YAML)
    tools/                 tools the model can call
    workflow/              stages, sub-agents, callbacks (when needed)
    .env                   local settings, never committed
  tests/
    test_*.py              unit tests, run without a model
    eval/                  ADK eval sets and thresholds, run with a model
  pyproject.toml           dependencies (groups: dev, eval)
  Dockerfile               the container agents-cli builds on Agent Runtime
  .env.example             every setting the agent reads, without secrets
```

`knowledge/` sits inside the package so it is built into the container with
the code.

### How an agent is deployed

`tasks.py deploy` runs `agents-cli` (pinned version, through `uvx`), which
builds the agent's Dockerfile into a container on Agent Runtime, the
container-based Vertex AI Agent Engine. Before that, `tasks.py` stages a
temporary folder with the agent and the shared `libs/` it uses, generates
`agents-cli-manifest.yaml` from `agent.yaml`, and pins the slot's engine ID so
the right engine is updated. The container serves `<name>/fast_api_app.py`:
the ADK API plus the routes Gemini Enterprise calls. On Agent Runtime the
agent gets Agent Platform sessions and Memory Bank automatically.
`tasks.py publish` registers the engine in Gemini Enterprise with the same
`agents-cli`.

### The model judges, code decides

How one request moves through an agent:

1. The user asks a question in Gemini Enterprise.
2. The **prompt** (`instructions/agent.md`) works out what is being asked and
   collects missing facts.
3. The model calls a **tool** (`tools/`) with those facts.
4. The tool calls a **rule** (`rules/`), a plain Python function.
5. The rule reads its values from `knowledge/*.yaml` and returns the decision.
6. The model explains the decision to the user in words.

The prompt never contains a threshold, an approver or a mapping. Changing a
value means editing a YAML file and its test, not the prompt.

### Tool types

All are declared under `tools` in `agent.yaml`; code patterns are in
`.agents/skills/add-tool/tool-types.md`.

| Type | What | Example |
|------|------|---------|
| `own` | Python function in `tools/` | wrapper around a rule |
| `mcp` | Server from sgb-dp-mcp, pinned version | `sgb-docx-templater-mcp` |
| `google` | `bigquery_data_agent` (no raw SQL) or `vertex_ai_search` | a Data Agent over `serving_*` views |
| `apis` | Company REST API from an OpenAPI file | CRM, ticketing |
| `agents` | Another agent over A2A | a pricing agent |

---

## 4. Building an agent through the chat

A developer opens the repo in Claude Code or Antigravity and says what agent
they want. `AGENTS.md` tells the tool to follow `build-agent`, which runs the
phases in order. Each phase ends with a word the developer types.

| Phase | Skill | Result | Gate |
|-------|-------|--------|------|
| 0 Setup | `setup-check` | Laptop ready (`tasks.py doctor`) | `YES` |
| 1 Design | `agent-spec` | Approved spec and `agent.yaml` | `CONFIRMED` |
| 2 Build | `scaffold-agent`, `add-tool`, `verify-agent` | Rules, tools, prompt, tests; `check` passes | `YES` |
| 3 Try | `run-locally` | Example questions answered correctly | `PLAYGROUND_OK` |
| 4 Evaluate | `evaluate-agent` | `tasks.py eval` passes | `EVAL_PASS` |
| 5 Pull request | `pr-ready` | Committed, pushed, PR open | `YES` |
| 6 Deploy (optional) | `deploy-agent` | Running in `ssg-prj-agents-dev`, listed in the Gemini Enterprise dev app | `YES` |

- `build-agent` is the only skill that calls other skills; the others call
  none.
- `troubleshooting` is used whenever a command fails, in any phase.
- Every skill has the same headings: When to use, Steps, Check, Done, Never.
- The developer never runs a command; the tool runs them and shows the
  results in the chat.

---

## 5. agent.yaml

The contract between the agent and the platform. `tasks.py check` validates
every field; `tasks.py deploy` reads the slot, region and engine ID from it.

| Field | Meaning |
|-------|---------|
| `schema_version`, `template_version` | Manifest format and the template the agent was created from |
| `name`, `display_name`, `description` | Folder and package name, registry name, one-sentence purpose |
| `owner` | Who maintains the agent: a name, any text (no groups) |
| `environments.<env>.<slot>.listing_users` | Named users who see the agent in Gemini Enterprise (no groups; the address format is not checked) |
| `business_units` | Who it serves |
| `department` | Optional; the branch-naming segment (`<department>/<name>`), e.g. `finance` |
| `tools` | `own`, `mcp`, `google`, `apis`, `agents` |
| `egress_hostnames` | Hosts the agent may call beyond the platform baseline |
| `storage.bucket` | Output bucket |
| `environments` | `dev` and `prod`, each with slots `live` / `canary`: engine ID, region, `protected`, `gateway_attached`, listings |
| `environments.<env>.<slot>.user_authorization` | Optional `true` or `false` (default `false`): use the agent's own Gemini Enterprise authorization (`sgb-ge-user-auth-<agent>`, built from the platform's one shared OAuth client), so the model and tools get the connected user's token (`ge_authorized_tool`). The ID is derived by `ge_authorization_id` in `agent_deploy.py` (sgb-dp-pipeline-templates) |
| `environments.<env>.<slot>.a2a` | Optional `true` or `false` (default `false`): deploy and register the slot as an A2A agent on Agent Runtime (for example for A2UI screens) instead of an ADK agent. Needs `user_authorization: true` and the container server (`<name>/fast_api_app.py`) serving the A2A routes under `/a2a/<name>`; the pipeline registers the agent's own card in Gemini Enterprise (see the sgb-dp-pipeline-templates README, "A2A agents") |
| `quality` | Minimum eval scores; must match `tests/eval/test_config.json`. `tool_trajectory_avg_score` plus exactly one of `response_match_score` or `rubric_based_final_response_quality_v1`; each is a number or a mapping with `threshold` and options (see `docs/02-agent-development-guide/evaluation-and-golden-datasets.md`) |

Two safety fields: `protected: true` marks an engine that serves live users,
which `tasks.py deploy` never touches; prod slots must have
`gateway_attached: true`.

---

## 6. tasks.py commands

Developers don't run these; the AI coding tool runs them during the phases
and shows the results in the chat. They are listed here for reviewers and
for CI.

| Command | Does | Touches Google Cloud |
|---------|------|----------------------|
| `doctor` | Checks Git, uv, gcloud, sign-in, credentials, skills | Reads only |
| `new-agent <name>` | Creates `agents/<name>/` from the template | No |
| `check <name>` / `check --all` | Layout, `agent.yaml`, placeholders, eval files, unit tests, import | No |
| `eval <name>` | Runs the ADK eval sets against `quality`; a pass is recorded in `agents/<name>/.eval-pass.json` (gitignored) | Calls the model |
| `deploy <name>` | Prints the deploy command (dry run); says when a real deploy would stop for a missing or stale eval pass | No |
| `deploy <name> --run` | Deploys with `agents-cli` to Agent Runtime in `ssg-prj-agents-dev`, writes the engine ID into `agent.yaml`. **Refused unless the agent's last eval pass is current** (nothing that shapes the agent changed since, including the model setting in `.env`; there is no override). In the pipeline the stage order is the gate instead | Yes |
| `pipeline-target <name>` | Pipeline only: when only another agent changed, tells the pipeline to skip the eval and deploy stages; fails when several agents changed | No |
| `publish <name>` | Prints the Gemini Enterprise registration (dry run) | No |
| `publish <name> --run` | Registers the engine with `agents-cli` in the dev app in `ssg-prj-agent-apps-prod` and shares it with the slot's `listing_users` | Yes |
| `check-skills` | Validates the skills and that `.claude/skills` is the symlink to `.agents/skills` | No |

---

## 7. From laptop to Gemini Enterprise

1. The developer and the AI tool go through phases 0 to 4 on a branch
   `<department>/<name>` (a new feature on an existing agent instead uses
   `<department>/<name>/feature-<feature>`; see
   `docs/02-agent-development-guide/creating-new-agent.md`).
2. The tool opens a pull request into `main`.
3. CI runs `check-skills` and `check --all`.
4. The pull request is reviewed and merged.
5. Before the first deploy, the platform team sets up the service account,
   IAM and egress in `infra/` (on the `infra` branch). The tool writes the request.
6. `tasks.py deploy <name> --run` deploys the ADK agent with `agents-cli` to
   Agent Runtime (Agent Engine) in `ssg-prj-agents-dev` and writes the engine
   ID into `agent.yaml`.
7. `tasks.py publish <name> --run` registers that engine in the Gemini
   Enterprise dev app (`gemini-enterprise-app-dev_1789459096736`, project
   `ssg-prj-agent-apps-prod`, location `eu`) and gives each of the slot's `listing_users` the role
   `roles/discoveryengine.agentUser` on the listing.
8. The `listing_users` see the agent in the Gemini Enterprise dev app.
9. Later, the agent is promoted to prod through the pipeline.

Not automated yet: step 5 and the prod pipeline.

| Target | Value | Set in |
|--------|-------|--------|
| Agent Engine project (dev) | `ssg-prj-agents-dev` | `PROJECTS` in `tasks.py` |
| Gemini Enterprise app (dev) | `gemini-enterprise-app-dev_1789459096736` in `ssg-prj-agent-apps-prod` (`111908506219`, `eu`) | `GE_APPS` in `tasks.py` |
| Who sees the agent | `listing_users` of the slot in `agent.yaml`, as `user:<address>` | `agent.yaml` |

---

## 8. The existing contract agent

`agents/sgb_contract_agent/` was built before the template. It works and its
tests pass, but it does not follow this structure: it deploys with a
`Makefile` and shell scripts, keeps deployment state in several files instead
of `agent.yaml`, and has no eval set. `check --all` skips it until it is
migrated. Use the template, not this folder, as the example for new agents.
