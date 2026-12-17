---
type: ArchitectureChapter
title: "04. Solution Strategy"
---

# 04. Solution Strategy

## 4.1 Fundamental Architectural Decisions

The solution strategy reconciles the technical greenfield baseline of SGB-SMIT with stringent enterprise security, compliance, and maintainability requirements. Every core architectural decision directly maps to a primary quality goal:

```mermaid
flowchart TD
    QG1["QG-1: Operational Simplicity<br>& Maintainability"] --> D1["ADR-001 / ADR-002 / ADR-010: Google-Native Serverless<br>(Cloud Run v2, BigQuery, Dataform, Agent Engine)"]
    QG2["QG-2: Strict EU Data Residency<br>& Legal Compliance"] --> D2["4-Location EU Residency Matrix<br>(EU, europe-west1, europe-west3, europe-west4)"]
    QG3["QG-3: Zero-Trust Security<br>& Confidentiality"] --> D3["ADR-006 / ADR-014 / ADR-016: 5-Layer Cortex V7 Medallion,<br>Policy Tags, Group IAM & Delegated User OAuth"]
    QG4["QG-4: Deterministic Automation<br>& Keyless CI/CD"] --> D4["ADR-008 / ADR-017: Central Templates (v1.7.0+),<br>WIF, 3-Pillar Evals & PR Review Agent"]
    QG5["QG-5: Auditability & Lineage"] --> D5["Google Knowledge Catalog (Dataplex)<br>& LeanIX / ServiceNow Integration"]
```

---

## 4.2 Trade-Off Evaluations & Solution Concepts

### 1. Google-Native Managed Stack vs. Best-of-Breed Multi-Vendor (ADR-001)
- **Decision**: Adopt Google Cloud Storage, BigQuery, Dataform, and Google Knowledge Catalog. Reject Snowflake, Databricks, dbt Cloud, and Fivetran.
- **Rationale**: An incoming internal team cannot absorb the overhead of cross-cloud network interconnects, multi-vendor contract upkeep, divergent IAM setups, and separate billing accounts. A single-vendor GCP platform ensures single-pane-of-glass governance and straightforward FinOps.

### 2. Serverless Batch Execution vs. Continuous Cluster Infrastructure (ADR-002)
- **Decision**: Execute scheduled Python extractors using containerized Cloud Run Jobs orchestrated by Cloud Scheduler. Reject Kubernetes (GKE) and defer Cloud Composer (Airflow).
- **Rationale**: Batch extracts from SAP run intermittently. Running dedicated GKE nodes or Composer environments introduces hundreds of euros in monthly idle compute and requires ongoing node pool maintenance, OS patching, and control-plane version upgrades. Cloud Run Jobs scale completely to zero between runs.

### 3. Native Dataform Transformation vs. External Runner Orchestration (ADR-003)
- **Decision**: Implement all SQL transformation, table materialization, and data quality checks using Google Cloud Dataform with SQLX.
- **Rationale**: Dataform executes directly inside the BigQuery engine via Google's managed serverless infrastructure. It eliminates the need for maintaining self-hosted dbt runners, Python virtual environments, and database connection profiles.

### 4. BigQuery Authorized Serving Views vs. API Gateway Middleware (ADR-006)
- **Decision**: Direct consumption via BigQuery Authorized Serving Views combined with Dataplex column-level policy tags. Exclude heavy enterprise API gateways like Apigee.
- **Rationale**: SGB-SMIT does not operate an API gateway team or service mesh. Authorized Views enforce row-level security and column masking natively at the query compilation layer, preventing unauthorized access to raw and staging data without intermediate API hops.

### 5. Centralized CI/CD Templates & Inverted Template Pattern (ADR-008, STRY0011747)
- **Decision**: Centralize all pipeline orchestration logic in `sgb-dp-pipeline-templates` using the Azure DevOps inverted template pattern (`extends: template: pipelines/terraform.yml@templates`).
- **Rationale**: Prevents code duplication and configuration drift across repositories. Consuming repositories supply fewer than 20 lines of declarative YAML parameters, while the central template strictly enforces stage progression, code formatting, `tflint`, Checkov SAST, and Gitleaks scanning.

