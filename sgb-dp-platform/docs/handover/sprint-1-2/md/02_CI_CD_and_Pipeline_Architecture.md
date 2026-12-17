# Azure DevOps CI/CD & Pipeline Template Architecture

## Document Control & Metadata

| Attribute | Specification |
|:---|:---|
| **Document ID** | SGB-DP-PKG-02 |
| **Document Title** | Azure DevOps CI/CD & Pipeline Template Architecture |
| **Document Version** | 1.0 |
| **Document Status** | Final / Accepted |
| **Publication Date** | 2026-10-29 |
| **Classification** | SGB-SMIT Internal / Confidential |
| **Primary Author** | Oliver Annau (EXT-Annau@sgb-trafo.de) |
| **Primary Author Role** | Lead DevOps & Platform Engineer |
| **Peer Reviewer** | Emerson Navarro (EXT-Navarr@sgb-trafo.de) |
| **Peer Reviewer Role** | Cloud Infrastructure Specialist |
| **Sign-Off Authority** | Dr. René Külheim (rene.kuelheim@sgb-smit.group) |
| **Sign-Off Role** | Head of Data & AI, SGB-SMIT Group |
| **Target Scope** | Centralized CI/CD Templates, Keyless WIF, Governance Gates & Runbooks |

---

## 1. Executive Summary & Purpose

### 1.1 Context & Objective
The SGB Agentic Data and AI Platform operates across multiple discrete repositories: foundational infrastructure (`sgb-dp-platform`), central CI/CD pipeline templates (`sgb-dp-pipeline-templates`), agentic runtimes (`sgb-dp-agents`), Model Context Protocol microservices (`sgb-dp-mcp`), data integration runtimes (`sgb-dp-data-integrations`), and the analytical lakehouse (`sgb-dp-data-modelling`). Managing deployments across these distributed domains requires a unified, auditable, and hardened continuous integration and continuous delivery (CI/CD) framework.

Prior to establishing the central pipeline framework, workload teams faced recurring operational challenges:
1. **Static Credential Exposure**: Storing long-lived service account JSON keys in CI variables introduced risk of credential compromise and compliance debt.
2. **Configuration Drift**: Decentralized deployment scripts led to divergent tool versions, inconsistent linting, and uncoordinated release patterns.
3. **Auditability Deficits**: Deploying directly to cloud environments bypassed mandatory peer reviews and segregation of duties.
4. **Environment Coupling**: Infrastructure code contained hardcoded state paths and environment dependencies.

To resolve these challenges, the platform enforces a **Centralized, Template-Driven CI/CD and IaC Architecture** centered on `sgb-dp-pipeline-templates`. Workload repositories contain minimal entry definitions that extend version-tagged templates, completely eliminating static credentials in favor of keyless Google Cloud Workload Identity Federation (WIF) and enforcing the Four-Eyes Principle across all production promotions.

### 1.2 Statement of Work (SOW) Alignment
This handover package delivers and formalizes the CI/CD and deployment architecture deliverables outlined in the SGB Platform Statement of Work (SOW):

| SOW Code | SOW Deliverable Description | Implementation & Verification Status | Handover Coverage |
|:---|:---|:---|:---|
| **D1.5** | Core CI/CD Pipeline Framework & Reusable Templates | Complete. Standardized pipeline orchestrators (`pipelines/terraform.yml`, `pipelines/agent-delivery.yml`, `pipelines/mcp-delivery.yml`) versioned at `v1.4.6`. | Section 2, Section 3, Section 5 |
| **D1.6** | Infrastructure-as-Code (IaC) CI/CD Automation | Complete. Staged Terraform lifecycle (Stage 0 Checks, Stage 1 Pre-Flight, Stage 2 PR Plan, Stage 3 Dev Apply, Stage 4 Prod Plan, Stage 5 Prod Apply). | Section 2, Section 3, Runbook 02.1 |
| **D2.7** | Data Product CI/CD & Automated Quality Gates | Complete. Dataform model compilation (`npx @dataform/cli compile`), syntax validation, and Python assertion suites integrated in CI. | Section 2, Section 3 |
| **D4.6** | Agent & MCP CI/CD Delivery Pipeline | Complete. Automated ADK trajectory evaluations (`eval`), distroless Docker image building, Trivy CVE scanning, immutable digest promotion, and `/healthz` smoke verification. | Section 2, Section 3, Runbook 02.2, Playbook 02.2 |

### 1.3 Target Audience & Operating Roles
This specification serves four technical groups across SGB-SMIT:
- **SGB Platform Engineers**: Responsible for maintaining runner pools, WIF pools, and shared YAML templates.
- **Data & Analytics Engineers**: Authors of Dataform models, SQLX transformations, and ingestion pipelines.
- **AI Agent & MCP Developers**: Engineers scaffolding ADK agents and FastMCP microservices.
- **Enterprise Security Gatekeepers**: Lead architects and auditors approving production releases.

---

## 2. Architecture & Design Principles

### 2.1 Target Topology & Container Architecture
The CI/CD pipeline architecture decouples workload authoring from execution logic. Consumer repositories declare intent via minimal YAML files, while `sgb-dp-pipeline-templates` governs execution on Azure DevOps runners authenticated via Google Cloud Workload Identity Federation.

![C4 Level 2 Container Diagram: Azure DevOps CI/CD and Pipeline Architecture](../diagrams/c4_02_cicd_pipeline_container.png)

#### C4 Element Catalog

