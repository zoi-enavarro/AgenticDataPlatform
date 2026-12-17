---
type: ArchitectureChapter
title: "05. Building Block View"
---

# 05. Building Block View

## 5.1 Level 1 Decomposition: System Overview

The SGB-SMIT Agentic Data and AI Platform is decomposed into seven primary Level 1 subsystems:

```mermaid
flowchart TD
    subgraph SOURCES["1. Source Systems Subsystem"]
        SAP["SAP ECC / S4HANA"]
        MES["MES / Plant Floor"]
        CRM["Salesforce CRM"]
    end

    subgraph CICD["2. Central Delivery Subsystem"]
        TEMPLATES["sgb-dp-pipeline-templates<br>(Inverted Pipeline Templates)"]
        WIF["Workload Identity Federation<br>(ado-pool / azure-devops)"]
        RUNNERS["Azure DevOps Agent Pools<br>(Self-Hosted Runner VM + Cloud Agents)"]
    end

    subgraph INGESTION["3. Ingestion Subsystem"]
        SCHED["Cloud Scheduler"]
        JOBS["Cloud Run Jobs<br>(Python Extractors)"]
        GCS["Cloud Storage<br>(Landing Buckets)"]
    end

    subgraph STORAGE_MODEL["4. Lakehouse & Modeling Subsystem"]
        BQ["BigQuery Lakehouse<br>(Prelanding, Landing, Staging, Marts, Serving)"]
        DATAFORM["Dataform Workspaces<br>& Release Runners (SQLX)"]
    end

    subgraph GOVERNANCE["5. Governance & Catalog Subsystem"]
        CATALOG["Google Knowledge Catalog<br>(Dataplex Universal Catalog)"]
        POLICY["Dataplex Policy Tags<br>& Data Masking Rules"]
    end

    subgraph AGENT_FACTORY["6. Agent & MCP Subsystem"]
        FACTORY["sgb-dp-agents<br>(ADK Factory, Runtimes, Feedback)"]
        MCP["sgb-dp-mcp<br>(Cloud Run MCP Servers)"]
        GATEWAY["Agent Gateway / SWP"]
    end

    subgraph CONSUMERS["7. Consumer Subsystem"]
        GE["Google Gemini Enterprise<br>(Workplace SSO)"]
        DASH["Looker Studio Dashboards"]
        LEANIX["LeanIX EAM / ServiceNow"]
    end

    CICD -.->|Deploys & Governs| INGESTION
    CICD -.->|Deploys & Governs| STORAGE_MODEL
    CICD -.->|Deploys & Governs| AGENT_FACTORY

    SOURCES -->|VPN / PSC| INGESTION
    INGESTION --> STORAGE_MODEL
    STORAGE_MODEL <--> GOVERNANCE
    STORAGE_MODEL --> AGENT_FACTORY
    AGENT_FACTORY --> CONSUMERS
    STORAGE_MODEL --> CONSUMERS
    GOVERNANCE -.-> LEANIX
```

### Level 1 Subsystem Descriptions

| Subsystem | Primary Responsibilities | Key Technologies |
| :--- | :--- | :--- |
| **1. Source Systems** | Provides raw transactional, manufacturing, and operational records. | SAP ECC / S4, MES, Salesforce, File Shares. |
| **2. Central Delivery** | Standardizes CI/CD pipelines, enforces automated security gates (SAST), and provides keyless OIDC identity federation for deployment. | Azure DevOps, `sgb-dp-pipeline-templates`, WIF (`ado-pool`), Compute Engine Runner VM. |
| **3. Ingestion** | Extracts raw source data over secure enterprise VPN/PSC, writes Parquet archives to GCS, and stages tables in BigQuery. | Cloud Scheduler, Cloud Run Jobs, Secret Manager, Cloud Storage (`europe-west1`). |
| **4. Lakehouse & Modeling** | Houses ingestion staging, raw extracts, cleansed staging models, domain data marts, and authorized serving views (with thin `app_*` views over `serving`). Executes automated quality assertions. | BigQuery (`EU` multi-region), Google Cloud Dataform (SQLX). |
| **5. Governance & Catalog** | Manages business metadata, schema discovery, end-to-end data lineage, and column-level policy tag access control. | Google Knowledge Catalog (Dataplex Universal Catalog), Dataplex Policy Tags. |
| **6. Agent & MCP** | Develops, evaluates, and hosts conversational ADK agents on Vertex AI Agent Engine and remote Model Context Protocol (MCP) tool servers on Cloud Run v2. | Google ADK, Vertex AI Agent Engine, Cloud Run v2 Services, Secure Web Proxy / Agent Gateway, Gemini Enterprise. |
| **7. Consumers** | User surfaces, reporting tools, and corporate IT governance platforms consuming governed data products. | Google Gemini Enterprise, Looker Studio, LeanIX EAM, ServiceNow ITSM. |

