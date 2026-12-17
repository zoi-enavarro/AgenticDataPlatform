---
type: Reference
title: "SGB-SMIT agentic data platform"
---

# SGB-SMIT Agentic Data and AI Platform — Architecture Two-Pager

## Executive Summary

SGB-SMIT is establishing a greenfield enterprise data foundation and agentic AI platform on Google Cloud Platform. Because an internal data organization is being built from the ground up under Dr. René Külheim, the primary architectural principle is **operational simplicity through Google-native managed services**.

The entire platform operates across **7 GCP projects** pinned strictly to European Union locations (`EU`, `europe-west1`, `europe-west3`, `europe-west4`). **Gemini Enterprise** is the sole business-facing AI surface; no custom frontend is built. Analytical business logic lives in version-controlled **Dataform SQLX** (`sgb-dp-data-modelling`), published via governed BigQuery serving views and accessed by **Vertex AI Agent Engine** runtimes and **FastMCP** tool servers using delegated end-user OAuth credentials.

## GCP-Native Solution Strategy

Managed services only, with minimal custom glue code and zero unmanaged container clusters.

| Component | Decision | Excluded, and Why |
| :--- | :--- | :--- |
| **Ingestion** | Cloud Run v2 Jobs (`job-sap-datasphere-dlt-ingest` in `europe-west3`), `dlt` (data load tool) CDC pipelines, and BigQuery federated `saphana` connection via `europe-west4` PSC Network Attachment ([ADR-019](../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md)) | Cloud Composer: idle GKE overhead for batch extracts. Deferred on defined scale triggers (see [Chapter 10](../02-architecture/10_quality_requirements_and_open_points.md)). |
| **Transformation** | Dataform (SQLX) in unified repository `sgb-dp-data-modelling` (`sgb-data-model`, `europe-west3`), executing 5-layer Cortex V7 medallion inside BigQuery (`EU`) | dbt: requires external runner infrastructure, Python environment maintenance, and adapter upkeep. |
| **Agent Data Access** | BigQuery Authorized Serving Views with Dataplex policy tags, accessed via delegated end-user OAuth 2.0 tokens (`sgb-ge-user-auth`, [ADR-016](../03-decisions/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)) | Apigee: no API team or service mesh. Static/ambient service account data access is prohibited for end-user queries. |
| **Agent Runtime & Tools** | Google ADK agents on **Vertex AI Agent Engine** (`europe-west1`), decoupled **FastMCP** (`StreamableHTTP`) servers on Cloud Run v2 (`europe-west1`), cataloged in **Google Cloud Agent Registry** ([ADR-010](../03-decisions/ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md)) | Custom web UIs and coupled agent/tool monoliths. |
| **Metadata & Catalog** | Google Knowledge Catalog (Dataplex Universal Catalog) | Third-party catalog licenses. |
| **Cost Control** | Daily Cloud Billing export into `ssg-prj-data-prod.gcp_billing_export` (`EU`), Looker Studio FinOps dashboard, and mandatory Terraform cost labels ([ADR-005](../03-decisions/ADR-005-central-finops-dashboard-via-bigquery-billing-export.md)) | Third-party FinOps SaaS tooling. |
| **Infrastructure & CI/CD** | Terraform across all 7 projects via central Azure DevOps inverted templates (`sgb-dp-pipeline-templates` `v1.5.3`+ on `ubuntu-26.04`) and keyless WIF ([ADR-008](../03-decisions/ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md)) | Hand-built environments and static service account JSON keys. |
| **Agentic IDE** | Antigravity with Google-native remote MCP servers and repository-local skills | Fragmented developer setups without shared governance. |

Ingestion and MCP compute scale to zero between invocations; there are no Kubernetes clusters to patch or keep alive.

## Building Block View

