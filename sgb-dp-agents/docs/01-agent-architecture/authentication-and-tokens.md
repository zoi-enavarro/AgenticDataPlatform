---
type: TechnicalConcept
title: "Authentication and Token Delegation Interface"
status: stable
---

# Authentication and Token Delegation Interface

## 1. Overview & Platform Decision References

Authentication across the SGB-SMIT Agent Platform is architected centrally to ensure zero-trust security in production and friction-free development locally.

The governing architectural decisions are centralized in the platform repository:
- **CI/CD Workload Identity Federation**: Centralized CI/CD Workload Identity Federation in `sgb-dp-platform`
- **Gemini Enterprise User OAuth Delegation**: Dual-path authentication standard in `sgb-dp-platform`

This guide documents the developer-facing authentication paths implemented within `sgb-dp-agents` via `libs/sgb_agent_auth`.

## 2. Dual-Path Implementation Architecture

Agents operate in one of two deterministic authentication modes selected at runtime via the `ADK_LOCAL_DEV` environment variable:

```mermaid
flowchart TD
    subgraph LocalDev["1. Local Developer Mode (ADK_LOCAL_DEV=true)"]
        Dev["Engineer Workstation"] -->|"gcloud auth application-default login"| ADC["Application Default Credentials (ADC)"]
        ADC -->|"Personal IAM Context"| LocalRE["Local Agent Process / Playground"]
        LocalRE -->|"Developer Permissions"| GCPDev["Google Cloud Services (Dev)"]
    end
    
    subgraph DeployedMode["2. Deployed Production Mode (ADK_LOCAL_DEV=false)"]
        GE["Gemini Enterprise"] -->|"X-Delegated-Authorization: Bearer <token>"| RE["Vertex AI Reasoning Engine"]
        RE -->|"sgb_agent_auth.extract_user_token()"| Context["Session Auth Context"]
        Context -->|"Delegated Bearer Token"| MCP["FastMCP Tool Microservice"]
        Context -->|"User OAuth Identity"| BQ["BigQuery (Row-Level Security & Policy Tags)"]
    end
```

## 3. Path 1: Local Development (`ADK_LOCAL_DEV=true`)

When testing agents locally via `tasks.py playground` or pytest:
1. The developer authenticates their local environment:
   ```bash
   gcloud auth login --update-adc
   ```
2. The agent runtime reads `ADK_LOCAL_DEV=true` from `.env`.
3. Calls to Google Cloud APIs automatically inherit the engineer's personal IAM identity (`@sgb-smit.group`).
4. **Key Rule**: Long-lived service account JSON keys are strictly prohibited and never used for local execution.

## 4. Path 2: Production End-User Delegation

When business users interact with agents in Gemini Enterprise:
1. Gemini Enterprise passes the human user's OAuth 2.0 access token in the `X-Delegated-Authorization` HTTP header.
2. The shared library `libs/sgb_agent_auth` extracts and validates the token:
   ```python
   from sgb_agent_auth import get_delegated_token

   token = get_delegated_token()
   # Pass token downstream to FastMCP services or BigQuery clients
   ```
3. Downstream tools receive the user's token, ensuring BigQuery row-level security (RLS) and Dataplex column policy tags execute against the **end-user's actual permissions**. The agent cannot access data the calling user is not permitted to see.

## 5. One Shared OAuth Client, One Authorization per Agent

Every agent can use the connected Gemini Enterprise user's token through **one shared OAuth client** owned by the platform (secret `ge-oauth-client` in `ssg-prj-agent-apps-prod`), with **one Discovery Engine authorization resource per agent** built from that client.

- **Switch**: `environments.<env>.<slot>.user_authorization: true` in `agent.yaml`. Any agent with a non-empty `tools.mcp`, or code that references `ge_authorized_tool`, `GeminiEnterpriseUserAuthorizedTool` or `get_delegated_access_token`, must set it on every configured slot; `tasks.py check` and the pipeline's `agent_check.py` enforce this. Every MCP tool wrapped by a pro-code agent therefore runs with the signed-in user's identity.
- **One authorization per agent**: Discovery Engine binds an authorization to a single agent, so a second agent on the same one fails `publish` with "`...authorizations/<id>` is used by another agent". The ID is derived by `ge_authorization_id(name)` in `agent_deploy.py` (`sgb-dp-pipeline-templates`) as `sgb-ge-user-auth-<agent name with hyphens>`, hash-shortened past 63 characters. `sgb_contract_agent` keeps the original `sgb-ge-user-auth` (`GE_LEGACY_AUTHORIZATION_IDS`). The resources live in `ssg-prj-agent-apps-prod` (`locations/eu`).
- **Provisioning**: `scripts/ensure_ge_authorization.py --auth-id <id>` creates the resource idempotently from the Secret Manager secret. `publish` runs it when `user_authorization` is on, verifies the agent's own authorization exists, and passes `--authorization-id` to `agents-cli publish gemini-enterprise`.
- **Local and CI evals**: `ADK_LOCAL_DEV=1` (set automatically by the eval harness) makes `get_delegated_access_token()` and `GeminiEnterpriseUserAuthorizedTool.run_async()` fall back to a local bearer token (ADC or the WIF service account). In a deployed agent `_stage_for_agents_cli` removes `ADK_LOCAL_DEV` and injects `AUTH_ID=<the agent's authorization ID>`; Gemini Enterprise then prompts the user for OAuth consent and injects the token under `temp:<that ID>`.

## 6. Security Guardrails for Agent Developers

- **Zero Hardcoded Secrets**: Secrets and tokens must never appear in source code or committed configuration.
- **Runtime Secret Access**: External API credentials (e.g. LeanIX API tokens) are retrieved at runtime from Google Secret Manager (`projects/ssg-prj-agents-dev/secrets/*`).
- **Fail-Closed Gate**: Automated quality gates block deployments if an agent invoking MCP tools fails to enforce `user_authorization: true` in its deployment slot.

## 7. Cross-References

- [Architecture Overview](overview.md)
- [Declarative Lifecycle](declarative-lifecycle.md)
- [LeanIX Key Rotation Runbook](../03-runbooks/rotate-leanix-service-account-key.md)
- [Platform Dual-Path Auth Standard in `sgb-dp-platform`](https://dev.azure.com/SGB-SMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_git/sgb-dp-platform)
