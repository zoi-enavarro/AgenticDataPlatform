---
okf_version: "0.1"
type: TechnicalConcept
title: Agent and MCP Delivery Pipeline Architecture
description: Standard delivery lifecycle, CI/CD pipeline automation, and Gemini Enterprise publishing model for SGB AI agents and MCP services across dev and prod environments.
timestamp: 2026-10-08T10:30:00Z
tags:
  - agents
  - delivery-pipeline
  - gemini-enterprise
  - agent-registry
  - mcp
  - azure-devops
---

# Agent and MCP Delivery Pipeline Architecture

This document defines the canonical delivery lifecycle, deployment conventions, and CI/CD promotion flow for autonomous AI agents and Model Context Protocol (MCP) services on the **SGB Agentic Data and AI Platform**.

---

## 1. Core Principles & Engine Topology

### Single-Engine Architecture (Dev & Prod)
Every pro-code agent in `sgb-dp-agents` operates with a deterministic two-tier engine model:
- **Development Engine**: Exactly one dev reasoning engine (`environments.dev.live`) hosted in `ssg-prj-agents-dev`.
- **Production Engine**: Exactly one prod reasoning engine (`environments.prod.live`) hosted in `ssg-prj-agents-prod`.
- **No Canary Engines**: Canary slots are retired for target state; visibility uses per-environment named `listing_users` ([ADR-014](../../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)). Only `sgb_contract_agent` retains a documented `dev.canary` exception ([ADR-009](../../03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md) §8).

```mermaid
flowchart TD
    subgraph Repo["sgb-dp-agents"]
        AgentCode["Agent Code (Google ADK)"]
        DeployEnvs["deploy/dev.env & deploy/prod.env"]
        AgentYaml["agents/<name>/agent.yaml"]
    end

    subgraph CI["Azure DevOps Agent Pipeline (pipelines/agent-delivery.yml)"]
        S1["Stage 1: Checks & Tests"]
        S2["Stage 2: DeployDev"]
        S3["Stage 3: EvalGate"]
        S4["Stage 4: ApproveProd (Manual Approval)"]
        S5["Stage 5: DeployProd & Verification"]
    end

    subgraph DevGCP["Dev GCP Environment (ssg-prj-agents-dev)"]
        DevEngine["Vertex AI Reasoning Engine (dev.live)"]
        DevMCP["Cloud Run Dev MCP Service"]
    end

    subgraph ProdGCP["Prod GCP Environment (ssg-prj-agents-prod)"]
        ProdEngine["Vertex AI Reasoning Engine (prod.live)"]
        ProdMCP["Cloud Run Prod MCP Service"]
    end

    subgraph AppsGCP["Gemini Enterprise Apps (ssg-prj-agent-apps-prod)"]
        DevGE["Dev GE App (gemini-enterprise-app-dev_1789459096736)"]
        ProdGE["Prod GE App (gemini-enterprise-app-prod)"]
        Registry["Agent Registry (ssg-agent-gateway-*)"]
    end

    AgentCode --> S1
    S1 --> S2
    S2 --> DevEngine
    S2 --> Registry
    S2 --> DevGE
    S2 --> S3
    S3 --> S4
    S4 --> S5
    S5 --> ProdEngine
    S5 --> Registry
    S5 --> ProdGE
```

---

## 2. Agent CI/CD Pipeline (`pipelines/agent-delivery.yml`)

Per [ADR-023](../../03-decisions/ADR-023-per-environment-pr-review-modes-and-human-override.md), `sgb-dp-agents` uses `working branch -> develop -> main` (`CheckAndTest` with `agent_check.py check --all` + PR review -> `DeployAgent` `dev` on `develop` -> `DeployAgent` `prod` on `main` via `agentic-apps-prod` four-eyes approval; on-demand `tasks.py eval`).

---

## 3. Environment Separation and Secret Hygiene

1. **Non-Secret Deployment Configurations**:
   - Stored in committed version-controlled files under `agents/<name>/deploy/`:
     - `dev.env`: Points to dev MCP Cloud Run endpoints (`https://<mcp>-<project-hash>.europe-west1.run.app/mcp`), non-secret feature flags, and logging settings.
     - `prod.env`: Points to prod MCP Cloud Run endpoints, prod logging levels, and prod configurations.
2. **Secret Injections**:
   - Secrets (such as `SGB_FEEDBACK_SALT`) **must never be committed** to git repositories.
   - `tasks.py check` enforces that secret keys remain empty in `deploy/*.env`.
   - In Azure DevOps, secrets are stored in ADO Variable Groups (`vg-gcp-agents-prod`, `vg-gcp-agents-dev`) and Google Secret Manager (`sgb-agent-feedback-salt`).