---

## 5.2 Level 2 Decomposition: Repository & Component Architecture

Platform capabilities are segregated across six dedicated Git repositories to enforce domain boundaries and decoupled lifecycles:

```mermaid
flowchart LR
    subgraph REPOS["Platform Repositories in Azure DevOps"]
        R_TEMPLATES["1. sgb-dp-pipeline-templates<br>Central CI/CD Templates<br>v1.6.1 release tags"]
        R_PLATFORM["2. sgb-dp-platform<br>Root Terraform, Identity,<br>arc42, ADRs, Shared VPC"]
        R_AGENTS["3. sgb-dp-agents<br>ADK Agent Runtimes,<br>Agent Factory, Feedback Sink"]
        R_MCP["4. sgb-dp-mcp<br>Remote MCP Servers,<br>Tool Discovery & Adapters"]
        R_INTEG["5. sgb-dp-data-integrations<br>Cloud Run Ingestion Jobs,<br>Python Extractors"]
        R_MODEL["6. sgb-dp-data-modelling<br>Dataform SQLX Models,<br>Marts, Assertions, Views"]
    end

    R_TEMPLATES -.->|extends: pipelines/terraform.yml| R_PLATFORM
    R_TEMPLATES -.->|extends: pipelines/agent-delivery.yml & terraform.yml| R_AGENTS
    R_TEMPLATES -.->|extends: pipelines/mcp-delivery.yml & terraform.yml| R_MCP
    R_TEMPLATES -.->|extends: pipelines/terraform.yml| R_INTEG
    R_TEMPLATES -.->|extends: pipelines/terraform.yml| R_MODEL
```

### Component Breakdown

#### 1. Central Pipeline Templates (`sgb-dp-pipeline-templates`)
- **Role**: Houses centralized, version-tagged Azure DevOps YAML templates (`pipelines/terraform.yml`, `pipelines/agent-delivery.yml`, and `pipelines/mcp-delivery.yml`) and the CI/CD validation and deployment scripts they run (`agents/scripts/`, `mcp/scripts/`). Consumers: each workload repository has one delivery entry at `.azuredevops/azure-pipelines.yml` (`sgb-dp-agents`: pipeline 140, `sgb-dp-mcp`: pipeline 147) and one infrastructure entry at `pipelines/infra.yml`.
- **Whitebox Decomposition**:

```mermaid
flowchart LR
    subgraph ORCHESTRATORS["Master Orchestrators (pipelines/)"]
        TF_PIPE["pipelines/terraform.yml<br/>(Infrastructure CI/CD)"]
        AG_PIPE["pipelines/agent-delivery.yml<br/>(Vertex AI Agent Engine CI/CD)"]
        MCP_PIPE["pipelines/mcp-delivery.yml<br/>(Cloud Run v2 MCP CI/CD)"]
    end

    subgraph JOBS["Reusable Job Templates & CI Helpers"]
        CHK_JOB["terraform/checks.yml<br/>(fmt, validate, tflint)"]
        PLN_JOB["terraform/plan.yml<br/>(init, plan, show, publish)"]
        APP_JOB["terraform/apply.yml<br/>(download artifact, apply)"]
        AG_JOBS["Agent CI/CD Jobs<br/>(validate, eval, deploy, publish,<br/>register, egress sync, rollback)"]
        MCP_JOBS["MCP CI/CD Jobs<br/>(validate, build once & scan,<br/>digest promotion, image rollout,<br/>healthz, FQDN sync, rollback)"]
        EVAL_JOB["eval_scorecard.py<br/>(ADR-017 3-Pillar Scorecard,<br/>Floors & eval_report/ Artifact)"]
    end

    subgraph STEPS["Reusable Step Templates (gcp/, security/ & steps/)"]
        WIF_STEP["gcp/wif-auth.yml<br/>(OIDC -> GCP WIF)"]
        GL_STEP["security/gitleaks.yml<br/>(Secret Scanning)"]
        CKV_STEP["security/checkov.yml<br/>(IaC SAST Scanning)"]
        PR_STEP["pipelines/steps/antigravity-pr-review.yml<br/>(Autonomous Antigravity SDK PR Review<br/>pr_review_agent.py)"]
    end

    TF_PIPE --> CHK_JOB
    TF_PIPE --> PLN_JOB
    TF_PIPE --> APP_JOB
    AG_PIPE --> AG_JOBS
    AG_PIPE --> EVAL_JOB
    MCP_PIPE --> MCP_JOBS

    CHK_JOB --> GL_STEP
    CHK_JOB --> CKV_STEP
    PLN_JOB --> WIF_STEP
    APP_JOB --> WIF_STEP
    AG_JOBS --> WIF_STEP
    AG_JOBS --> EVAL_JOB
    MCP_JOBS --> WIF_STEP

    TF_PIPE -.-> PR_STEP
    AG_PIPE -.-> PR_STEP
    MCP_PIPE -.-> PR_STEP
    PR_STEP --> WIF_STEP
```

