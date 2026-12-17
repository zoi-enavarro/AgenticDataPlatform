---
type: Runbook
title: Configure and triage platform alerts
description: One-time Google Workspace and Secret Manager setup, environment-aware [DEV]/[PROD] routing, operational incident triage across SAP ingestion, Dataform, Agents, MCP, and FinOps, and Phase 2 ServiceNow integration boundary.
owner_role: Platform team
skill: sgb-dp-agents/.agents/skills/platform-alerts/SKILL.md (planned)
status: active
generated:
  by: emerson.navarro
  at: 2026-12-11T08:05:00Z
stale_after: 2027-06-11T00:00:00Z
tags:
  - monitoring
  - alerting
  - runbook
  - google-chat
  - finops
  - dataform
  - agents
  - mcp
---

# Configure and triage platform alerts

> **Path Note (AB#56679)**: Under [ADR-025](../../03-decisions/ADR-025-unified-docs-directory-as-single-okf-bundle.md) and [ADR-028](../../03-decisions/ADR-028-platform-alerting-webhook-residency-and-probe-identities.md), this runbook resides in `docs/04-governance-operating-model/runbooks/platform-alerts.md` (`AB#56076`, `AB#56675`–`AB#56679`, `AB#57302`).

## 1. Outcome

Platform engineers (`grp-sgb-platform-engineers@sgb-smit.group`) and Data engineers (`grp-sgb-data-engineers@sgb-smit.group`) complete the one-time Google Workspace Chat Space and EU Secret Manager setup without manual production drift, receive environment-tagged `[DEV]` and `[PROD]` alerts within SLA across all 7 GCP projects, and execute deterministic triage across SAP Datasphere ingestion, Dataform assertions, Vertex AI Agents, Cloud Run MCP servers, and FinOps daily spend anomalies while keeping Pull Request review reminders strictly isolated.

```mermaid
flowchart LR
    classDef darkBlue fill:#00316C,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef primaryBlue fill:#004899,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef teal fill:#007695,stroke:#004558,color:#FFFFFF,stroke-width:1.5px;
    classDef accent fill:#FFFFFF,stroke:#EB6209,stroke-width:1.5px,color:#00316C;

    CM["Cloud Monitoring Policies<br>SAP · Dataform · Agents · MCP"]:::primaryBlue
    PRB["Read-Only ADO Probes<br>sgb-dp-agents-probe · sgb-dp-finops-anomaly"]:::teal
    PRN["PR Review Notifier<br>sgb-dp-pr-review-notify"]:::darkBlue

    CHAT_OPS["Google Chat: Platform Alerts<br>spaces/AAQAcJVsT5g ([DEV]/[PROD])"]:::primaryBlue
    EMAIL["Corporate Cloud Identity Groups<br>grp-sgb-platform/data-engineers"]:::teal
    CHAT_PR["Google Chat: PR Review Tracking<br>Isolated Space (GCHAT_WEBHOOK_PR_REVIEWS)"]:::accent

    CM --> CHAT_OPS
    CM --> EMAIL
    PRB --> CHAT_OPS
    PRN --> CHAT_PR
```

## 2. Inputs and prerequisites

| Parameter | Live Platform Value | Managed In |
| :--- | :--- | :--- |
| **Platform Alerts Google Chat Space** | `spaces/AAQAcJVsT5g` (`[DEV]` quiet; `[PROD]` `<users/all>` from probe & FinOps scripts) | Google Workspace + incoming webhooks (active); Terraform `google_chat` channel (`platform_alerts_google_chat_space_id` / `google_chat_space_id` in workload `.tfvars`, defaults to `""` — **still to be applied** pending Workspace Cloud Monitoring app enablement) |
| **PR Review Tracking Chat Space** | Dedicated Google Chat space (strictly distinct from `spaces/AAQAcJVsT5g`) | Google Workspace + `GCHAT_WEBHOOK_PR_REVIEWS` |
| **EU Webhook Secrets (`europe-west1`)** | `google-chat-platform-alerts-webhook-url`, `google-chat-pr-reviews-webhook-url` in `ssg-prj-shared-services` | [`infra/monitoring.tf`](../../../infra/monitoring.tf) (`ignore_changes = [secret_data]`) |
| **ADO Secret Variables** | `GCHAT_WEBHOOK_PLATFORM_ALERTS`, `GCHAT_WEBHOOK_PR_REVIEWS` (`vg-gcp-platform-prod`); `GCHAT_WEBHOOK_AGENTS_{DEV,PROD}` (`vg-gcp-agents-{dev,prod}`) | Azure DevOps Library (encrypted secret variables) |
| **Engineering Email Groups** | `grp-sgb-platform-engineers@sgb-smit.group` (Platform/Agents/MCP/FinOps); `grp-sgb-data-engineers@sgb-smit.group` (SAP/Dataform) | [`infra/iam_groups.tf`](../../../infra/iam_groups.tf) & [`infra/monitoring.tf`](../../../infra/monitoring.tf) |
| **Read-Only Probe Identities** | `sa-ado-probe-{dev,prod}@ssg-prj-shared-services.iam.gserviceaccount.com`, `sa-ado-finops-probe@ssg-prj-shared-services.iam.gserviceaccount.com` | [`infra/locals.tf`](../../../infra/locals.tf) |

**Compliance invariants**:
1. **100% EU Residency**: Secret Manager secrets replicate exclusively in `europe-west1`; BigQuery FinOps views reside in `EU`.
2. **Privacy by Design (`ADR-011`)**: Alert policies, log-based metrics, and probe reports capture zero user prompts, LLM answers, SQL result rows, or webhook tokens.
3. **Group-Only IAM (`ADR-006`)**: Zero individual `user:` bindings on Cloud Monitoring or Secret Manager; all notifications target `@sgb-smit.group` groups or shared spaces.

## 3. One-time Workspace, Secret Manager & ADO setup

Execute these steps once when bootstrapping or rotating a Google Chat space or incoming webhook:

1. **Authorize `@Google Cloud Monitoring` in the Platform Alerts Google Chat space** (required for Terraform `type = "google_chat"` notification channels):
   - Open the **Platform Alerts** space (`https://chat.google.com/room/AAQAcJVsT5g`) in Google Workspace as a Space Manager.
   - Click the space name → **Apps & integrations** → **+ Add apps** → add **Google Cloud Monitoring**.
   - In Google Cloud Console (**Monitoring → Alerting → Edit notification channels → Google Chat**), verify/complete the one-time Workspace link for `spaces/AAQAcJVsT5g`, then set `platform_alerts_google_chat_space_id = "spaces/AAQAcJVsT5g"` via Pull Request in the owning repository `.tfvars`.
2. **Create distinct Incoming Webhooks for scheduled probes and PR reviews**:
   - In **Platform Alerts** (`spaces/AAQAcJVsT5g`): **Apps & integrations → Webhooks → + Add webhooks** (`SGB Platform Probe`). Copy the `https://chat.googleapis.com/v1/spaces/...` URL.
   - In **PR Review Tracking** (separate Google Chat space): create a second webhook (`SGB PR Review Tracker`). Never reuse the Platform Alerts webhook URL (`pr_review_notify.py` fails closed if both match).
3. **Populate EU Secret Manager versions out-of-band** (never commit webhook URLs to Git):
   ```bash
   gcloud secrets versions add google-chat-platform-alerts-webhook-url \
     --project=ssg-prj-shared-services --data-file=/path/to/platform_alerts_webhook.txt
   gcloud secrets versions add google-chat-pr-reviews-webhook-url \
     --project=ssg-prj-shared-services --data-file=/path/to/pr_reviews_webhook.txt
   ```
4. **Set encrypted Azure DevOps Variable Group secrets**:
   - `vg-gcp-platform-prod`: set secret variables `GCHAT_WEBHOOK_PLATFORM_ALERTS` and `GCHAT_WEBHOOK_PR_REVIEWS`.
   - `vg-gcp-agents-dev` & `vg-gcp-agents-prod`: set `GCHAT_WEBHOOK_AGENTS_DEV` and `GCHAT_WEBHOOK_AGENTS_PROD`.

## 4. Alert inventory and incident triage procedures

Every alert carries `[DEV]` (`ssg-prj-*-dev`) or `[PROD]` (`ssg-prj-*-prod`). Production breaches from the scheduled probe and FinOps scripts include `<users/all>` in Google Chat alongside corporate group email; Cloud Monitoring alert policies notify the configured Chat channel and corporate group email, while `[DEV]` alerts stay non-paging in the shared channel for rapid developer feedback.

| Domain & Source Repo | Trigger Condition & Window | Primary Channels | Step-by-Step Triage |
| :--- | :--- | :--- | :--- |
| **SAP Datasphere Ingestion**<br>`sgb-dp-data-integrations` | Post-retry Cloud Run Job failure or missed 26h daily schedule (`landing_sap`) | Platform Alerts Chat + `grp-sgb-data-engineers@sgb-smit.group` | 1. Inspect Cloud Run Job execution logs in `ssg-prj-data-{dev,prod}`.<br>2. If timeout/5xx on `europe-west4` egress, run [Diagnose and recover cloud networking and hybrid connectivity](networking-hybrid-connectivity.md) §3.1 (`34.34.91.81/32` allowlist check).<br>3. Re-trigger job via ADO / Cloud Scheduler once upstream recovers. |
| **Dataform Assertions & Workflows**<br>`sgb-dp-data-modelling` | `dataform.googleapis.com` workflow or `staging_assertions` failure (`0` threshold, within 5m) | Platform Alerts Chat + `grp-sgb-data-engineers@sgb-smit.group` | 1. Open **BigQuery → Dataform → `sgb-data-model` → Workflow Execution Logs** in `ssg-prj-data-{dev,prod}`.<br>2. Query the failing view in `staging_assertions` (using group reader access) to inspect offending keys.<br>3. Fix upstream source mapping or `.sqlx` transformation via 4-eyes PR (`mart`/`serving_*` remain protected from corrupt refresh). |
| **MCP Cloud Run Availability**<br>`sgb-dp-mcp` | Cloud Run `5xx` responses or readiness probe failures across 3 consecutive 1-minute checks (`3m`) | Platform Alerts Chat + `grp-sgb-platform-engineers@sgb-smit.group` | 1. Check Cloud Run revision logs in `ssg-prj-agents-{dev,prod}` (`resource.type="cloud_run_revision"`).<br>2. Verify `SGB_MCP_ENABLED` kill switch and downstream OAuth/API reachability.<br>3. If caused by a recent release, execute `mcp/rollback.yml` via `sgb-dp-mcp` pipeline. |
| **Vertex AI Agent Runtime Errors**<br>`sgb-dp-agents` | Elevated Reasoning Engine error log metric (`aiplatform.googleapis.com/ReasoningEngine`, `5m` window, zero payload capture) | Platform Alerts Chat + `grp-sgb-platform-engineers@sgb-smit.group` | 1. Filter Cloud Logging by `resource.labels.reasoning_engine_id` in `ssg-prj-agents-{dev,prod}`.<br>2. Check Vertex AI model quota (`429`), Entra/OAuth token exchange (`ADR-016`), or per-agent GCS bucket IAM.<br>3. Roll back engine slot if needed via `agents/rollback.yml`. |
| **Hourly Agent & MCP Probe**<br>`sgb-dp-agents` (`sgb-dp-agents-probe` / `-dev`) | Hourly synthetic check (`sa-ado-probe-{dev,prod}`): ADK/A2A `"Authorization required"` gate, GE listing, MCP `Ready` + `tools/list` | `GCHAT_WEBHOOK_AGENTS_{DEV,PROD}` + `probe-*.json` build artifact | 1. Open the linked ADO build run and inspect `PASS`/`REMARK`/`FAIL` lines.<br>2. If an agent answered without `"Authorization required"`, treat as a **P1 auth-gate regression (`ADR-016`)** and roll back immediately.<br>3. If `REMARK` reports missing Gemini Enterprise listing or `agentAuthorization`, re-run the deploy pipeline for that agent and environment (publishing happens in the agent deploy pipeline, not `SyncDevInfra`). |
| **FinOps Daily Cost Anomaly**<br>`sgb-dp-platform` (`sgb-dp-finops-anomaly`) | Daily 09:00 UTC check on `serving.finops_daily_costs`: `daily_cost_eur >= 7d_avg * 1.50` AND `delta >= EUR 20.00` (`skip_on_missing_export: true`) | `GCHAT_WEBHOOK_PLATFORM_ALERTS` + `grp-sgb-platform-engineers@sgb-smit.group` | 1. Open the `finops-anomaly-*` JSON build artifact to identify breaching `project_id` and delta.<br>2. Query `ssg-prj-data-prod.serving.finops_daily_costs` and `serving.finops_agent_costs` grouped by `service_description`, `sku_description`, and `adk_agent_name`.<br>3. Throttle runaway workloads (`SGB_MCP_ENABLED=false` or agent retirement) if unexpected. |

## 5. Verification checklist (`dev`)

1. **Probe & Webhook Dry/Live Check**: Run `sgb-dp-agents-probe-dev` (`notify: always`) and verify a `[DEV] check` message lands in `spaces/AAQAcJVsT5g` without `<users/all>` and with zero prompt/answer text in the published `probe-1` artifact.
2. **FinOps Threshold & Delay Simulation**: Run `sgb-dp-finops-anomaly` with `environmentName: dev`, `pctThreshold: '0.01'`, `minDeltaEur: '0.01'` to confirm `[DEV][SGB-DP][FinOps]` Chat delivery, and with a future `targetDate` to verify `status=skipped_missing_export` (zero false-positive alerts).
3. **PR Review Isolation Check**: Run `sgb-dp-pr-review-notify` (`notify: always`) and confirm the pending PR summary arrives exclusively in the **PR Review Tracking** space with zero messages posted to **Platform Alerts**.

## 6. Phase 2 ServiceNow ITOM integration boundary

ServiceNow incident auto-creation is intentionally decoupled from Phase 1 (`ADR-009` / `AB#56076`). When SGB Corporate IT provides a ServiceNow Event Management / ITOM inbound webhook endpoint and MID/OAuth credentials in Phase 2:
1. Store the ServiceNow credential in `ssg-prj-shared-services` Secret Manager (`location = "europe-west1"`).
2. Add a secondary `google_monitoring_notification_channel` (`[PROD] ServiceNow ITOM`) in the **owning workload repositories' `infra/monitoring.tf`** (`sgb-dp-data-integrations`, `sgb-dp-data-modelling`, `sgb-dp-mcp`, `sgb-dp-agents`, where the alert policies reside — not `sgb-dp-platform/infra/monitoring.tf`), bound **only to `prod` `CRITICAL`/`ERROR` alert policies** (`[DEV]` alerts and PR review reminders never create ServiceNow tickets).
3. Attach the channel ID via `.tfvars` / Terraform outputs — zero alert policy metric filters or probe scripts need structural refactoring.