3. **Engine State Persistence**:
   - Engine IDs provisioned during CI are recorded in the environment's state bucket:
     - `gs://ssg-tf-state-agents-dev/agent-engines/<name>/<slot>.json`
     - `gs://ssg-tf-state-agents-prod/agent-engines/<name>/<slot>.json`
   - Pipelines read state across subsequent deployments so updates replace the existing engine in-place without manual ID commits.
4. **Protected Engine Safety Guard**:
   - Critical engines (such as legacy flagship engines) declare `protected: true` in `agent.yaml`.
   - The deployment automation strictly refuses mutating updates to protected engines from local scripts or CI runs.
5. **Automated Agent Identity (`principal://`) IAM Provisioning & Live MCP Verification (#55648)**:
   - GCP IAM does not support `principalSet://` wildcards for the managed `agents.global.org-800773337081.system.id.goog` identity pool on Project IAM or Cloud Run v2 IAM (see `docs/03-decisions/ADR-018-agent-identity-gateway-mcp-iam.md`).
   - During every `deploy` (including `--recreate`) and `rollback`, `agent_deploy.py` automatically constructs the canonical per-engine WIF principal:
     `principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/<PROJECT_NUMBER>/locations/<REGION>/reasoningEngines/<ENGINE_ID>`
   - It automatically binds:
     - `roles/iap.egressor` on `ssg-prj-agent-apps-prod` (delegated via conditional `roles/resourcemanager.projectIamAdmin` with condition `agent_gateway_egressor_role_only`) when `gateway_attached: true` or `tools.mcp` is non-empty.
     - `roles/run.invoker` on each declared Cloud Run MCP service (`tools.mcp[*].name`) in `ssg-prj-agents-dev` / `ssg-prj-agents-prod`.
     - Baseline runtime roles (`roles/aiplatform.user`, `roles/logging.logWriter`, `roles/monitoring.metricWriter`, `roles/cloudtrace.agent`, `roles/serviceusage.serviceUsageConsumer`, `roles/iap.egressor`) on `ssg-prj-agents-dev` / `ssg-prj-agents-prod`.
   - Manual `reasoning_engine_ids` lists in Terraform `tfvars` are obsolete and prohibited.
   - During `verify`, `agent_deploy.py` checks `agentGatewayConfig` matches the slot's declared `gateway_attached` posture ([ADR-022](../../03-decisions/ADR-022-agent-gateway-posture.md)), rejects `placeholder.invalid` MCP URLs, waits for gateway route compilation when attached, and executes an authenticated JSON-RPC 2.0 `tools/list` probe (`POST <mcp_url>/mcp`) against every declared MCP service.

---

## 4. MCP Server Delivery Pipeline (`sgb-dp-mcp`)

Model Context Protocol (MCP) servers run as managed Cloud Run services and are deployed via Terraform:
- **Repository**: `sgb-dp-mcp`
- **Pipelines**: `.azuredevops/azure-pipelines.yml` extends `pipelines/mcp-delivery.yml@templates` (`CheckAndTest` Gates 1–5 + `DeployMcp` Cloud Run deploy & Agent Registry FQDN sync); `pipelines/infra.yml` extends `pipelines/terraform.yml@templates`.
- **Promotion Flow**:
  1. `Checks`: Secret scanning (Gitleaks) and Terraform linting (`terraform fmt`, `terraform validate`).
  2. `Pre_Flight`: WIF authentication and GCS state bucket verification (`ssg-tf-state-agents-dev` / `ssg-tf-state-agents-prod`).
  3. `Deploy_Dev`: Terraform apply deploying dev Cloud Run MCP services to `ssg-prj-agents-dev`.
  4. `Plan_Prod`: Terraform plan for production Cloud Run MCP services.
  5. `Apply_Prod`: Terraform apply deploying prod Cloud Run MCP services to `ssg-prj-agents-prod`.

---

## 5. Developer & User Interaction Instructions

When helping a developer or business user deploy or update an agent:
1. **Explain the Workflow**:
   - Point them to `pipelines/agent-delivery.yml` (`develop -> dev`, `main -> prod` via four-eyes approval).
2. **Local Testing & Dry Runs**:
   - Instruct developers to run:
     ```bash
     uv run tasks.py check <name>
     uv run tasks.py deploy <name> --env dev    # Dry run
     uv run tasks.py publish <name> --env dev   # Dry run
     ```
   - All dry runs should pass cleanly before opening a pull request.
3. **Verifying Live Status**:
   - To verify that an agent is properly registered and connected to Gemini Enterprise:
     ```bash
     uv run tasks.py verify <name> --env dev --slot live
     uv run tasks.py verify <name> --env prod --slot live
     ```
   - This verifies that the engine exists, is registered in Agent Registry, and is listed in the respective Gemini Enterprise app.
