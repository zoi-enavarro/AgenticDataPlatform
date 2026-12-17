# AGENTS.md — {{name}}

> `CLAUDE.md` and `GEMINI.md` import this file with `@AGENTS.md`. Read the
> repo root [`AGENTS.md`](../../AGENTS.md) as well.

{{title}}. Google ADK agent on Vertex AI Agent Engine, listed in Gemini
Enterprise. Created from `templates/agent` version {{template_version}}.

## Where things go

| Folder | Holds |
|--------|-------|
| `{{name}}/agent.py` | Root agent wiring only: model, instruction, tool list |
| `{{name}}/workflow/` | Stages, sub-agents, callbacks |
| `{{name}}/rules/` | Decisions with one right answer, in plain Python |
| `{{name}}/tools/` | Function tools and tool clients (MCP, Google, APIs, A2A) |
| `{{name}}/instructions/` | Prompts as Markdown |
| `{{name}}/knowledge/` | Values the rules read (YAML, Markdown) |
| `tests/` | Unit tests; `tests/eval/` holds ADK eval sets |
| `fact_sheet.yaml` | Executive fact sheet metadata and lifecycle state |
| `docs/spec.md` | The approved one-page spec |

**The model judges, code decides.** Thresholds, approvers, routing and output
language are computed in `rules/` from values in `{{name}}/knowledge/` and covered by
unit tests. Never ask the prompt to decide them.

## Commands

From the repo root:

    uv run tasks.py check {{name}}
    uv run tasks.py eval {{name}}

Deploying and registering the agent is not a `tasks.py` command: it runs only in the Azure DevOps
pipeline `sgb-dp-agents` (code in the `sgb-dp-pipeline-templates` repo). Open a pull request into `main` and the
pipeline deploys the agent you changed to dev; or use Pipelines > sgb-dp-agents > Run pipeline.

From this folder:

    uv run pytest -q
    uv run adk web .

## Metadata and Architecture

Read `fact_sheet.yaml` before changing tools, rules, or prompts, and keep it up to
date with any lifecycle, tool, or ownership changes. For platform standards,
refer to the centralized documentation hierarchy under the repository root
`docs/` (`docs/01-agent-architecture/`, `docs/02-agent-development-guide/`,
`docs/03-runbooks/`, and `docs/04-playbooks/`).
