---
type: ArchitectureDecision
title: "ADR-018: Agent Identity IAM Model for Central Agent Gateways and Cloud Run MCP Services (principalSet:// vs principal://)"
status: stable
---

# ADR-018: Agent Identity IAM Model for Central Agent Gateways and Cloud Run MCP Services (`principalSet://` vs `principal://`)

## Status
Accepted - 2026-11

## Category
Security & Governance / Agent Platform & CI/CD

## Context

When Vertex AI Reasoning Engines are deployed with `identityType = AGENT_IDENTITY` (via `agents-cli deploy --agent-identity`), each Reasoning Engine receives a unique Workload Identity Federation (WIF) system principal URI of the form:

```text
principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/<PROJECT_NUMBER>/locations/<REGION>/reasoningEngines/<ENGINE_ID>
```

For an agent with `gateway_attached: true` and declared Model Context Protocol (MCP) tools (`tools.mcp` in `agent.yaml`) to function end-to-end:
1. **Gateway Egress (`roles/iap.egressor`)**: The engine's WIF `principal://` must hold `roles/iap.egressor` on the central Gemini Enterprise & Agent Gateway host project (`ssg-prj-agent-apps-prod`, hosting `ssg-agent-gateway-dev` and `ssg-agent-gateway-prod`).
2. **MCP Service Invocation (`roles/run.invoker`)**: The engine's WIF `principal://` must hold `roles/run.invoker` on each declared Cloud Run v2 MCP service in the target environment project (`ssg-prj-agents-dev` or `ssg-prj-agents-prod`).
3. **Agent Runtime Telemetry & Execution**: The engine's WIF `principal://` must hold baseline runtime roles (`roles/aiplatform.user`, `roles/logging.logWriter`, `roles/monitoring.metricWriter`, `roles/cloudtrace.agent`, `roles/serviceusage.serviceUsageConsumer`, `roles/iap.egressor`) on the target environment project (`ssg-prj-agents-dev` or `ssg-prj-agents-prod`).

### Problem Statement & Empirical `principalSet://` Investigation (#55648)

Whenever a new agent was onboarded, promoted to production, or recreated (`--recreate`), a new numeric `<ENGINE_ID>` was minted. Previously:
- `_grant_mcp_egress()` in `sgb-dp-pipeline-templates/agents/scripts/agent_deploy.py` contained a broken principal URI (`principal://agents.global.proj-${PROJECT_NUMBER}.system.id.goog/resources/aiplatform/reasoningEngines/${ENGINE_ID}` instead of `org-800773337081` + `/projects/${PROJECT_NUMBER}/locations/${REGION}/reasoningEngines/${ENGINE_ID}`).
- `sa-ado-agents-dev` and `sa-ado-agents-prod` lacked permission to bind `roles/iap.egressor` on `ssg-prj-agent-apps-prod`.
- `sgb_contract_agent/infra/` required manual commits of `reasoning_engine_ids` in `dev.tfvars` / `prod.tfvars`.

We evaluated whether wildcard/attribute-scoped `principalSet://agents.global.org-800773337081.system.id.goog/...` bindings in Terraform could replace per-engine `principal://` bindings across GCP Project IAM and Cloud Run v2 IAM:

| Target Resource Type | Tested `principalSet://` Member URI Format | GCP IAM API Behavior | Supported? |
| :--- | :--- | :--- | :--- |
| **GCP Project IAM** (`ssg-prj-agent-apps-prod`, `ssg-prj-agents-dev`, `ssg-prj-agents-prod`) | `principalSet://agents.global.org-800773337081.system.id.goog/*` or `/resources/aiplatform/projects/<PROJECT_NUMBER>/*` | Rejected by Cloud Resource Manager IAM validation (`INVALID_ARGUMENT: Principal ... is of an unsupported principal type` / system identity pool `agents.global.org-*.system.id.goog` only supports exact `principal://.../reasoningEngines/<id>` subjects for project-level bindings) | **No** |
| **Cloud Run v2 Service IAM** (`roles/run.invoker` on `sgb-docx-templater-mcp`) | `principalSet://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/<PROJECT_NUMBER>/*` | Rejected by Cloud Run v2 `setIamPolicy` (`INVALID_ARGUMENT`); furthermore, a project-wide `principalSet://` would violate least privilege by allowing every agent in the environment project to invoke every MCP service regardless of `agent.yaml` declarations | **No** |
| **Exact Per-Engine WIF Principal (`principal://`)** | `principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/<PROJECT_NUMBER>/locations/<REGION>/reasoningEngines/<ENGINE_ID>` | Accepted by both GCP Project IAM (`roles/iap.egressor`, runtime roles) and Cloud Run v2 IAM (`roles/run.invoker`) | **Yes** |

---

## Decision

We adopt an **Automated Per-Engine `principal://` Binding Model** enforced by the Agent Delivery Pipeline (`agent_deploy.py`) combined with **Least-Privilege Conditional IAM Delegation** in `sgb-dp-platform`:

1. **Canonical Engine Identity Format**:
   Every Reasoning Engine identity is constructed deterministically via `_build_engine_principal(project_num, region, engine_id)` in `sgb-dp-pipeline-templates/agents/scripts/agent_deploy.py`:
   ```text
   principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/{project_num}/locations/{region}/reasoningEngines/{engine_id}
   ```

