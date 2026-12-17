# Tool types

Reference for `add-tool`. Each snippet was checked against `google-adk` 2.10.
The template's `select_output_language` in `templates/agent/{{name}}/tools/` is
the working example of an own tool.

## Discovery: check before you build

Before writing a new `mcp` or `agents` tool, or a `google: bigquery_data_agent`
tool, check what already exists. This is a live GCP check, not a static file —
there is no local registry or inventory file to grep.

**MCP servers and A2A agents — Agent Registry.** Google Cloud's Agent
Registry is the fleet-wide catalog of registered MCP servers and agents
(`agentregistry.googleapis.com`, the same API the agent-gateway Terraform in
`sgb-dp-mcp` enables). Query its own MCP server:

- Endpoint: `https://agentregistry.googleapis.com/mcp` (streamable HTTP),
  authenticated with ADC — the same `gcloud auth application-default login`
  credentials `tasks.py doctor` already verifies work at all, though it
  doesn't check the specific `roles/mcp.toolUser` grant this call needs; if
  the call is denied, that grant is what's missing.
- Call `search_mcp_servers` with the capability the agent needs (e.g. "docx
  report generation"), or `list_mcp_servers` to enumerate everything in
  `ssg-prj-agents-dev`. Use `search_agents` / `list_agents` the same way for
  the `agents` tool kind.
- An empty result means nothing is registered yet — proceed to build, and
  say so explicitly rather than silently treating it as "checked, found
  nothing" vs. "didn't check."
- A server deployed on Cloud Run (like `sgb-docx-templater-mcp`) is not
  guaranteed to be auto-registered the way GKE-labelled or official Google
  servers are — a miss here doesn't prove the server doesn't exist, only
  that it isn't (yet) in the registry. If unsure, ask the developer.

**BigQuery — Data Agents.** There is no raw SQL tool type any more; every
BigQuery connection goes through a pre-configured Data Agent. Discovery is a
tool call, not a lookup table — use `DataAgentToolset`'s own
`list_accessible_data_agents` / `get_data_agent_info` (see below) against
the target project to find the Data Agent that covers the dataset. If none
covers it, that's a blocker to raise with the developer (provision a Data
Agent for that dataset first) — `add-tool` does not fall back to building
direct SQL access.

## own — Python function

A plain function with type hints and a docstring. ADK turns it into a tool; the
docstring is what the model reads. Decisions stay in `rules/`.

```python
from ..rules.approval import required_approver


def determine_discount_approver(deal_value: float, discount_pct: float) -> dict:
    """Return who must approve a discount on a deal.

    Args:
        deal_value: Total deal value in EUR before discount.
        discount_pct: Requested discount in percent.
    """
    try:
        decision = required_approver(deal_value, discount_pct)
    except ValueError as exc:
        return {"error": str(exc)}
    return {"approver": decision.approver, "reason": decision.reason}
```

### own — delegated OAuth to a Google API (Gemini Enterprise)

