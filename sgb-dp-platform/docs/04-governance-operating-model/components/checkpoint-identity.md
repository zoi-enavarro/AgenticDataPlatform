---
type: Component
title: Identity checkpoint
description: Mandatory control guaranteeing that every human user, CI/CD pipeline, and runtime workload acts under a known, managed SGB-SMIT identity with zero individual grants and zero static service account keys.
kind: checkpoint
layer: checkpoints
owner_role: Platform team
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T13:05:00Z
sources:
  - id: gcp-wif
    resource: https://cloud.google.com/iam/docs/workload-identity-federation
    title: "Workload Identity Federation (Google Cloud Documentation)"
  - id: gcp-sa-best-practices
    resource: https://cloud.google.com/iam/docs/best-practices-service-accounts
    title: "Best practices for working with service accounts (Google Cloud Documentation)"
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - checkpoint-identity
  - checkpoint
  - iam
  - wif
---

# Identity checkpoint

## 1. What it is

The Identity checkpoint is the mandatory control that guarantees every human user, CI/CD pipeline, data extractor, and AI agent on the platform acts under a verified, managed SGB-SMIT identity before any workload or access change reaches production. It prohibits individual `user:` IAM bindings, non-corporate email domains, and static Service Account JSON keys across all GCP projects.

## 2. Google best practice

- Use Workload Identity Federation (OIDC) for external CI/CD pipelines instead of exporting long-lived Service Account JSON keys ([Workload Identity Federation](https://cloud.google.com/iam/docs/workload-identity-federation)).
- Assign dedicated, single-purpose service accounts or managed Agent Identities to workloads and bind human users exclusively through Cloud Identity groups ([Best practices for working with service accounts](https://cloud.google.com/iam/docs/best-practices-service-accounts)).

## 3. SGB realization (simplest possible today)

SGB-SMIT enforces the Identity checkpoint across four identity classes as codified in [ADR-006](../../03-decisions/ADR-006-pragmatic-greenfield-governance-and-access-control.md), [ADR-008](../../03-decisions/ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md), [ADR-016](../../03-decisions/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md), and [Platform Identity, Group Taxonomy, and Access Control](../../02-architecture/concepts/access-control.md):

1. **Human identities**: Must belong to `@sgb-smit.group` groups managed in `sgb-dp-platform/infra/environments/prod.tfvars`. Terraform validation regexes in `infra/variables.tf` reject any email outside `@sgb-smit.group`, and Checkov/PR reviews reject direct `user:` IAM bindings.
2. **CI/CD pipeline identities (zero static keys)**: Azure DevOps pipelines authenticate via Workload Identity Federation (`google_iam_workload_identity_pool` in `sgb-dp-platform/infra/workload_identity.tf`) into segregated runner service accounts (`sa-ado-platform-prod` in `ssg-prj-shared-services`, `sa-ado-data-{dev,prod}`, `sa-ado-agents-{dev,prod}`, and `sa-ado-mcp-{dev,prod}`).
3. **Data pipeline identities**: Ingestion jobs and transformations execute under dedicated workload service accounts (`sa-sap-ingest@ssg-prj-data-{dev,prod}.iam.gserviceaccount.com` and `sa-dataform-runner@ssg-prj-data-{dev,prod}.iam.gserviceaccount.com`).
4. **Agent and MCP runtime identities**: Every deployed agent runs under a dedicated identity (`sa-<agent>@ssg-prj-agents-{dev,prod}.iam.gserviceaccount.com` or Vertex AI Reasoning Engine principal `principal://agents.global.org-800773337081.system.id.goog/...`), and pro-code agents calling MCP servers enforce end-user OAuth 2.0 delegation (`user_authorization: true` via `sgb-ge-user-auth`, [ADR-016](../../03-decisions/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)).

## 4. Responsibilities

| Accountable | Responsible | Consulted |
| :--- | :--- | :--- |
| [Infosec](infosec.md) | [Platform team](platform-team.md) | [Architecture board](architecture-board.md) |

## 5. Evidence

How to verify this is in place:
- Run `terraform validate` and `checkov` in `Stage 0 (Checks)` of `sgb-dp-platform` and `sgb-dp-data-modelling` to verify `@sgb-smit.group` regex validation and zero `user:` or static key resources.
- Inspect [`infra/workload_identity.tf`](../../../infra/workload_identity.tf) and [`infra/iam_groups.tf`](../../../infra/iam_groups.tf) in `sgb-dp-platform`.
- Run `uv run tasks.py check --all` in `sgb-dp-agents` to verify the static gate enforcing `user_authorization: true` on MCP tools ([ADR-016](../../03-decisions/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)).

## 6. Used in

- Playbooks: [Govern company data](../playbooks/govern-company-data.md), [Manage platform and data access](../playbooks/manage-platform-and-data-access.md)
- Runbooks: [Update Cloud Identity group membership](../runbooks/update-cloud-identity-group-membership.md), [Provision Cloud Identity access group](../runbooks/provision-cloud-identity-access-group.md)
- Related components: [Workforce identity & SCIM](workforce-identity-scim.md), [Access control checkpoint](checkpoint-access-control.md), [Governance enforcement](governance-enforcement.md), [Platform team](platform-team.md), [Infosec](infosec.md)