- **Core Features**:
  - **Infrastructure Pipeline (`pipelines/terraform.yml`)**: Six-stage lifecycle (`Checks`, `PR_Validation`, `Pre_Flight`, `Deploy_Dev`, `Plan_Prod`, and gated `Apply_Prod`) with dynamic Terraform backend configuration (`-backend-config="bucket=..."`).
  - **Agent Workload Pipeline (`pipelines/agent-delivery.yml`)**: Runs the Two-Axis Antigravity PR Review gate (`pipelines/steps/antigravity-pr-review.yml` / `pr_review_agent.py`), validates `agent.yaml` and non-root Dockerfile contracts, runs pytest and trajectory/scorecard evaluations (`eval_scorecard.py` per ADR-017), deploys Pro-Code Agents to Vertex AI Agent Engine via `agents-cli`, automatically binds the engine's WIF `principal://` identity (`roles/iap.egressor` on `ssg-prj-agent-apps-prod`, `roles/run.invoker` on declared Cloud Run MCP services, and runtime telemetry roles per [ADR-018](../03-decisions/ADR-018-agent-identity-gateway-mcp-iam.md)), publishes listings to Gemini Enterprise Dev/Prod apps, syncs `egress_hostnames` to the Agent Registry, verifies gateway attachment and live MCP `tools/list` reachability (`verify`), and supports manual `rollback` and `retire` actions (guarded by `'none'` parameter sentinels).
  - **MCP Server Pipeline (`pipelines/mcp-delivery.yml`)**: Validates `mcp.yaml` (including Gate 1b named-user IAM per ADR-014) and non-root Dockerfile contracts, runs unit tests, builds and scans the container image once, rolls that image (by digest) out to the Cloud Run v2 Service created by the infrastructure pipeline (`module.mcp_service`), probes `/healthz`, registers the exact Cloud Run FQDN in the Agent Registry, and rolls back by shifting traffic to the previous revision.
  - **Scheduled Health, FinOps & PR Review Templates (`pipelines/platform-probe.yml`, `pipelines/finops-anomaly.yml`, `pipelines/data-probe.yml`, `pipelines/pr-review-notify.yml`)**: Read-only scheduled monitors (`monitor/scripts/`) executing hourly Agent/MCP availability probes (`platform_probe.py`), daily BigQuery FinOps cost anomaly evaluations (`finops_anomaly_check.py`), daily SAP/Dataform status checks (`data_pipeline_probe.py`), and isolated Azure DevOps PR review reminders (`pr_review_notify.py`) per [ADR-028](../03-decisions/ADR-028-platform-alerting-webhook-residency-and-probe-identities.md).
  - **Keyless WIF Authentication (`gcp/wif-auth.yml`)**: All deployments to `ssg-prj-agents-dev` and `ssg-prj-agents-prod` run exclusively in Azure DevOps using Workload Identity Federation service accounts (`sa-ado-agents-dev/prod`, `sa-ado-mcp-dev/prod`), while scheduled monitoring pipelines authenticate under dedicated 1-to-1 read-only WIF identities (`sa-ado-probe-dev/prod`, `sa-ado-finops-probe`), eliminating local laptop deployments.
  - **Strict Tagging**: Consuming repositories pin to immutable git tags (e.g., `refs/tags/v1.11.0`).

