# AGENTS.md — sgb_weld_inspection_agent

> `CLAUDE.md` and `GEMINI.md` import this file with `@AGENTS.md`. Read the
> repo root [`AGENTS.md`](../../AGENTS.md) as well.

SGB Weld Inspection Agent. Google ADK agent on Vertex AI Agent Engine, listed in Gemini
Enterprise. Created from `templates/agent` version 1.4.0.

## Where things go

| Folder | Holds |
|--------|-------|
| `sgb_weld_inspection_agent/agent.py` | Root agent wiring only: model, instruction, tool list |
| `sgb_weld_inspection_agent/workflow/` | Stages, sub-agents, callbacks |
| `sgb_weld_inspection_agent/rules/` | Decisions with one right answer, in plain Python |
| `sgb_weld_inspection_agent/tools/` | Function tools and tool clients (MCP, Google, APIs, A2A) |
| `sgb_weld_inspection_agent/instructions/` | Prompts as Markdown |
| `sgb_weld_inspection_agent/knowledge/` | Values the rules read (YAML, Markdown) |
| `tests/` | Unit tests; `tests/eval/` holds ADK eval sets |
| `docs/spec.md` | The approved one-page spec |

**The model judges, code decides.** Thresholds, approvers, routing and output
language are computed in `rules/` from values in `sgb_weld_inspection_agent/knowledge/` and covered by
unit tests. Never ask the prompt to decide them.

## Commands

From the repo root:

    uv run tasks.py check sgb_weld_inspection_agent
    uv run tasks.py eval sgb_weld_inspection_agent

Deploying and registering the agent is not a `tasks.py` command: it runs only in the Azure DevOps
pipeline `sgb-dp-agents` (code in the `sgb-dp-pipeline-templates` repo). Open a pull request into `main` and the
pipeline deploys the agent you changed to dev; or use Pipelines > sgb-dp-agents > Run pipeline.

From this folder:

    uv run pytest -q
    uv run adk web .

## Knowledge bundle

Read `.okf/index.md` before changing tools, rules or prompts. Update it in the
same change: follow `.agents/skills/okf-update/SKILL.md`.
