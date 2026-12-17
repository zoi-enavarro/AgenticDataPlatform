---
type: ArchitectureChapter
title: "07. Deployment View"
---

# 07. Deployment View

## 7.1 Multi-Project Google Cloud Topology

The platform deploys across a multi-project GCP estate designed for environment isolation, strict blast-radius containment, and clear separation of concerns.

```mermaid
flowchart TD
    subgraph ON_PREM["SGB-SMIT Corporate Network (On-Premises)"]
        SAP_HOSTS["SAP ECC / S4HANA Systems"]
    end

    subgraph DEVOPS["Azure DevOps Platform (Keyless WIF)"]
        ADO_RUNNER["Self-Hosted GCP Runner VM<br>(STRY0011802)"]
        ADO_EPHEMERAL["Microsoft-Hosted Ephemeral Runners<br>(ubuntu-26.04)"]
    end

    subgraph GCP_ESTATE["Google Cloud Platform Estate (100% EU Residency)"]
        subgraph SHARED_TIER["Platform, Identity & Network Hub Tier"]
            NET_HUB["ssg-prj-networking-hub (391212045651)<br>• Central Hub VPC: vpc-sgb-network-hub<br>• Transit Subnet: snet-hub-transit-ew1 (10.200.0.0/24)<br>• Cloud Router & NAT (europe-west1)"]
            SHARED_SVC["ssg-prj-shared-services (243605214768)<br>• Central WIF Pool: ado-pool / azure-devops<br>• Platform Control-Plane SA: sa-ado-platform-prod<br>• Workload SAs: sa-ado-{agents,mcp,data}-{dev,prod}<br>• Self-Hosted Runner VM: vm-ado-runner-shared-01"]
            APPS_PROD["ssg-prj-agent-apps-prod (111908506219)<br>• Workplace AI Host Project<br>• Central Agent Gateways: ssg-agent-gateway-{dev,prod} (SWP)<br>• Project-Scoped SA: sa-ado-agent-apps-prod<br>• Gemini Enterprise Tenant & Apps"]
        end

        subgraph DATA_TIER["Data Lakehouse Tier (EU / ew1 / ew3)"]
            DATA_DEV["ssg-prj-data-dev (397546924729)<br>• GCS Landing (europe-west1)<br>• dlt Ingest & Dataform Dev (europe-west3)<br>• BigQuery Medallion (EU)"]
            DATA_PROD["ssg-prj-data-prod (695863413203)<br>• GCS Landing (europe-west1)<br>• dlt Ingest & Dataform Prod (europe-west3)<br>• BigQuery Medallion & FinOps Export (EU)"]
        end

        subgraph AGENT_TIER["Agent & AI Application Tier (europe-west1)"]
            AGENTS_DEV["ssg-prj-agents-dev (203848094741)<br>• Vertex AI Agent Engine (Dev Runtimes)<br>• Cloud Run v2 Services (Dev MCP Servers)<br>• Agent Registry (Dev)"]
            AGENTS_PROD["ssg-prj-agents-prod (630363036273)<br>• Vertex AI Agent Engine (Prod ADK Runtimes)<br>• Cloud Run v2 Services (Prod MCP Servers)<br>• Agent Registry (Prod)"]
        end
    end

    ON_PREM <-->|Cloud VPN / IPsec Interconnect| NET_HUB

    ADO_EPHEMERAL -.->|OIDC Token Exchange (WIF)| SHARED_SVC
    ADO_RUNNER -.->|Internal VPC Access & WIF| SHARED_SVC

    SHARED_SVC -.->|WIF Impersonation: sa-ado-platform-prod| NET_HUB
    SHARED_SVC -.->|WIF Impersonation: sa-ado-platform-prod| APPS_PROD
    SHARED_SVC -.->|WIF Impersonation: sa-ado-data-dev| DATA_DEV
    SHARED_SVC -.->|WIF Impersonation: sa-ado-data-prod| DATA_PROD
    SHARED_SVC -.->|WIF Impersonation: sa-ado-agents-dev / sa-ado-mcp-dev| AGENTS_DEV
    SHARED_SVC -.->|WIF Impersonation: sa-ado-agents-prod / sa-ado-mcp-prod| AGENTS_PROD

    AGENTS_PROD -->|Query Authorized Serving Views| DATA_PROD
```

### Project Inventory

