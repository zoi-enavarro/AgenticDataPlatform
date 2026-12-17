---
description: Architectural invariants, security controls, FinOps labels, and CLI rules for sgb-dp-mcp.
trigger: always_on
---

# SGB MCP Platform Engineering Standards

All MCP tools, servers, Docker images, and Terraform modules authored in `sgb-dp-mcp` MUST strictly comply with these core architecture invariants:

## 1. Architectural Invariants (ADR-010)

1. **Zero Data Access Roles (ADR-010 §10)**:
   - MCP runtime service accounts (`sa-<service>-mcp@<project>.iam.gserviceaccount.com`) MUST NOT be granted data access roles (`roles/storage.*`, `roles/bigquery.data*`).
   - MCP servers must never act as autonomous data principals with ambient data access.
2. **Fail-Closed Token Hopping & No Ambient ADC (ADR-010 §6, §10)**:
   - MCP servers operate purely on user-delegated OAuth/OIDC tokens provided in `Authorization: Bearer <token>`.
   - Never fall back to container-ambient Application Default Credentials (ADC) for data operations.
   - If an incoming request lacks a valid bearer token, fail closed immediately with HTTP 401/403.
3. **Internal Load Balancer Ingress (ADR-010 §5)**:
   - Cloud Run services MUST set `ingress = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"`.
   - No MCP server may be publicly accessible on the internet.
4. **Non-Root Execution (ADR-010 §5)**:
   - Container images MUST run under UID `65532` (`nonroot:nonroot`).
   - Root execution (`USER root` or UID 0) is forbidden in production Dockerfiles.
5. **No Direct `roles/run.invoker` in `sgb-dp-mcp` (ADR-010 §5)**:
   - This repository must NOT assign `roles/run.invoker` directly.
   - Invocation permissions are granted centrally by the calling agent's Terraform in the agents repository (service identities and Agent Gateway bindings). Named users in `allowed_users` get `roles/run.viewer` only; they cannot invoke the service.
6. **Named-Users-Only Human IAM (ADR-014)**:
   - All human IAM bindings target named users `<name>@sgb-smit.group` (`allowed_users`); Google groups are not used.
   - Enforced by Gate 1b and the `named_users_only_iam` Terraform check block.
7. **Enterprise Architecture Traceability**:
   - Every MCP service `mcp.yaml` MUST declare a valid `leanix_app_id` (format `FACT-XXXXXX`).

## 2. Mandatory FinOps Labels

All GCP resources provisioned via Terraform must include these standard labels:
- `environment`: `dev` | `prod`
- `team`: `data-platform`
- `service`: `<service-name>`
- `workstream`: `WS3`

## 3. Mandatory CLI Harness (`tasks.py`)

All MCP developers and agents must use `tasks.py` (via `python3 tasks.py` or `uv run tasks.py`) for local repository operations:
- Pre-flight doctor: `python3 tasks.py doctor`
- Create new MCP server: `python3 tasks.py new-mcp <name>`
- Run security check & unit tests: `python3 tasks.py check <name>` (or `python3 tasks.py check --all`)
- Check schema backward compatibility: `python3 tasks.py diff-schema <name>`
- Generate documentation catalog: `python3 tasks.py generate-catalog`
- Deployment commands (`build-image`, `deploy`, `register`, `rollback`, `verify`) have moved to the `sgb-dp-mcp` Azure DevOps pipeline (`pipelines/mcp-delivery.yml` in `sgb-dp-pipeline-templates`).

## 4. Promotion Architecture & The 5 Security Gates (CI/CD)

All MCP services follow a strict Dev -> Prod promotion lifecycle orchestrated by `.azuredevops/azure-pipelines.yml` (extending `pipelines/mcp-delivery.yml@templates`):

```mermaid
flowchart LR
    G1["Stage 1: Checks\n(Gate 1 & 3: check, checkov)"] --> G2["Stage 2: Build & Scan\n(Gate 2: Trivy CVE scan)"]
    G2 --> G3["Stage 3: Dev Deploy\n(Cloud Run Dev, /healthz)"]
    G3 --> G4["Stage 4: Contract Tests\n(Gate 4: diff-schema)"]
    G4 --> G5["Stage 5: Approval Gate\n(Gate 5: agentic-apps-prod manual)"]
    G5 --> G6["Stage 6: Prod Deploy\n(Cloud Run Prod, Agent Registry)"]
```

1. **Gate 1 (Code & Manifest Compliance)**:
   - Zero data access roles on runtime service accounts.
   - Fail-closed token hopping with user-delegated auth; zero ambient ADC fallback.
   - Non-root UID 65532 execution in Dockerfile.
   - Valid LeanIX App ID (`FACT-XXXXXX`) in `mcp.yaml`.
2. **Gate 2 (Container Vulnerability Scan)**:
   - Automated Trivy container scan on build.
   - Zero tolerance for `HIGH` and `CRITICAL` vulnerabilities.
3. **Gate 3 (Infrastructure Security Guardrails)**:
   - Checkov static analysis verifying Cloud Run ingress is restricted to `INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER`.
   - Serverless VPC Access connector enforced; no public endpoints.
   - No `roles/run.invoker` granted by this repository, to users or anyone else (named users in `allowed_users` get `roles/run.viewer` only).
4. **Gate 4 (SemVer Backward Compatibility & Contract Tests)**:
   - `python3 tasks.py diff-schema <name>` rejects breaking schema changes against base ref.
   - Tool input/output schemas conform to MCP 2024-11-05 spec.
5. **Gate 5 (Manual Production Approval)**:
   - Mandatory Azure DevOps environment `agentic-apps-prod` manual approval (`requesterCannotBeApprover: true`) before production deployment.
   - Production deployment synchronizes tools to Agent Registry (`catalog-<name>-<tool>`).
