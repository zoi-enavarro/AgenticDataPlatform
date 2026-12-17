---
type: ArchitectureDecision
title: "ADR-005: Central FinOps Dashboard via BigQuery Billing Export"
status: stable
---

# ADR-005: Central FinOps Dashboard via BigQuery Billing Export

## Status
Accepted - 2026-09

## Context
Operating a multi-project cloud environment spanning data ingestion, big data warehousing, and AI agent execution across development and production requires robust financial governance (FinOps). Without granular cost attribution, cloud spending can escalate unpredictably, with no clarity on which business domain or workload drives expenditures.

The platform architecture spans five distinct Google Cloud projects:
- `dev-ssg-prj-data`
- `prod-ssg-prj-data`
- `dev-ssg-prj-agents`
- `prod-ssg-prj-agents`
- `prod-ssg-prj-agent-apps`

SGB-SMIT leadership and project leads require complete transparency into daily and monthly costs, broken down by project, environment, and business workstream, without licensing expensive third-party FinOps tools.

## Decision
We decide to establish a centralized FinOps reporting architecture utilizing **native Google Cloud Billing Export to BigQuery** and **Google Data Studio**:

1. **Centralized Billing Export**: The enterprise Google Cloud Billing Account is configured to stream detailed, daily billing export records directly into a dedicated dataset (`gcp_billing_export`) hosted within `prod-ssg-prj-data`.
2. **Mandatory Tagging Governance**: Terraform enforces four mandatory resource labels across all provisioned cloud resources:
   - `environment`: `dev` or `prod`
   - `managed_by`: `terraform`
   - `cost_center`: SGB corporate cost center code
   - `team`: `data-platform` or `agent-engineering`
3. **Dataform Cost Modeling**: Automated Dataform SQLX views in `prod-ssg-prj-data` normalize and join billing records with cost-center metadata, generating daily summarized cost tables (`finops_daily_costs`).
4. **Unified Data Studio Dashboard**: Data Studio connects natively to the BigQuery FinOps summary views, providing interactive visualizations of monthly burn rate, cost trends by service, and automated anomaly alerts.
5. **Service-Level Cloud Hub & App Optimize Telemetry (`AB#55569`)**: Complementing the BigQuery billing export, `appoptimize.googleapis.com`, `cloudbilling.googleapis.com`, and `recommender.googleapis.com` are enabled across `ssg-prj-agent-apps-prod`, `ssg-prj-agents-dev`, and `ssg-prj-agents-prod`, with `roles/appoptimize.viewer`, `roles/cloudhub.operator`, `roles/recommender.viewer`, and `roles/run.viewer` granted to `grp-sgb-platform-engineers@sgb-smit.group` for per-service Cloud Run MCP server and Vertex AI Reasoning Engine cost/utilization inspection in the Google Cloud Console.

## Alternatives Considered

### Alternative 1: Google Cloud Console Billing Reports Alone
- **Advantages**: Pre-built in Google Cloud Console with zero initial configuration.
- **Disadvantages**: Limited customization; lacks automated joining with internal organizational structures; cannot be easily distributed to non-GCP console users.
- **Rejection Rationale**: Insufficient flexibility for custom workstream reporting and executive transparency.

### Alternative 2: Third-Party Enterprise FinOps Platforms (CloudHealth / Apptio / Finout)
- **Advantages**: Advanced multi-cloud cost optimization and forecasting features.
- **Disadvantages**: Significant ongoing software subscription fees, extra security boundary integrations, and additional tool management.
- **Rejection Rationale**: Excessive complexity and cost for a greenfield single-cloud deployment.

### Alternative 3: Isolated Standalone Billing Project
- **Advantages**: Isolates billing data into an independent administrative project.
- **Disadvantages**: Introduces a sixth GCP project to manage, with additional cross-project IAM and service account overhead.
- **Rejection Rationale**: Hosting the billing export inside `prod-ssg-prj-data` keeps analytical data together while maintaining strict IAM read controls.

## Consequences

### Positive
- **Zero Additional Software Cost**: Utilizes native Google Cloud features and free Data Studio dashboarding.
- **Comprehensive Coverage**: 100% of platform spending across all five GCP projects is captured in a single queryable dataset.
- **Auditability**: All cost calculations are written in open, inspectable SQL within Dataform, ensuring full auditability for corporate finance.
- **Proactive Budget Control**: Cloud Monitoring anomaly alerts notify leads before minor cost overruns become substantial.

### Negative
- **Tagging Discipline Required**: Cost attribution accuracy depends entirely on consistent labeling; unlabeled resources land in an `unattributed` category.
- **Pipeline Latency**: Detailed billing records can experience an ingestion latency of several hours from Google's billing engine.

### Neutral
- The BigQuery billing export schema is maintained and updated by Google Cloud, ensuring backward compatibility.

## Addendum (2026-12, `AB#57242`)
- **Projects & Export**: Covers all 7 projects (`ssg-prj-data-{dev,prod}`, `ssg-prj-agents-{dev,prod}`, `ssg-prj-agent-apps-prod`, `ssg-prj-networking-hub`, `ssg-prj-shared-services`) plus Gemini Enterprise seats via `ssg-billing.billing_export` (replacing `prod-ssg-prj-data.gcp_billing_export`).
- **3-Layer Dataform FinOps Suite**: `stg_gcp_billing_resource_export` + `stg_finops_bigquery_jobs` -> `fct_finops_cloud_costs` -> 5 `serving.finops_*` views (`finops_data_product_tco`, `finops_user_scaling_and_unit_economics`, etc.), replacing `finops_daily_costs`.
- **LLM Labels & Alerts**: `sgb_agent_monitoring` emits `adk_agent_name`, `environment`, `workload`, `team`, `cost_center` on Vertex AI calls; Cloud Monitoring budgets/alerts are centralized in `ssg-prj-shared-services`.