#### 2. Platform Core Infrastructure (`sgb-dp-platform`)
- **Role**: Foundational cloud topology, networking perimeters, and central architectural repository.
- **Core Features**:
  - Houses the authoritative arc42 documentation and MADR decision registry.
  - Provisions the central WIF Pool (`ado-pool`), Provider (`ado-provider` / `azure-devops`), dedicated deployment runner service accounts (`sa-ado-*`), and 1-to-1 read-only monitoring probe identities (`sa-ado-probe-dev`, `sa-ado-probe-prod`, `sa-ado-finops-probe`) alongside `europe-west1` Secret Manager webhook secrets (`google-chat-platform-alerts-webhook-url`, `google-chat-pr-reviews-webhook-url`) and standardized `[DEV]` / `[PROD]` Cloud Monitoring notification channels (`infra/monitoring.tf` per [ADR-028](../03-decisions/ADR-028-platform-alerting-webhook-residency-and-probe-identities.md)).
  - Manages host project baselines (`ssg-prj-agent-apps-prod`, `ssg-prj-shared-services`, and `ssg-prj-networking-hub`), including the `europe-west1` transit subnet (`snet-hub-transit-ew1`, `10.200.0.0/24`) and the dedicated `europe-west4` SAP Datasphere egress topology (`snet-hub-sap-ew4` `10.200.96.0/24`, static external IP `ip-hub-sap-nat-ew4`, `MANUAL_ONLY` Cloud NAT `nat-network-hub-sap-ew4`, and `ACCEPT_MANUAL` PSC Network Attachment `na-hub-sap-ew4` per [ADR-019](../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md)).

#### 3. Agent Application & Factory (`sgb-dp-agents`)
- **Role**: Builds, tests, and deploys conversational AI agents running Google Agent Development Kit (ADK) and Vertex AI Reasoning Engines.
- **Whitebox Decomposition (Agent Runtime & Manifest Engine)**:

```mermaid
flowchart TB
    subgraph MANIFEST["Agent Manifest Specification (agents/{name}/agent.yaml)"]
        YML["agent.yaml (schema_version: 2, template_version: 1.4.0)<br/>- name: sgb_contract_agent<br/>- owner: (named owner per ADR-014)<br/>- department: legal<br/>- tools: own & mcp (sgb-docx-templater-mcp)<br/>- environments.dev.live.listing_users: (named dev testers)<br/>- environments.prod.live.listing_users: (named prod users)<br/>- feedback_readers: (named readers)<br/>- eval.floors: factual_correctness_and_groundedness, tool_calling_and_extraction_precision, semantic_completeness_and_policy_compliance, safety_floor, composite_score"]
    end

    subgraph AGENT_FLEET["Active Pro-Code Fleet (sgb-dp-agents/agents/)"]
        F1["sgb_contract_agent<br/>(Legal contract review)"]
        F2["sgb_order_confirmation_agent<br/>(Sales DT order reconciliation)"]
        F3["sgb_deal_desk_agent<br/>(Procurement GOES deal pricing)"]
        F4["agent_health_agent<br/>(Platform health & telemetry)"]
        F5["sgb_weld_inspection_agent<br/>(Manufacturing quality inspection)"]
    end

    subgraph AGENT_INFRA["Per-Agent Terraform (agents/{name}/infra/) [AB#53557]"]
        TF_AGENT["Per-Agent Service Agent Bindings<br/>(gcp-sa-discoveryengine & gcp-sa-aiplatform-re<br/>roles/run.invoker on Cloud Run MCP)"]
    end

    subgraph RUNTIME_COMPONENTS["Agent Delivery & Runtime (pipelines/agent-delivery.yml)"]
        PARSER["Manifest Validator (agent_check.py)<br/>Enforces schema_version: 2, ADR-014 named users,<br/>and ADR-017 eval floors"]
        IAM_MGR["Discovery Engine IAM Controller (agent_deploy.py)<br/>Binds roles/discoveryengine.agentUser to listing_users"]
        REG_PUBLISHER["Agent Registry Service<br/>Syncs agent contract & egress_hostnames"]
        WIF_BINDER["WIF Principal IAM Controller (ADR-018)<br/>Binds engine principal:// to roles/iap.egressor & roles/run.invoker"]
        EVAL_ENGINE["ADK Evaluation & Scorecard (eval_scorecard.py)<br/>Enforces ADR-017 3-pillar quality gates & regression"]
    end

    subgraph AGENT_EXEC["Agent Execution Container (Vertex AI Agent Engine)"]
        ADK_CORE["Google ADK Agent Core & ContextCacheConfig (Python 3.12)<br/>Prompt-response reasoning, routing & 1-hr prefix cache"]
        AUTH_WRAPPER["sgb_agent_auth (ADR-016)<br/>Dual-path: Delegated user OAuth token in prod,<br/>ADC / pipeline SA in local dev (ADK_LOCAL_DEV)"]
        TOOL_CLIENT["FastMCP Client<br/>Authenticated streamable tool caller"]
        FB_LIB["sgb_agent_monitoring Plugin<br/>Feedback, Turn Telemetry, FinOps Labels, HMAC-SHA256, PII Scrubber"]
    end

    subgraph ENTERPRISE_TARGETS["Google Cloud & Gemini Enterprise Services"]
        GE_APP["Gemini Enterprise App (Dev / Prod)<br/>Displays agent ONLY to named listing_users"]
        MCP_SERVICES["Cloud Run v2 MCP Fleet<br/>(sgb-docx-templater-mcp, sgb-weld-inspection-report-mcp, sgb-onedrive-mcp)"]
        BQ_TABLE["BigQuery agent_feedback.sgb_agent_feedback"]
    end

    YML -->|"1. Declares metadata & listing_users"| PARSER
    AGENT_FLEET --> YML
    AGENT_FLEET --> TF_AGENT
    PARSER -->|"2a. Drives named-user visibility"| IAM_MGR
    PARSER -->|"2b. Publishes service schema"| REG_PUBLISHER
    PARSER -->|"2c. Verifies WIF principal requirements"| WIF_BINDER
    PARSER -->|"2d. Executes evaluation suite"| EVAL_ENGINE

    IAM_MGR -->|"Applies listing_users IAM"| GE_APP
    REG_PUBLISHER -->|"Syncs catalog entry"| GE_APP
    WIF_BINDER -->|"Authorizes engine principal://"| MCP_SERVICES

    ADK_CORE -->|"Delegates execution via"| AUTH_WRAPPER
    AUTH_WRAPPER -->|"Passes X-Delegated-Authorization"| TOOL_CLIENT
    TOOL_CLIENT -->|"Invokes authenticated MCP tool"| MCP_SERVICES
    ADK_CORE -->|"Emits telemetry via"| FB_LIB
    FB_LIB -.->|"Streams structured JSON events"| BQ_TABLE
```

