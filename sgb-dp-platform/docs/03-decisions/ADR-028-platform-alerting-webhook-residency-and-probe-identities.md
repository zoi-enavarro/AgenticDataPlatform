---
type: ArchitectureDecision
title: "ADR-028: Platform Alerting, EU Webhook Residency, and Read-Only Probe Identity Boundaries"
status: stable
---

# ADR-028: Platform Alerting, EU Webhook Residency, and Read-Only Probe Identity Boundaries

## Status
Accepted - 2026-12 (`AB#56076`, `AB#56675`–`AB#56679`, `AB#57302`)
Amends [ADR-005](ADR-005-central-finops-dashboard-via-bigquery-billing-export.md) and [ADR-006](ADR-006-pragmatic-greenfield-governance-and-access-control.md)

## Deciders
- Dr. René Külheim (`rene.kuelheim@sgb-smit.group`)
- Oliver Annau (`extern.oliver.annau@sgb-smit.group`)
- Emerson Navarro (`extern.emerson.navarro@sgb-smit.group`)
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)
- Omar Safi (`extern.omar.safi@sgb-smit.group`)

## Category
Architecture & Governance

## 1. Context

Across the seven-project SGB-SMIT GCP topology (`ssg-prj-shared-services`, `ssg-prj-networking-hub`, `ssg-prj-agent-apps-prod`, `ssg-prj-data-{dev,prod}`, `ssg-prj-agents-{dev,prod}`), platform and data engineers require automated, environment-aware (`[DEV]` vs. `[PROD]`) alerting for SAP Datasphere ingestion failures, Dataform assertion/workflow failures, Vertex AI Reasoning Engine runtime errors and availability, Cloud Run MCP server 5xx/readiness errors, and daily project cost anomalies (`AB#56076`), alongside non-intrusive reminders for pending Azure DevOps Pull Requests.

Four technical and governance constraints shape this architecture:
1. **Google Workspace Chat App Restrictions**: Corporate Google Workspace policy currently restricts installing Chat apps (including `@Google Cloud Monitoring`) in `spaces/AAQAcJVsT5g`, so native Cloud Monitoring `type = "google_chat"` notification channels return `HTTP 400`, while Google Chat incoming webhooks reject unformatted Cloud Monitoring `webhook_tokenauth` JSON payloads (`{"text": "..."}` required).
2. **No Corporate Billing-Account Admin IAM**: Platform service accounts do not hold organization/billing-account `roles/billing.budgets.admin`, ruling out Terraform-provisioned GCP Billing Budgets.
3. **Privacy-by-Design & EU Data Residency ([ADR-011](ADR-011-standard-agent-feedback-and-telemetry.md))**: Alert metrics and notifications MUST never capture or transmit user prompts, model answers, tool arguments, or sensitive BigQuery row payloads, and all webhook secrets MUST reside strictly in EU (`europe-west1` / `europe-west3`).
4. **Zero-Trust Keyless CI/CD ([ADR-006](ADR-006-pragmatic-greenfield-governance-and-access-control.md), [ADR-008](ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md))**: Scheduled probes MUST NOT reuse elevated Terraform/deployment runner service accounts (`sa-ado-agents-*`, `sa-ado-data-*`) or static JSON keys, and operational alert spaces MUST NOT be polluted by Pull Request review chatter.

## 2. Decision

We adopt a **two-path out-of-band alerting and scheduled read-only webhook probe architecture**, delivered 100% via Terraform and version-tagged `sgb-dp-pipeline-templates`:

```mermaid
flowchart LR
    classDef darkBlue fill:#00316C,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef primaryBlue fill:#004899,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef teal fill:#007695,stroke:#004558,color:#FFFFFF,stroke-width:1.5px;
    classDef accent fill:#FFFFFF,stroke:#EB6209,stroke-width:1.5px,color:#00316C;

    CM_AG["Cloud Monitoring Policies<br>Agents & MCP (ssg-prj-agents-*)"]:::primaryBlue
    CM_DATA["Cloud Monitoring Policies<br>SAP & Dataform (ssg-prj-data-*)"]:::primaryBlue
    PRB_AG["Hourly Read-Only Probes<br>sgb-dp-agents-probe(-dev)<br>(sa-ado-probe-prod / dev)"]:::teal
    PRB_FO["Daily FinOps & Data Probes<br>sgb-dp-finops-anomaly · sgb-dp-data-probe<br>(sa-ado-finops-probe / sa-ado-data-probe)"]:::teal
    PRN["Scheduled PR Review Notifier<br>sgb-dp-pr-review-notify<br>(SYSTEM_ACCESSTOKEN)"]:::darkBlue

    EMAIL_PL["Cloud Identity Group Email<br>grp-sgb-platform-engineers@sgb-smit.group"]:::teal
    CHAT_OPS["Google Chat: Platform Alerts<br>spaces/AAQAcJVsT5g ([DEV] / [PROD])"]:::primaryBlue
    CHAT_PR["Google Chat: PR Review Tracking<br>Isolated Webhook (GCHAT_WEBHOOK_PR_REVIEWS)"]:::accent

    CM_AG --> EMAIL_PL
    PRB_AG --> CHAT_OPS
    PRB_FO --> CHAT_OPS
    CM_DATA -.->|"Terraform-ready (enable_email_alerts / space_id)"| EMAIL_PL
    PRN --> CHAT_PR
```

