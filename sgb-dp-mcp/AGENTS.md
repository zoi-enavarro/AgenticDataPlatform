# AGENTS.md — sgb-dp-mcp Instructions

> Tool-neutral. `CLAUDE.md` (Claude Code) and `GEMINI.md` (gemini-cli / Antigravity) are one-line files that import this one with `@AGENTS.md`; Codex, Cursor, and other tools that follow the [agents.md](https://agents.md) convention read it directly. Don't turn them back into symlinks: git on Windows checks symlinks out as plain text files unless every developer enables them.

---

## 1. Absolute Truth & Platform Governance

- **Primary Source of Truth**: The canonical Open Knowledge Format bundle in [`sgb-dp-platform/okf/index.md`](../sgb-dp-platform/okf/index.md) and [`sgb-dp-platform/AGENTS.md`](../sgb-dp-platform/AGENTS.md) define the authoritative platform architecture, ADRs, and security boundaries.
- **Repository Architecture**: Refer to [`okf/architecture/repository-architecture.md`](../sgb-dp-platform/okf/architecture/repository-architecture.md) for domain boundaries across the six SGB repositories.
- **Strict Repository Boundary**: All MCP server implementations, templates, libraries, and runtime infrastructure must remain strictly contained within `sgb-dp-mcp/`. Never cross-contaminate code into other repositories.

---

## 2. What This Repo Is (and What It Is Not)

### In Scope
- **Model Context Protocol (MCP) Services**: High-performance FastMCP / Streamable HTTP services providing governed enterprise tools, document generators (e.g., branded DOCX templating), knowledge catalog lookups, and governed external APIs.
- **Consumers**: Exposed to both pro-code AI agents in `sgb-dp-agents` (via Cloud Run HTTPS with OIDC/OAuth) and Gemini Enterprise citizen users (via discoveryengine managed MCP connector).
- **Runtime Infrastructure**: Modular Terraform definitions under `infra/` provisioning Cloud Run v2 services, Serverless VPC Access for Private Service Connect (PSC), and least-privilege IAM bindings.

### Strictly Out of Scope
- **SAP Data Access**: Governed exclusively through the **Google Cloud Cortex Framework** within the data platform (`sgb-dp-data-modelling`). MCP services must **never** implement direct SAP extractors, RFC connectors, or SAP ERP table queries.
- **Direct Analytical BigQuery Queries**: Conversational and ad-hoc analytical queries against BigQuery marts and serving views are handled directly by native **Data Agents** in `sgb-dp-agents` (ADR-006 / ADR-010). MCP servers must not act as generic SQL proxies.
- **ServiceNow Automation**: Handled via standard enterprise IT service management processes. No direct ServiceNow automation is implemented in this repository.

---

## 3. Repository Layout: `mcp/<name>/`

All MCP servers reside under `mcp/` (per team consensus and ADR-010 reconciliation):

```text
sgb-dp-mcp/
├── AGENTS.md                  # Boundaries & instructions for AI coding assistants
├── CLAUDE.md, GEMINI.md       # Multi-tool agent pointer files (@AGENTS.md)
├── README.md                  # Repository architecture & quickstart
├── tasks.py                   # Mandatory CLI harness for all developer & CI workflows
├── .azuredevops/              # ADO pipelines extending sgb-dp-pipeline-templates
├── templates/
│   └── mcp/                   # Canonical scaffolding template for new MCP services
│       ├── mcp.yaml           # Service manifest (schema v1)
│       ├── Dockerfile         # Hardened non-root distroless container definition
│       ├── pyproject.toml     # uv / pip dependencies
│       ├── src/{{name}}/      # FastMCP implementation, tool definitions, health probes
│       └── tests/             # Unit, contract, and breaking-change tests
├── libs/
│   └── sgb_mcp_core/          # Shared platform library (auth, rate limiting, telemetry)
├── mcp/                       # Deployed MCP services
│   └── sgb-docx-templater-mcp/ # Reference service (Cloud Run: legal-agent-docx-templater-mcp)
└── infra/
    ├── terraform.tf           # Terraform >= 1.9, google-beta ~> 6.0
    ├── variables.tf, outputs.tf
    ├── tfvars/                # dev.tfvars (ssg-prj-agents-dev), prod.tfvars (ssg-prj-agents-prod)
    └── modules/
        └── mcp-runtime/       # Cloud Run v2 + Serverless VPC Access (PSC) + IAM module
```

Each service under `mcp/<name>/` is a self-contained deployable unit. Cross-service imports between `mcp/<name-a>/` and `mcp/<name-b>/` are strictly prohibited; shared runtime logic belongs in `libs/sgb_mcp_core/`.

---

## 4. Core Security & Governance Invariants

All agents, developers, and CI pipelines must enforce the following non-negotiable security invariants:

### Invariant 1: Zero Data Roles on Runtime Service Accounts
- Cloud Run runtime service accounts (`sa-mcp-<name>@ssg-prj-agents-<env>.iam.gserviceaccount.com`) have **strictly zero data access roles**.
- Prohibited roles: `roles/storage.objectViewer`, `roles/storage.objectAdmin`, `roles/bigquery.dataViewer`, `roles/bigquery.dataEditor`, or any broad data access.
- Allowed roles: Execution essentials only (`roles/run.serviceAgent`, `roles/logging.logWriter`, `roles/monitoring.metricWriter`).

### Invariant 2: Fail-Closed Delegated OAuth Token Hopping & No Ambient ADC
- Downstream access to enterprise data (e.g., GCS buckets, enterprise APIs) requires caller identity delegation.
- Runtimes MUST validate the delegated caller token (e.g., `X-Delegated-Authorization`).
- **Zero Ambient ADC Fallback**: If a valid delegated token is missing or expired, the service must **fail closed immediately** with HTTP 401 (`AUTH_REQUIRED`). Runtimes must NEVER fall back to the host runtime's Application Default Credentials (ADC) to access data.

### Invariant 3: Human Access via Named Users Only (ADR-014)
- Human access is granted to named users (`<name>@sgb-smit.group`) listed in `entitlements.visibility.allowed_users` and the Terraform `allowed_users` variable. Google groups are not used, same as `listing_users` in `sgb-dp-agents`.
- The retired `allowed_user_groups` / `allowed_agent_groups` fields are rejected by Gate 1b. Agents are identified by `execution.allowed_invoker_service_accounts`.

### Invariant 4: Enterprise Architecture Traceability (LeanIX)
- Every MCP service manifest (`mcp.yaml`) must declare a valid `leanix_app_id` (e.g., `LX-SGB-DOCX-001`) linking the tool to the SGB Enterprise Architecture Management catalog.

---

## 5. Mandatory `tasks.py` Usage

All developer tasks and CI/CD pipelines must execute via the repository root CLI harness [`tasks.py`](tasks.py) using `python3 tasks.py` (or `uv run tasks.py`). Never invoke underlying build tools (`pytest`, `ruff`, `terraform`) ad-hoc when a `tasks.py` command is defined.

| Command | Purpose |
|---|---|
| `python3 tasks.py doctor` | Validates environment prerequisites (Python 3.12+, uv, git, gcloud, terraform). |
| `python3 tasks.py check <name>` | Validates manifest schema, AST rules (zero-data-role, no ambient ADC), and runs tests (Gate 1). |
| `python3 tasks.py check --all` | Runs linting, manifest validation, AST scans, and unit tests across all services (CI Stage 1 gate). |
| `python3 tasks.py diff-schema <name>` | Validates SemVer backward compatibility of tool schemas against git target branch (Gate 4). |
| `python3 tasks.py new-mcp <name>` | Scaffolds a new MCP service from `templates/mcp/`. |
| `python3 tasks.py generate-catalog` | Renders human-facing documentation catalog in `docs/catalog.md`. |
| _moved_ | `build-image`, `deploy`, `register`, `rollback`, `verify` run only in the `sgb-dp-mcp` pipeline (code: `sgb-dp-pipeline-templates`, `mcp/scripts/mcp_deploy.py`). |

---

## 6. Telemetry & FinOps (ADR-011 Extension)

Every MCP tool invocation emits a structured `"mcp_tool_invocation"` event fire-and-forget to Google Cloud Logging:
- When called by a pro-code agent: logged to `sgb-agent-feedback-<agent_name>`, routing to that agent's BigQuery feedback table.
- When called by Gemini Enterprise (citizen users): logged to `sgb-agent-feedback-mcp-<mcp_service>`.
- Payload includes `latency_ms`, `success`, `error_code`, `source_system`, `risk_tier`, and `leanix_app_id`.
- Handled centrally via `libs/sgb_mcp_core/telemetry.py`.

---

## 7. Gemini Enterprise Direct Connector Knowledge & Mask Configuration

Gemini Enterprise supports attaching MCP servers directly as **Custom MCP Server Data Stores** alongside Gmail, Drive, Jira, and SharePoint.

When guiding users or responding to questions regarding direct Gemini Enterprise MCP integration:
1. **Console Location**: **Gemini Enterprise > Data stores > Create data store > Custom MCP Server**.
2. **Transport**: Must be **StreamableHTTP** (legacy SSE is unsupported).
3. **Network Egress**: Private Cloud Run services require routing through the **Agent Gateway** (`ssg-agent-gateway-dev` / `prod`) in `europe-west1` via Private Service Connect (PSC).
4. **Authentication Settings Mask**:
   - For **Microsoft Entra ID (M365)**:
     - Method: `OAuth 2.0`
     - MCP Server URL: `https://<service-url>.a.run.app/mcp`
     - Authorization URL: `https://login.microsoftonline.com/<TENANT_ID>/oauth2/v2.0/authorize`
     - Token URL: `https://login.microsoftonline.com/<TENANT_ID>/oauth2/v2.0/token`
     - Client ID & Secret: Registered Azure App Registration
     - Scopes: `openid profile email`
     - PKCE Support: **Enabled**
     - Use HTTP Basic Auth: **Unchecked** (credentials sent in POST body for Entra ID)
   - For **Google Cloud OAuth**:
     - Authorization URL: `https://accounts.google.com/o/oauth2/v2/auth`
     - Token URL: `https://oauth2.googleapis.com/token`
     - Use HTTP Basic Auth: **Checked**
5. **Detailed Documentation**: Refer to [`docs/gemini-enterprise-connector.md`](docs/gemini-enterprise-connector.md) for full step-by-step instructions.
 
---

## 8. Promotion Architecture & Quality Gates (CI/CD)

The MCP platform enforces a deterministic delivery and security pipeline defined in [`.azuredevops/azure-pipelines.yml`](.azuredevops/azure-pipelines.yml) (extending `pipelines/mcp-delivery.yml` in `sgb-dp-pipeline-templates`) and architecture decision records ADR-010 & ADR-012:

```mermaid
flowchart LR
    S1["Stage 1: Quality & Security Checks\n(Gates 1, 2, 3: tasks.py check, checkov)"] --> S2["Stage 2: Artifact Registry Build & Scan\n(Gate 2: Docker build, Trivy scan)"]
    S2 --> S3["Stage 3: Dev Deployment & Probe\n(Cloud Run Dev, /healthz probe)"]
    S3 --> S4["Stage 4: Contract Tests & Schema Diff\n(Gate 4: tasks.py diff-schema)"]
    S4 --> S5["Stage 5: Manual Prod Approval Gate\n(Gate 5: ADO Environment mcp-prod)"]
    S5 --> S6["Stage 6: Prod Deployment & Register\n(Cloud Run Prod, Agent Registry, Catalog)"]
```

### Dual Dev / Prod Environment Topology

- **Dual Dev / Prod Pair Invariant**:
  - Every MCP must exist in both **Dev** (`ssg-prj-agents-dev`) and **Prod** (`ssg-prj-agents-prod`). Dev enables pro-code and no-code agents to be tested safely before promoting to prod.
- **Dev Cloud Run**:
  - Project: `ssg-prj-agents-dev`, Region: `europe-west1`
  - Artifact Registry: `europe-west1-docker.pkg.dev/ssg-prj-agents-dev/mcp-servers/<service>`
  - Agent Gateway / Registry: `ssg-agent-gateway-dev`
- **Prod Cloud Run**:
  - Project: `ssg-prj-agents-prod`, Region: `europe-west1`
  - Artifact Registry: `europe-west1-docker.pkg.dev/ssg-prj-agents-prod/mcp-servers/<service>`
  - Agent Gateway / Registry: `ssg-agent-gateway-prod`

### The 5 Security Gates & 6 Pipeline Stages

| Stage | Name | Target Environment | Mandatory Actions & Security Gates |
|---|---|---|---|
| **1** | **Quality & Security Checks** | CI Runner | • **Gate 1**: `python3 tasks.py check --all` enforces manifest schema, AST rules (zero-data-roles, fail-closed token hopping, no ambient ADC), non-root UID 65532, and LeanIX App ID.<br>• **Gate 3**: `terraform fmt -check`, `terraform validate`, and Checkov static analysis ensuring zero high/critical infrastructure misconfigurations. |
| **2** | **Artifact Registry Build & Scan** | `ssg-prj-agents-dev` | • **Gate 2**: Builds hardened distroless container image.<br>• Runs Trivy vulnerability scanner on the container image. **0 HIGH and 0 CRITICAL CVEs allowed**; builds with unpatched critical CVEs fail immediately. |
| **3** | **Dev Deployment & Health Probe** | `ssg-prj-agents-dev` | • Applies Dev Terraform (`infra/environments/dev/terraform.tfvars`) targeting Cloud Run dev with Serverless VPC Access (PSC).<br>• Validates `/healthz` HTTP readiness and liveness probe. |
| **4** | **Contract Tests & Breaking Changes** | CI Runner / Dev | • **Gate 4**: `python3 tasks.py diff-schema <name>` checks SemVer backward compatibility against the git base ref. Breaking schema changes (e.g. removing tool parameters without deprecation) are rejected.<br>• Runs tool contract tests to ensure payload schemas match MCP 2024-11-05 specifications. |
| **5** | **Manual Prod Approval Gate** | ADO Environment (`mcp-prod`) | • **Gate 5**: Manual sign-off gate requiring Platform Architect and Security Lead approval before production promotion can proceed. |
| **6** | **Prod Deployment & Register** | `ssg-prj-agents-prod` | • Promotes container image to Prod Artifact Registry.<br>• Applies Prod Terraform (`infra/environments/prod/terraform.tfvars`) targeting Cloud Run prod.<br>• Validates `/healthz` probe on production instance.<br>• `python3 tasks.py register <name> --run`: Synchronizes tool descriptors into Google Cloud Agent Registry (`catalog-<name>-<tool>`).<br>• `python3 tasks.py generate-catalog`: Regenerates documentation catalog in `docs/catalog.md`. |

### Branching Strategy & Lifecycle

- **`main` Branch**: Reserved exclusively for verified, releasable production configurations. Never push unverified, experimental changes directly to `main`.
- **Feature Branches** (`mcp/<mcp-name>` or `<mcp-name>`): Development and feature work occur on dedicated branches.
- **Promotion Flow**: Local testing and dev deployment are verified first. Merging the feature branch to `main` via Pull Request triggers the 6-stage CI/CD pipeline and gated production promotion.