2. **Conditional IAM Admin Delegation on `ssg-prj-agent-apps-prod`**:
   In `sgb-dp-platform/infra/locals.tf`, both `sa-ado-agents-dev` and `sa-ado-agents-prod` (across `shared_services_service_accounts` and `legacy_host_workload_service_accounts`) are granted `roles/resourcemanager.projectIamAdmin` on `ssg-prj-agent-apps-prod` restricted by IAM Condition `agent_gateway_egressor_role_only`:
   ```cel
   api.getAttribute('iam.googleapis.com/modifiedGrantsByRole', []).hasOnly(['roles/iap.egressor'])
   ```
   This guarantees the agent deployment pipelines can only modify `roles/iap.egressor` bindings on the central gateway host project and cannot escalate privileges.

3. **Zero-Touch Automated IAM Provisioning on Deploy, `--recreate`, and Rollback**:
   During `deploy_agent()` (including `--recreate`) and `rollback_agent()`, `agent_deploy.py` automatically executes:
   - `_grant_agent_runtime_iam()`: Binds `roles/aiplatform.user`, `roles/logging.logWriter`, `roles/monitoring.metricWriter`, `roles/cloudtrace.agent`, `roles/serviceusage.serviceUsageConsumer`, and `roles/iap.egressor` on `PROJECTS[env]`.
   - `_grant_mcp_egress()`:
     - Binds `roles/iap.egressor` on `ssg-prj-agent-apps-prod` when `gateway_attached: true` or `tools.mcp` is non-empty.
     - Binds `roles/run.invoker` on each declared MCP Cloud Run service (`tools.mcp[*].name`) in `PROJECTS[env]`.

4. **Elimination of Manual `reasoning_engine_ids` in Terraform**:
   Per-agent Terraform (`sgb-dp-agents/agents/<name>/infra/`) manages only deterministic project-level service agent bindings (`service-<host_project_number>@gcp-sa-discoveryengine.iam.gserviceaccount.com` and `service-<project_number>@gcp-sa-aiplatform-re.iam.gserviceaccount.com`) using `google_cloud_run_v2_service_iam_member` (additive, non-authoritative), so Terraform and `agent_deploy.py` never overwrite each other's bindings.

5. **Fail-Closed Post-Deploy Gateway & Live MCP Verification**:
   `verify_agent()` verifies `agentGatewayConfig.agentToAnywhereConfig.agentGateway == AGENT_GATEWAYS[env]`, rejects `placeholder.invalid` MCP URLs, polls for route compilation readiness (up to 6 attempts x 10s), and sends a live authenticated JSON-RPC 2.0 `tools/list` request (`POST <mcp_url>/mcp`) to each declared MCP server. To perform this probe (`_probe_mcp_tools_list`) and execute live ADK evaluation against Cloud Run endpoints, the CI/CD pipeline identities (`sa-ado-agents-dev` and `sa-ado-agents-prod`) hold project-level `roles/run.invoker` on `ssg-prj-agents-dev` and `ssg-prj-agents-prod` (managed centrally in `sgb-dp-platform/infra/locals.tf`).

---

## Alternatives Considered

1. **Wildcard `principalSet://` in Terraform**:
   - *Rejected*: Unsupported by GCP IAM for the `agents.global.org-800773337081.system.id.goog` managed pool on Project and Cloud Run v2 IAM policies, and overly permissive across multi-agent projects.
2. **Manual `reasoning_engine_ids` in `dev.tfvars` / `prod.tfvars`**:
   - *Rejected*: Requires a follow-up commit and Terraform run after every engine creation or `--recreate`, creating a window where newly deployed engines fail with `403 Forbidden` on gateway egress and MCP tool calls.
3. **Unconditional `roles/resourcemanager.projectIamAdmin` on `ssg-prj-agent-apps-prod`**:
   - *Rejected*: Violates least privilege (`IV. Security, IAM & Compliance`). The CEL condition `hasOnly(['roles/iap.egressor'])` restricts the pipeline service accounts strictly to gateway egressor bindings.

---

## Consequences

### Positive
- **Zero-Touch Onboarding & Recreation**: New agents and `--recreate` deployments immediately receive gateway egress, MCP invoker, and runtime permissions within the same pipeline run.
- **Least-Privilege Per-Agent MCP Isolation**: Only agents that declare an MCP tool in `agent.yaml` receive `roles/run.invoker` on that Cloud Run service.
- **CI Verification & Evaluation Reliability**: `sa-ado-agents-{dev,prod}` hold project-level `roles/run.invoker` on `ssg-prj-agents-{dev,prod}` specifically for CI verification (`_probe_mcp_tools_list`) and live evaluation using self-minted OIDC tokens, avoiding deployment-time probe failures without granting broad runtime access.
- **Fail-Closed Verification**: Broken gateway bindings, uncompiled SWP routes, or missing MCP permissions are caught immediately during `verify_agent()` before a release completes.
- **No Terraform Drift**: Additive `google_cloud_run_v2_service_iam_member` and `gcloud ... add-iam-policy-binding` calls coexist cleanly without `tfvars` churn.

### Negative
- **Stale Bindings on Deleted Engines**: Until `retire` is run, deleted engine `principal://` entries may remain in IAM bindings as inert numeric principals.

### Neutral
- Supersedes manual per-engine IAM steps in operational runbooks while complementing [ADR-013](ADR-013-detached-agent-gateway-posture.md) and [ADR-016](ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md).