1. **Out-of-Band Cloud Monitoring Policies & Metadata-Only Metrics (`AB#56675`–`AB#56677`)**:
   - `sgb-dp-platform/infra/monitoring.tf` enables `monitoring.googleapis.com` across monitored projects, grants `roles/monitoring.editor` to Terraform runner service accounts, and provisions baseline `[DEV]` / `[PROD]` corporate group email channels (`grp-sgb-platform-engineers@sgb-smit.group` and `grp-sgb-data-engineers@sgb-smit.group`).
   - Workload repositories provision non-blocking log-based metrics and alert policies extracting strictly resource/service metadata labels (zero prompts, responses, or row payloads):
     - `sgb-dp-agents`: `agent_reasoning_engine_errors` (`5m` window) -> `grp-sgb-platform-engineers@sgb-smit.group`.
     - `sgb-dp-mcp`: `mcp_cloud_run_5xx` (`run.googleapis.com/request_count`) and `mcp_probe_and_readiness_failures` (`3 x 1m` consecutive checks, `duration = "180s"`) -> `grp-sgb-platform-engineers@sgb-smit.group`.
     - `sgb-dp-data-modelling` & `sgb-dp-data-integrations`: `dataform_workflow_invocation_failures`, `dataform_assertion_action_failures`, and SAP `dlt` ingestion policies.
   - Optional native `google_chat` notification channel blocks (`space = "spaces/..."`) remain declared behind `platform_alerts_google_chat_space_id = ""` / `google_chat_space_id = ""` so enabling native Cloud Monitoring Chat routing requires only a `.tfvars` update once Corporate IT permits the Google Cloud Monitoring Chat app.

2. **Scheduled Read-Only Keyless Probes & Google Chat Webhook Routing (`AB#56677`, `AB#56678`, `AB#57302`)**:
   - Formatted `[DEV]` and `[PROD]` Google Chat alerts (`{"text": "..."}`) are delivered to `spaces/AAQAcJVsT5g` via scheduled Azure DevOps pipelines extending `sgb-dp-pipeline-templates`:
     - **Hourly Agent & MCP Probes (`pipelines/platform-probe.yml` / `platform_probe.py`)**: `sgb-dp-agents-probe` (`prod`) and `sgb-dp-agents-probe-dev` (`dev`) verify Reasoning Engine OAuth-gate responsiveness without user tokens and Cloud Run MCP `Ready` status, kill switch, and JSON-RPC `tools/list`.
     - **Daily FinOps Cost Anomaly Check (`pipelines/finops-anomaly.yml` / `finops_anomaly_check.py`)**: `sgb-dp-finops-anomaly` (`09:00 UTC`) queries `ssg-prj-data-prod.serving.finops_daily_costs` (`EU`) across all 7 platform projects with a **dual-guard threshold** (`daily_cost_eur >= rolling_7d_avg_eur * 1.50` AND `delta >= EUR 20.00`, configurable per project) and graceful `skipped_missing_export` handling when daily billing exports are delayed.
     - **Daily Data Pipeline Probe (`pipelines/data-probe.yml` / `data_pipeline_probe.py`, `AB#57302`)**: Checks SAP Datasphere `dlt` Cloud Run executions, `prelanding_sap._table_refresh_status`, and Dataform `sgb-data-model` workflow/assertion statuses.
   - `<users/all>` mentions are restricted strictly to `prod` operational alerts; `[DEV]` alerts never page `<users/all>`.

3. **Strict 1-to-1 Read-Only WIF Probe Identities (`ADR-006`, `ADR-008`)**:
   - Every scheduled probe authenticates keylessly via OIDC/WIF to a dedicated read-only service account in `ssg-prj-shared-services` bound 1-to-1 to its Azure DevOps pipeline name (`sa-ado-probe-prod` -> `sgb-dp-agents-probe`, `sa-ado-probe-dev` -> `sgb-dp-agents-probe-dev`, `sa-ado-finops-probe` -> `sgb-dp-finops-anomaly`, `sa-ado-data-probe` -> `sgb-dp-data-probe`), holding zero write, deployment, or Terraform state roles.