```mermaid
flowchart LR
    SAP["SAP Datasphere / ECC<br>SGB-SMIT Enterprise"] -->|"PSC / Static NAT (ew4)<br>& dlt CDC"| CRJ["Cloud Run v2 Jobs<br>dlt Ingest (ew3)"]
    CRJ --> PRE["BigQuery prelanding_sap<br>Watermarks & dlt Staging (EU)"]
    PRE --> LAND["BigQuery landing_sap<br>Cortex V7 Raw CDC (EU)"]
    LAND --> DF["Dataform SQLX (ew3)<br>sgb-data-model<br>staging → mart + assertions"]
    DF --> SERV["BigQuery serving_*<br>Authorized Views + Policy Tags"]
    SERV --> MCP["FastMCP Cloud Run v2<br>ssg-prj-agents-prod (ew1)"]
    MCP <-->|"OIDC + Delegated OAuth"| AE["Vertex AI Agent Engine<br>ADK Runtimes (ew1)"]
    AE <--> REG["Google Cloud Agent Registry (ew1)"]
    AE --> GE["Gemini Enterprise & Agent Gateways<br>ssg-prj-agent-apps-prod<br>@sgb-smit.group"]
    SERV --> LS["Looker Studio<br>Self-Service BI"]
    SERV <--> GKC["Knowledge Catalog<br>Lineage, Glossary, Policy Tags"]
    BILL["Cloud Billing Export"] --> FIN["ssg-prj-data-prod<br>FinOps Views → Looker Studio"]
```

Data progresses through a **5-layer Cortex V7 Medallion** inside `sgb-dp-data-modelling`:
`prelanding_sap` (watermarks and `dlt` staging) -> `landing_sap` (raw Cortex V7 CDC tables) -> `staging` (cleansed, typed, English snake_case with assertions) -> `mart` (conformed dimensions and domain facts) -> `serving` (governed Authorized Serving Views with policy tags).

Three rules govern the data-to-agent boundary:
1. **No raw table access for end users**: `prelanding_sap`, `landing_sap`, and `staging` are owned by the platform team. Consumers and agents query only governed `serving_*` views.
2. **No business logic in prompts or Python**: Financial, SCM, and S&OP calculations live in version-controlled Dataform SQLX with automated assertions so they are testable and auditable.
3. **Zero-data-role agent runtimes**: Vertex AI Reasoning Engine runtimes hold no direct BigQuery data roles; MCP tools and data queries execute under delegated end-user OAuth identity ([ADR-016](../03-decisions/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)).

## Runtime View

- **Ingestion**: Cloud Scheduler triggers `job-sap-datasphere-dlt-ingest` (Cloud Run v2 Job in `europe-west3`). The job resolves credentials from Secret Manager, extracts incremental CDC deltas from SAP Datasphere via the `europe-west4` PSC Network Attachment (`na-hub-sap-ew4`) and static Cloud NAT (`ip-hub-sap-nat-ew4`), writes operational state to `prelanding_sap`, and loads raw tables into `landing_sap` (`EU`). Reruns are idempotent by watermark/partition.
- **Transformation**: Dataform (`sgb-data-model` in `europe-west3`) compiles the SQLX DAG, builds `staging`, executes uniqueness/non-null/referential assertions (`staging_assertions`), and materializes `mart` and `serving` views. Failed assertions halt downstream publication.
- **Agent Query**: An employee authenticates to Gemini Enterprise (`ssg-prj-agent-apps-prod`) via Google Workspace SSO (`@sgb-smit.group`). Gemini Enterprise invokes the target Vertex AI Agent Engine runtime (`ssg-prj-agents-prod`, `europe-west1`), passing the user's delegated OAuth token (`sgb-ge-user-auth`). The ADK agent invokes FastMCP servers on Cloud Run v2 over authenticated HTTPS/OIDC (`roles/run.invoker` bound per engine via [ADR-018](../03-decisions/ADR-018-agent-identity-gateway-mcp-iam.md)) and returns grounded results, logging pseudonymized telemetry to `agent_feedback` (`EU`, [ADR-011](../03-decisions/ADR-011-standard-agent-feedback-and-telemetry.md)).
- **Failure Handling**: Ingestion jobs retry with exponential backoff and emit structured JSON error logs monitored via Cloud Logging metrics (`sap_datasphere_ingest_table_failures`, `sap_datasphere_ingest_volume_anomalies`).

