---
type: Component
title: Access control checkpoint
description: Mandatory control guaranteeing least-privilege group RBAC, Zero-Human-Write on managed BigQuery datasets, serving-view isolation for consumers, and Dataplex column-level security.
kind: checkpoint
layer: checkpoints
owner_role: Platform team
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T13:05:00Z
sources:
  - id: bq-authorized-views
    resource: https://cloud.google.com/bigquery/docs/authorized-views
    title: "Authorized views in BigQuery (Google Cloud Documentation)"
  - id: bq-column-security
    resource: https://cloud.google.com/bigquery/docs/column-level-security-intro
    title: "Introduction to BigQuery column-level access control (Google Cloud Documentation)"
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - checkpoint-access-control
  - checkpoint
  - rbac
  - zero-human-write
  - bigquery
---

# Access control checkpoint

## 1. What it is

The Access control checkpoint is the mandatory control that guarantees permissions across GCP projects, Gemini Enterprise apps, and BigQuery datasets follow least privilege and Separation of Duties before go-live. It ensures that humans cannot directly mutate managed datasets (`Zero-Human-Write`), business consumers and AI agents read only governed serving views (`serving_*`), and restricted columns are protected by policy tags.

## 2. Google best practice

- Expose curated data to business consumers and applications through BigQuery authorized views (`serving_*`) so consumers never require direct access to raw landing or staging tables ([Authorized views in BigQuery](https://cloud.google.com/bigquery/docs/authorized-views)).
- Combine dataset-level group IAM with Dataplex policy tags for fine-grained column security on confidential and restricted attributes ([Introduction to BigQuery column-level access control](https://cloud.google.com/bigquery/docs/column-level-security-intro)).

## 3. SGB realization (simplest possible today)

SGB-SMIT enforces the Access control checkpoint through the Two-Tier IAM split and three-layer defense-in-depth architecture documented in [Platform Identity, Group Taxonomy, and Access Control](../../02-architecture/concepts/access-control.md) and [Granting User Access to Gemini Enterprise & Agents](../../02-architecture/concepts/gemini-enterprise-user-access.md):

1. **Two-tier repository boundary**: Organization-wide Cloud Identity groups and human memberships live exclusively in `sgb-dp-platform` (`infra/iam_groups.tf`, `infra/environments/prod.tfvars`), while workload repositories (`sgb-dp-data-modelling`, `sgb-dp-agents`, `sgb-dp-mcp`) bind those existing groups (`group:grp-sgb-*@sgb-smit.group`) to environment-specific projects, datasets, and services.
2. **Three-layer agent access control**:
   - **Layer 1 (Workplace app)**: Membership in `grp-sgb-gemini-enterprise-users@sgb-smit.group` grants `roles/discoveryengine.agentspaceUser`, `roles/aiplatform.user`, and `roles/discoveryengine.agentUser` on `ssg-prj-agent-apps-prod`.
   - **Layer 2 (Agent listing)**: Per-agent consumer access is scoped exclusively via per-environment named user lists (`environments.<env>.<slot>.listing_users`) in `agents/<name>/agent.yaml` ([ADR-014](../../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)).
   - **Layer 3 (Data layer)**: Agent service accounts and business analysts (`grp-sgb-data-analysts@sgb-smit.group`) read governed `serving_*` views and `mart` tables; they have zero access to `pre_landing_sap`, `landing_sap`, or `staging` in production.
3. **Zero-Human-Write and Policy Tags on BigQuery**: In `sgb-dp-data-modelling/infra/environments/prod.tfvars`, only automated identities (`sa-sap-ingest`, `sa-dataform-runner`, and the Dataform service agent) hold `roles/bigquery.dataEditor`. Human groups (`grp-sgb-data-engineers@sgb-smit.group`, `grp-sgb-platform-engineers@sgb-smit.group`) hold read-only or metadata-only roles, and `Restricted` columns require `roles/datacatalog.categoryFineGrainedReader` on Dataplex policy tags in `EU`.

## 4. Responsibilities

| Accountable | Responsible | Consulted |
| :--- | :--- | :--- |
| [Infosec](infosec.md), [Data product owners](data-product-owner.md) | [Platform team](platform-team.md) — Platform Engineers (`grp-sgb-platform-engineers@sgb-smit.group`) and Data Engineers (`grp-sgb-data-engineers@sgb-smit.group`) | Domain owners (`process-owner`, `solution-owner`) |

## 5. Evidence

How to verify this is in place:
- Inspect `datasets` and `data_engineers_dataset_roles` in `sgb-dp-data-modelling/infra/environments/prod.tfvars` confirming only service accounts hold `roles/bigquery.dataEditor`.
- Inspect `Checkov` results in Azure Pipelines (`CKV_GCP_117` blocking basic roles `roles/owner`, `roles/editor`, `roles/viewer`).
- Verify that `sgb-dp-platform/infra/iam_groups.tf` binds `grp-sgb-gemini-enterprise-users@sgb-smit.group` only to `ssg-prj-agent-apps-prod` and agent runtime invocation roles, with zero BigQuery dataset grants.

## 6. Used in

- Playbooks: [Govern company data](../playbooks/govern-company-data.md), [Manage platform and data access](../playbooks/manage-platform-and-data-access.md)
- Runbooks: [Update Cloud Identity group membership](../runbooks/update-cloud-identity-group-membership.md), [Provision Cloud Identity access group](../runbooks/provision-cloud-identity-access-group.md), `Mask or attach policy tags in Dataform` (planned in `sgb-dp-data-modelling`), `Grant BigQuery dataset and serving view access` (planned in `sgb-dp-data-modelling`)
- Related components: [Data product owner](data-product-owner.md), [Data products](data-products.md), [Identity checkpoint](checkpoint-identity.md), [Workforce identity & SCIM](workforce-identity-scim.md), [Governance enforcement](governance-enforcement.md), [Platform team](platform-team.md), [Infosec](infosec.md)
