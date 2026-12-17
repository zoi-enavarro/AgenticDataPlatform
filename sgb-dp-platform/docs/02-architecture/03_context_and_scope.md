---
type: ArchitectureChapter
title: "03. Context and Scope"
---

# 03. Context and Scope

## 3.1 Business Context

The SGB-SMIT Agentic Data and AI Platform sits at the center of the enterprise information ecosystem, acting as the secure bridge between operational core systems and analytical or AI-driven consumers.

```mermaid
flowchart TD
    subgraph SOURCES["Enterprise Source Systems"]
        SAP["SAP ECC / S4HANA<br>(Controlling, SCM, Materials)"]
        MES["MES / Shopfloor<br>(Factory Production & Sensors)"]
        CRM["Salesforce CRM<br>(Customer Accounts, RFQ, Deals)"]
        FILES["Departmental File Shares<br>(Excel / CSV S&OP Forecasts)"]
    end

    subgraph PLATFORM["SGB-SMIT Agentic Data and AI Platform"]
        INGEST["Ingestion Layer<br>(Cloud Run Jobs / GCS)"]
        LAKEHOUSE["Governed Lakehouse<br>(BigQuery Medallion & Dataform)"]
        CATALOG["Metadata & Governance<br>(Dataplex Universal Catalog)"]
        AGENTS["Agentic Runtime<br>(ADK & Gemini Enterprise)"]
    end

    subgraph CONSUMERS["Business & Enterprise Consumers"]
        GE_USERS["Gemini Enterprise Users<br>(Natural Language Chat)"]
        ANALYSTS["Domain Analysts<br>(Looker Studio & BigQuery Studio)"]
        EXEC["Executive Leadership<br>(FinOps & S&OP Dashboards)"]
        EAM_ITSM["Corporate Governance<br>(LeanIX EAM & ServiceNow ITSM)"]
    end

    SAP -->|Batch Parquet / RFC / JDBC| INGEST
    MES -->|Batch Extracts| INGEST
    CRM -->|API Connectors / Webhooks| INGEST
    FILES -->|GCS Landing Ingestion| INGEST

    INGEST --> LAKEHOUSE
    LAKEHOUSE <--> CATALOG
    LAKEHOUSE --> AGENTS

    AGENTS -->|Conversational Answers| GE_USERS
    LAKEHOUSE -->|Authorized Serving Views| ANALYSTS
    LAKEHOUSE -->|Aggregated KPI Views| EXEC
    CATALOG -.->|Asset & Policy Sync| EAM_ITSM
```

### Business External Entities

| Neighbor / System | Interaction / Data Flow | Business Role |
| :--- | :--- | :--- |
| **SAP ECC / S4HANA** | Daily/hourly financial transaction tables (`BKPF`, `BSEG`, `COEP`) and material master data (`MARA`, `MARC`). | Core enterprise transactional system recording inventory, manufacturing orders, and cost allocations. |
| **Salesforce CRM** | Pipeline data, deal velocity, and customer delivery requirements. | Upstream lead-to-order system informing the S&OP demand forecasting models. |
| **MES / Shopfloor Systems** | Factory floor production progress, transformer testing logs, and machine utilization. | Operational telemetry validating production capacity against planned manufacturing schedules. |
| **Gemini Enterprise Users** | Interactive queries submitted via natural language; receives synthesized, policy-filtered answers. | Cross-functional staff in Controlling, SCM, and Engineering interacting with platform agents. |
| **Domain Analysts** | Executes direct SQL queries against domain-specific Authorized Serving Views using Looker Studio or BigQuery Studio. | Technical power users modeling ad-hoc domain metrics and building operational dashboards. |
| **LeanIX & ServiceNow** | Registers data product schemas, policy classifications, and operational pipeline configurations. | Corporate enterprise architecture management and formal IT change authorization. |

---

## 3.2 Technical Context & Interfaces

The platform establishes deterministic, secure network and protocol interfaces with all external and internal components:

```mermaid
flowchart LR
    subgraph SGB_NETWORK["SGB On-Premises & Enterprise Network"]
        SAP_HOST["SAP Application Servers"]
    end

    subgraph GCP_INFRA["Google Cloud Platform Estate (EU / ew1 / ew3 / ew4)"]
        VPN["Cloud VPN / PSC Network Attachment (ew4)"]
        CR_INGEST["Cloud Run v2 Jobs<br>(dlt Ingestion, ew3)"]
        GCS_RAW["GCS Landing Bucket<br>(gs://ssg-landing-*, ew1)"]
        BQ_LAKEHOUSE["BigQuery Datasets<br>(Prelanding, Landing, Staging, Mart, EU)"]
        SERV_VIEWS["BigQuery Authorized Views<br>(serving_*, EU)"]
        MCP["FastMCP Cloud Run v2<br>(Tool Servers, ew1)"]
        AE["Vertex AI Agent Engine<br>(Reasoning Engines, ew1)"]
    end

    subgraph EXTERNAL_SERVICES["External Services & SaaS"]
        ADO["Azure DevOps Pipelines<br>(Keyless WIF)"]
        GE["Google Gemini Enterprise<br>(Workplace SSO)"]
    end

    SAP_HOST <-->|"PSC / Static NAT (ew4) & Cloud VPN"| VPN
    VPN <-->|"Private VPC / dlt CDC"| CR_INGEST
    CR_INGEST -->|"gRPC / TLS 1.3 / Write"| GCS_RAW
    CR_INGEST -->|"BigQuery Load API (prelanding / landing)"| BQ_LAKEHOUSE
    GCS_RAW -->|"BigQuery Load API"| BQ_LAKEHOUSE
    BQ_LAKEHOUSE -->|"Dataform SQLX Execution (ew3)"| SERV_VIEWS
    SERV_VIEWS -->|"BigQuery Read API / SQL (Delegated User OAuth)"| MCP
    MCP <-->|"HTTPS / OIDC (StreamableHTTP)"| AE
    AE <-->|"HTTPS / Session Context"| GE

    ADO <-->|"OIDC Token Exchange (WIF)"| GCP_INFRA
```