- **Core Features**:
  - Declarative agent manifest `agent.yaml` (`schema_version: 2`, `template_version: 1.4.0`) driving named-user visibility (`environments.<env>.live.listing_users` per ADR-014), explicit individual ownership, and optional `eval.floors` overrides (ADR-017).
  - Active pro-code fleet of 5 domain agents in `sgb-dp-agents`: `sgb_contract_agent` (Legal multi-stage contract review), `sgb_order_confirmation_agent` (Sales DT order reconciliation), `sgb_deal_desk_agent` (Procurement GOES deal pricing), `agent_health_agent` (cross-fleet health & telemetry), and `sgb_weld_inspection_agent` (Manufacturing quality inspection).
  - Dedicated per-agent Terraform infrastructure under `agents/<name>/infra/` (`AB#53557`) managing environment-specific service agent IAM bindings (`google_cloud_run_v2_service_iam_member` for Discovery Engine and AI Platform Reasoning Engine service agents) independently from shared platform infra.
  - Dual-path identity and authorization via `sgb_agent_auth` (ADR-016): extracts and injects human-delegated OAuth Bearer tokens (`X-Delegated-Authorization`) in production Gemini Enterprise sessions while supporting ADC / pipeline service account tokens during local development and CI evaluations via `ADK_LOCAL_DEV`.
  - Automated per-engine WIF identity provisioning (`principal://.../reasoningEngines/<id>` per ADR-018) granting `roles/iap.egressor` on `ssg-prj-agent-apps-prod` and `roles/run.invoker` on declared Cloud Run MCP services (`sgb-docx-templater-mcp`, `sgb-weld-inspection-report-mcp`, `sgb-onedrive-mcp`).
  - Quality scorecard and evaluation engine (`eval_scorecard.py` per ADR-017) enforcing trajectory, rubric-based response quality, safety floors, deterministic expect blocks, and regression tracking against baselines.
  - Vertex AI context caching (`ContextCacheConfig`, 1-hour prefix cache) and negative tool docstring guardrails required for larger flagship agents (>5 tools or >2,000 prompt tokens).
  - Operational feedback and telemetry sink (`sgb_agent_monitoring`): Cloud Logging export to `agent_feedback` BigQuery dataset with pseudonymous HMAC user tracking, FinOps LLM labels, and authorized `feedback_readers` access (ADR-011).

