---
type: ArchitectureChapter
title: "10. Quality Requirements and Open Points"
---

# 10. Quality Requirements and Open Points

## 10.1 Quality Scenarios

Quality scenarios define concrete, measurable criteria for evaluating the architecture against key quality attributes:

| ID | Quality Attribute | Scenario Description | Expected Response / Metric | Architectural Mechanism |
| :---: | :--- | :--- | :--- | :--- |
| **QS-01** | **Confidentiality** | An unauthorized domain user or citizen agent queries `v_orders` containing restricted margin and unit cost fields. | Sensitive fields are automatically masked (null or SHA-256 hash); no cleartext values leak into the response; access logged. | Dataplex Universal Catalog Policy Tags & BigQuery Authorized Serving Views (ADR-006). |
| **QS-02** | **Latency & Responsiveness** | A business stakeholder asks a complex natural language question in Gemini Enterprise requiring order aggregation. | The complete query turn completes with an accurate answer rendered in Gemini Enterprise in under 5.0 seconds. | Cloud Run serverless concurrency, parameterized BigQuery SQL against pre-materialized domain marts (ADR-003). |
| **QS-03** | **Data Freshness** | Daily batch ingestion extracts 5 GB of raw financial and inventory transaction tables from on-premises SAP. | Extraction, Parquet landing in GCS, and staging table updates complete within a 30-minute processing window. | Cloud Run Jobs with high network throughput over Cloud VPN and BigQuery Load API (ADR-002). |
| **QS-04** | **Auditability & Keyless Security** | A platform deployment pipeline executes via Azure DevOps targeting production infrastructure. | 100% keyless authentication via OIDC; every GCP API call mapped to the exact pipeline run ID; zero static keys in logs or storage. | GCP Workload Identity Federation (`ado-pool`, provider `ado-provider` / `azure-devops`) (ADR-008). |
| **QS-05** | **Fault Tolerance & Recovery** | An upstream SAP network timeout interrupts a raw table extraction midway through a batch job. | Cloud Scheduler retries with exponential backoff (3 attempts); GCS partition overwrite guarantees idempotent retry without corrupting existing data. | Hive-style partition staging paths (`dt=YYYY-MM-DD/hh=HH/`) and BigQuery partition overwrite logic. |
| **QS-06** | **Pipeline Plan Determinism** | A production Terraform deployment pauses at `Stage 5` (`Apply_Prod`) awaiting stakeholder approval. | `Stage 5` applies the exact immutable `tfplan-prod-attempt-N` binary artifact generated and scanned by Checkov in `Stage 4`. | Attempt-scoped binary plan artifacts (`tfplan-{env}-attempt-$(System.StageAttempt)`) (ADR-008). |

---

## 10.2 Open Architectural Points & Active Spikes

The platform architecture continuously evolves through formal architectural reviews and implementation spikes:

```mermaid
flowchart TD
    subgraph SPRINT2_POINTS["Active Open Points in Sprint 2"]
        OP1["OP-01: Shared Services & Network Hub Migration<br>(AB#54709)<br>Move WIF & Runners to Dedicated Projects"]
        OP2["OP-02: Cloud Identity Groups Hierarchy<br>(AB#54689 / AB#54690)<br>Standardize @sgb-smit.group Lifecycle"]
        OP3["OP-03: Agent & MCP Deployment Pipeline Template<br>(AB#54693)<br>Cloud Run CI/CD Standard in sgb-dp-pipeline-templates"]
    end

    subgraph DEFERRED_POINTS["Deferred & Forward-Looking Points"]
        OP4["OP-04: Cloud Composer Evaluation Triggers (OP-06)<br>Thresholds for Re-evaluating Managed Airflow"]
        OP5["OP-05: SAP S/4HANA Schema Evolution<br>Handling Parallel Coexistence during Enterprise Migration"]
    end

    OP1 -.-> SPRINT2_POINTS
    OP2 -.-> SPRINT2_POINTS
    OP3 -.-> SPRINT2_POINTS
```

### Detailed Open Point Descriptions

#### 1. OP-01: Shared Services & Network Hub Migration ([AB#54709](https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_workitems/edit/54709))
- **Current State**: In Sprint 1, WIF (`ado-pool`), runner SAs (`sa-ado-*`), and the runner VM (`STRY0011802`) were placed inside `ssg-prj-agent-apps-prod` to bootstrap delivery rapidly.
- **Resolution Plan**: Migrate shared identity and CI/CD runners into `ssg-prj-shared-services-prod` and core networking into `ssg-prj-network-hub-prod`, establishing clean hub-and-spoke isolation.

#### 2. OP-02: Google Groups Hierarchy & Lifecycle Automation ([AB#54690](https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_workitems/edit/54690))
- **Current State**: Group names are defined conceptually, but membership synchronization with SGB IT Active Directory / Entra ID requires formal onboarding protocols.
- **Resolution Plan**: Align on automated user provisioning via Google Cloud Identity and document approval lifecycles with Oliver Annau (WS6 Lead).

#### 3. OP-03: Cloud Run Deployment Template for Agents & MCP ([AB#54693](https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_workitems/edit/54693))
- **Current State**: Terraform pipelines are standardized in `sgb-dp-pipeline-templates`, but application container build/deploy stages for Cloud Run services in `sgb-dp-agents` and `sgb-dp-mcp` are still authoring custom steps.
- **Resolution Plan**: Create the centralized `pipelines/mcp-delivery.yml` template (same shape as `pipelines/agent-delivery.yml`) with multi-stage non-root (`UID 65532`) enforcement, container vulnerability scanning, digest promotion, `/healthz` smoke test and revision rollback (§8.6.4).

#### 4. OP-04: Cloud Composer (Airflow) Triggers (OP-06)
- **Current State**: Deferred in favor of serverless Cloud Run Jobs.
- **Trigger Conditions for Adoption**:
  - Upstream data sources exceed 4 heterogeneous systems requiring complex inter-job DAG dependencies.
  - Required orchestration workflows involve non-HTTP event streaming or extensive dynamic task generation.