| GCP Project ID | Project Number | Environment | Subsystem Role | Key Resources Hosted |
| :--- | :--- | :--- | :--- | :--- |
| **`ssg-prj-networking-hub`** | `391212045651` | Production | Central Network Hub | Central Hub VPC (`vpc-sgb-network-hub`), `europe-west1` transit subnet (`10.200.0.0/24`), `europe-west4` SAP Datasphere egress subnet (`snet-hub-sap-ew4`, `10.200.96.0/24`), Cloud Routers (`BGP ASN 64514`), Cloud NAT (`nat-network-hub-ew1` and `MANUAL_ONLY` `nat-network-hub-sap-ew4` with static IP `ip-hub-sap-nat-ew4`), PSC Network Attachment (`na-hub-sap-ew4`, [ADR-019](../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md)), and Shared VPC host readiness (`#54713`). |
| **`ssg-prj-shared-services`** | `243605214768` | Production | Central Identity & CI/CD Shared Services | Central WIF Pool (`ado-pool`), OIDC Provider (`azure-devops`), dedicated platform control-plane SA (`sa-ado-platform-prod`), workload runner SAs (`sa-ado-{agents,mcp,data}-{dev,prod}`), and self-hosted runner VM (`vm-ado-runner-shared-01` with `sa-ado-runner-host`) (`#54711`, `#54712`, `#55168`). |
| **`ssg-prj-agent-apps-prod`** | `111908506219` | Production | Workplace AI & Gemini Enterprise | Gemini Enterprise tenant, Dev/Prod Gemini Enterprise app listings, central Agent Gateways (`ssg-agent-gateway-{dev,prod}` in `europe-west1`, [ADR-022](../03-decisions/ADR-022-agent-gateway-posture.md)), project-specific runner SA (`sa-ado-agent-apps-prod`), and central Terraform state bucket (`ssg-prj-agent-apps-prod-tfstate`). |
| **`ssg-prj-data-dev`** | `397546924729` | Development | Data Development Lakehouse | GCS landing bucket (`europe-west1`), `dlt` Cloud Run v2 ingestion job & Artifact Registry (`europe-west3`), Dataform development workspaces (`sgb-data-model`, `europe-west3`), and BigQuery dev medallion datasets (`EU`). |
| **`ssg-prj-data-prod`** | `695863413203` | Production | Enterprise Data Lakehouse | GCS production landing (`europe-west1`), `dlt` Cloud Run v2 ingestion job & Artifact Registry (`europe-west3`), Dataform release runners (`europe-west3`), BigQuery production medallion datasets (`EU`), central FinOps billing export (`gcp_billing_export`), and Looker Studio models. |
| **`ssg-prj-agents-dev`** | `203848094741` | Development | Agent & MCP Development | Vertex AI Agent Engine dev runtimes (deployed via `agents-cli`), Cloud Run v2 Services for dev MCP servers (service via Terraform `module.mcp_service`, image via `pipelines/mcp-delivery.yml`), Artifact Registry `mcp-servers`, and Secret Manager in `europe-west1`. |
| **`ssg-prj-agents-prod`** | `630363036273` | Production | Production Agent & MCP Runtimes | Vertex AI Agent Engine production ADK runtimes, Cloud Run v2 Services for production MCP servers, Agent Registry, and `agent_feedback` BigQuery dataset (`EU`). Runtimes, Artifact Registry, and Agent Registry are provisioned in `europe-west1` (Belgium). Cloud Run Jobs are not used for Agent or MCP workloads. |

