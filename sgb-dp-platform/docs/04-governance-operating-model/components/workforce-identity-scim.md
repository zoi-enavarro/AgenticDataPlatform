---
type: Component
title: Workforce identity & SCIM
description: Central corporate identity boundary in Google Cloud Identity (@sgb-smit.group) and declarative group management that governs all human access to the SGB-SMIT platform.
kind: capability
layer: L4-platform-runtime
owner_role: Platform team
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T13:05:00Z
sources:
  - id: gcp-enterprise-identity
    resource: https://cloud.google.com/architecture/identity/best-practices-for-planning
    title: "Best practices for planning accounts and organizations (Google Cloud Architecture Center)"
  - id: gcp-group-management
    resource: https://cloud.google.com/iam/docs/groups-in-cloud-console
    title: "Manage groups in the Google Cloud console and Cloud Identity (Google Cloud Documentation)"
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - workforce-identity-scim
  - cloud-identity
  - iam-groups
---

# Workforce identity & SCIM

## 1. What it is

Workforce identity & SCIM provides the authoritative directory of human users (`@sgb-smit.group`) and role-based access groups in Google Cloud Identity (`customers/C01hjkk6r`) for GCP organization `800773337081`. It ensures that every employee and external partner authenticates with a single corporate identity and that group memberships are managed in one place across all platform projects.

## 2. Google best practice

- Federate corporate workforce identities into a single Google Cloud Identity organization and enforce a strict corporate domain boundary for all users and contractors ([Best practices for planning accounts and organizations](https://cloud.google.com/architecture/identity/best-practices-for-planning)).
- Manage access through role-based Cloud Identity groups rather than individual user bindings so onboarding and offboarding update entitlements atomically across all projects ([Manage groups in the Google Cloud console and Cloud Identity](https://cloud.google.com/iam/docs/groups-in-cloud-console)).

## 3. SGB realization (simplest possible today)

SGB-SMIT realizes workforce identity and group lifecycle management through Google Cloud Identity (`customers/C01hjkk6r`) and [Tier 1 (`sgb-dp-platform`) of the Two-Tier IAM architecture](../../02-architecture/concepts/access-control.md):

1. **Strict `@sgb-smit.group` corporate identity**: Every user holds a managed `@sgb-smit.group` account (`<firstname>.<lastname>@sgb-smit.group` for internal staff; `extern.<firstname>.<lastname>@sgb-smit.group` for external partners). External contractor addresses and Azure DevOps aliases (`@sgb-trafo.de`) are rejected by Terraform input validation regexes in [`infra/variables.tf`](../../../infra/variables.tf).
2. **Central group provisioning and membership in `sgb-dp-platform`**: Organization-level `google_cloud_identity_group` and `google_cloud_identity_group_membership` resources are provisioned exclusively in [`infra/iam_groups.tf`](../../../infra/iam_groups.tf) and [`infra/environments/prod.tfvars`](../../../infra/environments/prod.tfvars) via [`infra/modules/iam_group`](../../../infra/modules/iam_group/main.tf) (`grp-sgb-gemini-enterprise-users@sgb-smit.group`, `grp-sgb-platform-engineers@sgb-smit.group`, `grp-sgb-data-engineers@sgb-smit.group`, `grp-sgb-data-analysts@sgb-smit.group`, `grp-sgb-agent-developers@sgb-smit.group`, and `grp-sgb-security-auditors@sgb-smit.group`).
3. **Single-point revocation**: Workload repositories (`sgb-dp-data-modelling`, `sgb-dp-agents`, `sgb-dp-mcp`) set `create_cloud_identity_groups = false` and reference `group:grp-sgb-*@sgb-smit.group`. Removing a user from `prod.tfvars` in `sgb-dp-platform` revokes their access across all GCP projects in a single pipeline run.

## 4. Responsibilities

| Accountable | Responsible | Consulted |
| :--- | :--- | :--- |
| [Infosec](infosec.md) | [Platform team](platform-team.md) | Domain owners (`process-owner`, `data-product-owner`, `solution-owner`) |

## 5. Evidence

How to verify this is in place:
- Inspect [`infra/iam_groups.tf`](../../../infra/iam_groups.tf) and [`infra/environments/prod.tfvars`](../../../infra/environments/prod.tfvars) in `sgb-dp-platform` to view all provisioned `@sgb-smit.group` groups, owners, and members.
- Inspect `create_cloud_identity_groups = false` in `sgb-dp-data-modelling/infra/environments/dev.tfvars` and `prod.tfvars`.

## 6. Used in

- Playbooks: [Manage platform and data access](../playbooks/manage-platform-and-data-access.md)
- Runbooks: [Update Cloud Identity group membership](../runbooks/update-cloud-identity-group-membership.md), [Provision Cloud Identity access group](../runbooks/provision-cloud-identity-access-group.md)
- Related components: [Identity checkpoint](checkpoint-identity.md), [Access control checkpoint](checkpoint-access-control.md), [Platform team](platform-team.md), [Infosec](infosec.md)
