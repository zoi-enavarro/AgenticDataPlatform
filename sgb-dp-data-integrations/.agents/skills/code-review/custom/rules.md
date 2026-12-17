# `sgb-dp-data-integrations` Custom Code Review Rules (`custom/rules.md`)

## 1. Objective Hard Violations (`category: "hard_violation"` -> `CLEAR_FAIL`)

- **`INT-SECURITY-001` (No Hardcoded Credentials, Static Keys, or Root Containers)**: Never hardcode API keys, OAuth client secrets, SAP Datasphere passwords, or static service account keys in Python code, Dockerfiles, or Terraform. Secrets MUST be injected from Google Cloud Secret Manager (`google_secret_manager_secret`), and every `integrations/*/Dockerfile` MUST declare a non-root `USER`.
- **`INT-RESIDENCY-001` (Approved EU Data-Plane Residency & FinOps Labels)**: All Cloud Run v2 jobs/services, Artifact Registry repositories, and regional Cloud Storage buckets MUST use `europe-west3` (or `europe-west1`), Secret Manager replicas MUST use `europe-west1` (or `europe-west3`), BigQuery landing datasets (`landing_*`) and Dataplex/Knowledge Catalog resources MUST use `EU`/`eu`, and `ADR-019` PSC Network Attachments may use `europe-west4`. Any non-EU location (`us`, `us-*`, `asia-*`, `global`) is a hard violation. All labelable Terraform resources MUST carry the 4 FinOps labels (`environment`, `managed_by`, `cost_center`, `team`).
- **`INT-RELIABILITY-001` (Explicit Timeouts & Idempotent Landing Writes)**: Outbound HTTP/database connector calls MUST specify explicit timeouts and retry/backoff policies, and ingestion pipelines must write to `landing_*` in an idempotent or partition-isolated manner.

## 2. Ambiguous / Architectural Escalation Triggers (`category: "judgement_call"` -> `AMBIGUOUS_ESCALATE_HUMAN`)

- **`INT-SCHEMA-001` (Unspecified Schema Evolution or Breaking Payload Changes)**: Changes to source extraction schemas (`integrations/**/config/*.yaml`), watermarking/delta extraction logic, or dead-letter handling behavior that are not explicitly specified in the linked Azure DevOps Work Item (`AB#<id>`).
- **`INT-SCHED-001` (Extraction Frequency & Quota Trade-offs)**: Modifications to Cloud Scheduler cron intervals, batch concurrency, or full-load vs incremental extraction strategies that impact upstream SAP Datasphere or API rate limits.
