# AGENTS.md — sgb_order_confirmation_agent

> `CLAUDE.md` and `GEMINI.md` import this file with `@AGENTS.md`. Read the
> repo root [`AGENTS.md`](../../AGENTS.md) as well.

SGB Order Confirmation Agent. Google ADK agent on Vertex AI Agent Engine, listed in Gemini
Enterprise. Created from `templates/agent` version 1.4.0.

## Where things go

| Folder | Holds |
|--------|-------|
| `sgb_order_confirmation_agent/agent.py` | Root agent wiring only: model, instruction, tool list |
| `sgb_order_confirmation_agent/workflow/` | Stages, sub-agents, callbacks |
| `sgb_order_confirmation_agent/rules/` | Decisions with one right answer, in plain Python |
| `sgb_order_confirmation_agent/tools/` | Function tools and tool clients (MCP, Google, APIs, A2A) |
| `sgb_order_confirmation_agent/instructions/` | Prompts as Markdown |
| `sgb_order_confirmation_agent/knowledge/` | Values the rules read (YAML, Markdown) |
| `tests/` | Unit tests; `tests/eval/` holds ADK eval sets |
| `docs/spec.md` | The approved one-page spec |

**The model judges, code decides.** Document contamination filtering, document precedence (`Änderung zur AB`, `STORNO`, `Bestelländerung`, `Preisanpassung`), bipartite position matching, commercial/technical tolerances (`±10 %` weight/dimensions, `0,00 EUR` price tolerance), SGB baseline clauses (`Orgalime S`, `CBAM`), and escalation categories (`GREEN`, `YELLOW`, `RED`) are computed deterministically in `rules/` from values in `sgb_order_confirmation_agent/knowledge/dt_reconciliation_policy.yaml` and covered by unit tests. Never ask the prompt to decide them.

## Commands

From the repo root:

    uv run tasks.py check sgb_order_confirmation_agent
    uv run tasks.py eval sgb_order_confirmation_agent

Deploying and registering the agent is not a `tasks.py` command: it runs only in the Azure DevOps
pipeline `sgb-dp-agents` (code in the `sgb-dp-pipeline-templates` repo). Open a pull request into `main` and the
pipeline deploys the agent you changed to dev; or use Pipelines > sgb-dp-agents > Run pipeline.

From this folder:

    uv run pytest -q
    uv run adk web .

## Knowledge bundle

Read `.okf/index.md` before changing tools, rules or prompts. Update it in the
same change: follow `.agents/skills/okf-update/SKILL.md`.
