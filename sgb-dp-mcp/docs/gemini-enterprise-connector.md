# Connecting SGB MCP Servers Directly to Gemini Enterprise (Custom MCP Connector)

This document provides the authoritative technical reference for configuring an SGB MCP server as a **Custom MCP Server Data Store** directly inside **Gemini Enterprise** (Google Cloud Discovery Engine / Agent Builder), enabling citizen users in Gemini Enterprise chat to invoke MCP tools natively alongside connectors like Gmail, Drive, Jira, and SharePoint.

---

## 1. Architectural Overview

```mermaid
flowchart TD
    subgraph UI["Gemini Enterprise Chat UI"]
        User["Citizen User"] -->|"Chat Query"| GEApp["Gemini Enterprise App\n(Model Armor Protected)"]
    end

    subgraph IdP["Corporate Identity Provider"]
        GEApp -->|"3-Legged OAuth 2.0\n(Auth Code Flow)"| Entra["Microsoft Entra ID / Google IdP"]
        Entra -->|"access_token (Bearer)"| GEApp
    end

    subgraph GW["Egress Bridge (europe-west1)"]
        GEApp -->|"StreamableHTTP /mcp\nAuthorization: Bearer <token>"| Gateway["Agent Gateway\n(ssg-agent-gateway-dev / prod)"]
    end

    subgraph VPC["Internal VPC / Private Service Connect"]
        Gateway -->|"Private Service Connect"| CloudRun["Cloud Run MCP Service\n(e.g., sgb-docx-templater-mcp)"]
    end
```

### Key Technical Characteristics
- **Native Connector**: Sits directly under **Gemini Enterprise > Data stores > Create data store > Custom MCP Server**.
- **Transport**: Requires **StreamableHTTP** (FastMCP stream transport). Legacy Server-Sent Events (SSE) is *not* supported by Gemini Enterprise.
- **Action Discovery**: Gemini Enterprise automatically executes `tools/list` against the MCP endpoint to introspect available tools and surfaces them as **Actions** in the console.
- **Network Egress & Dual Gateways**: Outbound tool invocations route via the regional **Agent Gateway** (`europe-west1`) through Private Service Connect (PSC). Google Secure Web Proxy (SWP) inspects traffic directed to PSC endpoint `240.0.0.2:443` and enforces exact-string FQDN matching against the Agent Registry:
  - **Dev App** (`gemini-enterprise-app-dev_1789459096736`) routes through `ssg-agent-gateway-dev` (hosted in `ssg-prj-agent-apps-prod`, `europe-west1`), which is linked via `registries` to `//agentregistry.googleapis.com/projects/ssg-prj-agents-dev/locations/europe-west1`.
  - **Prod App** (`gemini-enterprise-app-prod`) routes through `ssg-agent-gateway-prod` (hosted in `ssg-prj-agent-apps-prod`, `europe-west1`), which is linked via `registries` to `//agentregistry.googleapis.com/projects/ssg-prj-agents-prod/locations/europe-west1`.
- **FQDN Registration**: Each Cloud Run MCP service (e.g., `sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app`) must be registered in its environment-scoped Agent Registry (`ssg-prj-agents-dev` or `ssg-prj-agents-prod`, `europe-west1`) with `interfaces.url = "https://<bare-fqdn>"` (no `/mcp` suffix in the Agent Registry entry; `/mcp` is configured only in the Gemini Enterprise connector URL and `DOCX_MCP_URL`) and `protocol_binding = "JSONRPC"`. Wildcards (`*.run.app`) and `placeholder.invalid` URLs are rejected.
- **Cross-Project IAM Requirements**:
  - `service-111908506219@gcp-sa-networkservices.iam.gserviceaccount.com` and `service-111908506219@gcp-sa-discoveryengine.iam.gserviceaccount.com` require `roles/agentregistry.viewer` and `roles/cloudapiregistry.viewer` on `ssg-prj-agents-dev` and `ssg-prj-agents-prod`.
  - `service-111908506219@gcp-sa-discoveryengine.iam.gserviceaccount.com` requires `roles/iap.egressor` on `ssg-prj-agent-apps-prod` and `ssg-prj-agents-{dev,prod}`, plus `roles/run.invoker` on the target Cloud Run v2 MCP service (`sgb-docx-templater-mcp`).
  - Pro-code Reasoning Engines (`sgb_contract_agent`) attaching to `ssg-agent-gateway-dev` / `ssg-agent-gateway-prod` require `roles/networkservices.viewer` and `roles/iap.egressor` on `ssg-prj-agent-apps-prod` and their workload project, plus a 60–90s wait after re-attaching `agentGatewayConfig` for Secure Web Proxy route compilation.

