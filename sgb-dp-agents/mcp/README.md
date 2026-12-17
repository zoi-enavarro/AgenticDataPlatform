# mcp/

MCP servers that back the agents in the sibling [`../agents/`](../agents/)
folder now live in their own repository, **sgb-dp-mcp** (Azure DevOps:
[`sgb-dp-mcp`](https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_git/sgb-dp-mcp),
branch `docx-templater-mcp`). On this branch there is no MCP server in this
repo; this folder only holds this pointer.

| MCP server (in sgb-dp-mcp) | Cloud Run service | Serves | Purpose |
|----------------------------|-------------------|--------|---------|
| `mcp/sgb-docx-templater-mcp/` (package `docx_templater_mcp`) | `sgb-docx-templater-mcp` | [`agents/sgb_contract_agent/`](../agents/sgb_contract_agent/) | Renders the Word (`.docx`) contract-review reports |

Build, tests, deploy and the `run.invoker` grant (`make grant-invoker`) are
done from that repo. Agents reach it over Streamable HTTP via `DOCX_MCP_URL`.
