# ssg-prj-agents

ADK-based AI agents built for SGB-SMIT, and the MCP servers that back them.

**New here? Start with [docs/BUILD_YOUR_FIRST_AGENT.md](docs/BUILD_YOUR_FIRST_AGENT.md).**
How the repo fits together: [docs/STRUCTURE.md](docs/STRUCTURE.md).

## Layout

- [`agents/`](agents/) — one subfolder per agent, each a self-contained
  deployable project. New agents are created from the template.
- [`templates/agent/`](templates/agent/) — the starting folder for every new
  agent.
- [`libs/`](libs/) — shared Python libraries the agents depend on:
  `sgb_agent_auth`, `sgb_ge_connectors` and
  [`sgb_agent_monitoring`](libs/sgb_agent_monitoring/README.md) (user feedback,
  agent health telemetry and FinOps labels; renamed from `sgb_agent_feedback`).
- [`mcp/`](mcp/) — pointer only; MCP servers live in the separate
  **sgb-dp-mcp** repo.
- `tasks.py` — repo commands: `uv run tasks.py --help`.

See each folder's own README for the current inventory and per-project
setup/deployment instructions.

## GCP

Default project: `ssg-prj-agents-dev`. Agent-specific output buckets follow
the pattern `agents-<agent_name>-output` (e.g.
`agents-legal_agent-output` for the contract review agent).
