---
type: ArchitectureChapter
title: "01. Introduction and Goals"
---

# 01. Introduction and Goals

## 1.1 Requirements Overview

The SGB-SMIT Group is modernizing its enterprise data analytics to support executive decision-making, operational transparency, and agentic AI workflows. The organization starts from a greenfield baseline: no prior cloud data warehouse existed, operational reporting was decentralized across disparate on-premises SAP instances, and an internal data team is currently being recruited under Dr. René Külheim.

The platform must satisfy four foundational business requirements:
1. **Accelerated Controlling & Financial Insight**: Enable automated extraction and consolidation of financial metrics (e.g., product margin calculations, manufacturing variance, and overhead allocations) from SAP Datasphere and SAP ECC / S/4HANA systems across European manufacturing facilities.
2. **End-to-End Supply Chain Management (SCM) & Production / S&OP Visibility**: Deliver a governed Sales and Operations Planning (S&OP) data product that aligns order intake, production capacity, component inventory, and shipment forecasting.
3. **Conversational Enterprise AI & Domain Workflow Agents (Gemini Enterprise)**: Enable business stakeholders to query analytical data products and execute document-centric workflows via Google Gemini Enterprise—including flagship pro-code agents for Legal Contract Analysis (`sgb_contract_agent`) and Sales Order Confirmation (`sgb_order_confirmation_agent`)—strictly adhering to delegated user OAuth, role-based access control, and confidentiality policies.
4. **Autonomous Operational Governance**: Provide an intuitive, low-maintenance operational framework that the incoming internal data team can own, operate, and extend without long-term external dependencies.

---

## 1.2 Quality Goals

The platform architecture is prioritized according to the following quality goals, defined in order of architectural precedence:

| Priority | Quality Goal | Scenario / Target Metric | Core Architectural Mechanism |
| :---: | :--- | :--- | :--- |
| **1** | **Operational Simplicity & Maintainability** | The internal team must operate, patch, and deploy platform components with minimal operational overhead. Zero unmanaged VM fleets or container orchestration clusters. | 100% Google-native managed services: BigQuery, Dataform, Cloud Run v2 Jobs & Services, Vertex AI Agent Engine, Cloud Scheduler, and Secret Manager (ADR-001, ADR-002, ADR-010). |
| **2** | **Strict EU Data Residency & Legal Compliance** | 100% of customer, financial, and operational data must remain within the European Union. Zero data processing in US or third-party cloud jurisdictions. | 4-location EU residency model: BigQuery datasets/connections and Vertex AI/Discovery Engine endpoints in `EU` multi-region; Hub VPC, GCS, Agent Engine, FastMCP Cloud Run v2, and Agent Gateway in `europe-west1`; Data Integrations Cloud Run Jobs, Artifact Registry (`data-integrations`), and Dataform (`sgb-data-model`) in `europe-west3`; SAP Datasphere PSC Network Attachment and static Cloud NAT in `europe-west4` (ADR-019). |
| **3** | **Zero-Trust Security & Confidentiality** | Clear separation between platform infrastructure and domain marts. Sensitive commercial data (unit margins, purchase prices) must be masked from unauthorized staff. | Dataplex Universal Catalog Policy Tags (`Public`, `Internal`, `Confidential`, `Restricted`), BigQuery Authorized Serving Views, Two-Tier Google Workspace Group IAM (ADR-006), named-user Gemini Enterprise sharing (ADR-014), and delegated user OAuth (ADR-016). |
| **4** | **Deterministic CI/CD & Keyless Automation** | All infrastructure and application artifacts deployed via automated pipelines with zero static credentials stored in repositories or pipeline engines. | Azure DevOps central pipeline templates (`sgb-dp-pipeline-templates` `v1.5.3`+ on `ubuntu-26.04`), Workload Identity Federation (WIF) via OIDC, Checkov/Gitleaks/tflint security gating (ADR-008), and autonomous quality gates (ADR-017, Two-Axis PR Review Agent). |
| **5** | **Auditability & Enterprise Traceability** | Every data product, view, and pipeline must have full technical and operational lineage traceable to enterprise architecture and change control. | Registration in LeanIX EAM, technical data lineage in Google Knowledge Catalog (Dataplex), and alignment with ServiceNow IT change processes. |

---

## 1.3 Stakeholders

The platform serves both technical delivery teams and corporate business stakeholders:

| Stakeholder Role | Name / Group | Concerns and Expectations |
| :--- | :--- | :--- |
| **Head of Enterprise Data** | Dr. René Külheim | Platform sustainability, total cost of ownership (FinOps), ease of internal handover, team enablement, and architectural simplicity. |
| **Platform Governance Lead** | Oliver Annau | Access governance, compliance with corporate data protection policies, Google Cloud Identity group synchronization, and least-privilege enforcement. |
| **Platform & Cloud Architect** | Emerson Navarro | arc42 architectural integrity, Google Cloud landing zone design, CI/CD pipeline standardization (WIF), and Terraform automation. |
| **Agent & AI Engineers** | Daniel Rauser / Omar Safi | ADK agent integration (`sgb_contract_agent`, `sgb_order_confirmation_agent`), Gemini Enterprise app listings, Agent Gateway networking, and FastMCP tool integration. |
| **Data Engineers & Modelers** | Data Engineering Team | Dataform SQLX pipeline development (`sgb-dp-data-modelling`), SAP Datasphere `dlt` ingestion schedules, schema evolution, and BigQuery table partition strategies. |
| **Controlling, SCM, Production & Legal Business Users** | SGB Business Analysts & Legal Counsel | Accurate, timely operational metrics, natural language chat and document workflows via Gemini Enterprise, and self-service Looker Studio dashboards. |
| **Enterprise Architecture & Security** | SGB IT Security & EAM | Compliance with ISO/IEC standards, ServiceNow change tracking, LeanIX data cataloging, and absence of static service account keys. |