---

## 2. Console Configuration Mask Reference

When creating a **Custom MCP Server** data store in the Google Cloud Console, you are presented with the **Authentication Settings** mask:

```text
Authentication settings
Select your authentication method:
(•) OAuth 2.0
( ) No authentication
```

### Field-by-Field Values

| Field | Description | Microsoft Entra ID (M365 / `@sgb-trafo.de`) | Google Cloud Identity / OAuth |
|---|---|---|---|
| **Authentication Method** | Protocol selection | Select `OAuth 2.0` | Select `OAuth 2.0` |
| **MCP Server URL \*** | Target service endpoint | `https://<service-url>.a.run.app/mcp` | `https://<service-url>.a.run.app/mcp` |
| **Authorization URL \*** | User consent login endpoint | `https://login.microsoftonline.com/<SGB_TENANT_ID>/oauth2/v2.0/authorize` | `https://accounts.google.com/o/oauth2/v2/auth` |
| **Authorization URL Parameters** | Extra query params | `&prompt=consent` *(forces consent dialog)* | `&access_type=offline&prompt=consent` |
| **Token URL \*** | Token exchange endpoint | `https://login.microsoftonline.com/<SGB_TENANT_ID>/oauth2/v2.0/token` | `https://oauth2.googleapis.com/token` |
| **Client ID \*** | OAuth Application ID | Application (Client) ID from Azure App Registration | Client ID from GCP OAuth Credentials |
| **Client Secret** | OAuth Application Secret | Client Secret from Azure App Registration | Client Secret from GCP OAuth Credentials |
| **Scopes** | Requested OAuth scopes | `openid profile email` *(or custom API scope)* | `openid email profile` |
| **Enable PKCE Support** | RFC 7636 Proof Key | **Checked** *(recommended for Entra ID)* | **Checked** *(supported by Google)* |
| **Use HTTP Basic Authentication** | Token endpoint auth mode | **Unchecked** *(Entra ID expects credentials in POST body)* | **Checked** *(Google token endpoint supports Basic auth)* |

> [!IMPORTANT]
> **OAuth Redirect URI**: When you save the configuration in Gemini Enterprise or click **Verify Auth**, Gemini Enterprise outputs a callback Redirect URI (e.g., `https://vertexaisearch.cloud.google.com/oauth/callback`). You **must** copy this URI and register it under the **Redirect URIs** in your Azure Entra ID App Registration or Google OAuth Client ID settings.

---

## 3. End-to-End Authentication Flow

1. **User Request**: A citizen user types in Gemini Enterprise: *"Generate a branded transformer sales contract for Project Pegasus."*
2. **Consent & Auth Exchange**:
   - If the user has not yet consented, Gemini Enterprise displays a prompt to authorize the MCP tool.
   - The user completes SSO login via Microsoft Entra ID / Google.
   - Gemini Enterprise receives an authorization code, exchanges it at `Token URL` using the Client ID and Secret, and receives an `access_token`.
3. **Execution**:
   - Gemini Enterprise sends a StreamableHTTP POST request to `<MCP Server URL>` with:
     ```http
     Authorization: Bearer <User_OAuth_Access_Token>
     Content-Type: application/json
     ```
4. **Server Validation (`sgb_mcp_core`)**:
   - `sgb_mcp_core.auth` verifies that a valid token is present.
   - The MCP tool executes using the user's delegated identity (never falling back to host ADC).
   - Structured telemetry is emitted to `sgb-agent-feedback-mcp-<service>` in Google Cloud Logging.
   - Result is returned via StreamableHTTP to Gemini Enterprise, scanned by Model Armor, and displayed to the user.

---

## 4. When to Use "No authentication"

The UI provides a `No authentication` radio button. 
- **Allowed Use**: Internal developer testing when Cloud Run is deployed with `--allow-unauthenticated` inside a closed VPC or behind Agent Gateway.
- **Production Standard**: **Strictly Prohibited** for production tools that access corporate data or generate legal/financial documents. All production MCP data stores must use **OAuth 2.0**.

---

## 5. Enabling Actions in Gemini Enterprise

After creating the Custom MCP Data Store:
1. Navigate to **Gemini Enterprise > Data stores > [Your Custom MCP Data Store]**.
2. Click **Actions > Reload custom actions**.
3. Review the discovered tools from `tools/list` (e.g., `generate_branded_docx`).
4. Select the checkboxes for the tools you wish to expose to users and click **Enable actions**.
5. In your Gemini Enterprise Chat Engine (`gemini-enterprise-app-dev_1789459096736` for Dev, or `gemini-enterprise-app-prod` for Prod), attach the data store under **Configurations > Tools / Data Stores**.
