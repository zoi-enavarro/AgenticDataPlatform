# AGENTS.md — sgb_deal_desk_agent

> `CLAUDE.md` and `GEMINI.md` import this file with `@AGENTS.md`. Read the
> repo root [`AGENTS.md`](../../AGENTS.md) as well.

SGB Deal Desk Agent. Google ADK agent on Vertex AI Agent Engine, listed in Gemini
Enterprise. Created from `templates/agent` version 1.2.0; on template 1.4.0 since 2026-10-20.

## Where things go

| Folder | Holds |
|--------|-------|
| `sgb_deal_desk_agent/agent.py` | Root agent wiring only: model, instruction, tool list |
| `sgb_deal_desk_agent/workflow/` | Stages, sub-agents, callbacks |
| `sgb_deal_desk_agent/rules/` | Decisions with one right answer, in plain Python |
| `sgb_deal_desk_agent/tools/` | Function tools and tool clients (MCP, Google, APIs, A2A) |
| `sgb_deal_desk_agent/instructions/` | Prompts as Markdown |
| `sgb_deal_desk_agent/knowledge/` | Values the rules read (YAML, Markdown) |
| `tests/` | Unit tests; `tests/eval/` holds ADK eval sets |
| `docs/spec.md` | The approved one-page spec |

**The model judges, code decides.** Thresholds, approvers, routing and output
language are computed in `rules/` from values in `sgb_deal_desk_agent/knowledge/` and covered by
unit tests. Never ask the prompt to decide them.

## Commands

From the repo root:

    uv run tasks.py check sgb_deal_desk_agent
    uv run tasks.py eval sgb_deal_desk_agent

Deploying and registering the agent is not a `tasks.py` command: it runs only in the Azure DevOps pipeline
`sgb-dp-agents` (code in the `sgb-dp-pipeline-templates` repo). Open a pull request into `main` and the pipeline
deploys the agent you changed to dev; or use Pipelines > sgb-dp-agents > Run pipeline.

From this folder:

    uv run pytest -q
    uv run adk web .

Run the A2A server (the screen as A2UI) on a laptop, with the values from `.env.example`:

    uv run uvicorn sgb_deal_desk_agent.a2a_app:app --host 0.0.0.0 --port 8080

## Configuration

| Variable | Meaning |
|----------|---------|
| `SGB_RFQ_FILE` | The RFQ workbook `Cores_Overview_Prices` (confidential, never committed). Deployed: `gs://<bucket>/pilot/Cores_Overview_Prices.xlsx`, read with the engine's Agent Identity. Tests and the pipeline eval use `tests/eval/rfq_sample.xlsx`. |
| `SGB_GOES_FILE` | The GOES master file (SGB-SMIT contract prices, confidential, never committed). Deployed: `gs://<bucket>/pilot/GOES_Master_File.xlsx`. Tests and the pipeline eval use `tests/eval/goes_sample.xlsx`. |
| `SGB_STORE_BUCKET` | Bucket that keeps the history and the last good reads (`deal_desk_store/*.json`). Empty: local files under `SGB_HISTORY_DIR`. |
| `AGENT_URL` | Public URL in the agent card (A2A server, local runs). |
| `SGB_EXPECTED_OAUTH_CLIENT` | When set, only access tokens issued to this OAuth client count (ADR-016). |

The bucket, its versioning and the engine's access (`roles/storage.objectUser` for its Agent Identity) are in `infra/`
(Terraform); there are no user or group bindings on it.

## Knowledge bundle

Read `.okf/index.md` before changing tools, rules or prompts. Update it in the
same change: follow `.agents/skills/okf-update/SKILL.md`.
