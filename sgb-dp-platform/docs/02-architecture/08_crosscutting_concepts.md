---
type: ArchitectureChapter
title: "08. Crosscutting Concepts"
---

# 08. Crosscutting Concepts

## 8.1 Medallion Data Architecture Standards

The platform implements a **5-layer Cortex V7 medallion progression** inside BigQuery (`EU`), combining `dlt` CDC ingestion (`sgb-dp-data-integrations`, `europe-west3`) with Dataform SQLX transformations in the unified `sgb-dp-data-modelling` (`sgb-data-model`, `europe-west3`) repository (see [Chapter 04 §4.3](04_solution_strategy.md#43-5-layer-cortex-v7-medallion-progression--unified-modeling) and [Chapter 12](../01-overview/glossary.md)):

```mermaid
flowchart LR
    P["1. Prelanding<br>(prelanding_*)<br>• dlt watermarks & load state<br>• Ingestion staging tables<br>• Cloud Run v2 Jobs (ew3)"]
    --> L["2. Landing<br>(landing_*)<br>• Raw Cortex V7 CDC tables<br>• Original source field names<br>• Replayable audit trail"]
    --> S["3. Staging<br>(staging + staging_assertions)<br>• snake_case naming<br>• Explicit type casting<br>• Automated SQLX assertions"]
    --> M["4. Domain Marts<br>(mart / mart_*)<br>• Conformed dimensions<br>• Domain fact & KPI tables<br>• Policy tags applied"]
    --> V["5. Serving Layer<br>(serving_*)<br>• Authorized SQL Views<br>• Column-level masking active<br>• Row-level access filters<br>• Direct table access blocked"]
```

1. **Prelanding Layer (`prelanding_<source>`, e.g., `prelanding_sap`)**:
   - Stores operational `dlt` watermarks, load metadata, and staging payloads produced by Cloud Run v2 Jobs (`job-sap-datasphere-dlt-ingest` in `europe-west3`).
   - Strictly platform-owned; never exposed to downstream analytical consumers.
2. **Landing Layer (`landing_<source>`, e.g., `landing_sap`)**:
   - Raw Cortex V7 CDC tables in BigQuery (`EU`) loaded idempotently by `dlt` (and GCS load jobs where applicable).
   - Preserves source column names, raw types, and formatting for auditability and deterministic replay.
3. **Staging Layer (`staging` and `staging_assertions`)**:
   - Cleaned, normalized, and typed via Dataform SQLX models in `sgb-dp-data-modelling` (`sgb-data-model`).
   - Renames cryptic German SAP technical abbreviations (e.g., `MATNR`, `WERKS`) to standardized English `snake_case` (e.g., `material_id`, `plant_id`).
   - Executes automated primary key uniqueness, non-null, and referential assertions (`staging_assertions`); failed assertions halt downstream publication.
4. **Domain Marts (`mart` / `mart_shared`, `mart_controlling`, `mart_scm`, `mart_sop`)**:
   - Models domain entities into conformed dimensions (`mart_shared`) and Kimball star/snowflake business facts and aggregated metrics (`mart_controlling`, `mart_scm`, `mart_sop`) with Dataplex policy tags applied.
   - Maintained in the unified `sgb-data-model` repository initially, with per-domain Dataform repository separation positioned as an explicit future scale-out trigger.
5. **Authorized Serving Layer (`serving_<domain>`)**:
   - BigQuery Authorized Views that allow consumers (Looker Studio, Gemini Enterprise agents via FastMCP) to query curated data without possessing underlying table read permissions.
   - Masks sensitive columns dynamically via Dataplex Universal Catalog Policy Tags based on caller identity.
   - *(Thin company/domain consumption datasets `app_<company>_<site>_<domain>` expose Authorized Views strictly downstream of `serving`.)*

---

## 8.2 Security, Identity & Governance

### Identity & Group-Based Access Control
- **Zero Individual Grants on GCP Project & Dataset IAM**: Direct IAM grants to individual email addresses (`user:...`) are strictly prohibited for infrastructure, projects, and dataset access. All infrastructure and data-platform IAM bindings must target Google Cloud Identity Groups (`grp-sgb-*@sgb-smit.group`), while Cloud Run v2 MCP service invocations (`roles/run.invoker`) are bound to per-engine WIF `principal://.../reasoningEngines/<id>` identities, project service agents (`gcp-sa-discoveryengine`, `gcp-sa-aiplatform-re`), and CI pipeline service accounts (`sa-ado-agents-{dev,prod}`) per [ADR-018](../03-decisions/ADR-018-agent-identity-gateway-mcp-iam.md). All group members must hold corporate `@sgb-smit.group` identities. Application-level agent entitlements — Gemini Enterprise agent listings (`environments.<env>.<slot>.listing_users`), BigQuery feedback row access (`feedback_readers` on `agent_feedback.sgb_agent_feedback` per [ADR-011](../03-decisions/ADR-011-standard-agent-feedback-and-telemetry.md) §4), and downstream MCP server entitlements (`entitlements.visibility.allowed_users` checked by `mcp_check.py` Gate 1b) — are the sole documented exception and use declarative named `@sgb-smit.group` users per [ADR-014](../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md).
- **Standard Platform Groups**:
  - `grp-sgb-platform-engineers@sgb-smit.group`: Full infrastructure troubleshooting, pipeline operations, Cloud Hub / App Optimize / Cloud Run cost & utilization telemetry, and metadata/log inspection across `host`, `dev`, and `prod`.
  - `grp-sgb-data-engineers@sgb-smit.group`: Dataform modeling in `ssg-prj-data-dev` (`roles/dataform.editor` + `sa-dataform-runner` impersonation) and read-only dataset/workflow inspection in `ssg-prj-data-prod`.
  - `grp-sgb-data-analysts@sgb-smit.group`: Query execution and read-only access to curated `mart` / Authorized Serving Views (`serving_*`); blocked from raw `prelanding_*`, `landing_*`, and `staging` tables in production.
  - `grp-sgb-agent-developers@sgb-smit.group`: Agent prompt, runtime, and MCP tool development in `ssg-prj-agents-dev`.
  - `grp-sgb-gemini-enterprise-users@sgb-smit.group`: End-user workplace access to Gemini Enterprise in `ssg-prj-agent-apps-prod`.
- **Two-Tier IAM Repository Ownership Split**:
  1. **Central Identity Control Plane (`sgb-dp-platform/infra/iam_groups.tf` & `prod.tfvars`)**: Because Google Cloud Identity Groups exist once at the **Organization / Directory level (`customers/C01hjkk6r`)** rather than inside individual GCP projects, all `google_cloud_identity_group` and `google_cloud_identity_group_membership` resources (`owners` and `members`) are provisioned and maintained centrally in `sgb-dp-platform`.
  2. **Workload Resource IAM (`sgb-dp-data-modelling`, `sgb-dp-agents`, `sgb-dp-mcp`)**: Workload repositories **never** create Cloud Identity groups or duplicate user email lists in their `dev.tfvars` / `prod.tfvars`. Instead, their `infra/` configurations reference the existing group email (`group:grp-sgb-*@sgb-smit.group`) to attach environment-specific `google_project_iam_member`, `google_bigquery_dataset_iam_member`, and `google_service_account_iam_member` bindings on their respective `dev` and `prod` projects.
  - See [Platform Identity, Group Taxonomy, and Access Control Architecture](concepts/access-control.md) for the complete cross-environment access matrix and membership lifecycle.

### Four-Tier Data Classification Taxonomy
All data elements are categorized into four confidentiality tiers:

| Classification | Definition & Examples | Protection Mechanism |
| :--- | :--- | :--- |
| **Public** | Information approved for public disclosure (none in Phase 1). | Standard dataset read access. |
| **Internal** | General operational data: material groups, factory schedules, order delivery dates. | Standard BigQuery `roles/bigquery.dataViewer` on serving views. |
| **Confidential** | Commercially sensitive operational data: customer revenues, total order volumes, supplier lead times. | Authorized Views, restricted group access, and audit logging. |
| **Restricted** | High-risk financial or personal data: unit purchase prices, individual profit margins, employee personal data. | **Dataplex Universal Catalog Policy Tags** requiring `roles/datacatalog.categoryFineGrainedReader`. Masked via hash or null-out for unauthorized users. |

---

## 8.3 CI/CD & Delivery Standards (ADR-008, ADR-023)

Platform deployments adhere to a centralized CI/CD model governed by `sgb-dp-pipeline-templates` (ADR-008), combined with a two-tier branch promotion model and per-environment automated PR review modes (ADR-023 / `AB#56503`):

```mermaid
flowchart TD
    subgraph AGENTS["Trunk-Based Agent Repository (sgb-dp-agents — AB#57098)"]
        WB_AG["Working Branch<br>(feat/*, dept/agent/*)"] -->|PR to main| PR_AG["PR Validation (main)<br>• prodReviewMode: advisory<br>• CheckAndTest + Auto Dev Preview<br>(agentic-apps-dev + [DEV] GE app, infra plan)"]
        PR_AG -->|Squash Merge| PROD_AG["Merged to main<br>• SyncDevInfra (apply dev infra & IAM)<br>• 4-Eyes Approval Gate (agentic-apps-prod)<br>• Direct deploy to prod"]
    end

    subgraph DUAL["Dual-Branch Workload Repositories (sgb-dp-mcp, sgb-dp-data-*)"]
        WB["Working Branch<br>(feat/*, fix/*, chore/*)"] -->|PR to develop| PR_DEV["PR Validation (develop)<br>• devReviewMode: advisory<br>• Stage 0 Checks & MCP Dev Preview<br>• Thread-resolution override audit"]
        PR_DEV -->|Squash Merge| DEV_MERGE["Merged to develop<br>• Auto-deploy to dev environment<br>(platform-infra-dev / agentic-apps-dev)"]
        DEV_MERGE -->|Promotion PR| PR_PROD["Promotion PR (develop -> main)<br>• prodReviewMode: mandatory<br>• Blocks on CLEAR_FAIL<br>• NoFastForward merge"]
        PR_PROD -->|NoFastForward Merge| PROD_MERGE["Merged to main<br>• 4-Eyes Manual Approval Gate<br>• Authoritative deploy to prod<br>(platform-infra-prod / agentic-apps-prod)"]
    end

    subgraph SINGLE["Single-Environment Repositories (sgb-dp-platform, sgb-dp-pipeline-templates)"]
        WB_PLAT["Working Branch<br>(feat/*, fix/*, chore/*)"] -->|PR to main| PR_PLAT["PR Validation (main)<br>• prodReviewMode: mandatory<br>• Stage 0 Checks & Prod Preview"]
        PR_PLAT -->|Squash / Merge| PLAT_MERGE["Merged to main<br>• 4-Eyes Manual Approval Gate<br>• Direct deploy to prod (platform-infra-prod)"]
    end
```

### 8.3.1 Dynamic Remote State Management
To prevent hardcoding infrastructure storage across multiple environments, consumer repositories define their Terraform backend as an empty block:

```hcl
# infra/terraform.tf
terraform {
  required_version = ">= 1.5.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 5.0.0"
    }
  }

  backend "gcs" {}
}
```

During pipeline execution, the shared template resolves environment-specific parameters and executes `terraform init` with command-line overrides:

```bash
terraform init \
  -backend-config="bucket=${GCS_BUCKET}" \
  -backend-config="prefix=${GCS_PREFIX}" \
  -input=false \
  -reconfigure
```

### 8.3.2 Consumer Integration Scenarios (`extends: template`)

Pipeline configurations pin centralized templates from `sgb-dp-pipeline-templates` (using immutable git tags, from `v1.7.0`, e.g. `refs/tags/v1.7.0`) and declare environment-specific review modes and branch promotion parameters:

#### Scenario A: Trunk-Based Dual-Environment Agent Repository (`sgb-dp-agents` — `.azuredevops/azure-pipelines.yml`, `AB#57098`)
```yaml
# .azuredevops/azure-pipelines.yml
# Pull Request validation on main is configured via Azure DevOps Build Validation Policy.
# (Azure Repos ignores YAML `pr:` blocks).
trigger:
  branches:
    include:
      - main
  paths:
    include:
      - agents/**
      - libs/**
      - .azuredevops/**
      - .agents/**

resources:
  repositories:
    - repository: templates
      type: git
      name: SGBSMIT Agentic Data and AI Platform/sgb-dp-pipeline-templates
      ref: refs/tags/v1.10.0

extends:
  template: pipelines/agent-delivery.yml@templates
  parameters:
    useDevelopBranch: false
    autoDeployProdOnMain: true
    prodReviewMode: "advisory"
    devVariableGroup: "vg-gcp-agents-dev"
    prodVariableGroup: "vg-gcp-agents-prod"
```
> **Note**: Multi-branch workload repositories (`sgb-dp-mcp`, `sgb-dp-data-integrations`, `sgb-dp-data-modelling`) use `useDevelopBranch: true`, `devBranch: "develop"`, `devReviewMode: "advisory"`, and `prodReviewMode: "mandatory"` (triggered on `develop` and `main`).

#### Scenario B: Single-Environment / Core Platform (`sgb-dp-platform`)
```yaml
# .azuredevops/azure-pipelines.yml
# Pull Request validation on main is configured via Azure DevOps Build Validation Policy #871.
# (Azure Repos ignores YAML `pr:` blocks).
trigger:
  branches:
    include:
      - main
  paths:
    include:
      - infra/**
      - .azuredevops/**
      - .agents/**

resources:
  repositories:
    - repository: templates
      type: git
      name: SGBSMIT Agentic Data and AI Platform/sgb-dp-pipeline-templates
      ref: refs/tags/v1.7.0

extends:
  template: pipelines/terraform.yml@templates
  parameters:
    workingDirectory: "infra"
    enableDev: false
    useDevelopBranch: false
    prodReviewMode: "mandatory"
    prodGcsBucket: "ssg-tf-state-platform-prod"
    prodGcsPrefix: "platform-prod"
    prodVariableGroup: "vg-gcp-platform-prod"
```

### 8.3.3 Automated PR Review Governance, Modes & Branch Promotion Topology (ADR-023, AB#56503)

To balance rapid developer velocity with non-negotiable production compliance, the platform implements per-environment automated PR review modes (`off`, `advisory`, `mandatory`) coupled with a structured branch promotion topology across repositories:

#### 1. Repository Classification & Topology Matrix

| Repository | Scope & Role | Branch Promotion Topology | `useDevelopBranch` | `devReviewMode` | `prodReviewMode` | Promotion Merge Strategy |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **`sgb-dp-agents`** | Pro-Code Agent runtimes, manifests, eval suites (`AB#57098`) | `working branch → main` (`autoDeployProdOnMain: true`: PR deploys `dev`, merge deploys gated `prod`) | `false` | N/A | `advisory` | Squash |
| **`sgb-dp-mcp`** | FastMCP Cloud Run server fleet | `working branch → develop → main` | `true` | `advisory` | `mandatory` | `NoFastForward` (`--no-ff`) |
| **`sgb-dp-data-integrations`** | Batch extractors, Cloud Run Jobs, Cloud Scheduler | `working branch → develop → main` | `true` | `advisory` | `mandatory` | `NoFastForward` (`--no-ff`) |
| **`sgb-dp-data-modelling`** | Medallion Dataform models, SQLX assertions | `working branch → develop → main` | `true` | `advisory` | `mandatory` | `NoFastForward` (`--no-ff`) |
| **`sgb-dp-platform`** | Central networking, WIF, Cloud Identity groups | `working branch → main` (`enableDev: false`) | `false` | N/A | `mandatory` | Squash / Rebase |
| **`sgb-dp-pipeline-templates`** | Central CI/CD templates, scripts, linting tools | `working branch → main` (Git Tags `vX.Y.Z`) | `false` | N/A | `mandatory` | Squash / Rebase |

#### 2. Review Mode Semantics

Each target environment evaluates PR Review Agent checks according to one of three explicit modes:

- **`off`**:
  - The automated PR Review Agent execution is skipped entirely ($0 AI token cost, zero WIF authentication overhead).
  - Emits the pipeline status `SKIPPED_OFF` and allows PR validation builds to pass immediately.
  - Used during intensive repository restructuring, framework upgrades, or greenfield bootstrapping.
- **`advisory`** (default for development):
  - Executes the automated two-axis review agent (standards review against platform architecture rules and spec review against linked Azure DevOps work items `AB#<id>`).
  - Posts actionable findings, markdown status tables, and severity badges directly into PR comment threads.
  - **Never fails the PR pipeline build** (`exit 0`). Human reviewers retain the authority to merge temporary pragmatic trade-offs without pipeline blockers.
- **`mandatory`** (default for production):
  - Strictly enforces repository standards, EU data residency invariants, zero-individual-IAM policies, and work-item specifications.
  - Any blocking defect or unsatisfied acceptance criterion producing a `CLEAR_FAIL` verdict exits non-zero and **fails the PR validation build**, preventing merge.
  - Enforced on all promotion PRs (`develop → main` or emergency `hotfix/* → main`) to ensure any temporary deviations accepted during development are remediated before reaching production.

#### 3. Advisory Human Override Audit Trail
When engineering teams agree on a temporary compromise during development (e.g. shipping an interim mock or single-currency calculation while awaiting upstream SAP table replication), human reviewers can override advisory agent findings:
- The overriding reviewer **must resolve the agent's PR comment thread with a concise one-line rationale** (e.g. `Overridden: Approved interim mock per AB#56503; production SAP interface tracked in AB#56510`).
- The reviewer then casts their standard approval vote in Azure Repos.
- This creates an immutable audit trail directly inside Azure DevOps pull request history without requiring pipeline re-runs, policy bypass permissions, or administrative tickets.

#### 4. Pre-Merge Dev Preview Deployments (`sgb-dp-agents` Auto-Deploy vs `sgb-dp-mcp` `ManualValidation@1`)
Pre-merge `dev` preview deployments deploy reasoning engines or containerized MCP services during PR validation to allow live end-to-end testing prior to merge:
- **`sgb-dp-agents` (`AB#57098`, Trunk-Based Auto-Deploy)**: Every open or updated Pull Request (Draft or Active) targeting `main` with a deployable agent change (`HasDeployableChange == 'true'`) runs `CheckAndTest` (with Antigravity PR Review in non-blocking `advisory` mode) and **automatically deploys the changed agent to `dev`** (`ssg-prj-agents-dev` + `[DEV]` Gemini Enterprise app, running `terraform plan` on `agents/<name>/infra/`) with zero `ManualValidation@1` pauses (skipping superseded PR commits). Merging into `main` runs `SyncDevInfra` (applying per-agent `dev` Terraform and reconciling engine IAM) followed by gated `prod` deployment (`agentic-apps-prod` 4-eyes approval).
- **`sgb-dp-mcp` (`NeedsHumanDevDeployConfirm` → `ManualValidation@1`)**: On a `CLEAR_PASS` agent verdict or when `devReviewMode: off`, the preview deployment on `PR → develop` executes automatically; when `devReviewMode: advisory` produces a `CLEAR_FAIL` or scoped `AMBIGUOUS_ESCALATE_HUMAN`, the pipeline pauses at an interactive Azure DevOps `ManualValidation@1` task while keeping the overall PR validation check green.

#### 5. Promotion Merges via `NoFastForward`
All `develop → main` promotion pull requests must be merged using the **`NoFastForward`** (`--no-ff`) merge strategy. This preserves explicit merge commits in git history, advancing `git merge-base origin/main HEAD` deterministically so that subsequent promotion reviews evaluate only changes introduced since the previous release.

---

### 8.3.4 Security Guardrails & Operational Troubleshooting Playbook
1. **Checkov SAST & Plan Verification**: Executes during `Stage 0` on raw HCL code and re-executes during `Stage 4` against the converted binary plan JSON (`terraform show -json tfplan-prod > tfplan.json`).
2. **Artifact Immutability & Retry Safety**: Plan files are staged under unique attempt keys (`tfplan-{env}-attempt-$(System.StageAttempt)`), preventing stale plan replay.
3. **Troubleshooting Common CI/CD Failures**:
   - **`WIF Provider returned 403 Forbidden`**: Verify that the Azure DevOps pipeline name matches the `pipelines` subject list in `sgb-dp-platform/infra/locals.tf` for the target runner Service Account.
   - **`Terraform state lock acquisition failure`**: Confirm no active pipelines are running, retrieve the Lock Info ID from the pipeline log, and execute `terraform force-unlock <LOCK-ID>`.
   - **`Checkov scan failed with CKV_GCP_*`**: Remediate the non-compliant resource definition in `infra/`. Do not bypass Checkov using inline suppression comments without explicit architectural review.

---

## 8.4 FinOps & Cost Governance (ADR-005)

To prevent budget overrun and maintain full cost transparency across all platform projects:
- **Centralized Billing Export**: Daily Google Cloud billing data exports automatically into BigQuery dataset `ssg-prj-data-prod.gcp_billing_export`.
- **Service-Level Console Cost & Utilization Telemetry (`AB#55569`)**: `appoptimize.googleapis.com`, `cloudbilling.googleapis.com`, and `recommender.googleapis.com` are enabled across `ssg-prj-agent-apps-prod`, `ssg-prj-agents-dev`, and `ssg-prj-agents-prod`. Members of `grp-sgb-platform-engineers@sgb-smit.group` hold `roles/appoptimize.viewer`, `roles/cloudhub.operator`, `roles/recommender.viewer`, and `roles/run.viewer` across host and agent projects to inspect per-service Cloud Run MCP server and Vertex AI Reasoning Engine cost/utilization trends and rightsizing recommendations in Google Cloud Console.
- **Mandatory Resource Tagging**: All Terraform resources that support labels (including `google_compute_address.hub_sap_nat_ip_ew4` in `ssg-prj-networking-hub` and `google_secret_manager_secret.sap_datasphere_password` in `ssg-prj-data-{dev,prod}` via `sgb-dp-data-integrations` per [ADR-019](../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md)) must define standard labels:
  - `environment`: `dev` | `prod`
  - `managed_by`: `terraform`
  - `cost_center`: SGB corporate cost center code (`sgb-dp`)
  - `team`: `data-platform` | `agent-engineering`
- **Executive Dashboard**: A central Looker Studio report provides real-time visibility into daily spend, cost attribution per team and cost center, and BigQuery query consumption.
- **Automated Daily Spend Anomaly Detection ([ADR-028](../03-decisions/ADR-028-platform-alerting-webhook-residency-and-probe-identities.md), `AB#56678`)**: Scheduled pipeline `sgb-dp-finops-anomaly` (`09:00 UTC`, executing under read-only `sa-ado-finops-probe@ssg-prj-shared-services.iam.gserviceaccount.com`) evaluates prior-day spend across all 7 platform projects from `serving.finops_daily_costs` (`EU`) with a dual-guard threshold (`+50%` over 7-day rolling average AND `+EUR 20.00` delta floor, skipping delayed billing exports) and posts `[DEV]` / `[PROD]` alerts to Google Chat (`spaces/AAQAcJVsT5g`).

---

## 8.5 Enterprise Architecture & ITSM Traceability

To maintain compliance with SGB corporate IT standards:
1. **LeanIX Enterprise Architecture Catalog**: All data products (e.g., S&OP Fact Table, Controlling View), AI agents, and analytical models are registered as EAM Factsheets in LeanIX, documenting data ownership, technical interfaces, and classification tier.
2. **ServiceNow IT Change Control**: Production infrastructure changes and pipeline promotions adhere to standard ServiceNow IT change requests, referencing the specific Azure DevOps release build and Pull Request ID.

---

## 8.6 Agent Platform Operating Model & Runtime Guardrails (ADR-009, ADR-010, ADR-011, ADR-014, ADR-016, ADR-018, ADR-022)

### 8.6.1 Dual-Track Operating Model & Immutable Invariants
1. **Dual-Track Operating Model**:
   - **Pro-Code Plane**: Flagship, multi-system agents (e.g., Legal Contract Agent, Sales Order Confirmation, S&OP Scheduling, Market Segment Controlling, Deal Desk) are managed through the `sgb-dp-agents` monorepo, declarative manifests (`agent.yaml` schema v2), **Google Cloud Agent Registry**, and **Vertex AI Reasoning Engines**, with outbound egress governed by the time-boxed detached gateway posture and compensating controls defined in [ADR-022](../03-decisions/ADR-022-agent-gateway-posture.md).
   - **Citizen Plane (Low-Code/No-Code)**: Business domain experts create and share citizen agents within Gemini Enterprise without IT ticket bottlenecks, protected by platform-level DLP, VPC Service Controls, and BigQuery column-level security.
2. **Agent Registry as Enterprise Source of Truth**: Reasoning Engines provide the execution runtime, while **Google Cloud Agent Registry** acts as the central catalog authority for all discoverable enterprise agents and tool schemas.
3. **Time-Boxed Detached Agent Gateway Posture ([ADR-022](../03-decisions/ADR-022-agent-gateway-posture.md), superseding [ADR-013](../03-decisions/ADR-013-detached-agent-gateway-posture.md))**:
   - Detached (`gateway_attached: false`, `agentGatewayConfig: {}`) is the official, time-boxed posture for Vertex AI Reasoning Engines in both `dev` (`ssg-prj-agents-dev`) and `prod` (`ssg-prj-agents-prod`) until `AB#54694` is resolved (gateway HTTP 413 payload limit above ~64 KiB on model calls and lack of VPC egress to internal-ingress Cloud Run MCP services; owner: Daniel Rauser; mandatory review by `2027-03-31`).
   - The earlier ADR-009/ADR-010 rule mandating `gateway_attached: true` in prod is retracted. The central Agent Gateways (`ssg-agent-gateway-{dev,prod}`) remain provisioned in `ssg-prj-agent-apps-prod` (`europe-west1`), and individual engines may opt in via `gateway_attached: true` where workload limits permit.
   - Compensating controls enforced while detached: per-engine WIF `principal://` IAM (`ADR-018`), zero data roles + delegated end-user OAuth (`ADR-016`), named-user listing exposure (`ADR-014`), declared `tools.mcp` + Agent Registry allowlist cross-checks, and ADK evaluation + four-eyes approval on `agentic-apps-prod`.
   - **Documented Exception ([ADR-022 §5](../03-decisions/ADR-022-agent-gateway-posture.md))**: Until `sgb_contract_agent` receives a dedicated production engine (`AB#53495`), its production Gemini Enterprise listing is served by its protected, gateway-attached engine (`6784369373424386048`, `dev.canary` manifest slot in `ssg-prj-agents-dev`), retiring upon prod promotion per [ADR-009 §8](../03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md).
4. **Named-User Sharing for Gemini Enterprise Visibility & MCP Entitlements ([ADR-014](../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md))**:
   - Legacy Google Group sharing (`user_group`) and top-level `listing_users` are retired and rejected by `agent_check.py` / `tasks.py check`.
   - Gemini Enterprise agent listings are shared exclusively with named `@sgb-smit.group` users declared per environment and slot under `environments.<env>.<slot>.listing_users` (bound as `roles/discoveryengine.agentUser` by `agent_deploy.py publish`).
   - Per the ADR-014 scope boundary, named-user lists apply only to application-level entitlements (Gemini Enterprise `listing_users`, BigQuery `feedback_readers` row access policies per [ADR-011](../03-decisions/ADR-011-standard-agent-feedback-and-telemetry.md), and MCP `entitlements.visibility.allowed_users` checked by `mcp_check.py` Gate 1b); GCP project and dataset IAM remains strictly `grp-sgb-*` group-based.
5. **Zero-Data-Role Security Invariant (Fail-Closed Hybrid Hopping)**: Agent runtime service accounts hold **zero** BigQuery or Cloud Storage data read/write roles (`roles/bigquery.dataViewer` and `roles/storage.objectViewer` are prohibited). All enterprise data queries execute under the end-user's delegated OAuth token passed via Gemini Enterprise (`sgb_agent_auth` / `GeminiEnterpriseUserAuthorizedTool` wrapper). Tools fail closed immediately if an end-user token is absent.
6. **Canonical Discovery Engine OAuth Lifecycle**: Every Discovery Engine authorization resource must specify `access_type=offline`, `prompt=consent`, and `response_type=code` to guarantee issuance of refresh tokens and eliminate continuous user consent loops. Client secrets are stored in Secret Manager and synchronized via automated CI pipelines targeting `eu-discoveryengine.googleapis.com`.
7. **Vertex AI Context Caching & Tool Disambiguation**:
   - Flagship agents exposing $>5$ tools or $>2,000$ prompt tokens must configure `ContextCacheConfig` (TTL: 1 hour, cache intervals: 10, min tokens: 1000) to reduce Time-To-First-Token latency and cut input token costs.
   - Agents exposing $>5$ tools must include explicit `CRITICAL: Never use this if...` negative guardrails in tool docstrings to eliminate model selection hallucinations across overlapping business domains.
8. **Privacy by Design Telemetry**: Telemetry and feedback emitted to BigQuery `EU` use HMAC-SHA256 pseudonymized user and session hashes with secret salts (`sgb-agent-feedback`). Raw prompt and response text are never retained in production operational telemetry sinks.

### 8.6.2 Declarative Agent Manifest Specification (`agent.yaml` Schema v2)

The binding manifest contract is [ADR-010](../03-decisions/ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md) section 3, enforced by `agent_check.py`. The example below is an anonymized shape of a live manifest in `sgb-dp-agents/agents/<agent_name>/agent.yaml`. Names, users, engine IDs and hostnames are placeholders.

```yaml
schema_version: 2
template_version: 1.4.0
name: <agent_name>
display_name: <agent-name>
description: "<one sentence on what the agent does>"
owner: "<Named Business Owner>"          # a person or team, no group (ADR-014)
business_units:
  - <business_unit>
department: <department>

tools:
  own:
    - <tool_function>
  mcp:
    - name: <mcp-server-name>
      version: 0.1.0
      env_var: <MCP_URL_ENV_VAR>
      fqdn: <service>-<hash>-ew.a.run.app
  google: []
  apis: []
  agents: []

egress_hostnames:
  - aiplatform.googleapis.com
  - europe-west1-aiplatform.googleapis.com

storage:
  bucket: <output-bucket>

feedback:
  dataset: agent_feedback

feedback_readers:                         # optional; named @sgb-smit.group emails, [] = nobody reads the rows
  - <user>@sgb-smit.group

environments:
  dev:
    live:
      engine: ""                          # quoted string, "" until the first deploy
      region: europe-west1
      protected: false
      gateway_attached: false             # detached posture, ADR-022
      user_authorization: true            # ADR-016
      listings:
        - dev
      listing_users:                      # named users per slot (ADR-014)
        - <user>@sgb-smit.group
  prod:
    live:
      engine: ""
      region: europe-west1
      protected: false
      gateway_attached: false
      user_authorization: true
      listings:
        - prod
      listing_users:
        - <user>@sgb-smit.group

quality:
  tool_trajectory_avg_score:
    threshold: 0.9
    match_type: IN_ORDER
  rubric_based_final_response_quality_v1:
    threshold: 0.7
    rubrics: []
    judge_model_options:
      judge_model: gemini-3.8-flash
      num_samples: 3

eval:                                     # optional block (ADR-017)
  ignore_tools:
    - <tool_function>
  floors:                                 # optional overrides, never below the platform minimum
    factual_correctness_and_groundedness: 0.90
    tool_calling_and_extraction_precision: 0.95
    semantic_completeness_and_policy_compliance: 0.90
    safety_floor: 1.00
    composite_score: 0.90
```

A slot is `live` or `canary`. The one documented `canary` exception is the protected, gateway-attached contract agent engine that serves the production listing from `ssg-prj-agents-dev` until its production engine exists ([ADR-022](../03-decisions/ADR-022-agent-gateway-posture.md) section 5).

### 8.6.3 Automated CI/CD Validation Invariants (`agent_check.py` & `mcp_check.py`)

Governance and security invariants are enforced by two Python scripts in `sgb-dp-pipeline-templates` that run in the delivery pipelines before any deployment. Both operate on the parsed manifest dictionaries. The tables list the invariants that matter for this chapter, with the function that enforces them. The scripts are the source of truth for the complete rule set.

**`agents/scripts/agent_check.py`** (`check --all`, run by `pipelines/agent-delivery.yml` as separate steps for layout, manifest, isolation, evals, governance and tests)

| Invariant | Enforced in | ADR |
| :--- | :--- | :--- |
| `schema_version` is `2`, `template_version` is semver, `name` equals the folder name, `owner` is a non-empty name | `_check_manifest` | ADR-010 |
| `user_group` and top-level `listing_users` are rejected, groups are not accepted for visibility | `_check_manifest` | ADR-014 |
| `storage.bucket` and `feedback.dataset` are set, `feedback_readers` holds unique named `@sgb-smit.group` emails (empty list allowed) | `_check_manifest` | ADR-011, ADR-014 |
| `environments` has exactly `dev` and `prod`, slots are `live` or `canary`, each slot carries `engine`, `region` (EU only), `protected`, `gateway_attached`, `listings` and a non-empty `listing_users` list of `@sgb-smit.group` emails. `gateway_attached` must be a boolean, its value is not enforced | `_check_environments` | ADR-014, ADR-022 |
| Every slot sets `user_authorization: true`, agents with `tools.mcp` wire `sgb_agent_auth`, and no function mixes delegated OAuth with a local ADC or gcloud fallback (AST inspection via `_find_mixed_auth_fallback_functions`) | `_check_user_authorization` | ADR-016 |
| The `quality` block has the trajectory metric plus exactly one response metric, each threshold at or above the platform minimum | `_check_quality` | ADR-017 |
| The `eval` block is optional. When `eval.floors` is present, no floor may be below the platform minimum (`0.85` / `0.90` / `0.80` / `1.00` / `0.85`). Without it, `eval_scorecard.py` applies these values as defaults | `_check_eval_config` | ADR-017 |
| A prod engine ID must not equal a dev engine ID, and dev and prod files must not reference the other environment's projects or hostnames | `_check_env_isolation` | ADR-009 |

**`mcp/scripts/mcp_check.py`** (run by `pipelines/mcp-delivery.yml`)

| Gate | Enforced in | Invariant |
| :--- | :--- | :--- |
| 1a | `validate_mcp_yaml` | `mcp.yaml` schema and governance attributes |
| 1b | `check_named_users_only` | `entitlements.visibility.allowed_users` is a non-empty list of named `@sgb-smit.group` users. `allowed_user_groups` and `allowed_agent_groups` are rejected (ADR-014) |
| 1c | `check_ast_auth_guardrail` | Server code uses `sgb_mcp_core.auth` and no ambient ADC |
| 1d | `check_tool_descriptions` | Tool description quality and ambiguity linter |
| 1e | `check_dockerfile` | Cloud Run container security gate for MCP Dockerfiles |
| 2, 3 | `audit_sbom`, `check_no_secrets` | Dependency vulnerability scan and static secret scan |
| 4, 5 | `diff_schema`, `run_mcp_tests` | Breaking tool schema changes need a major version bump, unit tests pass |

### 8.6.4 Agent & MCP CI/CD Deployment Contract (AB#54694)

Following the alignment between Platform Infrastructure, Agent Engineering, and MCP Development (`AB#54694`), all Pro-Code Agents (`sgb-dp-agents`) and MCP Servers (`sgb-dp-mcp`) adhere to six deployment rules.

| Repository | Delivery pipeline (entry → template) | Infrastructure pipeline (entry → template) | Target ADO Environments |
| :--- | :--- | :--- | :--- |
| `sgb-dp-agents` | `.azuredevops/azure-pipelines.yml` (pipeline 140) → `pipelines/agent-delivery.yml` | `pipelines/infra.yml` → `pipelines/terraform.yml` | `agentic-apps-dev` / `agentic-apps-prod` |
| `sgb-dp-mcp` | `.azuredevops/azure-pipelines.yml` (pipeline 147) → `pipelines/mcp-delivery.yml` | `pipelines/infra.yml` → `pipelines/terraform.yml` | `agentic-apps-dev` / `agentic-apps-prod` |

Consumers pin `sgb-dp-pipeline-templates` from `v1.7.0` (`refs/tags/v1.7.0`, which includes pre-flight checks, `enableDev`, `useDevelopBranch`, `devReviewMode`, `prodReviewMode`, enforced Checkov, centralized `agent-delivery.yml` / `mcp-delivery.yml` pipelines, and the 4 standardized ADO Environments from `AB#55278`).

1. **Responsibility Split Between Local `tasks.py` and `sgb-dp-pipeline-templates`**:
   - **Consumer Repositories (`sgb-dp-agents`, `sgb-dp-mcp`)**: Retain local developer CLI tools in `tasks.py` strictly for workstation tasks: `doctor` (local setup verification), `new-agent` / `new-mcp` scaffolding, skill generation from `AGENTS.md`, and local unit testing.
   - **Central Pipeline Templates (`sgb-dp-pipeline-templates`)**: Own all CI/CD validation, trajectory evaluation (`eval`), deployment (`deploy`), Gemini Enterprise publishing (`publish`), Agent Registry registration (`register`), and rollback (`rollback`) logic via `pipelines/agent-delivery.yml` and `pipelines/mcp-delivery.yml` and the scripts in `agents/scripts/` and `mcp/scripts/`.
   - **Zero Laptop Deployments**: All deployments to `ssg-prj-agents-dev` and `ssg-prj-agents-prod` execute exclusively through Azure DevOps pipelines using WIF service accounts (`sa-ado-agents-dev`, `sa-ado-agents-prod`, `sa-ado-mcp-dev`, `sa-ado-mcp-prod`). Individual engineers do not require personal GCP deployment permissions.

2. **Secret Injection & Configuration Boundary**:
   - **Azure DevOps Variable Groups (`vg-gcp-agents-dev`, `vg-gcp-agents-prod`, `vg-gcp-mcp-dev`, `vg-gcp-mcp-prod`)**: Store only CI/CD pipeline authentication and deployment target variables (`GCP_WIF_PROVIDER`, `GCP_SERVICE_ACCOUNT`, project IDs, build-time tokens, and in the agent groups the locked `sgb-agent-feedback-salt` variable synced from GCP Secret Manager per `AB#55698`).
   - **GCP Secret Manager**: Stores all runtime application secrets required by running Agents and MCP servers inside `ssg-prj-agents-dev` and `ssg-prj-agents-prod` (injected as Secret Manager references on Cloud Run v2 Services or retrieved at runtime, plus the canonical `sgb-agent-feedback-salt` secret verified at pre-deploy by `sa-ado-agents-{dev,prod}` with `roles/secretmanager.secretAccessor`; duplicate `SGB_FEEDBACK_SALT` secrets were retired under `AB#55698`).
   - **Manifest-Driven Non-Secret Config**: Non-secret settings come directly from `agent.yaml` / `mcp.yaml` and pipeline parameters. Copying `.env.example` to `.env.dev` or `.env.prod` during CI/CD builds is prohibited.

3. **Unified 2-Stage Non-Root Docker Packaging Standard**:
   - Both MCP servers (`sgb-dp-mcp`) and Pro-Code Agents (`sgb-dp-agents`) must use a **2-stage `python:3.12-slim` Dockerfile** running as non-root user `nonroot:nonroot` (`UID 65532`) on port `8080`:
     - **Stage 1 (`builder`)**: Installs `uv` and compiles dependencies into `/code/.venv` using `--frozen --no-dev`.
     - **Stage 2 (`runtime`)**: Copies `/code/.venv` and application source into a clean `python:3.12-slim` image, ensures `/code` is owned by `nonroot:nonroot`, switches to `USER nonroot:nonroot`, and starts `/code/.venv/bin/uvicorn` on port `8080`.
   - **Agent Gateway Root CA Injection**: For Agent Dockerfiles built by `agents-cli deploy`, `ARG AGENT_GATEWAY_ROOT_CERTIFICATES` and `update-ca-certificates` execute as `root` in the runtime stage prior to switching to `USER nonroot:nonroot`.
   - **CI Enforcement**: `pipelines/agent-delivery.yml` and `pipelines/mcp-delivery.yml` fail Stage 1 validation if a workload Dockerfile omits the multi-stage build or the `USER nonroot` declaration.

4. **Cloud Run & Agent Egress Policy (`AB#53932`, `AB#55648` / [ADR-018](../03-decisions/ADR-018-agent-identity-gateway-mcp-iam.md), & Agent Registry)**:
   - **Discovery Engine Organization Policy (`AB#53932`)**: Configured once at the GCP project level with `constraints/discoveryengine.managed.disableCustomMcpServerConnector = false` and `constraints/discoveryengine.managed.allowedEgressFqdns = ["d*.run.app", "*.a.run.app"]`. No per-deployment Org Policy edits are required.
   - **Agent Gateway Exact-FQDN Sync**: Because Google's Agent Gateway Secure Web Proxy (`240.0.0.2:443`) enforces exact-string hostname matching (no wildcards), `pipelines/mcp-delivery.yml` automatically registers the deployed Cloud Run v2 Service's exact FQDN (`<service>-<hash>-ew.a.run.app`) in the Google Cloud Agent Registry after Dev and Prod deployments, and `pipelines/agent-delivery.yml` syncs `egress_hostnames` declared in `agent.yaml` into the Agent Registry.
   - **Zero-Touch Per-Engine WIF `principal://` IAM Bindings (`AB#55648` / [ADR-018](../03-decisions/ADR-018-agent-identity-gateway-mcp-iam.md))**: Immediately after `deploy` (including `--recreate`) and `rollback`, `agent_deploy.py` constructs the engine's canonical WIF identity (`principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/<project_num>/locations/<region>/reasoningEngines/<engine_id>`) and automatically binds baseline runtime roles (`_grant_agent_runtime_iam`), `roles/iap.egressor` on `ssg-prj-agent-apps-prod` (using CEL-restricted `roles/resourcemanager.projectIamAdmin` with `hasOnly(['roles/iap.egressor'])`), and `roles/run.invoker` on each declared Cloud Run v2 MCP service (`_grant_mcp_egress`). Per-agent Terraform manages only project-level service agents (`gcp-sa-discoveryengine`, `gcp-sa-aiplatform-re`) via additive `google_cloud_run_v2_service_iam_member` resources, eliminating manual `reasoning_engine_ids` in `tfvars`.

5. **Runtime Target Separation**:
   - `pipelines/mcp-delivery.yml` rolls MCP server images out to **Cloud Run v2 Services**. The service itself is created and configured by the infrastructure pipeline (`module.mcp_service`), which ignores the container image; the delivery pipeline deploys revisions by image digest.
   - `pipelines/agent-delivery.yml` deploys Pro-Code Agents as **Vertex AI Agent Engine** services via `agents-cli` and manages their listings in Gemini Enterprise (`ssg-prj-agent-apps-prod`).
   - Cloud Run Jobs are reserved strictly for batch data extractors in `sgb-dp-data-integrations` and are never used for Agent or MCP workloads.

6. **Same Artifact, Verification, Smoke Test & Rollback**:
   - **Build once**: An MCP image is built and scanned once per run and pushed to `europe-west1-docker.pkg.dev/ssg-prj-agents-dev/mcp-servers/<name>:<git-sha>`. Prod receives the same digest, copied to the prod `mcp-servers` repository; it is never rebuilt. Mutable `latest` tags are not deployed; Terraform tfvars hold only the bootstrap image.
   - **Verification & Smoke test**: Every deployment is followed by live checks in the same job: `/healthz` for MCP servers, and for agents both `agent_deploy.py verify` (validating that `agentGatewayConfig` matches the slot's declared `gateway_attached` posture per [ADR-022](../03-decisions/ADR-022-agent-gateway-posture.md)—polling up to 6x10s for SWP route compilation when attached—probing each declared MCP server with a live authenticated JSON-RPC 2.0 `tools/list` request, and verifying prod feedback salt isolation) and `agent_deploy.py smoke` (one live `stream_query` to the engine).
   - **Rollback & Retire**: MCP servers roll back by shifting traffic to the previous (or a named) Cloud Run revision, automatically when the smoke test fails and manually with `action: rollback`. Agents update their engine in place, so `action: rollback` re-asserts per-engine WIF IAM bindings and repoints the listing to a named engine that still exists (`rollbackEngine` / `retireEngine` parameters default to the `'none'` sentinel to prevent Azure DevOps YAML validation errors when unused).

---

## 8.7 Automated Quality Gates: PR Review Agent & Evaluation Scorecard (ADR-017, ADR-023)

Two automated gates sit in front of every merge and every agent promotion. Both live in `sgb-dp-pipeline-templates` and are consumed by the SGB-DP repositories through the shared pipeline templates. The runtime sequence of the PR review is in §6.4.5 of the runtime view.

### 8.7.1 Two-Axis Antigravity PR Review Agent

`pipelines/steps/antigravity-pr-review.yml` runs `agents/scripts/pr_review_agent.py` as a build-validation step on pull requests.

- **Two axes**: a standards axis (the diff against repository standards, ADRs and the repository's `custom/rules.md`) and a spec axis (the diff against `Business Need`, `To Do` and `Definition of Done` of the linked `AB#<id>` work item). A work item with a missing section is `underspecified`.
- **Execution**: a cheap stdlib pre-flight short-circuits `off` mode (`SKIPPED_OFF`), Draft PRs, superseded commits, PRs without an `AB#<id>` and machine-generated noise diffs before any authentication. Otherwise one bounded single-pass review runs (`CONSOLIDATED_SINGLE_PASS_AI`, no subagents spawned, `gemini-3.5-flash`, `300s` timeout, `32,000` diff characters, `300` lines per file, `5` tool calls, `ModelAPIRetryConfig(max_retries=2)`) on Vertex AI in the `eu` multi-region. Authentication is keyless through Workload Identity Federation as the dedicated `sa-ado-pr-reviewer` service account, and a background loop refreshes the Azure DevOps OIDC token during the run.
- **Per-environment review modes ([ADR-023](../03-decisions/ADR-023-per-environment-pr-review-modes-and-human-override.md))**: `off` skips review at `$0`, `advisory` (default for PRs into `develop` / `dev`, and for `sgb-dp-agents` trunk PRs into `main` under `AB#57098`) posts findings with `exit 0` and PR status `succeeded` so reviewers can override by resolving the agent thread with a one-line rationale, and `mandatory` (default for PRs into `main` / `prod` on multi-branch and platform repositories) fails CI (`exit 1`) on `CLEAR_FAIL`.
- **Clarity Matrix**: the verdict is deterministic.

| Verdict | Condition | Effect |
| :--- | :--- | :--- |
| `CLEAR_PASS` | No violations, spec satisfied, no protected governance path touched | Closed summary thread, reviewer vote `+10`, dev auto-deploy allowed |
| `CLEAR_FAIL` | Objective standards breach (`hard_violation`) or spec defect (`spec_defect`) | Active inline and summary threads, no vote cast (`0`); in `mandatory` mode CI fails (`exit 1`) and PR status is `failed`; in `advisory` mode CI stays green (`exit 0`, PR status `succeeded`) for documented human override |
| `AMBIGUOUS_ESCALATE_HUMAN` | Protected governance path touched, underspecified or missing work item, judgement call, failed or noise-only diff analysis | Human escalation brief, human reviewer assigned, no vote cast (`0`) |

- **Protected governance paths** (`PROTECTED_GOVERNANCE_GLOBS`) include `infra/locals.tf`, `infra/workload_identity.tf`, `docs/adrs/**` (`docs/03-decisions/**` post-ADR-025) and `.azuredevops/**`. A change to any of them always escalates to a human, so ADR and pipeline changes never auto-approve.
- **Delivery coupling**: In **multi-branch mode** (`useDevelopBranch: true`, e.g. `sgb-dp-mcp`), the `dev` preview deploy runs automatically on `CLEAR_PASS` or `SKIPPED_OFF` and pauses at `ManualValidation@1` when `NeedsHumanDevDeployConfirm` is `true` (an `advisory` `CLEAR_FAIL`, or a scoped `AMBIGUOUS_ESCALATE_HUMAN` with clear work item and zero protected paths, technical errors, or binary package exclusions). In **trunk-based mode** (`sgb-dp-agents` with `useDevelopBranch: false`, `autoDeployProdOnMain: true`, `prodReviewMode: 'advisory'`), `ManualValidation@1` is not used: every open/updated PR targeting `main` with a deployable agent change automatically deploys to `dev` regardless of the advisory review outcome.

### 8.7.2 ADR-017 Three-Pillar Evaluation Scorecard

`agents/scripts/eval_scorecard.py` is a standard-library module that computes the scorecard, evaluates the deterministic `expect` assertions of each eval case and compares against the stored baseline. It is used by `agent_check.py`, not by the PR review agent.

| Pillar | Default floor |
| :--- | :--- |
| 1. Factual Correctness & Groundedness | `0.85` |
| 2. Tool Calling & Extraction Precision | `0.90` |
| 3. Semantic Completeness & Policy Compliance | `0.80` |

The scorecard additionally requires `safety_floor` of `1.00` and `composite_score` of at least `0.85`, applies the deterministic `expect` invariants (`required_tools`, `forbidden_tools`, `expected_fields`, `forbidden_substrings`, `side_effects`), and fails any pillar that drops by more than `0.05` against the stored baseline (`REGRESSION_TOLERANCE`). An agent may raise floors under the optional `eval.floors` key of `agent.yaml` but not lower them (§8.6.3). Baselines are stored in Git at `agents/<agent_name>/tests/eval/baseline_scorecard.json`.

Where it runs: `agent_check.py eval <agent_name>` executes the live ADK evaluation and computes the scorecard (it calls the model). The delivery pipeline runs the static `check --all --only evals` step, which validates the eval sets, tool coverage and the ADR-017 gate rules of the manifest.

---

## 8.8 Platform Alerting, EU Webhook Residency & Read-Only Probe Isolation (ADR-028)

Cross-platform incident alerting and scheduled health checks follow [ADR-028](../03-decisions/ADR-028-platform-alerting-webhook-residency-and-probe-identities.md) and operational runbook [`docs/04-governance-operating-model/runbooks/platform-alerts.md`](../04-governance-operating-model/runbooks/platform-alerts.md):

- **Environment-Prefixed Routing (`[DEV]` vs. `[PROD]`)**: Every alert policy, notification channel, and scheduled probe message prefixes its environment (`[DEV]` or `[PROD]`); `<users/all>` mentions are restricted strictly to `prod` operational alerts.
- **Zero-Payload Privacy Boundary (`ADR-011`)**: Log-based metrics (`agent_reasoning_engine_errors`, `mcp_probe_and_readiness_failures`, `dataform_workflow_invocation_failures`, `dataform_assertion_action_failures`) and scheduled probes extract only service, revision, repository, or engine identifiers — never prompts, responses, tool arguments, or BigQuery table rows.
- **1-to-1 Read-Only Probe WIF Identities (`ADR-006`)**: `sa-ado-probe-prod`, `sa-ado-probe-dev`, and `sa-ado-finops-probe` in `ssg-prj-shared-services` trust only their single scheduled pipeline (`sgb-dp-agents-probe`, `sgb-dp-agents-probe-dev`, `sgb-dp-finops-anomaly`) with read/invoke-only roles and zero deployment or state-bucket write permissions.
- **EU Secret Residency & PR Review Isolation**: Google Chat incoming webhook URLs reside in `europe-west1` user-managed Secret Manager secrets in `ssg-prj-shared-services` (`google-chat-platform-alerts-webhook-url`, `google-chat-pr-reviews-webhook-url`), and `sgb-dp-pr-review-notify` enforces fail-closed webhook inequality between `GCHAT_WEBHOOK_PR_REVIEWS` and `GCHAT_WEBHOOK_PLATFORM_ALERTS`.
