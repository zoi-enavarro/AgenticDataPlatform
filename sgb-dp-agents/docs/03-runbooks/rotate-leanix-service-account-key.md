---
title: "Rotate LeanIX service account key"
type: runbook
status: draft
owner_role: "Security engineer"
skill: none
generated: false
stale_after: "2027-02-15"
---

# Rotate LeanIX service account key

## 1. Outcome

A new SAP LeanIX API token is generated, stored as the latest version of `sgb-leanix-api-token` in Google Secret Manager (`ssg-prj-agents-dev` and `ssg-prj-agents-prod`), verified against the synchronization job, and the retired token version is safely destroyed.

## 2. Inputs and prerequisites

| Input | Example | Where it comes from |
| :--- | :--- | :--- |
| `secret_name` | `sgb-leanix-api-token` | Google Secret Manager secret ID |
| `token_name` | `sgb-agent-platform-sync-2026-11` | LeanIX API Token naming scheme |
| `project_id` | `ssg-prj-agents-dev` | GCP project ID hosting sync jobs |

Required access: LeanIX Administrator privileges to generate API tokens; Secret Manager Admin role (`roles/secretmanager.admin`) on target GCP projects.

## 3. Steps

1. Generate a new API token in the SGB-SMIT LeanIX portal:
   - Navigate to **Administration** > **API Tokens**.
   - Create token named `sgb-agent-platform-sync-<YYYY-MM>` with 90-day expiry.
   - Hold token value in memory (never write to disk or unencrypted `.env` files).

   Expected result: New active token generated in LeanIX.

2. Add a new secret version to Google Secret Manager:

   ```bash
   echo -n "$NEW_LEANIX_TOKEN" | gcloud secrets versions add sgb-leanix-api-token \
     --project="ssg-prj-agents-dev" \
     --data-file=-
   ```

   Expected result: Command returns new version number (e.g. `version 3`) in `ENABLED` state.

3. Trigger a test run of the catalog synchronization job:

   ```bash
   gcloud run jobs execute sgb-leanix-catalog-sync \
     --project="ssg-prj-agents-dev" \
     --region="europe-west1" \
     --wait
   ```

   Expected result: Job execution finishes with status `Ready: True` and zero authentication errors in Cloud Logging.

4. Destroy the deprecated secret version after a 24-hour verification window:

   ```bash
   gcloud secrets versions destroy <PREVIOUS_VERSION> \
     --secret="sgb-leanix-api-token" \
     --project="ssg-prj-agents-dev" \
     --quiet
   ```

   Expected result: Previous version status changes to `DESTROYED`.

## 4. Verification

- Verify the latest secret version is enabled and active:

  ```bash
  gcloud secrets versions list sgb-leanix-api-token \
    --project="ssg-prj-agents-dev" \
    --format="table(name,state,createTime)"
  ```

- Confirm Cloud Run job logs show successful metadata sync without 401/403 errors:

  ```bash
  gcloud logging read \
    'resource.type="cloud_run_job" AND resource.labels.job_name="sgb-leanix-catalog-sync" AND severity>=ERROR' \
    --project="ssg-prj-agents-dev" \
    --limit=5
  ```

## 5. Rollback

1. If the new token fails authentication:
   - Enable previous secret version: `gcloud secrets versions enable <PREVIOUS_VERSION> --secret=sgb-leanix-api-token --project=ssg-prj-agents-dev`.
   - Destroy the malfunctioning new version: `gcloud secrets versions destroy <NEW_VERSION> --secret=sgb-leanix-api-token --project=ssg-prj-agents-dev --quiet`.

## 6. Used by

- Playbooks: [Pipeline gate failures](../04-playbooks/pipeline-gate-failures.md)
- Architecture: [Authentication and tokens](../01-agent-architecture/authentication-and-tokens.md)
