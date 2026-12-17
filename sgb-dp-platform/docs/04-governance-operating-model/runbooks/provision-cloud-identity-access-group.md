---
type: Runbook
title: Provision Cloud Identity access group
description: Creates a new organization-level Google Cloud Identity group (@sgb-smit.group) and binds its baseline host-project IAM roles in sgb-dp-platform.
owner_role: Platform team
skill: sgb-dp-agents/.agents/skills/provision-cloud-identity-access-group/SKILL.md (planned)
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T13:15:00Z
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - runbook
  - provision-cloud-identity-access-group
  - cloud-identity
  - terraform
---

# Provision Cloud Identity access group

## 1. Outcome

A new Google Cloud Identity group (`grp-sgb-<slug>@sgb-smit.group`) is created once at the organization level under customer `C01hjkk6r` (`800773337081`) with declared `@sgb-smit.group` owners, members, and baseline project IAM bindings, ready to be referenced by email across workload repositories (`sgb-dp-data-modelling`, `sgb-dp-agents`, `sgb-dp-mcp`).

## 2. Inputs and prerequisites

| Input | Example | Where it comes from |
| :--- | :--- | :--- |
| `group_email` | `grp-sgb-data-analysts@sgb-smit.group` or `grp-sgb-controlling-readers@sgb-smit.group` | Approved group taxonomy in [Platform Identity, Group Taxonomy, and Access Control](../../02-architecture/concepts/access-control.md) |
| `display_name` | `SGB Data Analysts` | Approved Azure DevOps work item (`AB#<id>`) |
| `description` | `Business and domain analysts accessing governed BigQuery serving views` | Approved Azure DevOps work item (`AB#<id>`) |
| `owners` | `["extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group"]` | Accountable group owner (`@sgb-smit.group`) |
| `members` | `["ana.rojas@sgb-smit.group"]` | Initial approved `@sgb-smit.group` members |
| `project_roles` | `["roles/discoveryengine.viewer"]` (or `[]` if roles are bound in a workload repo) | Target host project role list |

Required access: Contributor access to `sgb-dp-platform` and four-eyes approval on the `Apply_Prod` Azure Pipelines stage (`sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com`).

## 3. Steps

1. Create a feature branch from `main` in `sgb-dp-platform`:

   ```bash
   git checkout main && git pull origin main
   git checkout -b feat/provision-iam-group-AB-<work_item_id>
   ```

   Expected result: Working tree is switched to the new feature branch.

2. Declare the group email, owners, members, and roles variables in [`infra/variables.tf`](../../../infra/variables.tf) (including the `@sgb-smit.group` validation rule) and instantiate `module "iam_group"` in [`infra/iam_groups.tf`](../../../infra/iam_groups.tf):

   ```hcl
   module "custom_access_group" {
     source = "./modules/iam_group"

     project_id    = var.host_project_id
     customer_id   = local.resolved_customer_id
     group_email   = var.custom_group_email
     display_name  = "SGB <Group Display Name>"
     description   = "<Purpose and scope of the group>"
     project_roles = var.custom_group_roles
     members       = var.custom_group_members
     owners        = var.custom_group_owners

     depends_on = [
       google_project_service.host_iam_api,
       google_project_service.host_cloudidentity_api,
     ]
   }
   ```

   Expected result: Module block is added to `infra/iam_groups.tf` and corresponding values are populated in [`infra/environments/prod.tfvars`](../../../infra/environments/prod.tfvars).

3. Check formatting and validate the Terraform configuration:

   ```bash
   terraform -chdir=infra fmt -check
   terraform -chdir=infra init -backend=false
   terraform -chdir=infra validate
   ```

   Expected result: All commands exit with status `0` and Terraform prints `Success! The configuration is valid.`

4. Commit the changes, push the branch, and open a Pull Request targeting `main` in `sgb-dp-platform`:

   ```bash
   git add infra/variables.tf infra/iam_groups.tf infra/environments/prod.tfvars
   git commit -m "feat(iam): provision <group_email> access group AB#<work_item_id>"
   git push -u origin feat/provision-iam-group-AB-<work_item_id>
   ```

   Expected result: Azure Pipelines `Stage 0 (Checks)` and `Stage 2 (PR Validation)` pass and show `google_cloud_identity_group.this[0]` scheduled for creation.

5. Obtain four-eyes peer review approval, merge the Pull Request to `main`, and approve the `Apply_Prod` stage gate in Azure Pipelines.

   Expected result: `Apply_Prod` creates the Cloud Identity group, owner memberships, member bindings, and host project IAM bindings.

## 4. Verification

- Verify the group exists in Google Cloud Identity:

  ```bash
  gcloud identity groups describe "grp-sgb-<slug>@sgb-smit.group"
  ```

- Confirm the group's memberships (`OWNER` and `MEMBER` roles) match `infra/environments/prod.tfvars`:

  ```bash
  gcloud identity groups memberships list \
    --group-email="grp-sgb-<slug>@sgb-smit.group" \
    --format="table(preferredMemberKey.id,roles.name)"
  ```

## 5. Rollback

1. Revert the group provisioning commit in `sgb-dp-platform`, open a Pull Request targeting `main`, and run `Apply_Prod` after removing any downstream workload IAM bindings that reference the group email:

   ```bash
   git revert <commit_sha>
   ```

## 6. Used by

- Playbooks: [Govern company data](../playbooks/govern-company-data.md), [Manage platform and data access](../playbooks/manage-platform-and-data-access.md)
- Components: [Workforce identity & SCIM](../components/workforce-identity-scim.md), [Identity checkpoint](../components/checkpoint-identity.md), [Access control checkpoint](../components/checkpoint-access-control.md), [Platform team](../components/platform-team.md)