### 6. Keyless Workload Identity Federation (WIF) vs. Static Service Account Keys (ADR-008, STRY0011748)
- **Decision**: Eliminate all static service account JSON keyfiles. Authenticate Azure DevOps pipelines via ephemeral OpenID Connect (OIDC) tokens exchanged with GCP Workload Identity Pools (`ado-pool`).
- **Rationale**: Eliminates the danger of static credential leakage in code or logs, prevents token harvesting, and completely eliminates administrative key rotation overhead.

### 7. Dynamic GCS Backend & Remote State Decoupling (ADR-008, STRY0011749)
- **Decision**: Terraform configurations declare an empty `backend "gcs" {}` block. The pipeline dynamically injects bucket names and state prefixes at initialization via `-backend-config` flags.
- **Rationale**: Decouples application code from environment infrastructure, ensuring identical code can be promoted seamlessly from development to production without hardcoded bucket configurations.

### 8. Self-Hosted VM Runner & Agent Pool Topology (STRY0011751, STRY0011802)
- **Decision**: Establish dedicated Azure DevOps Agent Pools backed by a self-hosted GCP Compute Engine runner VM anchored inside the GCP private network for internal network access, complemented by ephemeral Microsoft-hosted agents (`ubuntu-26.04`) for standard tasks.
- **Rationale**: Self-hosted runners allow pipeline jobs to access internal GCP VPC resources, private endpoints, and on-premises networks directly, while maintaining strict isolation through dedicated runner service accounts (`sa-ado-*`).

### 9. Decoupled Agent Monorepo & MCP Tool Server Delivery (ADR-010)
- **Decision**: Separate pro-code ADK agents (`sgb-dp-agents`, deployed to Vertex AI Agent Engine) from shared FastMCP tool servers (`sgb-dp-mcp`, deployed to Cloud Run v2 Services), governed by declarative `agent.yaml` and `mcp.yaml` manifests and split `roles/run.invoker` IAM ownership (ADR-018).
- **Rationale**: Decouples independent release cadences, prevents Terraform IAM state collisions between shared tool servers and multiple consuming agents, and allows FastMCP services to scale to zero independently of Reasoning Engine runtimes.

### 10. Named-User Gemini Enterprise Sharing & Delegated User OAuth (ADR-014, ADR-016)
- **Decision**: Govern Gemini Enterprise agent listing visibility declaratively via corporate named-user entitlements (ADR-014) while enforcing human-in-the-loop Google OAuth 2.0 delegation (`sgb-ge-user-auth`, `user_authorization: true`) for all MCP-consuming agents, with `ADK_LOCAL_DEV=1` dual-path WIF authentication reserved strictly for CI evaluation runs (ADR-016).
- **Rationale**: Eliminates ambient service-account data access on end-user queries, ensures BigQuery and downstream tools enforce the caller's own identity, and reconciles Gemini Enterprise's current lack of native group-based listing filters with strict corporate identity boundaries.

### 11. Autonomous Quality Gates — Three-Pillar Eval Scorecard (ADR-017) & Two-Axis PR Review Agent
- **Decision**: Enforce automated multi-turn agent evaluation via a unified `.evalset.json` suite scored by EU-only Gemini judges against GCS baselines (Three-Pillar Eval Scorecard, [ADR-017](../03-decisions/ADR-017-agent-evaluation-standard-full-eval-cases-and-metric-suite.md)), complemented by an autonomous Two-Axis PR Review Agent (`standards_reviewer` and `spec_reviewer`; formal ADR tracked separately in `AB#56338`) prior to 1-peer human four-eyes approval.
- **Rationale**: Catches prompt regressions, tool-trajectory drift, Terraform/IAM guardrail violations, and Azure DevOps specification gaps deterministically before merge without requiring bespoke per-agent scoring harnesses.

