# `sgb-dp-platform` Custom Code Review Rules (`custom/rules.md`)

## 1. Objective Hard Violations (`category: "hard_violation"` -> `CLEAR_FAIL`)

- **`PLAT-FINOPS-001` (Mandatory FinOps Labels)**: Every labelable GCP resource in Terraform (`google_bigquery_dataset`, `google_storage_bucket`, `google_cloud_run_v2_service`, `google_secret_manager_secret`, etc.) MUST include the 4 standard FinOps labels (`environment`, `managed_by`, `cost_center`, `team`) via `local.common_labels` or explicit module label propagation.
- **`PLAT-RESIDENCY-001` (EU Region Residency)**: All regional GCP resources MUST be provisioned in `europe-west1` (with the sole ratified exception of `ADR-019`, which permits `europe-west4` for the PSC Network Attachment paired with `EU` multi-region BigQuery connections). Using `us`, `us-*`, `asia-*`, or `global` compute/storage regions is a hard violation.
- **`PLAT-IDENTITY-001` (Corporate Identity Boundary)**: Never grant IAM roles or listing access to external vendor identities (such as `@zoi.tech`) or raw individual `user:` bindings in Terraform where Google Workspace groups (`group:*@sgb-smit.group`) or Service Accounts are required.
- **`PLAT-SECURITY-001` (Zero Static Service Account Keys)**: Never provision `google_service_account_key` resources or commit static JSON credentials. All CI/CD and workload authentication MUST use Workload Identity Federation (`google_iam_workload_identity_pool_provider`).

## 2. Ambiguous / Architectural Escalation Triggers (`category: "judgement_call"` -> `AMBIGUOUS_ESCALATE_HUMAN`)

- **`PLAT-GOV-001` (Broad Cross-Project IAM Grants)**: Any new `roles/owner`, `roles/editor`, or custom organization/folder-level IAM role assignment in `infra/iam.tf` or `infra/locals.tf`.
- **`PLAT-GOV-002` (Workload Identity Federation Trust Conditions)**: Any modification to WIF attribute mappings, attribute conditions, or `local.service_accounts` pipeline bindings in `infra/workload_identity.tf` or `infra/locals.tf`.
- **`PLAT-GOV-003` (ADR & Knowledge Fabric Updates)**: Any new or amended Architectural Decision Record (`docs/03-decisions/**`) or Open Knowledge Format concept (`docs/**`) requires human Principal Architect sign-off.
