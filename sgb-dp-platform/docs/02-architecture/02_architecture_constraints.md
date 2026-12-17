---
type: ArchitectureChapter
title: "02. Architecture Constraints"
---

# 02. Architecture Constraints

## 2.1 Technical Constraints

The platform design is strictly bounded by technical guardrails established to ensure security, compliance, and long-term operational viability:

| ID | Constraint Category | Technical Rule & Enforcement |
| :--- | :--- | :--- |
| **TC-01** | **100% EU Data Residency (4-Location Matrix)** | All platform resources must be provisioned exclusively within four authorized European locations: `EU` multi-region (BigQuery datasets, federated connections, and Vertex AI / Discovery Engine `eu` endpoints), `europe-west1` (Hub VPC transit, runner VM, GCS buckets, Vertex AI Agent Engine, FastMCP Cloud Run v2 Services, Artifact Registry `mcp-servers`, and Agent Gateway), `europe-west3` (Data Integrations Cloud Run v2 Jobs, Artifact Registry `data-integrations`, and Dataform repository `sgb-data-model`), and `europe-west4` (SAP Datasphere PSC Network Attachment `na-hub-sap-ew4` and static Cloud NAT per ADR-019). Non-EU regions are prohibited via GCP Organization Policies (`constraints/gcp.resourceLocations`). |
| **TC-02** | **Serverless-First & No Kubernetes** | Kubernetes (GKE) clusters are prohibited across all platform environments. Workloads execute on fully managed serverless platforms: **Vertex AI Agent Engine** for ADK agent runtimes, **Cloud Run v2 Services** for FastMCP tool servers, and **Cloud Run v2 Jobs** for batch `dlt` ingestion (ADR-001, ADR-002, ADR-010). |
| **TC-03** | **Deferred Cloud Composer (Airflow)** | Cloud Composer is deferred during Phase 1 to prevent continuous idle infrastructure expenses (triggers tracked in [Chapter 10](10_quality_requirements_and_open_points.md)). Batch pipelines are orchestrated via Cloud Scheduler triggering Cloud Run Jobs until complex multi-system DAG dependencies justify Composer. |
| **TC-04** | **Google-Native Transformation Stack** | Transformations inside BigQuery must be implemented using Google Cloud Dataform with SQLX and automated assertions (ADR-003). External transformation engines (e.g., dbt Cloud) requiring dedicated execution nodes are excluded. |
| **TC-05** | **Zero Static Credentials & Workload Identity Federation** | Long-lived Service Account JSON keys are strictly banned from Git repositories, developer workstations, and Azure DevOps variable groups. CI/CD pipelines authenticate via Azure DevOps OpenID Connect (OIDC) exchanging tokens with GCP Workload Identity Federation (`ado-pool`, provider `ado-provider` / `azure-devops`) (ADR-008). |
| **TC-06** | **Central Inverted Pipeline Pattern** | Consumer repositories cannot maintain standalone, custom CI/CD pipelines. All repositories extend central templates (`pipelines/terraform.yml`, `pipelines/mcp-delivery.yml`, `pipelines/agent-delivery.yml`) from `sgb-dp-pipeline-templates` pinned to immutable git release tags (`v1.5.3`+) executing on `ubuntu-26.04` Microsoft-hosted runners (or the self-hosted VPC runner VM for private network jobs). |
| **TC-07** | **Four-Tier Classification & Policy Tagging** | Data assets must be classified according to the corporate taxonomy: `Public`, `Internal`, `Confidential`, and `Restricted`. Columns categorized as `Confidential` or `Restricted` must carry Dataplex Universal Catalog policy tags enforced by BigQuery fine-grained access control (ADR-006). |
| **TC-08** | **Automated Static Security & Quality Gates** | Every CI/CD pipeline execution must pass automated validation in Stage 0: `checkov --framework terraform` for IaC security posture, `gitleaks` for secret detection, and `tflint` for code quality. Agent deliveries additionally enforce the Three-Pillar Eval Scorecard (ADR-017), and pull requests are evaluated by the autonomous Two-Axis PR Review Agent. |

---

## 2.2 Organizational Constraints

Organizational boundaries define how human actors and systems interact with the platform:

| ID | Constraint Category | Organizational Rule & Enforcement |
| :--- | :--- | :--- |
| **OC-01** | **Transition to Internal Team** | Architectural solutions must favor low-code or declarative specifications over bespoke custom code. Operational runbooks and architecture documentation must enable seamless handover to incoming SGB data team members. |
| **OC-02** | **Identity Isolation, Two-Tier Group IAM & Named-User Agent Entitlements** | All human identities accessing Google Cloud Platform or Gemini Enterprise must authenticate using corporate SGB accounts (`@sgb-smit.group` or `@sgb-trafo.de`). GCP infrastructure and data IAM bindings follow the Two-Tier model targeting centralized Cloud Identity Google Groups (`grp-sgb-*@sgb-smit.group`); direct user grants in GCP IAM are prohibited. For Gemini Enterprise agent listings—where native group visibility is not yet supported—entitlements are managed declaratively via named-user sharing under ADR-014, paired with delegated user OAuth under ADR-016. External partner email domains are forbidden across all IAM bindings, documentation, and configurations. |
| **OC-03** | **Separation of Platform and Domain Territory** | The Platform Team owns core infrastructure (`prelanding_*`, `landing_*`, `staging`, `mart_shared`, and CI/CD templates). Domain owners (Controlling, SCM, S&OP) independently own and govern their analytical marts (`mart_controlling`, `mart_scm`, `mart_sop`) and authorize consumer access. |
| **OC-04** | **Four-Eyes Principle & Autonomous PR Review Policy** | Direct commits or forced pushes to `main` are blocked across all repositories. Changes require a Pull Request approved by at least one independent peer (`requesterCannotBeApprover: true`, `minRequiredApprovers: 1`), accompanied by automated pipeline pre-flight validation and the autonomous Two-Axis PR Review Agent (Standards & Spec compliance). |
| **OC-05** | **Enterprise Architecture & ITSM Traceability** | Platform components, data products, and AI citizen agents must be inventoried in SGB's corporate LeanIX Enterprise Architecture Management (EAM) repository. Production deployments adhere to ServiceNow IT change control tickets. |

---

## 2.3 Conventions

All engineering artifacts and documentation within the platform must adhere to standard architectural conventions:

- **Architectural Documentation**: Conforms to the international **arc42** structure (Chapters 01 through 12) located exclusively under `docs/02-architecture/`.
- **Architecture Decisions**: Documented using the Markdown Architectural Decision Records (**MADR**) standard under `docs/03-decisions/`.
- **Handover & Operational Playbooks**: Structured in three formats (Markdown, branded DOCX, and headless vector PDF) under `docs/handover/` per [ADR-021](../03-decisions/ADR-021-sow-documentation-handover-and-operational-playbook-framework.md).
- **Diagramming Standards**: System models, sequence flows, and deployment topologies must use standard GitHub-flavored Markdown Mermaid diagrams (`flowchart TD`, `flowchart LR`, `sequenceDiagram`, `erDiagram`).
- **Tone and Style**: Clear, technical, objective engineering prose without icons, emojis, or marketing terminology.
- **Repository Work Item Standards**: Work item titles follow `[SGB-DP][<Area>] <Title>` with mandatory sections: *Business Need*, *To Do*, and *Definition of Done*.