When a tool must call a Google API as the signed-in Gemini Enterprise user
(not as the agent's own service account), wrap it with `ge_authorized_tool`
from `sgb_agent_auth` (AB#53840/#53844). It extracts the delegated OAuth
token from session state and injects it as a `credential` argument; if no
token is present it returns `{"error": "AuthenticationRequired", ...}`
instead of calling your function.

Steps to opt in. All agents use **one** OAuth client (secret `ge-oauth-client`), but each agent gets its **own**
Gemini Enterprise authorization built from it, `sgb-ge-user-auth-<agent name with hyphens>` (ADR-016): Discovery
Engine binds an authorization to a single agent, so a shared one fails the second agent's `publish` with
"is used by another agent". There is nothing to create by hand:

1. In `agent.yaml`, `user_authorization: true` must be set in every slot (the template ships it as `true`;
   `tasks.py check` fails if any slot has it off, whether or not the agent has a tool that needs the token).
2. Wrap the tool as below and say in its docstring which Google scope it uses. The scopes belong to the OAuth
   client's authorization, not to your agent: if the tool needs a scope it does not grant, ask the platform team
   to change it for the whole fleet.
3. `tasks.py deploy` sets `AUTH_ID=sgb-ge-user-auth-<agent>` on the engine; `tasks.py publish` creates or updates
   that authorization from the shared OAuth client (`scripts/ensure_ge_authorization.py --auth-id <id>`) and binds
   it to the agent's listing. `sgb_contract_agent` keeps the original `sgb-ge-user-auth`. The ID is derived by
   `ge_authorization_id` in `agent_deploy.py` (sgb-dp-pipeline-templates), never typed in `agent.yaml`.
4. Never read user data with the agent's own service account instead.

```python
from sgb_agent_auth import ge_authorized_tool


@ge_authorized_tool
def list_my_calendar_events(max_results: int, credential=None) -> dict:
    """Return the signed-in user's upcoming calendar events.

    Args:
        max_results: Maximum number of events to return.

    CRITICAL: Never use this tool if the user has not been authenticated —
    check for an AuthenticationRequired error before retrying.
    """
    # Use `credential` (a google.adk.auth.auth_credential.AuthCredential)
    # to call the Calendar API on the user's behalf. Never call this tool's
    # own service account scopes here — that would defeat delegated auth.
    ...
```

### own — context caching for flagship agents

Agents with 5 or more `tools.own` entries, or prompt instructions over
roughly 2,000 tokens, should enable Vertex AI context caching to cut
recurring input-token billing. `sgb_agent_auth` provides the sizing rule and
config object; wire the result into your deployment config in `deploy_agent`
(`tasks.py`), not into `agent.py`:

```python
from sgb_agent_auth import create_agent_cache_config

cache_config = create_agent_cache_config(
    agent_name="{{name}}",
    tool_count=len(root_agent.tools),
    estimated_prompt_tokens=2500,
)
# cache_config is None below the threshold, or a ContextCacheConfig otherwise.
```

### Negative guardrails are mandatory past 5 tools

`tasks.py check` fails any agent with more than 5 `tools.own` entries unless
every one of those tools' docstrings contains a line starting with
`CRITICAL: Never use this tool if...`. Add it even for tools that seem safe
— state the one condition under which the model must not call it (missing
auth, wrong document type, destructive action, etc.).

## mcp — server from sgb-dp-mcp

Streamable HTTP with a Google ID token per request. Returns `None` when the URL
is unset so the agent runs locally.

```python
import os
from urllib.parse import urlsplit

from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams
from google.auth.transport.requests import Request
from google.oauth2 import id_token


def docx_toolset() -> McpToolset | None:
    url = os.environ.get("DOCX_MCP_URL")
    if not url:
        return None
    audience = "{0.scheme}://{0.netloc}".format(urlsplit(url))
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(url=url),
        header_provider=lambda _ctx: {"Authorization": f"Bearer {id_token.fetch_id_token(Request(), audience)}"},
    )
```

## google — BigQuery Data Agent

The only way an agent gets BigQuery access — there is no raw SQL tool type.
Requires a Data Agent already provisioned over the target dataset (found via
"Discovery" above). It wraps the Conversational Analytics API: the model
asks in natural language, the Data Agent's own pre-configured semantic layer
resolves it, no SQL generation and no direct table access in this agent.

```python
import google.auth
from google.adk.tools.data_agent.credentials import DataAgentCredentialsConfig
from google.adk.tools.data_agent.config import DataAgentToolConfig
from google.adk.tools.data_agent.data_agent_toolset import DataAgentToolset

credentials, _ = google.auth.default()
DataAgentToolset(
    credentials_config=DataAgentCredentialsConfig(credentials=credentials),
    data_agent_tool_config=DataAgentToolConfig(max_query_result_rows=100),
    # list_accessible_data_agents / get_data_agent_info are the discovery
    # calls from the "Discovery" section above; keep only ask_data_agent
    # once the right Data Agent's resource name is known and pinned.
    tool_filter=["ask_data_agent"],
)
```

Declare the resource name of the Data Agent it talks to in `agent.yaml`
under `tools.google: bigquery_data_agent`, the same way an `mcp` entry pins
a server version — don't let the agent re-discover it on every run.

## google — Vertex AI Search

```python
import os

from google.adk.tools import VertexAiSearchTool

VertexAiSearchTool(
    data_store_id=os.environ["SEARCH_DATA_STORE_ID"],
    bypass_multi_tools_limit=True,  # needed to use it next to function tools
)
```

## apis — OpenAPI or Application Integration

Keep the spec file inside the package so it deploys with the agent, for example
`<name>/knowledge/apis/crm.yaml`, and declare it as
`spec: <name>/knowledge/apis/crm.yaml`.

```python
from pathlib import Path

from google.adk.tools.openapi_tool import OpenAPIToolset

OpenAPIToolset(
    spec_str=(Path(__file__).resolve().parents[1] / "knowledge" / "apis" / "crm.yaml").read_text(encoding="utf-8"),
    spec_str_type="yaml",
)
```

For Application Integration connectors use
`google.adk.tools.application_integration_tool.ApplicationIntegrationToolset`.

## agents — another agent over A2A

Needs `google-adk[a2a,gcp]` in `pyproject.toml`.

```python
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent

RemoteA2aAgent(name="pricing_agent", agent_card=os.environ["PRICING_AGENT_CARD_URL"])
```

Register it under `sub_agents=[...]` or wrap it with `AgentTool`. Declare it in
`agent.yaml` in block style:

```yaml
  agents:
    - name: pricing_agent
      card_url: https://pricing-agent.example/.well-known/agent-card.json
```

## connectors — Gemini Enterprise M365 Connectors

Bridges pre-activated Gemini Enterprise connectors (`outlook`, `onedrive`, `sharepoint`) in Discovery Engine (`ssg-prj-agent-apps-prod` / EU) directly into ADK tools without writing custom MCP microservices.

Outbound message transmission (`send_mail`, `reply_*`, `forward_*`), destructive deletions (`delete_*`), permission/sharing changes (`share_*`), and calendar invitations with external/internal attendees are permanently blocked by platform policy. Read, list, and search capabilities are enabled by default, while non-destructive staging (`stage_draft`, `stage_calendar_event` without attendees, `stage_files`, `stage_documents`) is opt-in per capability.

### Dual-Path Authentication (ADR-016)
- **Local Development / CLI**: Uses `build_connector_tools_local` with a local GCP Bearer token provider (`get_local_gcp_token`) matching the developer's authenticated SGB account.
- **Production / Gemini Enterprise**: Uses `build_connector_tools_ge`, wrapping tools in `GeminiEnterpriseUserAuthorizedTool` (`sgb_agent_auth`) to seamlessly delegate the end-user's stored OAuth refresh token through the Agent Gateway.

```python
# Local test or script:
from sgb_ge_connectors.toolset import build_connector_tools_local
from sgb_ge_connectors.cli_verify import get_local_gcp_token

tools = build_connector_tools_local(
    connector_name="outlook",
    capabilities=["read_mail", "download_attachments"],
    token_provider=get_local_gcp_token,
)

# Deployed agent tools (tools/outlook.py):
from sgb_ge_connectors.toolset import build_connector_tools_ge

outlook_tools = build_connector_tools_ge(
    connector_name="outlook",
    capabilities=["read_mail", "download_attachments"],
)
```

Declare in `agent.yaml`:

```yaml
tools:
  connectors:
    - name: outlook
      capabilities:
        - read_mail
        - download_attachments
    - name: onedrive
      capabilities:
        - read_files
        - stage_files
    - name: sharepoint
      capabilities:
        - read_documents
```

