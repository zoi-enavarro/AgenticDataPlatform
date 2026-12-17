---
type: ArchitectureChapter
title: "11. Risks and Technical Debt"
---

# 11. Risks and Technical Debt

## 11.1 Risk Register & Mitigation Strategies

The platform architecture actively monitors and mitigates key architectural, technical, and operational risks:

| Risk ID | Risk Category | Description & Impact | Probability / Impact | Architectural Mitigation Strategy |
| :---: | :--- | :--- | :---: | :--- |
| **R-01** | **Internal Team Greenfield Skills Gap** | The newly recruited SGB internal data team under Dr. René Külheim may lack specialized familiarity with Google Cloud, Dataform SQLX, or Google ADK. | High / High | Eliminate complex custom infrastructure; mandate 100% Google-native managed serverless services; deliver comprehensive arc42 documentation and step-by-step developer onboarding guides. |
| **R-02** | **SAP Extraction Bottlenecks & Table Locks** | Direct batch extraction from production SAP ECC instances could cause database CPU spikes or read-locks on critical transactional tables (`BSEG`, `COEP`). | Medium / High | Restrict extractions to off-peak manufacturing hours; extract via RFC read modules using indexed primary keys; enforce chunked batch pagination with Cloud Run Jobs. |
| **R-03** | **Parallel S/4HANA ERP Migration** | SGB-SMIT is concurrently preparing an enterprise-wide ERP migration from legacy SAP ECC to SAP S/4HANA, which alters underlying table structures (e.g., introduction of Universal Journal `ACDOCA`). | High / High | Medallion architecture abstraction: Staging tier models isolate upstream physical table schemas, exposing stable, version-controlled business entity views (`v_orders`, `v_materials`) that remain constant when upstream ERP schemas change. |
| **R-04** | **Credential Exposure in CI/CD Pipelines** | Storing long-lived service account credentials inside pipeline configurations presents a high blast-radius security risk. | Low / Critical | Strictly enforce Workload Identity Federation (WIF) over OIDC (ADR-008); automated Gitleaks secret detection scans on every commit; zero static service account keys in repositories. |
| **R-05** | **Cloud Cost Sprawl (FinOps Exposure)** | Unoptimized BigQuery full-table scans or unconstrained agent loop execution could result in unpredictable cloud expenditures. | Medium / Medium | BigQuery partition filters strictly required on all raw and staging tables; automated daily FinOps billing export to BigQuery; spend alerts configured in Google Cloud Monitoring (ADR-005). |

---

## 11.2 Technical Debt Tracking & Remediation Backlog

To balance immediate delivery velocity with long-term architectural cleanliness, intentional technical debt incurred during Sprint 1 is cataloged below with scheduled remediation milestones:

```mermaid
flowchart LR
    TD1["TD-01: WIF & Runners in Apps Project<br>(Sprint 1 Incurred)"] -->|Remediated via AB#54709 & AB#55168| SOL1["Dedicated ssg-prj-shared-services<br>& ssg-prj-networking-hub + sa-ado-platform-prod"]
    TD2["TD-02: Missing Cloud Run Pipeline Template<br>(Sprint 1 Incurred)"] -->|Remediated via AB#54693 in Sprint 2| SOL2["Standardized pipelines/mcp-delivery.yml<br>in sgb-dp-pipeline-templates"]
    TD3["TD-03: Pre-Flight State Bootstrap Caveat<br>(Sprint 1 Incurred)"] -->|Documented & Automated| SOL3["Automated Terraform State Bucket Check<br>in Pipeline Stage 1"]
    TD4["TD-04: Broad Editor Role on Deployer SAs<br>(Bootstrap Debt)"] -->|Remediated via AB#55129| SOL4["Granular Least-Privilege IAM Roles<br>for Agent & MCP Deployer SAs"]
    TD5["TD-05: Manual Cross-Project IAM Bootstrap<br>(Bootstrap Debt)"] -->|Remediated via AB#54710 & AB#55168| SOL5["Explicit 7-Project Control-Plane IAM<br>under sa-ado-platform-prod (AB#55130 Closed)"]
```

### Detailed Technical Debt Items

