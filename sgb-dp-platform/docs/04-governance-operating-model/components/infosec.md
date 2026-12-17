---
type: Component
title: Infosec
description: SGB-SMIT information security role accountable for data classification tiers, identity boundary rules, content screening baselines, and quarterly access audits.
kind: role
layer: L4-platform-runtime
owner_role: Infosec
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T13:00:00Z
sources:
  - id: gcp-security-foundations
    resource: https://cloud.google.com/architecture/blueprints/security-foundations
    title: "Enterprise foundations blueprint (Google Cloud Architecture Center)"
  - id: bq-column-security
    resource: https://cloud.google.com/bigquery/docs/column-level-security-intro
    title: "Introduction to BigQuery column-level access control (Google Cloud Documentation)"
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - infosec
  - role
  - security
---

# Infosec

## 1. What it is

Infosec is the SGB-SMIT group security governance role accountable for defining information security boundaries, data confidentiality rules, and compliance controls on the platform. Instead of reviewing every individual code deployment, Infosec defines the security policies that the [Platform team](platform-team.md) codifies into the six mandatory checkpoints and verifies compliance through audit logs and quarterly access reviews.

## 2. Google best practice

- Define a clear security baseline covering identity federation, least-privilege group RBAC, regional data residency, and audit logging, and enforce it through automated CI/CD checks ([Enterprise foundations blueprint](https://cloud.google.com/architecture/blueprints/security-foundations)).
- Classify sensitive data columns using a central catalog taxonomy and restrict access via column-level policy tags rather than duplicating filtered tables ([Introduction to BigQuery column-level access control](https://cloud.google.com/bigquery/docs/column-level-security-intro)).

## 3. SGB realization (simplest possible today)

At SGB-SMIT, Infosec governance (aligned with Workstream 6 IT Governance, **ISO/IEC 27001:2022**, **ISO/IEC 27017 & 27018**, **EU GDPR**, and the **EU NIS2 Directive**) operates through five concrete controls codified in [ADR-006](../../03-decisions/ADR-006-pragmatic-greenfield-governance-and-access-control.md) and [Platform Identity, Group Taxonomy, and Access Control](../../02-architecture/concepts/access-control.md):

1. **Identity and domain boundary (`ISO/IEC 27001 A.5.15–A.5.18`, `NIS2`)**: Mandates that all human access uses corporate `@sgb-smit.group` identities in Google Cloud Identity (`customers/C01hjkk6r`), zero individual `user:` grants on GCP projects or BigQuery datasets (with per-agent Gemini Enterprise listing visibility scoped to named `@sgb-smit.group` users in `listing_users` per [ADR-014](../../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)), and zero static service account JSON keys (Workload Identity Federation only).
2. **Exception-based data confidentiality taxonomy — `Internal` by default (`ISO/IEC 27001 A.5.12–A.5.13`, `A.8.11`, `ISO/IEC 27018`)**: Defines the active sensitivity levels (`Internal`, `Confidential`, and `Restricted`; `Public` is not used as no platform data is exposed outside `@sgb-smit.group`). All columns default to `Internal` without manual tagging; only `Confidential` and `Restricted` exception columns are flagged and approved by the [Data product owner](data-product-owner.md) and enforced via `serving_*` [Authorized Serving Views](../../01-overview/glossary.md) or [Dataplex Policy Tags](../../01-overview/glossary.md) (`roles/datacatalog.categoryFineGrainedReader`) in the `EU` multi-region, with Infosec informed when `Restricted` columns or new access groups are configured (and consulted on classification escalations) so day-to-day data releases are never bottlenecked.
3. **Runtime, residency, and CI security gates (`ISO/IEC 27001 A.8.32`, `ISO/IEC 27017`, `GDPR Art. 25 & 32`, `NIS2`)**: Approves Checkov security policy baselines (`CKV_GCP_*`) enforcing 100% EU data residency (`EU`, `eu`, `europe-west1`, `europe-west3`), Gitleaks secret scanning, Secure Web Proxy egress whitelisting (`ssg-agent-gateway`), and Model Armor / Sensitive Data Protection (`model-armor-sdp`) rules.
4. **Data retention, pseudonymization, and incident revocation (`ISO/IEC 27001 A.5.24–A.5.28`, `A.8.10`, `GDPR Art. 5(1)(e)`)**: Enforces corporate data retention and archival schedules on [Data products](data-products.md), HMAC-SHA256 pseudonymization of user telemetry ([ADR-011](../../03-decisions/ADR-011-standard-agent-feedback-and-telemetry.md)), and the 2-hour urgent access revocation SLA in [Manage platform and data access](../playbooks/manage-platform-and-data-access.md).
5. **Quarterly access audit and logging review (`ISO/IEC 27001 A.5.18`, `A.8.15`)**: Reviews the declarative group memberships in [`infra/environments/prod.tfvars`](../../../infra/environments/prod.tfvars), BigQuery dataset bindings in `sgb-dp-data-modelling/infra/environments/prod.tfvars`, and Cloud Audit Logs once per quarter.

## 4. Responsibilities

| Accountable | Responsible | Consulted |
| :--- | :--- | :--- |
| [Infosec](infosec.md) (SGB IT Security / WS6 Lead) | [Platform team](platform-team.md) | [Architecture board](architecture-board.md), [Data product owners](data-product-owner.md) |

## 5. Evidence

How to verify this is in place:
- Inspect [`infra/environments/prod.tfvars`](../../../infra/environments/prod.tfvars) in `sgb-dp-platform` and [`docs/02-architecture/concepts/access-control.md`](../../02-architecture/concepts/access-control.md) to verify 100% `@sgb-smit.group` group-based membership and Zero-Human-Write dataset rules.
- Inspect Cloud Audit Logs in `ssg-prj-agent-apps-prod` and `ssg-prj-data-prod` and Checkov validation steps in Azure Pipelines.

## 6. Used in

- Playbooks: [Govern company data](../playbooks/govern-company-data.md), [Manage platform and data access](../playbooks/manage-platform-and-data-access.md)
- Runbooks: [Update Cloud Identity group membership](../runbooks/update-cloud-identity-group-membership.md), [Provision Cloud Identity access group](../runbooks/provision-cloud-identity-access-group.md), `Mask or attach policy tags in Dataform` (planned in `sgb-dp-data-modelling`)
- Related components: [Governance enforcement](governance-enforcement.md), [Data product owner](data-product-owner.md), [Data products](data-products.md), [Platform team](platform-team.md), [Architecture board](architecture-board.md), [Identity checkpoint](checkpoint-identity.md), [Access control checkpoint](checkpoint-access-control.md)
