# AGENTS.md — agent_health_agent

> `CLAUDE.md` and `GEMINI.md` import this file with `@AGENTS.md`. Read the
> repo root [`AGENTS.md`](../../AGENTS.md) as well.

Agent Health Agent. Google ADK agent on Vertex AI Agent Engine, listed in Gemini
Enterprise. Created from `templates/agent` version 1.4.0.

## Where things go

| Folder | Holds |
|--------|-------|
| `agent_health_agent/agent.py` | Root agent wiring only: model, instruction, tool list |
| `agent_health_agent/workflow/` | Stages, sub-agents, callbacks |
| `agent_health_agent/rules/` | Decisions with one right answer, in plain Python |
| `agent_health_agent/tools/` | Function tools and tool clients (MCP, Google, APIs, A2A) |
| `agent_health_agent/instructions/` | Prompts as Markdown |
| `agent_health_agent/knowledge/` | Values the rules read (YAML, Markdown) |
| `tests/` | Unit tests; `tests/eval/` holds ADK eval sets |
| `docs/spec.md` | The approved one-page spec |

**The model judges, code decides.** Thresholds, approvers, routing and output
language are computed in `rules/` from values in `agent_health_agent/knowledge/` and covered by
unit tests. Never ask the prompt to decide them.

## Commands

From the repo root:

    uv run tasks.py check agent_health_agent
    uv run tasks.py eval agent_health_agent

Deploying and registering the agent is not a `tasks.py` command: it runs only in the Azure DevOps
pipeline `sgb-dp-agents` (code in the `sgb-dp-pipeline-templates` repo). Open a pull request into `main` and the
pipeline deploys the agent you changed to dev; merging into `main` runs `SyncDevInfra` and queues prod behind the `agentic-apps-prod` 4-eyes approval gate, or use Pipelines > sgb-dp-agents > Run pipeline.

From this folder:

    uv run pytest -q
    uv run adk web .

## Metadata and Architecture

Read `fact_sheet.yaml` and `docs/spec.md` before changing tools, rules, or prompts, and keep
them up to date with any lifecycle, tool, or ownership changes. For platform standards,
refer to the centralized documentation hierarchy under the repository root
`docs/` (`docs/01-agent-architecture/`, `docs/02-agent-development-guide/`,
`docs/03-runbooks/`, and `docs/04-playbooks/`).
