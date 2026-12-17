# agents/

ADK agents developed for SGB-SMIT. Each agent is a self-contained project in
its own subfolder. New agents are created with `uv run tasks.py new-agent <name>`
from [`../templates/agent/`](../templates/agent/) and must pass
`uv run tasks.py check <name>`. MCP servers live in the separate **sgb-dp-mcp**
repo (see [`../mcp/README.md`](../mcp/README.md)).

| Agent | Purpose | On template | Docs |
|-------|---------|-------------|------|
| [`sgb_contract_agent/`](sgb_contract_agent/) | Multi-BU legal contract review (DT, LPT, PT) — evaluates contracts against BU checklists, flags escalation-tier deviations, generates customer negotiation + internal audit Word reports via the `sgb-docx-templater-mcp` service (sgb-dp-mcp repo) | Yes (template 1.2.0) | [README](sgb_contract_agent/README.md) · [deployment](sgb_contract_agent/docs/DEPLOYMENT.md) |