## Deployment View

```mermaid
flowchart LR
    SRC["SAP Datasphere / ECC<br>SGB-SMIT Enterprise"]

    subgraph GCP["GCP Organization — 7 Projects (100% EU Residency)"]
        subgraph SHARED["Shared Hub & Identity"]
            NH["ssg-prj-networking-hub<br>Hub VPC, ew1 Transit<br>ew4 SAP PSC & NAT"]
            SS["ssg-prj-shared-services<br>Central WIF ado-pool<br>sa-ado-* SAs, Runner VM"]
            APP["ssg-prj-agent-apps-prod<br>Gemini Enterprise Tenant<br>Agent Gateways (ew1)"]
        end
        subgraph DATA["Data Lakehouse (EU / ew1 / ew3)"]
            DD["ssg-prj-data-dev<br>dlt Ingest, Dataform Dev<br>BQ Dev Medallion"]
            DP["ssg-prj-data-prod<br>dlt Ingest, Dataform Prod<br>BQ Prod Medallion, FinOps"]
        end
        subgraph AGENTS["Agent & MCP Tier (ew1)"]
            AD["ssg-prj-agents-dev<br>Agent Engine Dev<br>FastMCP Dev, Registry"]
            AP["ssg-prj-agents-prod<br>Agent Engine Prod<br>FastMCP Prod, Registry"]
        end
    end

    SRC <-->|"PSC / Static NAT (ew4) & VPN (ew1)"| NH
    NH <--> DATA
    SS -.->|"Keyless WIF"| NH
    SS -.->|"Keyless WIF"| APP
    SS -.->|"Keyless WIF"| DATA
    SS -.->|"Keyless WIF"| AGENTS
    AP -->|"Delegated User OAuth"| DP
    APP -->|"Discovery Engine"| AP
```

| GCP Project ID | Project Number | Environment | Primary Role |
| :--- | :--- | :--- | :--- |
| **`ssg-prj-networking-hub`** | `391212045651` | Production | Hub VPC (`vpc-sgb-network-hub`), `europe-west1` transit & VPN, `europe-west4` SAP Datasphere PSC Network Attachment (`na-hub-sap-ew4`) and static Cloud NAT. |
| **`ssg-prj-shared-services`** | `243605214768` | Production | Central WIF pool (`ado-pool`), `sa-ado-platform-prod` control-plane SA, domain workload SAs (`sa-ado-{agents,mcp,data}-{dev,prod}`), and self-hosted runner VM (`vm-ado-runner-shared-01`). |
| **`ssg-prj-agent-apps-prod`** | `111908506219` | Production | Gemini Enterprise tenant, Dev/Prod app listings, OAuth authorization (`sgb-ge-user-auth`), central Agent Gateways (`ssg-agent-gateway-{dev,prod}` in `europe-west1`), and central Terraform state bucket. |
| **`ssg-prj-data-dev`** | `397546924729` | Development | Development `dlt` ingestion (`europe-west3`), Dataform workspaces (`europe-west3`), GCS landing (`europe-west1`), and BigQuery dev medallion (`EU`). |
| **`ssg-prj-data-prod`** | `695863413203` | Production | Production `dlt` ingestion (`europe-west3`), Dataform releases (`europe-west3`), BigQuery prod medallion (`EU`), and central FinOps billing export (`gcp_billing_export`). |
| **`ssg-prj-agents-dev`** | `203848094741` | Development | Development Vertex AI Agent Engine runtimes, FastMCP Cloud Run v2 services, Artifact Registry (`mcp-servers`), and dev Agent Registry (`europe-west1`). |
| **`ssg-prj-agents-prod`** | `630363036273` | Production | Production Vertex AI Agent Engine runtimes, FastMCP Cloud Run v2 services, prod Agent Registry (`europe-west1`), and `agent_feedback` BigQuery dataset (`EU`). |

