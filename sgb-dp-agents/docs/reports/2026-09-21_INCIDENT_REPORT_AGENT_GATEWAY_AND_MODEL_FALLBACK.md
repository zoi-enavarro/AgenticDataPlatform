---
type: Log
title: "Incident Report: Agent Gateway Instability and Model Fallback"
status: stable
---

# Incident Post-Mortem & Technical Report: Agent Gateway Instability & Gemini 3.8 Flash Fallback

**Date of Incident:** 2026-09-21  
**Target Service:** `sgb_contract_agent` (Legal Contract Review Agent)  
**Environment:** Production (`ssg-prj-agents-dev` / `ssg-prj-agent-apps-prod`)  
**Status:** Service Restored & Operational (Temporary Downgrade Configuration Active)  
**Prepared By:** AI Platform & Agentic Systems Engineering Team  

---

## Executive Summary

On 2026-09-21, a user-facing issue was reported during Gemini Enterprise contract review execution: the agent replied that report export failed with `"401 Unauthorized / temporärer Authentifizierungsfehler im Cloud-Storage-Dienst"`. 

Subsequent investigation in Cloud Logging revealed that **this GCS storage authorization error never occurred**. Instead, the user-facing message was an LLM hallucination disguising an underlying network transport block caused by the newly-attached **Agent Gateway**. The gateway's egress allowlist lacked the hostname for the agent's DOCX-export MCP microservice, blocking session creation with `403 Forbidden`.

Attempts to iteratively update the gateway's egress allowlist live triggered a cascade of secondary network errors (Secure Web Gateway propagation delays, mTLS model endpoint blocks, and connection failures to previously allowlisted hosts). To safeguard service availability, the decision was made to **fully detach Agent Gateway** from the Reasoning Engine (`agentGatewayConfig: {}`).

Simultaneously, a separate, independent transport regression was identified: `gemini-3.8-flash` in the `eu` region—which functioned correctly as recently as 2026-09-16—now fails with a `TransportError` reaching Vertex AI regional mTLS replica endpoints (`aiplatform.eu.rep.mtls.googleapis.com`). This correlates with a deployment target migration on 2026-09-18 (`agent_engine` → containerized `agent_runtime`).

**Current Status:** Service is fully restored and verified operational on **`gemini-2.5-flash` in `europe-west1`** with **Agent Gateway detached**.

---

## 1. Symptom vs. Reality: The LLM Error-Masking Pattern

### Reported User Symptom
In Gemini Enterprise chat, the agent returned the following error message:
> *"Es gab einen temporären Authentifizierungsfehler im Cloud-Storage-Dienst [401 Unauthorized]. Der Bericht konnte nicht hochgeladen werden."*

### Empirical Technical Reality
1. **No GCS Error Occurred:** Searching `docx_templater_mcp` logs and `resource.type="aiplatform.googleapis.com/ReasoningEngine"` confirmed that no GCS call returned `401 Unauthorized`.
2. **Generic Exception Wrapper:** The tool function wrapped exceptions with `except Exception as e: return f"Error: {str(e)}"`. When `ADK McpToolset` failed to connect to the MCP server, the model received an unhandled transport error (`ConnectionError`).
3. **LLM Hallucination:** Deprived of specific error context, the LLM synthesized a plausible-sounding narrative attributing the failure to Cloud Storage permissions.

> [!WARNING]
> **Standing Architecture Gotcha:** This marks the **3rd time** in project history (see 2026-09-15 incident history) where an unhandled network or transport failure caused the LLM to invent a storage/permissions narrative. User-facing chat error text MUST be treated as a symptom to investigate, never as a diagnostic truth.

---

## 2. Deep-Dive: Why Agent Gateway Failed

Agent Gateway (`sgb-contract-agent-gateway`) was configured as an `AGENT_TO_ANYWHERE` egress proxy using Google Cloud Secure Web Gateway (SWG). In this mode, any outbound connection from the Reasoning Engine not explicitly allowlisted in Agent Registry is blocked by a `default_denied` policy.

```
[Reasoning Engine / Agent Runtime]
        │
        ▼ (Outbound MCP / Model Call)
[Agent Gateway (SWG Proxy)] ──► Default Policy: DENY
        │
        ├── Endpoint in Agent Registry allowlist? ──► ALLOW
        └── Endpoint missing from allowlist?      ──► BLOCK (HTTP 403 / Connection Refused)
```

### Cascade of Live Failures

When attempting to resolve the initial block live, a cascade of unpredictable behaviors occurred:

| Step | Action Taken | Result / Error Observed |
| :--- | :--- | :--- |
| **Initial State** | Gateway attached with baseline Google endpoints. | MCP tool call blocked (`403 Forbidden` / `default_denied`). Hostname missing from allowlist. |
| **Attempt 1** | Added MCP Cloud Run hostname to Agent Registry allowlist via Terraform. | MCP calls still blocked. Discovered SWG does not watch Agent Registry live; required manual PATCH re-attach (`agentGatewayConfig`) to trigger proxy sync. |
| **Attempt 2** | Applied PATCH re-attach. MCP connected. Next turn executed model call. | Failed with `403 default_denied` to `aiplatform.eu.rep.mtls.googleapis.com` (Vertex AI regional mTLS model endpoint). |
| **Attempt 3** | Added `aiplatform.eu.rep.{mtls,}googleapis.com` to allowlist and re-applied. | `ClientConnectorError` connecting to `aiplatform.googleapis.com`—a hostname already present in the allowlist. |

### Root Cause & Architectural Decision