| Element Name | Type | Technology | Description |
|:---|:---|:---|:---|
| **Azure Repos Workload Repositories** | Container | Git Repository | Houses domain application code, Terraform definitions, and entry pipeline configurations. |
| **sgb-dp-pipeline-templates** | Container | Git Repository (Tagged) | Central repository hosting reusable YAML pipeline templates, security gates, and Python deployment scripts. |
| **Branch Policy Engine** | Container | Azure Repos Policy | Enforces 1+ peer review, self-approval prevention, comment resolution, and path-filtered build validation. |
| **Azure Pipelines Agent Pool** | Container | Self-Hosted / MS Hosted Runner | Executes linting, static analysis, container image builds, Terraform commands, and smoke tests. |
| **ADO Environment Approval Gate** | Container | Environment Check | Pauses production deployments (`platform-prod`, `agentic-apps-prod`) for manual gatekeeper approval. |
| **Workload Identity Federation** | Container | GCP Cloud IAM | Exchanges ephemeral Azure DevOps OIDC JWTs for short-lived Google Cloud access tokens via `ado-pool`/`azure-devops` in `ssg-prj-shared-services` (`243605214768`). Zero static keys. |
| **Workload Service Accounts** | Container | GCP Service Account | Domain-scoped execution identities (`sa-ado-platform-prod@ssg-prj-shared-services`, `sa-ado-agents-{dev,prod}`, `sa-ado-mcp-{dev,prod}`, `sa-ado-data-{dev,prod}`). |
| **Terraform Remote State** | Container | Google Cloud Storage | Versioned GCS state buckets (`ssg-tf-state-platform-prod`, `ssg-tf-state-{agents,mcp,data}-{dev,prod}`) maintaining isolated remote state files. |
| **Artifact Registry** | Container | OCI Registry | Secure container registry storing Docker images tagged by commit SHA and promoted by immutable `@sha256` digest. |
| **Cloud Run v2 Services** | Container | Serverless Runtime | Hosts containerized FastMCP tool microservices with internal load balancer ingress and readiness probes. |
| **Vertex AI Agent Engine** | Container | Reasoning Engine Runtime | Executes ADK reasoning engine instances deployed to `europe-west1`. |
| **Google Cloud Agent Registry** | Container | Fleet Catalog | Enterprise catalog synchronizing agent cards (A2A) and catalog tool endpoints (`catalog-*`). |
| **Gemini Enterprise Apps** | Container | Discovery Engine | Citizen-facing assistant applications in `ssg-prj-agent-apps-prod` (`eu`). |

### 2.2 Governing Architecture Decision Records (ADRs)
The CI/CD pipeline framework implements the core architectural decisions ratified by the SGB-SMIT Architecture Board:

| ADR Number | ADR Title | Status | Impact on CI/CD Architecture |
|:---|:---|:---|:---|
| **ADR-008** | Centralized IaC and Application CI/CD Pipeline Architecture | Accepted | Mandates the `extends: template` inverted pattern, keyless OIDC WIF authentication, and retry-safe plan artifact staging. |
| **ADR-009** | Agent Platform Environments Isolation and Promotion | Accepted | Enforces strict project isolation between development (`ssg-prj-agents-dev`) and production (`ssg-prj-agents-prod`). |
| **ADR-010** | Agents Monorepo MCP Split and Delivery Pipelines | Accepted | Establishes dedicated delivery pipelines for FastMCP servers (`mcp-delivery.yml`) and ADK agents (`agent-delivery.yml`). |
| **ADR-013** | Detached Agent Gateway Posture | Accepted | Configures Vertex AI Reasoning Engine deployments with empty gateway posture until regional European GA is achieved. |
| **ADR-014** | Named User Sharing for Gemini Enterprise Listings | Accepted | Enforces per-environment `listing_users` validation; binds listings exclusively to named `@sgb-smit.group` accounts. |
| **ADR-016** | Gemini Enterprise User OAuth Delegation & Dual-Path Auth | Accepted | Injects `ADK_LOCAL_DEV=1` into CI evaluation jobs while enforcing runtime OAuth user delegation on deployed engines. |
| **ADR-021** | SOW Documentation Handover Standards, Operational Runbooks, and Incident Playbook Framework | Proposed | Establishes the three-tier documentation structure (MD, DOCX, PDF), operational runbooks (RB), and incident triage playbooks (PB). |

### 2.3 Staged Deployment Lifecycle & Runtime Sequence
The pipeline framework enforces a deterministic, staged delivery progression. Speculative preview runs on pull requests, followed by automated development deployment and manual gatekeeper sign-off for production.

![Sequence Diagram: Staged Pipeline Execution and Promotion Flow](../diagrams/c4_02_ado_cicd_pipeline_sequence.png)

#### Lifecycle Stage Matrix

```text
[ Feature Branch / PR ] ──► Stage 0: Checks (fmt, validate, Gitleaks, Checkov)
                                  │
                                  ▼
                            Stage 2: PR_Validation (Dev & Prod Speculative Plan Preview)
                                  │
                                  ▼
                        [ Pull Request Merged to main ]
                                  │
                                  ▼
                            Stage 1: Pre_Flight (Ensure APIs & State Buckets)
                                  │
                                  ▼
                            Stage 3: Deploy_Dev (Apply Dev / Deploy Dev Workload)
                                  │
                                  ▼
                            Stage 4: Plan_Prod (Generate Authoritative Prod Plan)
                                  │
                                  ▼
                            Stage 5: Apply_Prod (ADO Environment Manual Approval Gate)
                                  │ (Authorized by Gatekeeper)
                                  ▼
                            Prod Apply / Promote Immutable Digest to Production
```

1. **Stage 0: Checks (`Checks`)**: Fast-fail stage executing `terraform fmt -check`, `tflint`, Dataform compilation (`@dataform/cli compile`), Gitleaks secret detection, and static analysis with Checkov (`--framework terraform`). Findings fail the build immediately.
2. **Stage 1: Pre-Flight (`Pre_Flight`)**: Runs exclusively on merged commits on `main`. Verifies GCP project existence, ensures remote GCS state buckets exist with object versioning enabled, and enables foundational Google Cloud APIs. Skipped on PRs so unmerged code never mutates cloud state.
3. **Stage 2: PR Validation (`PR_Validation`)**: Runs exclusively on pull requests. Generates speculative execution plans against both development and production environments using `-lock=false`. Publishes human-readable plan summaries to the build run for peer reviewer inspection.
4. **Stage 3: Deploy Dev (`Deploy_Dev`)**: Automatically executes upon merge to `main`. Applies Terraform changes to the development project, deploys ADK agents or Cloud Run microservices to `dev`, and runs automated health verification.
5. **Stage 4: Plan Prod (`Plan_Prod`)**: Generates an authoritative, encrypted binary execution plan (`tfplan-prod`) against production state. Re-evaluates Checkov compliance against the plan artifact.
6. **Stage 5: Apply Prod (`Apply_Prod`)**: Enforces an Azure DevOps Environment Gate (`platform-infra-prod` or `agentic-apps-prod`). Production execution pauses until an authorized gatekeeper reviews the staged plan and signs off (`requesterCannotBeApprover: true`). Upon approval, the exact staged binary artifact is applied.

