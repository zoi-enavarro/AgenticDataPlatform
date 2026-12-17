---
type: GovernancePolicy
title: Platform Identity, Group Taxonomy, and Access Control Architecture
description: Canonical specification for Google Cloud Identity groups (@sgb-smit.group), membership lifecycle, repository ownership boundaries, and project/BigQuery IAM access matrices across dev and prod environments.
resource: https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_workitems/edit/54689
tags:
  - governance
  - iam
  - cloud-identity
  - bigquery
  - access-control
  - zero-human-write
timestamp: 2026-11-18T12:00:00Z
---

# Platform Identity, Group Taxonomy, and Access Control Architecture

This specification defines the canonical Identity and Access Management (IAM) architecture for the **SGB Agentic Data and AI Platform** (AB#54689, AB#54690, AB#54691, AB#54692). It establishes how Google Cloud Identity groups (`@sgb-smit.group`) are provisioned, how human memberships are governed, and **where** permissions are declared across platform and workload repositories.

---

## 1. Two-Tier IAM Responsibility Split (Where to Define What)

A core architectural distinction in Google Cloud is that **Cloud Identity Groups** exist once at the **Google Workspace / Cloud Identity Organization level** (`customers/C01hjkk6r`), whereas **IAM Role Bindings** exist at the **GCP Project, Dataset, or Service Account level** (`dev` and `prod`).

To prevent duplicate group creation conflicts between `dev` and `prod` environments and avoid scattering user email lists across multiple repositories, IAM is strictly split into two tiers:

```mermaid
flowchart TB
    subgraph Tier1["Tier 1: Central Identity Control Plane (sgb-dp-platform)"]
        CI["Google Cloud Identity (customers/C01hjkk6r)<br>• google_cloud_identity_group<br>• google_cloud_identity_group_membership<br>• Single Source of Truth for @sgb-smit.group owners & members"]
        HOST["Host Project IAM (ssg-prj-agent-apps-prod)<br>• Gemini Enterprise app-level bindings"]
    end

    subgraph Tier2["Tier 2: Workload Resource IAM (Workload Repositories)"]
        DATA["sgb-dp-data-modelling (infra/)<br>• Project IAM on ssg-prj-data-dev & ssg-prj-data-prod<br>• BigQuery Dataset IAM (landing_*, staging, mart, serving_*)<br>• sa-dataform-runner actAs binding (dev only)"]
        AGENTS["sgb-dp-agents (infra/)<br>• Project & Runtime IAM on ssg-prj-agents-dev & ssg-prj-agents-prod<br>• Per-agent Gemini Enterprise listing IAM (named users, ADR-014)"]
        MCP["sgb-dp-mcp (infra/)<br>• Cloud Run service invoker IAM on ssg-prj-agents-dev & ssg-prj-agents-prod"]
    end

    CI -->|"Referenced by Group Email<br>group:grp-sgb-*@sgb-smit.group"| DATA
    CI -->|"Group emails for runtime IAM<br>(listings use named users, ADR-014)"| AGENTS
    CI -->|"Referenced by Group Email<br>group:grp-sgb-*@sgb-smit.group"| MCP
```

| Responsibility | Owning Repository | Terraform Files | Scope & Frequency |
| :--- | :--- | :--- | :--- |
| **1. Cloud Identity Group Creation & Human Memberships** | **`sgb-dp-platform`** | `infra/iam_groups.tf`<br>`infra/environments/prod.tfvars` | **Organization-wide (`customers/C01hjkk6r`)**. Provisioned once. All human `owners` and `members` (`@sgb-smit.group`) are maintained exclusively here. |
| **2. Host Project / Gemini Enterprise App & Platform Observability Access** | **`sgb-dp-platform`** | `infra/iam_groups.tf`<br>`infra/environments/prod.tfvars` | **Project-scoped (`ssg-prj-agent-apps-prod`, `ssg-prj-networking-hub`, `ssg-prj-shared-services`, `ssg-prj-agents-dev`, `ssg-prj-agents-prod`)**. Binds `roles/discoveryengine.agentspaceRestrictedUser` and `roles/aiplatform.user` for `grp-sgb-gemini-enterprise-users` (`agentspaceUser` is granted per engine and `agentUser` per listing to named users only, AB#56274, ADR-014), plus `roles/aiplatform.user` and `roles/serviceusage.serviceUsageConsumer` for the same group on `ssg-prj-agents-prod` only (ADR-016 as amended, ADR-009), and binds predefined observability and FinOps cost visibility roles (`roles/appoptimize.viewer`, `roles/cloudhub.operator`, `roles/iam.securityReviewer`, `roles/logging.viewer`, `roles/monitoring.viewer`, `roles/recommender.viewer`, `roles/run.viewer`) for `grp-sgb-platform-engineers` (`AB#55569`). |
| **3. Data Platform Project & BigQuery Dataset IAM** | **`sgb-dp-data-modelling`** | `infra/iam_groups.tf`<br>`infra/environments/dev.tfvars`<br>`infra/environments/prod.tfvars` | **Environment-scoped (`ssg-prj-data-dev`, `ssg-prj-data-prod`)**. References existing group emails (`group:grp-sgb-*@sgb-smit.group`) to bind project roles, BigQuery dataset roles, and `sa-dataform-runner` impersonation. **Never creates Cloud Identity groups or user memberships.** |
| **4. Agent Runtime & Listing IAM** | **`sgb-dp-agents`** | `infra/` & `agents/*/agent.yaml` | **Environment-scoped (`ssg-prj-agents-dev`, `ssg-prj-agents-prod`)**. Binds per-agent listing visibility as `roles/discoveryengine.agentUser` for the named `listing_users` of each environment slot (ADR-014, no groups), and dev runtime debugging permissions by referencing group emails. |

### 1.1 CI/CD Control-Plane vs. Workload Runner Privilege Segregation (`AB#55168`)

To enforce strict Separation of Duties across the multi-project GCP estate:
- **Central IAM Control-Plane Runner (`sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com`)**: Hosted in `ssg-prj-shared-services` (`243605214768`) and bound exclusively to the `sgb-dp-platform` pipeline. It is the sole CI/CD identity holding unconditional cross-project `roles/resourcemanager.projectIamAdmin`, `roles/secretmanager.admin` (for Secret Manager IAM bindings), `roles/serviceusage.serviceUsageAdmin`, `roles/iam.serviceAccountAdmin`, and `roles/iam.workloadIdentityPoolAdmin` across platform projects, while holding **zero** workload deployment roles (`roles/editor`, `roles/discoveryengine.admin`, `roles/aiplatform.admin`, `roles/bigquery.admin`, `roles/run.admin`).
- **Workload Resource Runners (`sa-ado-agent-apps-prod`, `sa-ado-agents-{dev,prod}`, `sa-ado-mcp-{dev,prod}`, `sa-ado-data-{dev,prod}`)**: Scoped strictly to deploying application and data resources inside their target workload projects without cross-project IAM or WIF pool administration rights. Under `AB#55129`, `roles/editor` has been completely removed from `sa-ado-agents-{dev,prod}` and `sa-ado-mcp-{dev,prod}` on `ssg-prj-agents-{dev,prod}` and replaced with narrowly scoped predefined roles (`roles/aiplatform.admin`, `roles/artifactregistry.admin`, `roles/bigquery.admin`, `roles/browser`, `roles/compute.networkViewer`, `roles/iam.serviceAccountAdmin`, `roles/iam.serviceAccountUser`, `roles/logging.configWriter`, `roles/logging.viewer`, `roles/run.admin`, `roles/run.invoker`, `roles/serviceusage.serviceUsageAdmin`, `roles/storage.admin`, `roles/vpcaccess.admin`). In addition, `sa-ado-agents-{dev,prod}` hold a CEL-constrained `roles/resourcemanager.projectIamAdmin` restricted to the Vertex AI Agent Identity baseline runtime roles, plus authoritative `roles/secretmanager.secretAccessor` bindings on `projects/ssg-prj-agent-apps-prod/secrets/ge-oauth-client` and `projects/ssg-prj-agents-{dev,prod}/secrets/sgb-agent-feedback-salt` codified in `infra/service_accounts.tf` under `AB#55648`.

---

## 2. Standard Cloud Identity Group Taxonomy (`@sgb-smit.group`)

Direct IAM bindings to individual users (`user:<email>`) are strictly prohibited across all GCP projects and BigQuery datasets. The exceptions are listed in the ADR-014 scope clause: `roles/discoveryengine.agentUser` on a single Gemini Enterprise agent listing for the named `listing_users` of that environment slot, and object roles on an agent's own private bucket for those same users when the agent reads the data with the user's own token (ADR-016). Every other human entitlement is granted through one of the canonical Cloud Identity groups below:

| Cloud Identity Group Email | Persona / Audience | Approving Authority | Purpose |
| :--- | :--- | :--- | :--- |
| `grp-sgb-platform-engineers@sgb-smit.group` | Cloud Infrastructure & Platform Engineers (WS3) | Platform Lead / WS6 Governance | Infrastructure troubleshooting, pipeline operations, Cloud Logging/Monitoring/Cloud Hub inspection, App Optimize & Recommender cost/utilization telemetry (`roles/appoptimize.viewer`, `roles/cloudhub.operator`, `roles/recommender.viewer`, `roles/run.viewer`), and BigQuery metadata/job visibility across `host`, `dev`, and `prod`. |
| `grp-sgb-data-engineers@sgb-smit.group` | Analytics & Data Engineers (WS2) | Data Platform Lead | Dataform pipeline authoring, BigQuery data modeling in `ssg-prj-data-dev`, and read-only troubleshooting across `ssg-prj-data-prod` datasets. |
| `grp-sgb-data-analysts@sgb-smit.group` | Business & Domain Analysts (Controlling, SCM, S&OP) | Domain Owner / WS6 Governance | Query execution and read-only access to curated `mart` / Authorized Serving Views (`serving_*`). Blocked from raw `landing_*` and `staging` tables in production. |
| `grp-sgb-agent-developers@sgb-smit.group` | Pro-Code AI Agent & MCP Engineers (WS3/WS4/WS5) | Agent Platform Lead | Vertex AI Reasoning Engine development, trace inspection, and MCP service testing in `ssg-prj-agents-dev`. |
| `grp-sgb-gemini-enterprise-users@sgb-smit.group` | End-Users of Gemini Enterprise Workplace | Project Manager / WS6 Governance | Application-level login and assistant access in `ssg-prj-agent-apps-prod`. Does not grant access to any agent listing (no project-level `agentUser`, ADR-014). |
| `grp-sgb-gemini-enterprise-dev-users@sgb-smit.group` | Engineers using the Gemini Enterprise dev app | Project Manager / WS6 Governance | Access to the dev app (`gemini-enterprise-app-dev_*`) only, via an engine-level `agentspaceUser` grant (`infra/scripts/grant_engine_user.sh`); project-level `agentspaceRestrictedUser` and workload roles on `ssg-prj-agents-dev` (AB#54784). |
| *None. Named users in `agent.yaml` (`environments.<env>.<slot>.listing_users`)* | Domain Consumers of a Specific Agent | Domain Owner (WS4/WS5) | Visibility and invocation rights on a specific published agent listing in Gemini Enterprise. Per-agent Google groups were dropped (ADR-014, AB#53559). |

### Domain Boundary Rule
- **100% `@sgb-smit.group` Enforcement**: Every member and owner added to any group must hold a corporate `@sgb-smit.group` identity:
  - Internal employees: `<firstname>.<lastname>@sgb-smit.group`
  - External partners: `extern.<firstname>.<lastname>@sgb-smit.group`
- External contractor domains (`@zoi.tech`) or Azure DevOps login aliases (`@sgb-trafo.de`) are rejected by Terraform input validation regexes.

---

## 3. User Membership Lifecycle

1. **Onboarding Request**:
   - A developer, analyst, or domain owner opens a Pull Request against `sgb-dp-platform` adding the user's `@sgb-smit.group` email to the target group's `members` list in `infra/environments/prod.tfvars`, referencing an Azure DevOps work item (`AB#<id>`).
2. **Automated Policy & Plan Validation**:
   - Azure Pipelines (`Stage 0` & `Stage 2`) validates the `@sgb-smit.group` domain constraint via `terraform validate`, runs `tflint` and `checkov`, and generates a speculative `terraform plan` showing the exact `google_cloud_identity_group_membership` addition.
3. **4-Eyes Approval & Promotion**:
   - A platform maintainer reviews and approves the PR. Upon merge to `main` and approval of the `Apply_Prod` gate, the platform control-plane runner (`sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com`) applies the membership in Cloud Identity.
4. **Offboarding & Quarterly Access Review**:
   - When a team member rotates off the project, removing their email from `prod.tfvars` in `sgb-dp-platform` immediately revokes their access across all 7 GCP projects (`ssg-prj-networking-hub`, `ssg-prj-shared-services`, `ssg-prj-agent-apps-prod`, `ssg-prj-agents-{dev,prod}`, and `ssg-prj-data-{dev,prod}`) in a single atomic apply.
   - Group memberships in `prod.tfvars` are audited quarterly with SGB IT Governance (WS6).

---

## 4. Data Platform Access Matrix (`ssg-prj-data-dev` vs. `ssg-prj-data-prod`)

In accordance with **[ADR-006](../../03-decisions/ADR-006-pragmatic-greenfield-governance-and-access-control.md)**, the data platform enforces a **Zero-Human-Write** posture in production (and prohibits direct human table mutation on managed datasets): all schema DDL and DML mutations in `landing_*`, `staging`, `mart`, and `serving_*` are executed exclusively by automated identities (`sa-ado-data-{dev,prod}` via Terraform and `sa-dataform-runner@{dev,prod}` via Dataform workflows).

### 4.1 Project-Level IAM Bindings (`sgb-dp-data-modelling/infra/iam_groups.tf`)

| Cloud Identity Group | `ssg-prj-data-dev` (`dev.tfvars`) | `ssg-prj-data-prod` (`prod.tfvars`) | Rationale |
| :--- | :--- | :--- | :--- |
| `grp-sgb-platform-engineers` | `roles/iam.securityReviewer`<br>`roles/logging.viewer`<br>`roles/monitoring.viewer` | `roles/iam.securityReviewer`<br>`roles/logging.viewer`<br>`roles/monitoring.viewer` | Predefined read-only observability and IAM auditing roles (basic roles such as `roles/viewer` are prohibited by Checkov `CKV_GCP_117`). All infrastructure mutations execute via CI (`sa-ado-data-{dev,prod}`). |
| `grp-sgb-data-engineers` | `roles/bigquery.jobUser`<br>`roles/bigquery.readSessionUser`<br>`roles/bigquery.metadataViewer`<br>`roles/dataform.editor`<br>`roles/dataplex.viewer`<br>`roles/datacatalog.viewer`<br>`roles/datalineage.viewer`<br>`roles/logging.viewer`<br>`roles/serviceusage.serviceUsageConsumer` | `roles/bigquery.jobUser`<br>`roles/bigquery.readSessionUser`<br>`roles/bigquery.metadataViewer`<br>`roles/dataform.viewer`<br>`roles/dataplex.viewer`<br>`roles/datacatalog.viewer`<br>`roles/datalineage.viewer`<br>`roles/logging.viewer`<br>`roles/serviceusage.serviceUsageConsumer` | Develop and execute Dataform workspaces in `dev`; inspect compiled workflows, lineage, job logs, and dataset schemas in `prod` without direct modification rights. |
| `grp-sgb-data-analysts` | `roles/bigquery.jobUser`<br>`roles/bigquery.metadataViewer` | `roles/bigquery.jobUser` | Allows running analytical SQL queries (`bigquery.jobs.create`) while restricting actual table visibility to dataset-level grants below. |

### 4.2 Service Account Impersonation (`sa-dataform-runner`)

| Cloud Identity Group | `ssg-prj-data-dev` (`sa-dataform-runner`) | `ssg-prj-data-prod` (`sa-dataform-runner`) | Rationale |
| :--- | :--- | :--- | :--- |
| `grp-sgb-data-engineers` | `roles/iam.serviceAccountUser` | *None (CI/CD & Cloud Workflows only)* | Data Engineers require `iam.serviceAccountUser` on the `dev` Dataform runner SA to execute interactive Dataform workspace runs in `ssg-prj-data-dev`. In `prod`, only automated schedules and CI/CD pipelines may trigger Dataform runs. |

### 4.3 BigQuery Dataset-Level IAM Matrix (Medallion Tiers)

| Medallion Dataset | `grp-sgb-platform-engineers` (`dev` & `prod`) | `grp-sgb-data-engineers` (`dev`) | `grp-sgb-data-engineers` (`prod`) | `grp-sgb-data-analysts` (`dev`) | `grp-sgb-data-analysts` (`prod`) | Automated Writer Identity |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`landing_*`** (e.g. `landing_sap`) | *Metadata only* | `roles/bigquery.dataViewer` | `roles/bigquery.dataViewer` | *No Access* | *No Access* | `sa-extractor-*` (`dataEditor`), `sa-dataform-runner` (`dataViewer`) |
| **`staging`** & **`staging_assertions`** | *Metadata only* | `roles/bigquery.dataViewer` | `roles/bigquery.dataViewer` | `roles/bigquery.dataViewer` | *No Access* | `sa-dataform-runner` (`dataEditor`) |
| **`mart`** (`mart_*`) | *Metadata only* | `roles/bigquery.dataViewer` | `roles/bigquery.dataViewer` | `roles/bigquery.dataViewer` | `roles/bigquery.dataViewer` *(Phase 0)* | `sa-dataform-runner` (`dataEditor`) |
| **`serving_*`** *(Authorized Views)* | *Metadata only* | `roles/bigquery.dataViewer` | `roles/bigquery.dataViewer` | `roles/bigquery.dataViewer` | `roles/bigquery.dataViewer` | `sa-dataform-runner` (`dataEditor`) |

> **Column-Level Security (Dataplex Policy Tags)**: Even when a group holds `roles/bigquery.dataViewer` on a dataset, columns classified as **Restricted** (e.g., unit purchase prices, individual profit margins, employee personal data) are protected by Dataplex Universal Catalog Policy Tags in `EU` multi-region and require an explicit `roles/datacatalog.categoryFineGrainedReader` grant on the specific policy tag taxonomy.

---

## Related Concepts

- **Gemini Enterprise Access Guide**: [Granting User Access to Gemini Enterprise & Agents](gemini-enterprise-user-access.md)
- **Governance ADR**: [ADR-006: Pragmatic Greenfield Governance and Access Control](../../03-decisions/ADR-006-pragmatic-greenfield-governance-and-access-control.md)
- **Repository Topology**: [Decoupled Multi-Repository Architecture](repository-architecture.md)
- **arc42 Security & Governance**: [08. Crosscutting Concepts (§8.2)](../08_crosscutting_concepts.md)