### Technical Interface Specifications

| Interface | Protocol / Standard | Authentication / Security | Data Format | Direction |
| :--- | :--- | :--- | :--- | :--- |
| **SAP Ingestion** | RFC / JDBC over Cloud VPN / PSC | Technical Service Account credentials stored in Google Secret Manager | Snappy-compressed Parquet | Inbound to GCP |
| **GCS Staging** | HTTPS / Google Cloud Storage API | Google Cloud IAM; CMEK or Google-managed encryption; uniform bucket-level access | Apache Parquet / NDJSON | Internal |
| **Dataform Modeling** | BigQuery REST / SQL Engine | Dataform Service Agent with dataset-scoped IAM roles | SQLX DDL / DML | Internal |
| **Serving Views** | BigQuery REST API / Storage Read API | Authorized Views with Dataplex column-level policy tag masking | Arrow / JSON / SQL Table | Internal to Downstream |
| **Agent Runtime** | HTTPS / Google ADK Protocol | Google Workspace OAuth 2.0 / Service Account token impersonation | JSON | Bi-directional |
| **Gemini Enterprise** | HTTPS / Agent-to-Agent (A2A) | Workspace SSO (`@sgb-smit.group`) with session pass-through | Structured JSON Prompts & Responses | Bi-directional |
| **CI/CD Orchestration** | OIDC / HTTPS (`sts.googleapis.com` & `iamcredentials.googleapis.com`) | Workload Identity Federation (`ado-pool`, provider `ado-provider` / `azure-devops`) | Azure Pipelines YAML, OIDC JWT & Terraform Plan | Inbound to GCP |

---

## 3.3 Agent Platform Interface Contract Matrix

Within the Agent and Gemini Enterprise subsystem, container-to-container interactions are governed by explicit interface contracts:

| Interface ID | Origin Container | Target Container | Protocol / Transport | Authentication / Security | Functional Responsibility |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **IF-01** | Gemini Enterprise App | Agent Registry | HTTPS / Discovery Engine API | Google Cloud OIDC Service Account | Catalog synchronization, tool definition discovery, and agent listing metadata. |
| **IF-02** | Gemini Enterprise App | Vertex AI Reasoning Engine | gRPC / HTTPS (Vertex AI API) | Google Workspace SSO Token (End-User) | Interactive chat dispatch, streaming token generation, and session context passing. |
| **IF-03** | FastMCP Cloud Run v2 Services / Attached Engines | Central Agent Gateway (`ssg-prj-agent-apps-prod`) | HTTPS Forward Proxy (SWG) | VPC Internal Forwarding / Egress Route | Network perimeter egress filtering for external SaaS/API calls and opt-in attached engines; drops any call to non-allowlisted FQDNs. Reasoning Engines default to a time-boxed detached gateway posture per [ADR-022](../03-decisions/ADR-022-agent-gateway-posture.md) (superseding ADR-013). |
| **IF-04** | Vertex AI Reasoning Engine | FastMCP Cloud Run v2 Services | HTTPS / FastMCP (`StreamableHTTP`) | Per-Engine WIF OIDC (`roles/run.invoker`, ADR-018) + Delegated End-User OAuth (ADR-016) | Direct authenticated invocation of structured backend tools (Legal Contract Analysis, Sales Order Confirmation, BigQuery queries). |
| **IF-05** | Vertex AI Reasoning Engine | BigQuery Telemetry Sink | Cloud Logging Structured Sink | Agent Runtime Default Service Identity | Asynchronous streaming of interaction events, tool call timings, and scrubbed ratings (ADR-011). |
| **IF-06** | Cloud Run v2 `dlt` Job / BigQuery (`EU`) | SAP Datasphere (`EU10`) | HTTPS / HANA SQL over `europe-west4` PSC Network Attachment (`na-hub-sap-ew4`) | Static Cloud NAT (`ip-hub-sap-nat-ew4`) + Secret Manager (`sap-datasphere-password`, ADR-019) | Incremental CDC ingestion into `prelanding_sap`/`landing_sap` (`job-sap-datasphere-dlt-ingest`) and federated `saphana` queries (`sap-datasphere`). |
| **IF-07** | CI/CD Pipeline (`agent.yml`) | Discovery Engine Authorization API (`eu-discoveryengine.googleapis.com`) | HTTPS REST | Workload Identity Federation (`sa-ado-agents-*`) | Automated synchronization of OAuth client credentials from Secret Manager (`access_type=offline`, `prompt=consent`). |
| **IF-08** | Vertex AI Reasoning Engine (Non-Prod) | Cloud Storage Completions Bucket (`gs://ssg-prj-agents-dev-completions`) | HTTPS / Cloud Storage API | Agent Runtime Service Account (`roles/storage.objectCreator`) | Asynchronous raw JSONL dump of complete turns, tool traces, and prompts for offline evaluation and prompt debugging. |