**Networking & Residency**: Resources are pinned across four authorized EU locations: `EU` multi-region (BigQuery datasets/connections, Discovery Engine/Vertex AI `eu` endpoints), `europe-west1` (Hub VPC transit, runner VM, GCS buckets, Agent Engine, FastMCP Cloud Run v2, and central Agent Gateways in `ssg-prj-agent-apps-prod`), `europe-west3` (Data Integrations Cloud Run Jobs, Artifact Registry `data-integrations`, Dataform `sgb-data-model`), and `europe-west4` (SAP Datasphere PSC Network Attachment and static NAT). Reasoning Engine runtimes default to a time-boxed detached gateway posture (`gateway_attached: false`, `agentGatewayConfig: {}`) in dev and prod under [ADR-022](../03-decisions/ADR-022-agent-gateway-posture.md) (superseding ADR-013) due to the gateway 64 KiB payload limit and internal-ingress MCP VPC egress constraint (`AB#54694`, review by `2027-03-31`).

**Storage Lifecycle**: GCS landing objects remain in Standard storage for 90 days before transitioning to Nearline and Archive storage classes. BigQuery `landing_sap` partitions are retained for auditability; marts maintain 7-day time travel.

## Governance

- **Two-Tier GCP Group IAM + Named-User Agent Sharing**: Infrastructure and data access in GCP is governed strictly via centralized Cloud Identity Google Groups (`grp-sgb-*@sgb-smit.group`, Tier 1 control plane vs. Tier 2 workload plane, `AB#55168`). For Gemini Enterprise agent listings, where Google Cloud does not support group-based visibility filtering natively, named-user sharing is governed declaratively per [ADR-014](../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md) using corporate accounts (`@sgb-smit.group` / `@sgb-trafo.de`).
- **Unified Modeling with Domain Scale-Out Path**: All 5 medallion layers currently reside in the unified `sgb-dp-data-modelling` repository (`sgb-data-model`) to minimize operational overhead for the initial team. As domains mature (Controlling, SCM, S&OP), individual domains can be split into dedicated Dataform repositories without migrating BigQuery datasets.
- **Confidentiality Taxonomy**: Four levels (`Public`, `Internal`, `Confidential`, `Restricted`) enforced via Dataplex Universal Catalog Policy Tags. Unclassified columns default to `Confidential`; `Restricted` fields (unit prices, margins, personal data) require IT Security review and fine-grained reader grants.
- **Identity Boundary**: All human identities accessing GCP, BigQuery, Dataform, Gemini Enterprise, and Azure DevOps must use corporate SGB accounts (`@sgb-trafo.de` or `@sgb-smit.group`). External vendor domain addresses are prohibited across all IAM bindings, documentation, and configurations.

## Current Open Points

Authoritative open point IDs, owners, and decision triggers are tracked centrally in **[Chapter 10 — Quality Requirements and Open Points](../02-architecture/10_quality_requirements_and_open_points.md)**. Active architectural topics currently tracked include:

- **Agent Gateway Re-Attachment (`ADR-022` / `AB#54694`)**: Re-attaching Reasoning Engines once gateway >64 KiB payloads and internal-ingress MCP egress are verified (review date `2027-03-31`), and retiring the contract agent's temporary `dev.canary` exception (`AB#53495`).
- **Unified vs. Federated Dataform Repositories**: Trigger criteria for splitting per-domain repositories out of `sgb-dp-data-modelling` (`sgb-data-model`) as domain data engineers onboard.
- **Fine-Grained Authorization Evolution**: Transition toward ABAC and native Google Group sharing in Gemini Enterprise once generally available.
- **BigQuery Capacity Model & Cloud Composer Triggers**: Re-evaluating reserved slots from FinOps data (`ssg-prj-data-prod.gcp_billing_export`) and Cloud Composer adoption thresholds.
- **LeanIX & ServiceNow Integration**: Automated API synchronization vs. manual governance for Phase 1.
