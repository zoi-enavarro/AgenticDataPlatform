---
type: Component
title: Platform team
description: Central engineering hub team comprising Platform Engineers and Data Engineers, accountable for operating the 5-project GCP topology, Cloud Identity access groups, Medallion data pipelines, CI/CD pipeline templates, and mandatory governance checkpoints.
kind: role
layer: L4-platform-runtime
owner_role: Platform team
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T18:50:00Z
sources:
  - id: gcp-platform-engineering
    resource: https://cloud.google.com/solutions/platform-engineering
    title: "Platform engineering on Google Cloud (Google Cloud Solutions)"
  - id: gcp-iam-best-practices
    resource: https://cloud.google.com/iam/docs/using-iam-securely
    title: "Use IAM securely (Google Cloud Documentation)"
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - platform-team
  - role
  - hub
---

# Platform team

## 1. What it is

The Platform team is the central engineering Hub that builds, secures, and operates the shared Google Cloud foundation, Medallion data pipelines, CI/CD delivery pipelines, and identity control plane for SGB-SMIT. Under the Platform team are two specialist engineering roles — **Platform Engineers** (cloud infrastructure, identity, and CI/CD) and **Data Engineers** (source ingestion, Dataform modeling, and BigQuery security) — who provide self-service templates and enforce the six mandatory checkpoints so domain teams can build data products and AI agents safely.

## 2. Google best practice

- Establish a central Cloud Platform Engineering function that codifies networking, identity, logging, and deployment pipelines as reusable self-service guardrails for product teams ([Platform engineering on Google Cloud](https://cloud.google.com/solutions/platform-engineering)).
- Grant engineers predefined observability, development, and security review roles while executing all production infrastructure, IAM, and data mutations through automated CI/CD service accounts ([Use IAM securely](https://cloud.google.com/iam/docs/using-iam-securely)).

## 3. SGB realization (simplest possible today)

At SGB-SMIT, the Platform team is realized through two specialist Cloud Identity groups defined in [`infra/iam_groups.tf`](../../../infra/iam_groups.tf) and [`infra/environments/prod.tfvars`](../../../infra/environments/prod.tfvars) in `sgb-dp-platform`:

1. **Platform Engineers (`grp-sgb-platform-engineers@sgb-smit.group`)**:
   - **Permissions**: Holds predefined read-only observability and audit roles (`roles/iam.securityReviewer`, `roles/logging.viewer`, `roles/monitoring.viewer`) across `ssg-prj-agent-apps-prod`, `ssg-prj-networking-hub`, `ssg-prj-shared-services`, `ssg-prj-data-dev`, and `ssg-prj-data-prod`. Holds zero human write or administrative roles on production projects or BigQuery datasets; all mutations execute via the control-plane runner `sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com` or workload runners.
   - **Owned repositories & decisions**: Operates `sgb-dp-platform` (central IAM groups, WIF pools, networking hub, shared services, and OKF governance bundle) and `sgb-dp-pipeline-templates` (standardized Terraform, Dataform, and Agent CI/CD templates); executes Cloud Identity group and membership changes after business owner sign-off.
2. **Data Engineers (`grp-sgb-data-engineers@sgb-smit.group`)**:
   - **Permissions**: Holds Dataform authoring and BigQuery read/job roles in `ssg-prj-data-dev` (`roles/dataform.editor`, `roles/bigquery.jobUser`, `roles/bigquery.dataViewer`, plus `roles/iam.serviceAccountUser` on `sa-dataform-runner@ssg-prj-data-dev`) and read-only inspection roles in `ssg-prj-data-prod` (`roles/dataform.viewer`, `roles/bigquery.dataViewer`). All production table writes and dataset IAM changes execute exclusively via `sa-dataform-runner` and `sa-ado-data-prod` (`Zero-Human-Write`).
   - **Owned repositories & decisions**: Operates `sgb-dp-data-integrations` (source extractors) and `sgb-dp-data-modelling` (Medallion `landing_<source>` -> `staging` -> `mart` -> `serving_*` pipelines, Dataform data quality assertions, Dataplex policy tags, and dataset IAM bindings).

## 4. Responsibilities

| Accountable | Responsible | Consulted |
| :--- | :--- | :--- |
| [Platform team](platform-team.md) (Platform Lead) | [Platform team](platform-team.md) — Platform Engineers (`grp-sgb-platform-engineers@sgb-smit.group`) and Data Engineers (`grp-sgb-data-engineers@sgb-smit.group`) | [Architecture board](architecture-board.md), [Infosec](infosec.md) |

## 5. Evidence

How to verify this is in place:
- Inspect `module "platform_engineers_group"` and `module "data_engineers_group"` in [`infra/iam_groups.tf`](../../../infra/iam_groups.tf) and [`infra/environments/prod.tfvars`](../../../infra/environments/prod.tfvars).
- Inspect `platform_engineers_project_roles`, `data_engineers_project_roles`, and `data_engineers_dataset_roles` in `sgb-dp-data-modelling/infra/environments/prod.tfvars` confirming read-only production visibility with zero human write access.

## 6. Used in

- Playbooks: [Govern company data](../playbooks/govern-company-data.md), [Manage platform and data access](../playbooks/manage-platform-and-data-access.md)
- Runbooks: [Update Cloud Identity group membership](../runbooks/update-cloud-identity-group-membership.md), [Provision Cloud Identity access group](../runbooks/provision-cloud-identity-access-group.md), `Mask or attach policy tags in Dataform` (planned in `sgb-dp-data-modelling`), `Grant BigQuery dataset and serving view access` (planned in `sgb-dp-data-modelling`)
- Related components: [Governance enforcement](governance-enforcement.md), [Workforce identity & SCIM](workforce-identity-scim.md), [Identity checkpoint](checkpoint-identity.md), [Access control checkpoint](checkpoint-access-control.md), [Standard release route](release-route.md)