4. **EU Webhook Secret Residency & PR Review Channel Isolation (`AB#56675`, `AB#56076`)**:
   - Webhook URLs are stored in `europe-west1` user-managed Secret Manager secrets in `ssg-prj-shared-services` (`google-chat-platform-alerts-webhook-url`, `google-chat-pr-reviews-webhook-url`) with `lifecycle.ignore_changes = [secret_data]` over non-sensitive placeholders so secret tokens never enter Git or Terraform state diffs, mirrored as secret Azure DevOps variables where required by pipeline steps.
   - `sgb-dp-pr-review-notify` (`pipelines/pr-review-notify.yml` / `pr_review_notify.py`) queries active non-draft PRs across the 6 platform repositories via `SYSTEM_ACCESSTOKEN` (authorized read-only via `job.uses.repositories`) and posts exclusively to `GCHAT_WEBHOOK_PR_REVIEWS`, failing closed if `GCHAT_WEBHOOK_PR_REVIEWS == GCHAT_WEBHOOK_PLATFORM_ALERTS`.

5. **Phase 2 ServiceNow ITOM Decoupling**:
   - Phase 1 keeps incident delivery strictly in Google Chat and corporate Cloud Identity email groups. Phase 2 ServiceNow Event Management attaches as an additive webhook/Pub-Sub notification channel without altering metric definitions or alert conditions.

## 3. Alternatives Considered

### Alternative 1: Direct Cloud Monitoring `webhook_tokenauth` Against Google Chat Incoming Webhooks
- **Advantages**: Native Terraform resource without scheduled probe scripts.
- **Disadvantages**: Cloud Monitoring `webhook_tokenauth` emits an incident schema JSON payload lacking a top-level `"text"` or `"cardsV2"` field, which Google Chat incoming webhooks reject with `HTTP 400`, and passing raw webhook URLs into `google_monitoring_notification_channel.labels` via `nonsensitive(...)` exposes webhook tokens in plan outputs and console UI.
- **Rejection Rationale**: Fails functionally at runtime and risks secret token exposure unless fronted by an extra Cloud Run/Functions proxy.

### Alternative 2: GCP Cloud Billing Budgets via Terraform (`google_billing_budget`)
- **Advantages**: Sub-daily threshold notifications directly from the Cloud Billing API.
- **Disadvantages**: Requires corporate Billing Account `roles/billing.budgets.admin` outside the SGB-DP folder perimeter and lacks per-project rolling 7-day baseline anomaly logic.
- **Rejection Rationale**: Querying `serving.finops_daily_costs` (`EU`) under read-only `sa-ado-finops-probe` operates entirely within existing platform boundaries with zero corporate billing IAM dependency.

### Alternative 3: Reusing Elevated Terraform / Deployment Runner SAs for Scheduled Probes
- **Advantages**: Fewer service accounts and WIF bindings in `sgb-dp-platform/infra/locals.tf`.
- **Disadvantages**: Grants hourly/daily cron jobs write access to GCS Terraform state, Cloud Run deployments, and project IAM.
- **Rejection Rationale**: Violates least-privilege WIF blast-radius isolation ([ADR-006](ADR-006-pragmatic-greenfield-governance-and-access-control.md), [ADR-008](ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md)).

## 4. Consequences

### Positive
- Complete `[DEV]` and `[PROD]` observability across ingestion, Dataform quality gates, MCP services, Reasoning Engines, and 7-project FinOps spend with zero live request latency impact and zero PII/prompt leakage.
- Immediate compatibility with corporate Google Workspace webhook-only Chat spaces while preserving drop-in Terraform readiness for native `@Google Cloud Monitoring` Chat app routing.
- Strict blast-radius and noise isolation between operational incidents (`spaces/AAQAcJVsT5g`) and engineering PR review reminders (`GCHAT_WEBHOOK_PR_REVIEWS`).

### Negative
- Cloud Run MCP services configured with `INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER` cannot be reached over public HTTP by Microsoft-hosted Azure Pipelines runners (`HTTP 404` on `/mcp` until migrated to the self-hosted VPC runner or `INGRESS_TRAFFIC_ALL` in `dev`).
- BigQuery billing export latency means FinOps anomaly alerts evaluate completed prior-day spend (`09:00 UTC` daily cadence) rather than sub-hour streaming spend.

### Neutral
- Operational setup, secret population, and incident triage procedures are maintained in [`docs/04-governance-operating-model/runbooks/platform-alerts.md`](../04-governance-operating-model/runbooks/platform-alerts.md).

## Related Decisions
- [ADR-005](ADR-005-central-finops-dashboard-via-bigquery-billing-export.md)
- [ADR-006](ADR-006-pragmatic-greenfield-governance-and-access-control.md)
- [ADR-008](ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md)
- [ADR-011](ADR-011-standard-agent-feedback-and-telemetry.md)
- [ADR-021](ADR-021-sow-documentation-handover-and-operational-playbook-framework.md)
- [ADR-025](ADR-025-unified-docs-directory-as-single-okf-bundle.md)
