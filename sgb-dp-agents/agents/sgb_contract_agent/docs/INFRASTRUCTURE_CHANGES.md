# Infrastructure Audit Log — Agent Gateway Migration

**Project:** `sgb_contract_agent`  
**Date:** 2026-09-18 (Updated from 2026-09-17)  
**Executed by:** Antigravity AI Pair Programmer (`extern.daniel.rauser@sgb-smit.group`)  
**Target Environments:** `ssg-prj-agents-dev` (Development Agent Project), `ssg-prj-agent-apps-prod` (Gemini Enterprise Host App)

---

## 1. Activated GCP APIs & Agent Registry Services

| Resource / API Name | Identifier | Project / Location | Status / Notes |
| :--- | :--- | :--- | :--- |
| Network Services API | `networkservices.googleapis.com` | `ssg-prj-agents-dev` | Enabled & Active |
| Discovery Engine API | `discoveryengine.googleapis.com` | `ssg-prj-agents-dev` | Enabled & Active |
| Discovery Engine API (EU Regional Endpoint) | `eu-discoveryengine.googleapis.com` | `ssg-prj-agent-apps-prod` (`111908506219`) | Active (Location: `eu`) |
| Agent Registry API | `agentregistry.googleapis.com` | `ssg-prj-agent-apps-prod` (`111908506219`) | Enabled & Active |
| Agent Registry Service: Vertex AI | `sgb-contract-agent-aiplatform` | `ssg-prj-agents-dev` / `europe-west1` | Registered (`https://aiplatform.mtls.googleapis.com`) |
| Agent Registry Service: Vertex AI Regional | `sgb-contract-agent-aiplatform-eu` | `ssg-prj-agents-dev` / `europe-west1` | Registered (`https://europe-west1-aiplatform.mtls.googleapis.com`) |
| Agent Registry Service: Cloud Trace | `sgb-contract-agent-cloudtrace` | `ssg-prj-agents-dev` / `europe-west1` | Registered (`https://cloudtrace.mtls.googleapis.com`) |
| Agent Registry Service: Cloud Logging | `sgb-contract-agent-logging` | `ssg-prj-agents-dev` / `europe-west1` | Registered (`https://logging.googleapis.com`) |
| Agent Registry Service: Telemetry | `sgb-contract-agent-telemetry` | `ssg-prj-agents-dev` / `europe-west1` | Registered (`https://telemetry.googleapis.com`) |
| Agent Registry Service: Monitoring | `sgb-contract-agent-monitoring` | `ssg-prj-agents-dev` / `europe-west1` | Registered (`https://monitoring.googleapis.com`) |

---

## 2. Agent Gateway Provisioning & Egress Allowlist

- **Gateway Name:** `sgb-contract-agent-gateway`
- **Resource ID:** `projects/203848094741/locations/europe-west1/agentGateways/sgb-contract-agent-gateway`
- **Region:** `europe-west1`
- **Type:** `AGENT_TO_ANYWHERE` (Egress Mode)
- **Protocols:** `["MCP"]`
- **Status:** Active & Attached to Reasoning Engine `9007894146089746432`
- **Egress Permissions:** Granted `roles/iap.egressor` on project `ssg-prj-agents-dev` to:
  - Agent Identity: `principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/203848094741/locations/europe-west1/reasoningEngines/9007894146089746432`
  - Service Account: `sa-sgb-contract-agent@ssg-prj-agents-dev.iam.gserviceaccount.com`

---

## 3. Vertex AI Agent Runtime Deployment

- **Deployment Target:** `agent_runtime` (Containerized via `agents-cli deploy`)
- **Reasoning Engine Resource Name:** `projects/ssg-prj-agents-dev/locations/europe-west1/reasoningEngines/9007894146089746432`
- **Agent Registry URN:** `projects/ssg-prj-agents-dev/locations/europe-west1/agents/agentregistry-00000000-0000-0000-44af-bcc22b50a26f`
- **Region:** `europe-west1`
- **Gateway Binding:** `spec.deploymentSpec.agentGatewayConfig.agentToAnywhereConfig.agentGateway` = `projects/ssg-prj-agents-dev/locations/europe-west1/agentGateways/sgb-contract-agent-gateway`
- **Container Resources:** 2 vCPU, 4 GiB RAM, min instances: 1, max instances: 5
- **Environment Variables:**
  - `GOOGLE_GENAI_USE_VERTEXAI`: `"TRUE"`
  - `GOOGLE_CLOUD_LOCATION`: `"eu"`
  - `SGB_CONTRACT_AGENT_MODEL`: `"gemini-3.8-flash"`
  - `GCS_BUCKET`: `"agents-legal_agent-output"`
  - `DOCX_MCP_URL`: `"https://legal-agent-docx-templater-mcp-wwivbulcca-ew.a.run.app/mcp"`
- **Vendored Dependencies:** Local `.whl` package `legal_agent_docx_templater_mcp-0.1.0-py3-none-any.whl` vendored into `./vendor/` and built into Docker container with `uv sync --frozen`.

---

## 4. Gemini Enterprise App Registration

- **Gemini Enterprise App ID:** `gemini-enterprise-app-dev_1789459096736`
- **Host Project:** `ssg-prj-agent-apps-prod` (Project Number: `111908506219`)
- **App Location:** `eu`
- **Full App Resource Name:** `projects/111908506219/locations/eu/collections/default_collection/engines/gemini-enterprise-app-dev_1789459096736`
- **Agent Listing Resource Name:** `projects/111908506219/locations/eu/collections/default_collection/engines/gemini-enterprise-app-dev_1789459096736/assistants/default_assistant/agents/14250271111270396465`
- **Display Name:** `SGB Contract Review Agent (Gateway)`
- **Linked Engine:** `projects/ssg-prj-agents-dev/locations/europe-west1/reasoningEngines/9007894146089746432`
- **Routing Status:** Routed via Agent Registry URN (`projects/ssg-prj-agents-dev/locations/europe-west1/agents/sgb-contract-agent`) and fronted by `sgb-contract-agent-gateway` in egress mode.
- **Gateway Setting Configuration:** `agentGatewaySetting.defaultEgressAgentGateway.name` successfully bound/patched to `projects/203848094741/locations/europe-west1/agentGateways/sgb-contract-agent-gateway`.
- **Associated Registry:** Derived server-side (queries return `null` inside the Engine resource, verifying direct integration and gateway-fronted egress).
- **Listing Synchronization:** Re-published agent listing `14250271111270396465` with state `ENABLED` using `agents-cli publish gemini-enterprise`.

---

## 5. Security Access & User Access Control

- **Current Access Model (ADR-014):** Access to Gemini Enterprise listings is
  restricted to named `@sgb-smit.group` individual users configured in
  `agent.yaml` (`environments.<env>.<slot>.listing_users`); group-based access
  (`ge_agent_user_members.json`) was retired.
- **Active Auth Account:** `extern.daniel.rauser@sgb-smit.group`

---

## 6. Pending / Legacy Lifecycle Status

- **Legacy Reasoning Engine:** `projects/203848094741/locations/europe-west1/reasoningEngines/9007894146089746432`
- **Legacy Engine Status:** **Active & Retained** (Per user explicit rule, legacy engine is kept intact until live user confirmation in Gemini Enterprise UI).