The repeated failure of successive allowlist fixes to converge indicates **platform feature immaturity** in the integration between Agent Gateway, Secure Web Gateway, and Vertex AI Agent Runtime:
* SWG configuration updates do not propagate reliably without tearing down and re-attaching gateway bindings.
* Transient connection drops (`ClientConnectorError`) occur during gateway policy sync.
* Under production pressure, live troubleshooting of gateway rules poses an unacceptable risk to service continuity.

**Decision:** Fully detach `agentGatewayConfig` (`PATCH` payload `{"spec":{"deploymentSpec":{"agentGatewayConfig":{}}}}`). This restores the pre-migration ungated egress state. Re-attaching Agent Gateway is deferred to offline staging verification.

---

## 3. Deep-Dive: Fallback from Gemini 3.8 Flash to 2.5 Flash

### Model Identity & Validity
Initial debugging hypotheses questioned whether `gemini-3.8-flash` was a valid model string. Official Google Cloud documentation confirms:
* **Model ID:** `gemini-3.8-flash`
* **Status:** Generally Available (GA)
* **Supported Regions:** Global, Multi-region (`eu`)
* **Historical Proof:** The agent executed successfully on `eu` / `gemini-3.8-flash` as recently as Wednesday, 2026-09-16.

### The Failure Signature

When querying `gemini-3.8-flash` at `GOOGLE_CLOUD_LOCATION=eu`, the SDK raises:
```text
google.api_core.exceptions.TransportError: 
Failed to send request to https://aiplatform.eu.rep.mtls.googleapis.com/v1/projects/.../locations/eu/publishers/google/models/gemini-3.8-flash:streamGenerateContent
```

### Empirical Isolation & Hypothesis

To isolate the root cause, tests were executed across multiple permutations:
1. **With Agent Gateway attached:** `TransportError`
2. **With Agent Gateway detached:** `TransportError`
3. **With `GOOGLE_API_USE_MTLS_ENDPOINT=never`:** `TransportError`

Because the error persists with the gateway detached and mTLS endpoint auto-selection disabled, the failure is **independent of Agent Gateway**.

```
Deployment History Correlation:
─────────────────────────────────────────────────────────────────────────────
2026-09-16: Working on `eu` / `gemini-3.8-flash` (`agent_engine` target)
2026-09-18: Redeployed via `agents-cli deploy` (`agent_runtime` container target)
2026-09-21: First execution post-redeploy -> TransportError on mTLS endpoint
```

**Leading Hypothesis:** On 2026-09-18, the agent was migrated from the legacy `agent_engine` target to the containerized `agent_runtime` target (`deployment_metadata.json`). The `agent_runtime` container environment appears to lack the mTLS/S2A network sidecar or client certificate configuration required to authenticate with Vertex AI's regional replica (`*.rep.mtls.googleapis.com`) endpoints.

---

## 4. Current Live Operational Matrix

To guarantee immediate service restoration while root-cause investigations continue, the agent has been configured with a known-good fallback environment:

| Attribute | Target End-State | Current Live State (Restored) | Rationale / Status |
| :--- | :--- | :--- | :--- |
| **Model** | `gemini-3.8-flash` | `gemini-2.5-flash` | Temporary fallback; avoids `agent_runtime` mTLS transport bug. |
| **Region** | `eu` | `europe-west1` | Standard regional endpoint verified fully functional. |
| **Agent Gateway** | Attached & Governed | **Detached** (`{}`) | Restores unblocked egress for MCP and model API traffic. |
| **Deployment Target** | `agent_runtime` | `agent_runtime` | Retained container target; verified working with 2.5 Flash. |
| **Service Status** | Pending GCP Fixes | **100% Operational** | Verified via live `streamQuery` smoke test. |

---

## 5. Verification Evidence

Direct live API verification was executed against the restored Reasoning Engine (`projects/203848094741/locations/europe-west1/reasoningEngines/9007894146089746432`):

```bash
# Live streamQuery Execution Test
curl -X POST \
  -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  -H "Content-Type: application/json" \
  https://europe-west1-aiplatform.googleapis.com/v1/projects/203848094741/locations/europe-west1/reasoningEngines/9007894146089746432:streamQuery \
  -d '{"input": {"message": "Hallo! Bitte bestatige deine Einsatzbereitschaft."}}'
```

**Response Output Summary:**
* **HTTP Status:** `200 OK`
* **Model Version:** `gemini-2.5-flash`
* **MCP Integration:** DOCX-export MCP tools listed and responsive.
* **Audit Log Check:** Zero `default_denied` entries in `networkservices.googleapis.com/Gateway`.

---

## 6. Action Items & Follow-Up Plan

| Priority | Track | Item / Task Description | Target Owner |
| :---: | :--- | :--- | :--- |
| **P1** | **GCP Support** | File GCP Support Ticket for `agent_runtime` mTLS provisioning failure when accessing `aiplatform.eu.rep.mtls.googleapis.com`. | Cloud Platform Team |
| **P1** | **GCP Support** | File GCP Support Ticket / Bug for Secure Web Gateway propagation latency and spurious `ClientConnectorError` during live Agent Registry updates. | Cloud Network Team |
| **P2** | **Resilience** | Update MCP client error handling in `sgb_contract_agent` to return structured exception details rather than raw exception strings that provoke LLM hallucinated diagnoses. | Agent Dev Team |
| **P3** | **Gateway Staging** | Build an isolated staging test suite for Agent Gateway egress policy verification prior to attempting production re-attachment. | Security & DevOps |

---

*Report committed to repository at `docs/reports/2026-09-21_INCIDENT_REPORT_AGENT_GATEWAY_AND_MODEL_FALLBACK.md`.*