#### 1. TD-01: Shared Services Collocation in Workload Project (Incurred in Sprint 1 — Remediated in Sprint 2 via AB#54709 & AB#55168)
- **Description**: Due to the immediate need to unblock team CI/CD pipelines in Sprint 1, the Workload Identity Federation pool (`ado-pool`), runner service accounts (`sa-ado-*`), and the self-hosted Compute Engine runner VM (`STRY0011802`) were deployed inside `ssg-prj-agent-apps-prod`.
- **Architectural Debt**: Workload project lifecycles were coupled with shared platform infrastructure. Deleting or modifying the agent apps project could disrupt CI/CD for all other platform repositories.
- **Remediation Status**: Implemented in Sprint 2 under **[AB#54709](https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_workitems/edit/54709)** and **[AB#55168](https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_workitems/edit/55168)** by provisioning the central WIF pool (`ado-pool`), dedicated platform control-plane runner identity (`sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com`), workload deployer SAs (`sa-ado-{agents,mcp,data}-{dev,prod}`), and self-hosted runner VM (`vm-ado-runner-shared-01` with `sa-ado-runner-host`) in **`ssg-prj-shared-services`** (`243605214768`), while provisioning the central hub VPC (`vpc-sgb-network-hub`) in **`ssg-prj-networking-hub`** (`391212045651`) and scoping **`sa-ado-agent-apps-prod@ssg-prj-agent-apps-prod.iam.gserviceaccount.com`** exclusively to `ssg-prj-agent-apps-prod`.

#### 2. TD-02: Bespoke Cloud Run Build Scripts in Application Repositories
- **Description**: While Terraform deployments are centralized via `pipelines/terraform.yml`, container image builds and Cloud Run deployments in `sgb-dp-agents` and `sgb-dp-mcp` currently use custom script steps.
- **Architectural Debt**: Divergent container build practices and inconsistent vulnerability scanning across repos.
- **Remediation Plan**: Scheduled in Sprint 2 under **[AB#54693](https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_workitems/edit/54693)** to author a centralized, reusable `pipelines/mcp-delivery.yml` template in `sgb-dp-pipeline-templates`. Agents are covered by `pipelines/agent-delivery.yml` (merged 2026-10-14).

#### 3. TD-03: First-Run Pull Request State Bootstrap Caveat
- **Description**: In the central Terraform pipeline, Stage 1 (`Pre_Flight` which creates GCS state buckets) is deliberately skipped on Pull Requests to prevent unmerged code from mutating GCP state. However, a brand-new repository without an existing state bucket will fail its first speculative PR plan.
- **Remediation Plan**: Documented in [08_crosscutting_concepts.md](08_crosscutting_concepts.md#83-cicd--delivery-standards-adr-008): initial repository bootstrapping requires one merge of an empty skeleton to `main` (or a one-time pre-provisioning step) before speculative PR plans can succeed.

#### 4. TD-04: Broad `roles/editor` on Agent and MCP Deployer Service Accounts (Remediated via AB#55129)
- **Description**: To unblock rapid initial pipeline delivery across `ssg-prj-agents-dev` and `ssg-prj-agents-prod`, the workload deployer service accounts (`sa-ado-agents-dev`, `sa-ado-agents-prod`, `sa-ado-mcp-dev`, `sa-ado-mcp-prod`) were granted primitive `roles/editor` alongside specific roles (`roles/agentregistry.editor`, `roles/secretmanager.secretAccessor`).
- **Architectural Debt**: Primitive `roles/editor` grants overly broad write permissions across unrelated project resources, violating strict least-privilege separation between infrastructure provisioning and workload delivery.
- **Remediation Status**: Remediated under **[AB#55129](https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_workitems/edit/55129)** by removing `roles/editor` from `sa-ado-agents-{dev,prod}` and `sa-ado-mcp-{dev,prod}` across `ssg-prj-agents-{dev,prod}` and replacing it with least-privilege predefined roles (`roles/aiplatform.admin`, `roles/artifactregistry.admin`, `roles/bigquery.admin`, `roles/browser`, `roles/compute.networkViewer`, `roles/iam.serviceAccountAdmin`, `roles/iam.serviceAccountUser`, `roles/logging.configWriter`, `roles/logging.viewer`, `roles/run.admin`, `roles/run.invoker`, `roles/serviceusage.serviceUsageAdmin`, `roles/storage.admin`, `roles/vpcaccess.admin`).

#### 5. TD-05: Manual Cross-Project IAM Bootstrapping for New Child Projects (Closed via AB#54710, AB#55168 & AB#55130)
- **Description**: Because the initial Sprint 1 runner (`sa-ado-agent-apps-prod@ssg-prj-agent-apps-prod.iam.gserviceaccount.com`) only held project-level IAM permissions on `ssg-prj-agent-apps-prod`, onboarding child projects required a one-time manual `gcloud` bootstrap of `roles/resourcemanager.projectIamAdmin` and `roles/serviceusage.serviceUsageAdmin`.
- **Remediation Status**: Resolved under **[AB#54710](https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_workitems/edit/54710)** and **[AB#55168](https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_workitems/edit/55168)** (`AB#55130` closed as superseded). All 7 platform GCP projects (`ssg-prj-networking-hub`, `ssg-prj-shared-services`, `ssg-prj-agent-apps-prod`, `ssg-prj-agents-{dev,prod}`, and `ssg-prj-data-{dev,prod}`) are onboarded and managed by the dedicated control-plane identity `sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com`, while `sa-ado-agent-apps-prod` has been stripped of all cross-project and IAM administrative roles. Folder-level IAM inheritance on `folders/1055853551523` (governed by SGB Corporate IT) is intentionally omitted to preserve a narrower, explicit per-project blast radius in `infra/locals.tf`.
