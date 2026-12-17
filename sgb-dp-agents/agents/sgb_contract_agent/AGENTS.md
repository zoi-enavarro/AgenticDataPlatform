# AGENTS.md — sgb_contract_agent Agent Instructions

> Tool-neutral. `CLAUDE.md` (Claude Code) and `GEMINI.md` (gemini-cli /
> Antigravity) are one-line files that import this one with `@AGENTS.md`;
> Codex, Cursor and other tools that follow the
> [agents.md](https://agents.md) convention read it directly.

SGB contract review agent (Google ADK), deployed to Vertex AI Agent Engine.
Its DOCX MCP server lives in the separate **sgb-dp-mcp** repo at
`mcp/sgb-docx-templater-mcp/` (Cloud Run service `sgb-docx-templater-mcp`) —
see that project's own README. The agent reaches it over HTTP only
(`DOCX_MCP_URL`, required); report rendering changes belong in that repo, and
`sgb_contract_agent/report_labels.py` must stay in sync with its
`_INTERNAL_LABELS`.

## Metadata and Architecture

Read [`fact_sheet.yaml`](fact_sheet.yaml) and [`docs/spec.md`](docs/spec.md)
before changing tools, rules, or prompts, and keep them current with any
lifecycle, tool, or ownership changes. Per-agent `.okf/` bundles are retired in
favor of `fact_sheet.yaml`, `docs/spec.md`, and the centralized repository
documentation under `../../docs/` (`docs/01-agent-architecture/`,
`docs/02-agent-development-guide/`, `docs/03-runbooks/`, and
`docs/04-playbooks/`).

## Deployment & Quality Gates

From the repo root:

    uv run tasks.py check sgb_contract_agent
    uv run tasks.py eval sgb_contract_agent

Deploying to Vertex AI Agent Engine and registering in Gemini Enterprise runs
only in the Azure DevOps pipeline `sgb-dp-agents`
([`../../.azuredevops/azure-pipelines.yml`](../../.azuredevops/azure-pipelines.yml),
implementation in `sgb-dp-pipeline-templates`). Open a pull request into
`develop` (dev) or `main` (prod, with approval gate) per ADR-023 — do not use a
local `Makefile`. See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) for runtime
details.