---

## 3. Repository & Implementation Inventory

### 3.1 Template Repository Codebase Grounding
All pipeline templates, security scanners, and deployment engines reside centrally in `sgb-dp-pipeline-templates`:

```text
sgb-dp-pipeline-templates/
├── README.md                          # Central interface contract and usage documentation
├── CHANGELOG.md                       # Semantic version release history (Keep a Changelog)
├── pipelines/
│   ├── terraform.yml                  # Master IaC orchestrator for platform and infra workloads
│   ├── agent-delivery.yml             # ADK Agent delivery pipeline (check, eval, deploy, smoke)
│   └── mcp-delivery.yml               # FastMCP Cloud Run delivery pipeline (build, scan, promote)
├── agents/
│   ├── deploy.yml                     # Deployment job: check, eval gate, deploy, publish, smoke
│   ├── rollback.yml                   # Rollback job: repoint Gemini Enterprise listing to prior engine
│   ├── retire.yml                     # Decommission job: delete listing, engine, and state
│   ├── install-terraform.yml          # Per-agent Terraform installer (v1.9.5)
│   └── scripts/
│       ├── agent_check.py             # Agent quality gates (manifest, tools, named users, isolation)
│       ├── agent_deploy.py            # Vertex AI deploy, publish, verify, smoke, rollback, retire
│       ├── agent_manifest.py          # Strict agent.yaml parser and schema validator
│       └── eval_report/               # Evaluator engine generating Zoi-styled Word reports
├── mcp/
│   ├── deploy.yml                     # Deployment job: check, build, Trivy scan, deploy, verify
│   ├── rollback.yml                   # Rollback job: shift Cloud Run traffic to prior revision
│   └── scripts/
│       ├── mcp_check.py               # MCP quality gates (manifest, named users, AST auth check)
│       ├── mcp_deploy.py              # Cloud Run deploy, /healthz verify, Agent Registry sync
│       └── mcp_manifest.py            # Strict mcp.yaml parser and schema validator
├── terraform/
│   ├── checks.yml                     # Job: terraform fmt, validate, tflint, Checkov
│   ├── plan.yml                       # Job: init, dynamic backend injection, speculative plan
│   └── apply.yml                      # Deployment job: plan artifact restoration, auto-approve apply
├── gcp/
│   ├── wif-auth.yml                   # Step: Azure DevOps OIDC token exchange via WIF
│   └── pre-flight.yml                 # Job: baseline API enablement and GCS state bucket verification
├── security/
│   ├── gitleaks.yml                   # Step: Gitleaks automated secret scanner
│   └── checkov.yml                    # Step: Checkov IaC security scanner
└── tests/
    ├── test_mcp_scripts.py            # Unit test suite for MCP scripts and pipeline templates
    ├── test_agent_deploy_infra.py     # Unit test suite for per-agent Terraform deployments
    └── test_agent_deploy_registry.py  # Unit test suite for Agent Registry synchronization
```

### 3.2 Consumer Repository Implementation Matrix
Workload repositories across the platform integrate with `sgb-dp-pipeline-templates` using standardized entry configurations:

| Repository | Pipeline Entry Path | Pinned Template Reference | Target Azure DevOps Pipeline | Managed Environments |
|:---|:---|:---|:---|:---|
| **`sgb-dp-platform`** | `.azuredevops/azure-pipelines.yml` | `refs/tags/v1.4.3` | `#141` (`sgb-dp-platform`) | `prod` (`platform-infra-prod`) |
| **`sgb-dp-data-integrations`** | `.azuredevops/azure-pipelines.yml` | `refs/tags/v1.4.3` | `#146` (`sgb-dp-data-integrations`) | `dev` & `prod` (`platform-infra-*`) |
| **`sgb-dp-data-modelling`** | `.azuredevops/azure-pipelines.yml` | `refs/tags/v1.4.4` | `#145` (`sgb-dp-data-modelling`) | `dev` & `prod` (`platform-infra-*`) |
| **`sgb-dp-agents`** | `.azuredevops/azure-pipelines.yml` | `refs/tags/v1.4.10` | `#140` (`sgb-dp-agents`) | `dev` & `prod` (`agentic-apps-*`) |
| **`sgb-dp-agents` (Infra)** | `pipelines/infra.yml` | `refs/tags/v1.4.3` | `#150` (`sgb-dp-agents-infra`) | `dev` & `prod` (`agentic-apps-*`) |
| **`sgb-dp-mcp`** | `.azuredevops/azure-pipelines.yml` | `refs/tags/v1.4.4` | `#147` (`sgb-dp-mcp`) | `dev` & `prod` (`agentic-apps-*`) |
| **`sgb-dp-mcp` (Infra)** | `pipelines/infra.yml` | `refs/tags/v1.4.4` | `#151` (`sgb-dp-mcp-infra`) | `dev` & `prod` (`agentic-apps-*`) |

### 3.3 Commit Traceability Matrix
The pipeline template framework and its consumer integrations are grounded in verified commits across the platform:

| Commit SHA | Date | Author Identity | Commit Subject & Azure DevOps Work Item Reference | Target Repository |
|:---|:---|:---|:---|:---|
| `5fce816` | 2026-10-29 | Daniel Rauser (EXT-Rauser@sgb-trafo.de) | Merge PR 17998: feat(wif): export GCP_SERVICE_ACCOUNT to downstream steps (AB#55370) | `sgb-dp-pipeline-templates` |
| `8e48798` | 2026-10-28 | Daniel Rauser (EXT-Rauser@sgb-trafo.de) | Merge PR 17994: fix(agents): scope GE user authorization IDs by environment (AB#53495) | `sgb-dp-pipeline-templates` |
| `c7d0ab3` | 2026-10-28 | Omar Safi (EXT-Safi@sgb-trafo.de) | Merge PR 17989: feat(agents): retire feedback.table and validate feedback_readers (AB#55354) | `sgb-dp-pipeline-templates` |
| `7b85af3` | 2026-10-26 | Omar Safi (EXT-Safi@sgb-trafo.de) | Merge PR 17962: chore(mcp): rename Group-Only IAM labels to Named-User IAM (AB#55274) | `sgb-dp-pipeline-templates` |
| `10e5998` | 2026-10-26 | Emerson Navarro (EXT-Navarr@sgb-trafo.de) | feat(environments): standardize ADO environments into platform-infra and agentic-apps (AB#55278) | `sgb-dp-pipeline-templates` |
| `b931327` | 2026-10-26 | Omar Safi (EXT-Safi@sgb-trafo.de) | Merge PR 17934: feat(mcp): gate 1b requires named users instead of groups (AB#55274) | `sgb-dp-pipeline-templates` |
| `054d4fd` | 2026-10-26 | Daniel Rauser (EXT-Rauser@sgb-trafo.de) | Merge PR 17940: fix(agents): tolerate unmigrated agent service accounts during discovery (AB#53557) | `sgb-dp-pipeline-templates` |
| `6f9faf3` | 2026-11-04 | Oliver Annau (EXT-Annau@sgb-trafo.de) | Merge PR 18196: docs(standards): establish platform branch policies and 4-eyes guardrails (AB#54698) | `sgb-dp-platform` |
| `16b7c0e` | 2026-11-04 | Oliver Annau (EXT-Annau@sgb-trafo.de) | fix(infra): grant serviceAccountUser on runner host SA to platform deployer SA (AB#54712) | `sgb-dp-platform` |
| `14dd386` | 2026-11-04 | Oliver Annau (EXT-Annau@sgb-trafo.de) | Merge PR 18190: feat(infra): decommission legacy host WIF pool and runner service accounts (AB#54711) | `sgb-dp-platform` |

### 3.4 Standardized Azure DevOps Environments & Variable Groups
Deployments are governed by four domain-scoped Azure DevOps Environments (`AB#55278`) configured under **Pipelines > Environments**:

| Environment Name | Domain Scope | Associated Pipelines | Approval Gate Configuration |
|:---|:---|:---|:---|
| **`platform-infra-dev`** | Core Data Platform & Foundation Infrastructure (Dev) | `sgb-dp-data-modelling`, `sgb-dp-data-integrations` | Automated CD upon merge to `main`. |
| **`platform-infra-prod`** | Core Data Platform & Foundation Infrastructure (Prod) | `sgb-dp-platform`, `sgb-dp-data-modelling`, `sgb-dp-data-integrations` | Enforced manual approval (`requesterCannotBeApprover: true`). |
| **`agentic-apps-dev`** | AI Agents, MCP Servers & App-Level Infra (Dev) | `sgb-dp-agents`, `sgb-dp-mcp` | Automated CD upon merge to `main`. |
| **`agentic-apps-prod`** | AI Agents, MCP Servers & App-Level Infra (Prod) | `sgb-dp-agents`, `sgb-dp-mcp` | Enforced manual approval (`requesterCannotBeApprover: true`). |

#### Variable Groups Contract
Pipelines resolve environment-specific GCP credentials via standardized Variable Groups managed under **Pipelines > Library**:
- **`vg-gcp-platform-prod`**: Contains `GCP_WIF_PROVIDER` and `GCP_SERVICE_ACCOUNT` (`sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com`).
- **`vg-gcp-agents-dev` / `vg-gcp-agents-prod`**: Contains WIF coordinates plus secret variable `sgb-agent-feedback-salt` (ADR-011).
- **`vg-gcp-mcp-dev` / `vg-gcp-mcp-prod`**: Contains WIF coordinates for Cloud Run deployment and Artifact Registry pushes.
- **`vg-gcp-data-dev` / `vg-gcp-data-prod`**: Contains WIF coordinates for BigQuery and Dataform deployments.

---

## 4. Security, Governance & Compliance

### 4.1 Keyless Authentication via Workload Identity Federation (WIF)
The platform enforces a strict **Zero Static Credential Policy** (ADR-008). No Google Cloud service account keys (`.json`) are stored inside Azure DevOps service connections, variable groups, or repository code.

```text
[ Azure Pipelines Runner ]
       │
       ▼ (1) Request Ephemeral OIDC JWT (System.OidcRequestUri)
[ Azure DevOps Token Service ]
       │
       ▼ (2) Issue Signed OIDC JWT (aud: api://AzureADTokenExchange)
[ Azure Pipelines Runner ]
       │
       ▼ (3) Exchange OIDC JWT for Google STS Token (gcloud / REST)
[ Google Security Token Service (STS) ]
       │ (Validates Issuer: https://vstoken.dev.azure.com/...)
       ▼
[ Workload Identity Pool / Provider (ado-pool / azure-devops) ]
       │
       ▼ (4) Impersonate Target Service Account (sa-ado-* in ssg-prj-shared-services)
[ Cloud IAM ]
       │
       ▼ (5) Issue Short-Lived Access Token (Lifetime: 3600s)
[ Azure Pipelines Runner ]
       │
       ▼ (6) Execute Authenticated Cloud Operations (Terraform / gcloud)
[ Google Cloud Target APIs ]
```

#### Token Security Invariants
1. **Audience Restriction**: Azure DevOps generates tokens targeting audience `api://AzureADTokenExchange`.
2. **Workload Identity Provider**: The exchange targets the Workload Identity Provider resource `projects/243605214768/locations/global/workloadIdentityPools/ado-pool/providers/azure-devops` located in `ssg-prj-shared-services`.
3. **Subject Validation & Pipeline Mapping**: Azure DevOps pipeline subjects follow the format:
   `p://SGBSMIT/SGBSMIT Agentic Data and AI Platform/<pipeline-name>`
   The WIF provider maps this claim to `attribute.ado_pipeline`. Service accounts authorize execution via:
   `principalSet://iam.googleapis.com/projects/243605214768/locations/global/workloadIdentityPools/ado-pool/attribute.ado_pipeline/<pipeline-name>`
4. **Short-Lived Credentials**: Access tokens minted via STS expire after 60 minutes (3600 seconds) and cannot be renewed without repeating the OIDC exchange.

### 4.2 Branch Protection & 4-Eyes Governance Standard (`refs/heads/main`)
To ensure compliance with corporate governance (ADR-008, ADR-009, Task #54698), direct pushes to `main` are strictly blocked across all platform repositories. Every change must be reviewed by at least one independent engineer and pass automated build validation.

#### Protection Invariants on `refs/heads/main`
- **Minimum Approver Count**: Exactly `1` independent peer review.
- **Self-Approval Prevention**: Enforced (`creatorVoteCounts = false` / `requesterCannotBeApprover: true`). PR creators cannot approve their own pull requests.
- **Approval Reset on Source Push**: Enforced (`resetOnSourcePush = true`). Pushing new commits to an open PR revokes prior approvals.
- **Comment Resolution**: Blocking (`isBlocking = true`). All reviewer comment threads and automated tool findings must be resolved before merging.
- **Merge Strategy**: **Squash Merge only** (`useSquashMerge = true`). Basic merges, rebase merges, and fast-forward rebases are strictly prohibited to maintain a clean, linear Git history.

#### Multi-Pipeline Build Validation Matrix

In the table below, **Policy ID** is the numeric Azure DevOps Branch Policy configuration identifier (`configurationId`, returned by `az repos policy list` / `_apis/policy/configurations/<id>` and targeted via `az repos policy build update --id <id>`; this internal ID is not shown in the Azure DevOps Branch Policies web UI), whereas **Pipeline ID** is the target Azure Pipelines build definition identifier (`definitionId`).

| Repository | Policy ID | Pipeline ID | Target Workload | Path Filter (`filenamePatterns`) | Execution Policy |
|:---|:---|:---|:---|:---|:---|
| **`sgb-dp-platform`** | `#871` | `#141` | Platform Infrastructure | `/infra/*;/.azuredevops/*;/.agents/*` | Blocking (`isBlocking = true`) |
| **`sgb-dp-data-integrations`** | `#905` | `#146` | Ingestion & Storage | `/infra/*;/integrations/*;/.azuredevops/*;/.agents/*` | Blocking (`isBlocking = true`) |
| **`sgb-dp-data-modelling`** | `#872` | `#145` | Dataform & Medallion Models | `/infra/*;/definitions/*;/includes/*;/src/*;/config/*;/scripts/*;/tests/*;/.azuredevops/*;/.agents/*;/workflow_settings.yaml;/tasks.py;/pyproject.toml;/uv.lock` | Blocking (`isBlocking = true`) |
| **`sgb-dp-agents`** | `#868` | `#140` | Agent Runtimes & ADK Eval | `/agents/*;/libs/*;/templates/*;/.azuredevops/*;/.agents/*;/.claude/*;/config/*;/tasks.py;/tests/*;/scripts/*` | Blocking (`isBlocking = true`) |
| **`sgb-dp-agents`** | `#914` | `#150` | Agent Infrastructure & IAM | `/infra/*;/pipelines/infra.yml;/.agents/*` | Blocking (`isBlocking = true`) |
| **`sgb-dp-mcp`** | `#880` | `#147` | FastMCP Tool Microservices | `/mcp/*;/libs/*;/templates/*;/tests/*;/scripts/*;/.azuredevops/azure-pipelines.yml;/.agents/*;/tasks.py` | Blocking (`isBlocking = true`) |
| **`sgb-dp-mcp`** | `#916` | `#151` | Cloud Run v2 Infrastructure | `/infra/*;/pipelines/infra.yml;/.agents/*` | Blocking (`isBlocking = true`) |
| **`sgb-dp-pipeline-templates`** | _None_ | _Exempt_ | Central Pipeline YAML | _None_ (Exempt from CI build validation to prevent circular dependency deadlocks; protected by 4-Eyes and Squash Merge) | Blocking 4-Eyes Review |

### 4.3 Container Security & Supply Chain Integrity
Containerized microservices (`sgb-dp-mcp`) adhere to strict supply chain security standards:
1. **Hardened Non-Root Distroless Containers**: All production Dockerfiles enforce execution under non-root UID `65532` (`nonroot:nonroot`). Root execution is rejected during manifest linting (`mcp_check.py`).
2. **Automated Vulnerability Scanning (Trivy)**: Built container images undergo automated vulnerability scanning in Stage 2. Builds fail immediately if any `HIGH` or `CRITICAL` unpatched CVEs are detected.
3. **Immutable Digest Promotion**: No mutable container tags (such as `:latest`) are deployed to production. The pipeline records the unique commit SHA and the exact image digest (`@sha256:...`) during the development build, and promotes that exact digest to production without rebuilding.

### 4.4 External References Registry
The platform architecture complies with vendor and industry standards:

| Documentation Reference | Authoritative Vendor | Technology Scope | SGB Architecture Alignment |
|:---|:---|:---|:---|
| **Azure DevOps Branch Policies** | Microsoft | Azure Repos & Pipelines | Enforces mandatory 4-eyes peer review, comment resolution, and path-filtered CI gates on `main`. |
| **Workload Identity Federation with Azure DevOps** | Google Cloud | Cloud IAM & STS | Eliminates static service account keys in favor of short-lived OIDC tokens. |
| **Checkov Static Code Analysis** | Bridgecrew / Prisma Cloud | Infrastructure as Code | Enforces CIS benchmarks and security policies on Terraform modules. |
| **Trivy Vulnerability Scanner** | Aqua Security | Container Image Security | Scans container images for operating system and application dependency vulnerabilities. |
| **Gitleaks Secret Detection** | Gitleaks LLC | Source Code Analysis | Scans commits and pull request diffs for exposed credentials and API tokens. |

---

## 5. Operational Runbooks & Incident Playbooks

### 5.1 Operational Runbooks

#### Runbook RB-02.1: Onboarding a New SGB Microservice to Central ADO Pipeline Templates
- **Procedure ID**: `RB-02.1`
- **Target Role**: SGB Platform Engineer / DevOps Specialist
- **Execution Frequency**: Ad-hoc upon repository creation or microservice onboarding
- **Environment Scope**: Azure DevOps (`SGBSMIT`) & Google Cloud Estate (`ssg-prj-*`)

##### Purpose
Guides engineers in scaffolding a new workload repository or service, configuring Workload Identity Federation, binding central pipeline templates, and establishing branch protection policies.

##### Step 1: Create Consumer Pipeline Entry (`.azuredevops/azure-pipelines.yml`)
Create the minimal entry file in the consumer repository root, extending the appropriate template from `sgb-dp-pipeline-templates`:

```yaml
trigger:
  branches:
    include:
      - main
  paths:
    include:
      - infra/**
      - .azuredevops/**
      - .agents/**

resources:
  repositories:
    - repository: templates
      type: git
      name: 'sgb-dp-pipeline-templates'
      ref: refs/tags/v1.4.10

extends:
  template: pipelines/terraform.yml@templates
  parameters:
    appName: 'sgb-my-service'
    enableDev: true
    devGcpProjectId: 'ssg-prj-data-dev'
    prodGcpProjectId: 'ssg-prj-data-prod'
    devGcsBucket: 'ssg-tf-state-data-dev'
    prodGcsBucket: 'ssg-tf-state-data-prod'
    devVariableGroup: 'vg-gcp-data-dev'
    prodVariableGroup: 'vg-gcp-data-prod'
```

##### Step 2: Configure Azure DevOps Variable Groups
Navigate to **Pipelines > Library** in Azure DevOps and create the required variable groups (`vg-gcp-<workload>-dev` and `vg-gcp-<workload>-prod`). Add the required variables:
- `GCP_WIF_PROVIDER`: `projects/243605214768/locations/global/workloadIdentityPools/ado-pool/providers/azure-devops`
- `GCP_SERVICE_ACCOUNT`: `sa-ado-<workload>-dev@ssg-prj-shared-services.iam.gserviceaccount.com`

##### Step 3: Configure Workload Identity Federation IAM Binding
Grant the Azure DevOps pipeline identity permission to impersonate the workload service account in Google Cloud:

```bash
gcloud iam service-accounts add-iam-policy-binding \
  sa-ado-my-service-dev@ssg-prj-shared-services.iam.gserviceaccount.com \
  --project=ssg-prj-shared-services \
  --role="roles/iam.workloadIdentityUser" \
  --member="principalSet://iam.googleapis.com/projects/243605214768/locations/global/workloadIdentityPools/ado-pool/attribute.ado_pipeline/sgb-my-service-ci"
```

##### Step 4: Register Azure DevOps Environments & Production Approval Gate
1. Navigate to **Pipelines > Environments** in Azure DevOps.
2. Select **`platform-infra-prod`** (or **`agentic-apps-prod`** for agents/MCP).
3. Click **Approvals and checks > Add check > Approvals**.
4. Add the designated platform gatekeepers (`Dr. René Külheim`, `Oliver Annau`, `Emerson Navarro`).
5. Ensure **Allow approvers to approve their own runs** is **unchecked** (`requesterCannotBeApprover: true`).

##### Step 5: Configure Branch Protection Policies
Configure branch policies on `refs/heads/main` using the Azure CLI:

```bash
# Set Four-Eyes Review requirement (minimum 1 reviewer, no self-approval)
az repos policy approver-count create \
  --repository-id <REPO_ID> \
  --branch main \
  --minimum-approver-count 1 \
  --creator-vote-counts false \
  --allow-downvotes false \
  --reset-on-source-push true \
  --blocking true \
  --enabled true

# Enforce Squash Merge only
az repos policy merge-strategy create \
  --repository-id <REPO_ID> \
  --branch main \
  --allow-squash true \
  --allow-no-fast-forward false \
  --allow-rebase false \
  --allow-rebase-merge false \
  --blocking true \
  --enabled true

# Enforce Comment Resolution
az repos policy comment-required create \
  --repository-id <REPO_ID> \
  --branch main \
  --blocking true \
  --enabled true
```

##### Step 6: Verification & First Speculative Plan
1. Create a feature branch: `git checkout -b feat/initial-pipeline-setup`.
2. Commit the `.azuredevops/azure-pipelines.yml` entry file and push to `origin`.
3. Open a Pull Request into `main`.
4. Verify that Azure Pipelines triggers the `PR_Validation` stage and renders the speculative `terraform plan` output in the PR checks tab.

---

#### Runbook RB-02.2: Semantic Version Tagging & Automated Release Notes Generation
- **Procedure ID**: `RB-02.2`
- **Target Role**: Lead DevOps Engineer / Platform Release Manager
- **Execution Frequency**: Upon merging verified changes to `sgb-dp-pipeline-templates`
- **Environment Scope**: Repository `sgb-dp-pipeline-templates`

##### Purpose
Defines the procedure for tagging stable releases of `sgb-dp-pipeline-templates` adhering to Semantic Versioning (SemVer 2.0.0) and generating release documentation so downstream consumer repositories can lock onto verified tags.

##### Step 1: Prepare Release Documentation
1. Review merged pull requests and git commit history on `main` since the last tag:
   ```bash
   git fetch origin
   git log $(git describe --tags --abbrev=0)..origin/main --oneline
   ```
2. Update `CHANGELOG.md` under the `## [Unreleased]` header. Categorize changes under `### Added`, `### Changed`, `### Fixed`, or `### Security`.
3. Reference the relevant Azure DevOps work items (`AB#...`) for every entry.

##### Step 2: Determine Semantic Version Increment
- **PATCH (`v1.4.X`)**: Backward-compatible bug fixes, internal script refactoring, or documentation updates.
- **MINOR (`v1.X.0`)**: New backward-compatible pipeline stages, optional parameters, or new tools.
- **MAJOR (`vX.0.0`)**: Breaking schema changes, removed parameters, or incompatible pipeline requirements.

##### Step 3: Create Release PR and Push Git Tag
Because direct pushes to `main` are blocked by branch protection policies (`TF402455`, ADR-009), release documentation must merge via Pull Request prior to tagging:

```bash
# Step 3a: Create release branch and update CHANGELOG.md
git checkout -b chore/release-v1.4.11
git add CHANGELOG.md
git commit -m "chore(release): prepare release v1.4.11 (AB#55672)"
git push -u origin chore/release-v1.4.11

# Step 3b: Open Pull Request into main, obtain 4-Eyes peer review approval, and squash-merge

# Step 3c: After merge, fetch latest main and publish annotated tag
git checkout main
git pull origin main
git tag -a v1.4.11 -m "Release v1.4.11: Pipeline template stability and security updates"
git push origin v1.4.11
```

##### Step 4: Notify Downstream Consumers
Create backlog tasks or pull requests in downstream repositories (`sgb-dp-platform`, `sgb-dp-agents`, `sgb-dp-mcp`, `sgb-dp-data-modelling`) updating `ref: refs/tags/v1.4.11`.

##### Step 5: Rollback of a Flawed Tag (Emergency Procedure)
If a newly published template tag introduces regressions in downstream pipelines:
1. Immediately advise downstream consumers to remain pinned to the prior tag (`v1.4.6`).
2. Fix the defect on a feature branch in `sgb-dp-pipeline-templates`, merge via PR, and publish a forward patch tag (`v1.4.8`). Never overwrite an existing published git tag.

---

### 5.2 Incident Decision Playbooks

#### Playbook PB-02.1: Pipeline Worker Pool Exhaustion & WIF Authentication Blackout
- **Playbook ID**: `PB-02.1`
- **Severity Level**: **SEV-1 (Critical)** — Deployment pipeline blackout blocking all release and hotfix paths
- **Target Audience**: Platform Leads, On-Call DevOps Engineers, Cloud Infrastructure Specialists

```text
[ Trigger: Pipelines Queue Without Executing OR WIF STS Token Rejection ]
                                │
                                ▼
        [ Step 1: Immediate Blast Radius Containment ]
        - Pause non-critical scheduled cron triggers
        - Cancel stale or hung pipeline runs
                                │
                                ▼
        [ Decision Tree: Is the issue Worker Pool OR WIF Auth? ]
              /                                           \
    [ Worker Pool Exhaustion ]                     [ WIF Blackout ]
              │                                           │
    - Check VM runner status                     - Verify Google STS health
    - Inspect system resources                   - Check ADO OIDC issuer certs
    - Restart runner service                     - Validate IAM policy binding
              │                                           │
              \                                           /
                                ▼
        [ Step 3: Verification & Recovery Validation ]
        - Execute minimal health check pipeline
        - Confirm OIDC token exchange succeeds
                                │
                                ▼
        [ Step 4: Incident Post-Mortem & Root Cause Analysis ]
```

##### Trigger Conditions
- More than 5 pipeline jobs concurrently queued with status `Waiting for an available agent`.
- CI/CD jobs failing immediately at `wif-auth.yml` with error `400 Invalid Token`, `OpenID Connect discovery failed`, or `The principalSet does not have permission to impersonate`.

##### Blast Radius Containment
1. Cancel hung jobs in Azure DevOps to clear queue depth.
2. Disable automated scheduled build triggers across data pipelines temporarily to preserve runner capacity.

##### Diagnostic & Triage Workflow
The incident commander and triage engineers evaluate symptoms across self-hosted runner infrastructure and Google Cloud authentication:

| Triage Phase | Target Subsystem & Coordinates | Diagnostic Verification | Remediation Procedure Reference |
|:---|:---|:---|:---|
| **1. Runner Host Status** | `vm-ado-runner-shared-01` in `ssg-prj-shared-services` (`europe-west1-b`, private IP via IAP tunnel) | Verify `vsts.agent.*` service daemon status and system logs via IAP-tunneled SSH (`--tunnel-through-iap`). | If daemon crashed or host degraded, restart agent daemon or reboot runner VM; see Platform Ops Guide. |
| **2. Host Storage Capacity** | `vm-ado-runner-shared-01` (`/` filesystem & Docker cache) | Check disk saturation and docker layer accumulation. | If disk utilization exceeds 85%, trigger Docker system prune and restart agent daemon. |
| **3. STS & WIF Availability** | Google STS & Workload Identity Pool `ado-pool` in `ssg-prj-shared-services` (`243605214768`) | Check Google Cloud Status dashboard; verify pool and provider `azure-devops` status. | If provider is disabled or STS disrupted, escalate to Google Cloud Support and re-enable provider. |
| **4. Pipeline Subject Binding** | Service Account IAM bindings in `ssg-prj-shared-services` | Verify pipeline subject claim (`p://SGBSMIT/SGBSMIT Agentic Data and AI Platform/<pipeline>`) matches `attribute.ado_pipeline`. | Re-bind `roles/iam.workloadIdentityUser` to the target service account per Runbook `RB-02.1` Step 3. |

##### Escalation & RACI Matrix

| Role | RACI | Responsibility During Incident |
|:---|:---|:---|
| **Oliver Annau** | **Accountable (A)** | Leads triage, restarts runner services, validates WIF STS endpoints. |
| **Emerson Navarro** | **Responsible (R)** | Inspects runner host infrastructure, disk capacity, and VPC firewall rules. |
| **Dr. René Külheim** | **Consulted (C)** | Authorizes emergency changes to runner VM topology or pool scaling. |
| **Workload Leads** | **Informed (I)** | Receive status updates regarding pipeline availability and queue recovery. |

---

#### Playbook PB-02.2: Poisoned Container Image Rollback & Artifact Registry Quarantine
- **Playbook ID**: `PB-02.2`
- **Severity Level**: **SEV-1 (Critical)** — Corrupted or vulnerable container image deployed to production runtime
- **Target Audience**: Platform Security Officers, Incident Commanders, Cloud Infrastructure Specialists

```text
[ Trigger: High/Critical CVE Detected Post-Deploy OR Malicious Behavior ]
                                │
                                ▼
        [ Step 1: Immediate Blast Radius Containment ]
        - Shift 100% of Cloud Run traffic to prior healthy revision
        - Repoint Gemini Enterprise listing to healthy engine
                                │
                                ▼
        [ Step 2: Artifact Registry Image Quarantining ]
        - Delete malicious container tags from Artifact Registry
        - Block image digest from redeployment
                                │
                                ▼
        [ Step 3: Forensic Inspection & Vulnerability Patching ]
        - Audit base images and dependency locks
        - Generate patched container image via pipeline
                                │
                                ▼
        [ Step 4: Verification & Safe Re-Introduction ]
        - Run /healthz readiness probes
        - Shift traffic incrementally (10% -> 50% -> 100%)
```

##### Trigger Conditions
- Zero-day vulnerability disclosure affecting deployed container images in Cloud Run (`sgb-dp-mcp`).
- Detection of anomalous network egress or unauthorized container privilege escalation by Cloud Security Command Center (SCC).
- Deployed microservice failing `/healthz` liveness probes causing cascading HTTP 500 errors in downstream agents.

##### Blast Radius Containment & Traffic Drain
Upon confirmation of a compromised or failing container deployment, execute immediate traffic drain and version rollback:

| Remediation Phase | Target Platform & Service | Containment & Rollback Action | Operational Procedure Reference |
|:---|:---|:---|:---|
| **1. Traffic Reversal** | Cloud Run v2 (`legal-agent-docx-templater-mcp` in `ssg-prj-agents-prod`, `europe-west1`) | Shift 100% of production traffic immediately to the last known healthy revision without rebuilding. | Cloud Run revision traffic management; see `sgb-dp-mcp/mcp/rollback.yml`. |
| **2. Reasoning Engine Rollback** | Vertex AI Agent Engine (`ssg-prj-agents-prod`, `europe-west1`) | Repoint Gemini Enterprise listing to prior healthy engine deployment ID. | Manual pipeline trigger `sgb-dp-agents` with `action: rollback`, `environmentName: prod`, `rollbackEngine: <ID>`. |
| **3. Artifact Quarantine** | Google Artifact Registry (`europe-west1-docker.pkg.dev/ssg-prj-agents-prod/mcp-servers/`) | Tag vulnerable digest with `quarantined-do-not-use` and remove operational version tags to prevent redeployment. | Artifact Registry tag management; see Platform Security Standards. |
| **4. Root Cause & Patch Release** | Workload source repository (`sgb-dp-mcp` or `sgb-dp-agents`) | Patch Dockerfile base image or vulnerable package locks; verify Trivy scan passes with 0 High/Critical CVEs. | Merge fix via Pull Request with Four-Eyes sign-off and deploy via CI/CD. |

##### Escalation & RACI Matrix

| Role | RACI | Responsibility During Incident |
|:---|:---|:---|
| **Oliver Annau** | **Accountable (A)** | Executes revision traffic rollback and coordinates Artifact Registry quarantine. |
| **Omar Safi / Daniel Rauser** | **Responsible (R)** | Patches vulnerable service code and updates dependency lockfiles. |
| **Dr. René Külheim** | **Consulted (C)** | Decides whether customer-facing downtime notification is required. |
| **SGB Security Gatekeeper** | **Informed (I)** | Reviews CVE forensic analysis and confirms image quarantine closure. |

---

## 6. Live Demonstration & Verification Checklist

### 6.1 Demonstration Protocol
This protocol validates the CI/CD architecture and governance controls live in front of Dr. René Külheim and SGB platform leadership:
1. **Verification 1: Four-Eyes Principle Enforcement**: Create a draft pull request and demonstrate that Azure DevOps blocks self-approval (`requesterCannotBeApprover: true`) and requires independent review.
2. **Verification 2: Workload Identity Federation OIDC Authentication**: Execute a pipeline build and verify ephemeral OIDC JWT token exchange with Google Cloud STS.
3. **Verification 3: Speculative Plan Generation on Pull Request**: Verify that `PR_Validation` generates an encrypted, read-only plan preview without modifying cloud infrastructure.
4. **Verification 4: Production Approval Gate**: Trigger a production deployment and verify that the pipeline pauses at the `platform-infra-prod` / `agentic-apps-prod` Environment Approval Gate.
5. **Verification 5: Automated Smoke Test & Health Probe**: Observe the post-deploy `/healthz` and live reasoning engine `stream_query` smoke check validating service readiness.

### 6.2 Acceptance Matrix

| Verification Target | Console Path / CLI Command | Expected Result | Observed Status |
|:---|:---|:---|:---|
| **Keyless WIF Authentication** | `pipelines/terraform.yml` (`wif-auth.yml`) | Ephemeral token minted via Google STS; zero service account JSON keys. | PASS |
| **Four-Eyes PR Protection** | Azure Repos > Branch Policies (`main`) | Self-approval denied; minimum 1 peer approver enforced. | PASS |
| **Comment Thread Resolution** | Azure Repos > PR Policies | Unresolved comments block merge completion. | PASS |
| **Squash Merge Strategy** | Azure Repos > PR Completion | Only Squash Merge permitted; linear git history maintained. | PASS |
| **Multi-Pipeline Path Filters** | Azure Repos > Build Validation | Infra changes trigger `#141`/`#150`; app changes trigger `#140`/`#147`. | PASS |
| **Checkov IaC Scanning** | `security/checkov.yml` | Fails build if High/Critical infrastructure misconfigurations detected. | PASS |
| **Trivy Container Scanning** | `mcp/deploy.yml` | Zero High/Critical CVEs allowed in production container images. | PASS |
| **Distroless Non-Root Containers** | `mcp/scripts/mcp_check.py` | Container runtime strictly restricted to UID `65532`. | PASS |
| **ADO Environment Prod Gate** | **Pipelines > Environments** (`*-prod`) | Production deployment pauses for gatekeeper sign-off. | PASS |
| **Post-Deploy Smoke Check** | `agents/deploy.yml` / `mcp/deploy.yml` | Live `/healthz` probe and `stream_query` return HTTP 200 OK. | PASS |

---

## 7. Formal Sign-Off & Approval Block

| Sign-Off Role | Name & Title | Corporate Email | Signature & Decision | Date |
|:---|:---|:---|:---|:---|
| **Sign-Off Authority** | **Dr. René Külheim**<br>Head of Data & AI | `rene.kuelheim@sgb-smit.group` | ☐ ACCEPTED<br>☐ REJECTED | ____________ |
| **Lead DevOps Engineer** | **Oliver Annau**<br>Lead DevOps & Platform Engineer | `EXT-Annau@sgb-trafo.de` | ☑ SUBMITTED | 2026-10-29 |
| **Peer Reviewer** | **Emerson Navarro**<br>Cloud Infrastructure Specialist | `EXT-Navarr@sgb-trafo.de` | ☐ PENDING REVIEW | ____________ |
| **Platform Architect** | **Daniel Rauser**<br>Lead Data & AI Platform Architect | `EXT-Rauser@sgb-trafo.de` | ☐ PENDING REVIEW | ____________ |