### 12. Per-Environment PR Review Modes & Branch Promotion Topology (ADR-023, AB#56503, AB#57098)
- **Decision**: Adopt a `working branch → develop → main` promotion model for shared dual-environment workload repositories (`sgb-dp-mcp`, `sgb-dp-data-integrations`, `sgb-dp-data-modelling`), a trunk-based `working branch → main` flow (`useDevelopBranch: false`, `autoDeployProdOnMain: true`, `prodReviewMode: 'advisory'`) for isolated single-agent branches in `sgb-dp-agents` (`AB#57098`), and `main`-only (`mandatory`) for platform infrastructure (`sgb-dp-platform`, `enableDev: false`) and central pipeline templates (`sgb-dp-pipeline-templates`).
- **Rationale**: Under strict automated PR review enforcement (`CLEAR_FAIL`), human reviewers were previously blocked from shipping agreed temporary compromises in development. On `sgb-dp-agents`, opening or updating any PR into `main` runs deterministic gates plus `advisory` AI review and immediately deploys the changed agent to `dev` (`[DEV]` Gemini Enterprise app), while merging into `main` promotes directly to gated `prod` (`agentic-apps-prod` 4-eyes approval). On shared schema/service repositories (`sgb-dp-mcp`, `sgb-dp-data-*`), the two-tier `develop → main` flow enforces mandatory standards (`NoFastForward` merges) before production.

---

## 4.3 5-Layer Cortex V7 Medallion Progression & Unified Modeling

The data architecture enforces a strict **5-layer Cortex V7 medallion progression** implemented in the unified Dataform repository **`sgb-dp-data-modelling`** (`sgb-data-model`, hosted in `europe-west3` targeting BigQuery `EU`):

```mermaid
flowchart LR
    subgraph PLATFORM_TERRITORY["Platform-Managed Ingestion & Foundation (sgb-dp-data-integrations + sgb-dp-data-modelling)"]
        PRE["1. Prelanding<br>(prelanding_sap)<br>dlt Watermarks & Staging"]
        LANDING["2. Landing<br>(landing_sap)<br>Raw Cortex V7 CDC Tables"]
        STAGING["3. Staging<br>(staging + staging_assertions)<br>Cleansed, Typed, Asserted"]
    end

    subgraph DOMAIN_TERRITORY["Analytical Marts (Unified sgb-data-model; Per-Domain Repo Split as Future Scale-Out Trigger)"]
        MART["4. Analytical Marts<br>(mart / mart_controlling, mart_scm, mart_sop)<br>Conformed Dimensions & Domain Facts"]
    end

    subgraph SERVING_TERRITORY["Governed Serving Layer"]
        SERV["5. Authorized Serving Views<br>(serving_*)<br>Policy Tags & Column Masking"]
    end

    PRE -->|dlt CDC Load| LANDING
    LANDING -->|Dataform Cleanse| STAGING
    STAGING -->|Dataform Model| MART
    MART --> SERV
```

1. **Unified Repository with Domain Scale-Out Path**: Keeping all five layers in `sgb-dp-data-modelling` (`sgb-data-model`) minimizes operational overhead for the initial internal team. Splitting Controlling, SCM, and S&OP into dedicated per-domain Dataform repositories is positioned as an explicit future scale-out trigger once dedicated domain data engineers are onboarded (see [Chapter 10](10_quality_requirements_and_open_points.md)).
2. **Serving & Governance Isolation**: End consumers, Looker Studio dashboards, and Gemini Enterprise agents never query physical tables (`prelanding_sap`, `landing_sap`, `staging`, `mart`). Access routes through Authorized Views in `serving` (governed by `00_governance` `SESSION_USER()` RLS and Dataplex policy tags) and thin site projections in `05_application` (`app_regensburg_controlling`, `app_nijmegen_controlling`) alongside Cortex V7 models ([ADR-026](../03-decisions/ADR-026-dataform-governance-application-layers-and-cortex-v7.md)).