#### 4. Model Context Protocol Services (`sgb-dp-mcp`)
- **Role**: Hosts standalone, containerized MCP servers on Cloud Run v2 (`sgb-docx-templater-mcp`, `sgb-weld-inspection-report-mcp`, `sgb-onedrive-mcp`).
- **Core Features**:
  - Exposes governed document generation, quality report archival, and M365 workspace tools to agent runtimes via streamable HTTP interfaces, enforcing Gate 1b named-user entitlements (`entitlements.visibility.allowed_users` per ADR-014) and per-engine WIF `principal://` invocation (`ADR-018`).
  - Connects to private VPC resources through Serverless VPC Access connectors.

#### 5. Data Ingestion Services (`sgb-dp-data-integrations`)
- **Role**: Houses batch extraction logic and source connectivity infrastructure from upstream operational systems.
- **Core Features**:
  - Python extractors packaged as container images deployed to Cloud Run Jobs.
  - Cloud Scheduler cron trigger definitions with OIDC authentication tokens.
  - Staging landing Parquet files in Cloud Storage partitioned by `dt=YYYY-MM-DD/hh=HH/`.
  - Environment-gated BigQuery `saphana` federated connection (`sap-datasphere` in location `EU`) bound to `projects/ssg-prj-networking-hub/regions/europe-west4/networkAttachments/na-hub-sap-ew4` with Secret Manager credential injection (`sap-datasphere-password`) and least-privilege `roles/bigquery.connectionUser` IAM ([ADR-019](../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md)).

#### 6. Data Modeling & Lakehouse (`sgb-dp-data-modelling`)
- **Role**: Implements the medallion transformation pipelines and data quality assertions.
- **Core Features**:
  - Dataform repository containing SQLX models organized into `staging`, `mart_shared`, `mart_controlling`, and `mart_scm`, backed by the 5-layer Cortex V7 Medallion BigQuery datasets in the `EU` multi-region (`prelanding_sap`, `landing_sap`, `staging`, `staging_assertions`, `mart`, `serving_*`).
  - Automated assertions verifying uniqueness, foreign key validity, non-null constraints, and numeric ranges.
  - Generates BigQuery Authorized Serving Views (`serving_*`) with column-level Dataplex policy tags (and thin company/domain consumption datasets `app_<company>_<site>_<domain>` exposing Authorized Views strictly downstream of `serving`).

---

## 5.3 Architectural Boundary & Forbidden Dependency Rules

To prevent coupling and governance failure, the platform enforces strict boundary rules:

```mermaid
flowchart TD
    subgraph ALLOWED["Permitted Architectural Dependencies"]
        A1["Consumer Repositories ──extends──> sgb-dp-pipeline-templates"]
        A2["Cloud Run Jobs ──writes──> GCS Landing Buckets"]
        A3["Dataform SQLX ──transforms──> Staging to Mart Tables"]
        A4["Agents / Analysts ──queries──> BigQuery Authorized Serving Views"]
    end

    subgraph FORBIDDEN["Forbidden Dependencies (Strictly Blocked)"]
        F1["Agents / Business Users ──x──> Raw Landing & Staging Physical Tables"]
        F2["Consumer Repositories ──x──> Custom Unaudited CI/CD Scripts"]
        F3["Workload Service Accounts ──x──> Static Stored JSON Keyfiles"]
        F4["Repositories ──x──> US or Non-EU Regional Cloud Resources"]
        F5["Domain Marts ──x──> Prompts Containing Hardcoded Business Arithmetic"]
    end
```

1. **Direct Raw Table Access Prohibited**: Agents and business users are strictly blocked from querying `prelanding_*`, `landing_*`, or `staging_*` datasets directly. Queries must execute through Authorized Serving Views (`serving_*`).
2. **No Custom Pipeline Scripts**: Application and data repositories cannot create independent deployment scripts or bypass the central template in `sgb-dp-pipeline-templates`.
3. **No Business Logic in Prompts or Python**: Financial definitions (e.g., EBIT, contribution margins) must live exclusively in version-controlled Dataform SQLX assertions, never in conversational agent instructions or Python code.
4. **Zero Static Credentials**: Workload service accounts must never have static JSON keys generated or exported. All execution is authenticated dynamically via WIF or Cloud Run metadata server Application Default Credentials (ADC).