> **Sprint 2 Architectural Evolution (AB#54709 & AB#55168)**:
> Foundational identity resources (WIF `ado-pool`, runner SAs, and self-hosted runner VM) were initially anchored in `ssg-prj-agent-apps-prod` during Sprint 1. Under Sprint 2 work item **AB#54709**, these central services are provisioned in **`ssg-prj-shared-services`** (`243605214768`) and **`ssg-prj-networking-hub`** (`391212045651`) using a two-step zero-downtime migration (`var.enable_legacy_host_wif_and_sas`). To respect project naming conventions and enforce control-plane privilege segregation (**AB#55168**), **`sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com`** serves as the dedicated platform control-plane running identity, while **`sa-ado-agent-apps-prod@ssg-prj-agent-apps-prod.iam.gserviceaccount.com`** is retained exclusively for `ssg-prj-agent-apps-prod` workloads.

---

## 7.2 WIF Identity Governance & Pipeline Runners

### 7.2.1 Workload Identity Federation Configuration
- **Central WIF Pool**: `ado-pool` (hosted in `ssg-prj-shared-services`, project number `243605214768`; legacy host WIF pool in `ssg-prj-agent-apps-prod` decommissioned under AB#54711)
- **WIF Provider**: `azure-devops`
  - **Issuer URL**: `https://vstoken.dev.azure.com/b3ea9958-55de-4c08-9b2c-17b86884f68e`
  - **Allowed Audiences**: `api://AzureADTokenExchange`
  - **Attribute Mapping**: `google.subject = assertion.sub` (bound per Azure DevOps pipeline subject `p://SGBSMIT/SGBSMIT Agentic Data and AI Platform/<pipeline>`)
- **Domain-Scoped Runner Service Accounts & Variable Groups**:
  - `sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com` (`vg-gcp-platform-prod` / `vg-gcp-agent-apps-prod` — dedicated central platform control-plane Terraform runner for `sgb-dp-platform`; holds strictly IAM, API activation, Cloud Identity, and network/runner infrastructure roles across `ssg-prj-shared-services`, `ssg-prj-networking-hub`, `ssg-prj-agent-apps-prod`, `ssg-prj-agents-{dev,prod}`, and `ssg-prj-data-{dev,prod}`, with zero workload deployment roles per `AB#55168`)
  - `sa-ado-agent-apps-prod@ssg-prj-agent-apps-prod.iam.gserviceaccount.com` (scoped strictly to `ssg-prj-agent-apps-prod` workloads — `roles/agentregistry.editor`, `roles/aiplatform.user`, `roles/discoveryengine.admin`, and `roles/serviceusage.serviceUsageConsumer` — with zero cross-project IAM or WIF administration roles per `AB#55168`)
  - `sa-ado-data-dev@ssg-prj-shared-services.iam.gserviceaccount.com` (`vg-gcp-data-dev`)
  - `sa-ado-data-prod@ssg-prj-shared-services.iam.gserviceaccount.com` (`vg-gcp-data-prod`)
  - `sa-ado-agents-dev@ssg-prj-shared-services.iam.gserviceaccount.com` (`vg-gcp-agents-dev` — holds least-privilege predefined workload roles on `ssg-prj-agents-dev` (`roles/agentregistry.editor`, `roles/aiplatform.admin`, `roles/bigquery.admin`, `roles/browser`, `roles/iam.serviceAccountAdmin`, `roles/iam.serviceAccountUser`, `roles/logging.configWriter`, `roles/logging.viewer`, `roles/run.admin`, `roles/run.invoker`, `roles/serviceusage.serviceUsageAdmin`, `roles/storage.admin`; `roles/editor` removed per `AB#55129`) plus `roles/discoveryengine.admin` and CEL-restricted `roles/resourcemanager.projectIamAdmin` (`hasOnly(['roles/iap.egressor'])`, [ADR-018](../03-decisions/ADR-018-agent-identity-gateway-mcp-iam.md)) on `ssg-prj-agent-apps-prod`)
  - `sa-ado-agents-prod@ssg-prj-shared-services.iam.gserviceaccount.com` (`vg-gcp-agents-prod` — holds least-privilege predefined workload roles on `ssg-prj-agents-prod` (`roles/agentregistry.editor`, `roles/aiplatform.admin`, `roles/bigquery.admin`, `roles/browser`, `roles/iam.serviceAccountAdmin`, `roles/iam.serviceAccountUser`, `roles/logging.configWriter`, `roles/logging.viewer`, `roles/run.admin`, `roles/run.invoker`, `roles/serviceusage.serviceUsageAdmin`, `roles/storage.admin`; `roles/editor` removed per `AB#55129`) plus `roles/discoveryengine.admin` and CEL-restricted `roles/resourcemanager.projectIamAdmin` (`hasOnly(['roles/iap.egressor'])`, [ADR-018](../03-decisions/ADR-018-agent-identity-gateway-mcp-iam.md)) on `ssg-prj-agent-apps-prod`)
  - `sa-ado-mcp-dev@ssg-prj-shared-services.iam.gserviceaccount.com` (`vg-gcp-mcp-dev` — holds least-privilege predefined Cloud Run & MCP deployment roles on `ssg-prj-agents-dev` (`roles/agentregistry.editor`, `roles/artifactregistry.admin`, `roles/browser`, `roles/compute.networkViewer`, `roles/iam.serviceAccountAdmin`, `roles/iam.serviceAccountUser`, `roles/run.admin`, `roles/serviceusage.serviceUsageAdmin`, `roles/storage.admin`, `roles/vpcaccess.admin`; `roles/editor` removed per `AB#55129`))
  - `sa-ado-mcp-prod@ssg-prj-shared-services.iam.gserviceaccount.com` (`vg-gcp-mcp-prod` — holds least-privilege predefined Cloud Run & MCP deployment roles on `ssg-prj-agents-prod` (`roles/agentregistry.editor`, `roles/artifactregistry.admin`, `roles/browser`, `roles/compute.networkViewer`, `roles/iam.serviceAccountAdmin`, `roles/iam.serviceAccountUser`, `roles/run.admin`, `roles/serviceusage.serviceUsageAdmin`, `roles/storage.admin`, `roles/vpcaccess.admin`; `roles/editor` removed per `AB#55129`))
  - `sa-ado-runner-host@ssg-prj-shared-services.iam.gserviceaccount.com` (Compute Engine host identity for `vm-ado-runner-shared-01` — holds `roles/logging.logWriter`, `roles/monitoring.metricWriter`, `roles/artifactregistry.reader`, and resource-scoped `roles/secretmanager.secretAccessor` on `ado-agent-pat` per `AB#54712`)
- **Cross-Project Discovery Engine Service Agent Delegation**:
  - `service-111908506219@gcp-sa-discoveryengine.iam.gserviceaccount.com` holds `roles/aiplatform.user` and `roles/discoveryengine.serviceAgent` on both `ssg-prj-agents-dev` and `ssg-prj-agents-prod` to invoke Vertex AI Reasoning Engines across project boundaries.

### 7.2.2 Hybrid Pipeline Runner Architecture

The platform utilizes a hybrid runner architecture to balance operational simplicity, cost, and network reachability:

```mermaid
flowchart LR
    subgraph ADO_POOLS["Azure DevOps Agent Pools"]
        VM["Self-Hosted Runner VM<br>(STRY0011802 / STRY0011751)<br>GCP Compute Engine (e2-standard-4)<br>Private VPC Subnet, europe-west1"]
        CLOUD["Microsoft-Hosted Runners<br>(ADR-008)<br>ubuntu-26.04 Ephemeral Pools"]
    end

    subgraph ROLES["Pipeline Execution Roles"]
        INT["Internal Network Jobs<br>• SAP Ingestion Smoke Tests<br>• Private VPC Endpoint Calls<br>• Internal Peering Verification"]
        PUB["Standard Terraform Deployments<br>• Stage 0: Checks (Checkov, Gitleaks)<br>• Stage 2: Speculative PR Plans<br>• Stage 4 & 5: Production Plan/Apply"]
    end

    VM --> INT
    CLOUD --> PUB
```

1. **Self-Hosted Runner VM (`STRY0011802`, Pool `Gemini-Enterprise` / `sgb-dp-devops-runners`)**:
   - Provisioned on a GCP Compute Engine VM (`e2-standard-4`) running Ubuntu 22.04 LTS inside the VPC in `europe-west1`.
   - Dedicated to pipeline workloads requiring line-of-sight to private GCP VPC subnets, internal database endpoints, or on-premises SAP instances over Cloud VPN.
2. **Microsoft-Hosted Ephemeral Runners (`ubuntu-26.04`)**:
   - Executes standard Terraform linting, Checkov security scans, speculative PR validation plans, and public GCP API resource deployments.
   - Guarantees a pristine, uncompromised execution environment for every job, destroying ephemeral tokens upon job completion.

### 7.2.3 Standardized Azure DevOps Environments & Approval Governance (`AB#55278`, `AB#56503`)

Azure DevOps deployment stages are partitioned into four domain-aligned environments to separate baseline platform/data infrastructure from agentic application workloads while enforcing 4-eyes production release controls and per-environment PR review modes ([ADR-023](../03-decisions/ADR-023-per-environment-pr-review-modes-and-human-override.md)):

| ADO Environment | Domain Scope | Consuming Pipelines | Approval Gate & Governance |
| :--- | :--- | :--- | :--- |
| **`platform-infra-dev`** | Baseline Platform & Data Infrastructure (Dev) | `sgb-dp-data-modelling` (`145`), `sgb-dp-data-integrations` (`146`) | Automated continuous deployment on merge to `develop`. (`sgb-dp-platform` operates `main`-only with `enableDev: false`). |
| **`platform-infra-prod`** | Baseline Platform & Data Infrastructure (Prod) | `sgb-dp-platform` (`141`), `sgb-dp-data-modelling` (`145`), `sgb-dp-data-integrations` (`146`) | 4-eyes manual approval (`requesterCannotBeApprover: true`, `minRequiredApprovers: 1`) on merge to `main` following `mandatory` promotion review. Approvers: Nithin, Emerson, Oliver. |
| **`agentic-apps-dev`** | Pro-Code Agents, FastMCP Servers & App-Level Infra (Dev) | `sgb-dp-agents` (`140` + `pipelines/infra.yml`), `sgb-dp-mcp` (`147` + `pipelines/infra.yml`) | On `sgb-dp-agents` (`AB#57098` trunk-based mode), every green PR targeting `main` (`prodReviewMode: advisory`) auto-deploys the changed agent to `dev` with no `ManualValidation@1`. On `sgb-dp-mcp`, PRs targeting `develop` auto-deploy on `CLEAR_PASS`/`devReviewMode: off` (or pause at `ManualValidation@1` on `advisory` findings), followed by CD on merge to `develop`. |
| **`agentic-apps-prod`** | Pro-Code Agents, FastMCP Servers & App-Level Infra (Prod) | `sgb-dp-agents` (`140` + `pipelines/infra.yml`), `sgb-dp-mcp` (`147` + `pipelines/infra.yml`) | 4-eyes manual approval (`requesterCannotBeApprover: true`, `minRequiredApprovers: 1`) on merge to `main` (triggered directly on PR completion in `sgb-dp-agents` via `autoDeployProdOnMain: true`, and via `mandatory` promotion PR in `sgb-dp-mcp`), runtime-verified by `agent_deploy.py check-approval`. Approvers: Omar, Daniel, Nithin, Oliver, Emerson. |

---

## 7.3 Network Topology & Security Perimeters

- **VPC Configuration**: Dedicated VPC in `europe-west1` (`snet-hub-transit-ew1`, `10.200.0.0/24`) connected to on-premises SGB facilities via redundant Cloud VPN (IPsec) tunnels with BGP dynamic routing.
- **SAP Datasphere Federated Egress (`europe-west4`, [ADR-019](../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md))**: Dedicated subnet `snet-hub-sap-ew4` (`10.200.96.0/24`) in `vpc-sgb-network-hub` (`europe-west4`) paired with Cloud Router `cr-network-hub-ew4`, `MANUAL_ONLY` Cloud NAT `nat-network-hub-sap-ew4`, static external IP `ip-hub-sap-nat-ew4`, and `ACCEPT_MANUAL` Compute Engine Network Attachment `na-hub-sap-ew4` (`producer_accept_lists = ["ssg-prj-data-dev", "ssg-prj-data-prod"]`). Enables BigQuery `EU` multi-region federated `saphana` connections (`sap-datasphere`) to egress via a single SGB-owned `/32` IP allowlisted in SAP Datasphere.
- **Serverless VPC Access**: Cloud Run Jobs and Agent Services attach to the VPC using Serverless VPC Access Connectors (`/28` subnets in `europe-west1`), permitting serverless containers to route traffic into internal subnets without public internet exposure.
- **Private Google Access**: All subnets enforce Private Google Access, enabling VMs and serverless containers to communicate with Google Cloud APIs (`bigquery.googleapis.com`, `storage.googleapis.com`) entirely across Google's private fiber backbone.
- **Agent Gateway & Secure Web Proxy (SWP)**: Central Agent Gateways (`ssg-agent-gateway-{dev,prod}`) in `ssg-prj-agent-apps-prod` provide Managed Secure Web Proxy FQDN filtering; per [ADR-022](../03-decisions/ADR-022-agent-gateway-posture.md), Reasoning Engines currently operate in a time-boxed detached posture (`gateway_attached: false` over Private Google Access) until `AB#54694` is resolved.

---

## 7.4 Region & Data Residency Matrix

To strictly enforce **100% EU Data Residency (TC-01)** while optimizing cloud infrastructure spend, all resources are pinned to European locations:

| Service | Pinned Location | Architectural Rationale |
| :--- | :--- | :--- |
| **BigQuery Datasets & Connections** | `EU` (Multi-Region) | High-availability analytical query execution across 5-layer Cortex V7 Medallion datasets (`sgb-dp-data-modelling`), FinOps billing export (`gcp_billing_export`), `agent_feedback`, and federated connections (`sap-datasphere` owned by `sgb-dp-data-integrations`) across European data centers with zero data transfer to foreign jurisdictions. |
| **Vertex AI & Discovery Engine Endpoints** | `eu` / `EU` (Multi-Region) | EU-pinned Gemini model inference, automated evaluation judging (ADR-017), and Discovery Engine authorization endpoints (`eu-discoveryengine.googleapis.com`) ensuring 100% EU prompt and response processing. |
| **Data Integrations Cloud Run Jobs, Artifact Registry & Dataform** | `europe-west3` (Frankfurt) | Hosts `job-sap-datasphere-dlt-ingest`, Artifact Registry (`data-integrations`), Secret Manager (`sap-datasphere-password`), and the unified Dataform repository (`sgb-data-model`) per `sgb-dp-data-integrations/infra/variables.tf` and `sgb-dp-data-modelling/infra/variables.tf`, collocated close to SGB-SMIT's German headquarters and SAP Datasphere EU10 region. |
| **SAP Datasphere PSC Network Attachment & Cloud NAT** | `europe-west4` (Netherlands) | Mandated by Google Cloud for `EU` multi-region BigQuery PSC Network Attachments (`na-hub-sap-ew4`, `snet-hub-sap-ew4` `10.200.96.0/24`, `ip-hub-sap-nat-ew4` per [ADR-019](../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md)), maintaining 100% EU residency. |
| **Cloud Storage Buckets** | `europe-west1` (Belgium) | Selected for lower GCP regional storage and network pricing compared to higher-cost EU regions, while maintaining low latency to SGB's European network core and 100% EU residency. |
| **Agent Engine, MCP Cloud Run v2 Services, Artifact Registry (`mcp-servers`), and Central Agent Gateways** | `europe-west1` (Belgium) | Agent Engine, FastMCP Cloud Run v2 services, and Agent Registry in `ssg-prj-agents-{dev,prod}` are collocated in `europe-west1` with the central Agent Gateways (`ssg-agent-gateway-{dev,prod}`) in `ssg-prj-agent-apps-prod` for lower regional compute pricing and 100% EU residency. |
| **Compute Engine Runner VM** | `europe-west1` (Belgium) | Positioned inside the `europe-west1` regional VPC subnet for cost-effective compute and low-latency line-of-sight to Cloud VPN tunnels. |
| **Google Secret Manager (Platform & Agents)** | `europe-west1` (Belgium) | Stores platform runner PATs, OAuth client secrets, and agent feedback HMAC salts within the `europe-west1` European compliance perimeter. |
| **Knowledge Catalog (Dataplex)** | `europe-west1` / `EU` | Catalog metadata, lineage graphs, and policy tag taxonomies reside strictly within European boundaries. |

---

## 7.5 Agent Platform Container & Environment Topology (ADR-009)

### 7.5.1 Container & Environment Topology

```mermaid
flowchart TD
    subgraph USERS["1. Enterprise Users"]
        BIZ["SGB Business Users & Citizen Builders<br/>(Controlling, SCM, Legal, Sales, Quality)<br/>Access ONLY Prod App"]
        ENG["Platform Engineers & QA<br/>(Internal testing in Dev App)"]
    end

    subgraph APPS["2. Gemini Enterprise Apps & Agent Gateways (ssg-prj-agent-apps-prod)"]
        GE_PROD["Prod Gemini Enterprise App<br/>[gemini-enterprise-app-prod]<br/>Visibility per listing_users (ADR-014)"]
        GE_DEV["Dev Gemini Enterprise App<br/>[gemini-enterprise-app-dev]<br/>Internal testing per dev listing_users"]
        GE_AUTH["Per-Agent Discovery Engine OAuth Resources (AB#53495)<br/>sgb-ge-user-auth-slug / sgb-ge-user-auth-slug-prod<br/>access_type=offline, prompt=consent"]
        GW["Central Agent Gateway<br/>[ssg-agent-gateway-prod]<br/>Managed Secure Web Proxy (SWP)"]
    end

    subgraph PLATFORM["3. Production Agent Platform (ssg-prj-agents-prod | europe-west1)"]
        REGISTRY["Google Cloud Agent Registry<br/>Enterprise Tool & Agent Catalog"]
        RE["Vertex AI Reasoning Engines<br/>Pro-Code Fleet: Legal, SCM, Deal Desk, Health, Weld Inspection<br/>[ContextCacheConfig & Per-Engine WIF principal:// (ADR-018)]"]
        MCP["FastMCP Cloud Run Fleet<br/>sgb-docx-templater-mcp, sgb-weld-inspection-report-mcp, sgb-onedrive-mcp<br/>[Gate 1b Named-User IAM (ADR-014)]"]
        GCS_COMP["Cloud Storage Completions<br/>[gs://ssg-prj-agents-*-completions]<br/>Raw JSONL offline eval sink"]
    end

    subgraph BACKEND["4. Enterprise Data & Storage"]
        BQ["BigQuery Data Platform (EU)<br/>Curated Domain Marts & Feedback Sink<br/>[agent_feedback.sgb_agent_feedback]"]
        BQ_COMP["BigQuery External View<br/>[v_completions] joined on trace_id"]
        GCS_OUT["Cloud Storage Output Buckets<br/>(Generated Review Reports / Artefacts)"]
    end

    GEMINI["Vertex AI Gemini (Google-managed)<br/>eu multi-region endpoint, gemini-3.8-flash"]

    BIZ -->|"SSO Login"| GE_PROD
    ENG -.->|"Test Login"| GE_DEV

    GE_PROD -->|"1. Filter listings by named listing_users (ADR-014)"| REGISTRY
    GE_PROD -->|"2. Synchronize OAuth via"| GE_AUTH
    GE_PROD -->|"3. Invoke agent execution (passes delegated token)"| RE

    RE -->|"4. Outbound model calls via PGA (detached posture, ADR-022)"| GEMINI
    RE -.->|"Opt-in only: gateway_attached true (ADR-022)"| GW
    RE -->|"5. Authenticated tool call (X-Delegated-Authorization)"| MCP

    MCP -->|"Write generated artefacts under user context"| GCS_OUT
    RE -.->|"Tier 1: Operational log sink"| BQ
    RE -.->|"Tier 2: Async turn completions dump"| GCS_COMP
    GCS_COMP -.->|"External Table join"| BQ_COMP
```

> **Documented Production Exception ([ADR-022 §5](../03-decisions/ADR-022-agent-gateway-posture.md))**: While `sgb_order_confirmation_agent` runs detached in `ssg-prj-agents-prod` (engine `871764286756618240`), the Legal Contract agent (`sgb_contract_agent`) does not yet have a production engine (`AB#53495`). Until production promotion completes per [ADR-009 §8](../03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md), its production Gemini Enterprise listing is served by its protected, gateway-attached engine (`6784369373424386048`, `dev.canary` manifest slot) hosted in `ssg-prj-agents-dev`.

### 7.5.2 Lifecycle Progression to Target State

```mermaid
flowchart LR
    P0["Current Operating State (ADR-022 Detached Posture)<br/>• Active fleet live on dev & prod Vertex AI Agent Engine<br/>• Named-user listing_users access active (ADR-014)<br/>• Detached gateway posture (gateway_attached: false, agentGatewayConfig: {}) in dev and prod<br/>• Discovery Engine OAuth delegation active (ADR-016)"]
    P1["Exit Trigger (AB#54694, review date 2027-03-31)<br/>• Gateway accepts model calls above ~64 KiB (today HTTP 413)<br/>• Gateway reaches internal-ingress Cloud Run MCP services<br/>• Verified end to end for the contract agent in dev<br/>• Live MCP json-rpc tools/list & WIF principal:// authorization (ADR-018)"]
    P2["Target State (Governed Attached Posture, new superseding ADR)<br/>• Manifests set gateway_attached: true through reviewed PRs, dev first, prod after a green dev run<br/>• End-to-end SWP egress filtering on outbound tool calls<br/>• Zero Data Roles enforced on runtime SAs under delegated OAuth"]

    P0 -->|"Resolve AB#54694 & verify exit trigger"| P1
    P1 -->|"Reviewed manifest changes & new ADR"| P2
```
