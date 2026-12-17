---
type: TechnicalConcept
title: "Tool Integration and FastMCP Microservice Protocols"
status: stable
---

# Tool Integration and FastMCP Microservice Protocols

## 1. Tool Typology in SGB-SMIT Agent Platform

All tools invoked by an agent must be declared in `agent.yaml` under `tools`:

| Tool Type | Execution Location | Best Used For | Example |
| :--- | :--- | :--- | :--- |
| `own` | In-process Python (`tools/`) | Rule wrappers, data formatting, in-memory filtering | `select_output_language` |
| `mcp` | Cloud Run microservice (`sgb-dp-mcp`) | Heavy CPU compute, headless document generation | `sgb-docx-templater-mcp` |
| `google` | Google-managed service | Grounded enterprise search, structured BigQuery queries | `bigquery_data_agent` |
| `apis` | External REST endpoint | Enterprise ticketing, SAP LeanIX, CRM lookups | `sap_order_lookup` |
| `agents` | Peer Agent (A2A Protocol) | Cross-domain agent handoffs | `pricing_agent` |

## 2. FastMCP Architecture & Integration Pattern

FastMCP provides high-performance, stateless tool endpoints deployed as Serverless containers on Google Cloud Run. Communication utilizes HTTP/SSE with structured Pydantic models.

```mermaid
sequenceDiagram
    participant Agent as Vertex Reasoning Engine
    participant FastMCP as Cloud Run FastMCP Server (sgb-dp-mcp)
    participant GCS as Cloud Storage Bucket
    
    Agent->>FastMCP: HTTP POST /mcp/call (JSON-RPC + Pydantic Payload)
    Note over FastMCP: Validates input schema<br/>Renders Word Document (.docx)
    FastMCP->>GCS: Upload generated document
    GCS-->>FastMCP: Stored object URI
    FastMCP->>GCS: Generate 60-min Signed URL
    GCS-->>FastMCP: Signed HTTPS URL
    FastMCP-->>Agent: Return Tool Result { status: "success", download_url: "..." }
```

## 3. Authoring FastMCP Tool Clients in Python

In `agents/<name>/<name>/tools/mcp_client.py`:

```python
from __future__ import annotations
import os
import httpx
from pydantic import BaseModel, Field

class ContractReportPayload(BaseModel):
    contract_id: str = Field(..., description="Unique contract identifier")
    bu: str = Field(..., pattern=r"^(dt|pt|lpt)$")
    findings: list[dict] = Field(..., min_length=1)

async def generate_contract_report(payload: ContractReportPayload) -> dict:
    """Invokes the FastMCP DOCX templater microservice."""
    mcp_url = os.environ.get("DOCX_MCP_URL")
    if not mcp_url:
        raise ValueError("DOCX_MCP_URL environment variable is not configured.")

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{mcp_url}/render-contract-report",
            json=payload.model_dump(),
            headers={"Content-Type": "application/json"}
        )
        response.raise_for_status()
        return response.json()
```

## 4. Error Handling & Circuit Breaking
- **Input Validation**: Client and server enforce Pydantic validation before payload processing.
- **Explicit Exceptions**: Never swallow errors (`except Exception: pass`). Return typed error objects with correlation IDs.
- **Timeouts**: FastMCP requests must enforce a hard client timeout (max 30 seconds).

## 5. Discover Before You Build

Before building a new `mcp`, `agents` or `google` tool, check live GCP whether something already covers the need. There is no static registry file in this repo.

### 5.1 MCP servers and A2A agents: Agent Registry

Google Cloud Agent Registry (`agentregistry.googleapis.com`) is the fleet-wide catalog. It has its own MCP server:

| | |
| :--- | :--- |
| Endpoint | `https://agentregistry.googleapis.com/mcp` (streamable HTTP) |
| Auth | ADC with `roles/mcp.toolUser`; `tasks.py doctor` only confirms that ADC works, not this grant |
| Discovery tools | `search_mcp_servers` / `list_mcp_servers` (kind `mcp`), `search_agents` / `list_agents` (kind `agents`) |

An empty result means nothing is registered yet, not that nothing exists: a Cloud Run server such as `sgb-docx-templater-mcp` is not guaranteed to be auto-registered. Ask the team before treating a miss as "safe to build new". Inspect the live registry state with `uv run tasks.py inspect-registry`.

### 5.2 BigQuery: Data Agents only, no raw SQL

The only BigQuery access for an agent is `google: bigquery_data_agent`, which wraps ADK's `DataAgentToolset` (Conversational Analytics API). Discover candidates with `list_accessible_data_agents` / `get_data_agent_info` against the target project. If no Data Agent covers the dataset, provisioning one is a blocker for the developer to resolve; `add-tool` never falls back to direct SQL.

### 5.3 Microsoft 365 data: Gemini Enterprise connectors

Agents that need Outlook, OneDrive or SharePoint data consume the connectors already activated in Gemini Enterprise instead of writing a custom MCP service. Library: `libs/sgb_ge_connectors` (targets Discovery Engine `v1alpha`).

- **Central provisioning**: the connectors live in `ssg-prj-agent-apps-prod` (`eu`) and serve dev and prod agents, so the tenant consent cycle runs once. Dev and prod are separated at engine level (`GE_ENGINE_ID`): dev agents target the dev engine, prod agents their own prod engine, each with its own session context and RBAC.
- **Connectors**: `outlook`, `onedrive`, `sharepoint`.
- **Safety policy**: sending mail (`send_mail`, `reply_*`, `forward_*`), deletions (`delete_*`), permission changes (`share_*`) and calendar invitations with attendees are permanently blocked. Read, list and search capabilities (`read_mail`, `read_calendar`, `read_contacts`, `read_files`, `read_documents`) and the opt-in staging capabilities (`stage_draft`, `stage_calendar_event` without attendees, `stage_files`, `stage_documents`) are governed per capability.
- **Authentication (dual path)**: `build_connector_tools_local` uses local developer credentials; a deployed agent uses `build_connector_tools_ge` with `GeminiEnterpriseUserAuthorizedTool`.
- **Live check**: `python -m sgb_ge_connectors.cli_verify verify-all` confirms connectivity, token validity and search end to end.

Code patterns for every tool type: `.agents/skills/add-tool/tool-types.md`.

## 6. Cross-References
- [Overview](../01-agent-architecture/overview.md)
- [FastMCP Incident Playbook](../04-playbooks/fastmcp-circuit-breaker-incident.md)
