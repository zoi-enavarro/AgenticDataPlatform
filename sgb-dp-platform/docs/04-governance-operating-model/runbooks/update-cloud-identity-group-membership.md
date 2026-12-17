---
type: Runbook
title: Update Cloud Identity group membership
description: Updates human user membership in an organization-level SGB-SMIT Cloud Identity access group (@sgb-smit.group) via Terraform in sgb-dp-platform.
owner_role: Platform team
skill: sgb-dp-agents/.agents/skills/update-cloud-identity-group-membership/SKILL.md (planned)
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T13:15:00Z
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - runbook
  - update-cloud-identity-group-membership
  - cloud-identity
  - iam
---

# Update Cloud Identity group membership

## 1. Outcome

The target user (`@sgb-smit.group`) is added to (or removed from) the specified Google Cloud Identity group (`grp-sgb-*@sgb-smit.group`) under customer `C01hjkk6r`, and their corresponding GCP project and Gemini Enterprise entitlements are active (or revoked) across all bound projects.

## 2. Inputs and prerequisites

| Input | Example | Where it comes from |
| :--- | :--- | :--- |
| `user_email` | `extern.marina.surendra@sgb-smit.group` | Approved Azure DevOps work item (`AB#<id>`) |
| `target_group_variable` | `gemini_enterprise_user_members`, `platform_engineers_members`, or `data_engineers_members` | Playbook step in [Manage platform and data access](../playbooks/manage-platform-and-data-access.md) |
| `target_group_email` | `grp-sgb-gemini-enterprise-users@sgb-smit.group`, `grp-sgb-platform-engineers@sgb-smit.group`, or `grp-sgb-data-engineers@sgb-smit.group` | Group email corresponding to `target_group_variable` in [`infra/environments/prod.tfvars`](../../../infra/environments/prod.tfvars) |
| `action` | `add` (onboarding) or `remove` (offboarding) | Approved Azure DevOps work item (`AB#<id>`) |
| `work_item_id` | `AB#55639` | Azure DevOps sprint backlog |

Required access: Contributor access to create a feature branch and Pull Request in `sgb-dp-platform`, plus membership in `grp-sgb-platform-engineers@sgb-smit.group` (or designated production gatekeeper) to approve the `Apply_Prod` stage in Azure Pipelines. The CI/CD control-plane runner `sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com` must be an `OWNER` of the target group under `customers/C01hjkk6r`.

## 3. Steps

1. Create a feature branch from `main` in `sgb-dp-platform`:

   ```bash
   git checkout main && git pull origin main
   git checkout -b feat/iam-group-membership-AB-<work_item_id>
   ```

   Expected result: Working tree is on the new feature branch tracking the latest `main`.

2. Edit [`infra/environments/prod.tfvars`](../../../infra/environments/prod.tfvars) and add (in alphabetical order) or remove `user_email` inside the target list (`gemini_enterprise_user_members`, `platform_engineers_members`, or `data_engineers_members`):

   ```hcl
   gemini_enterprise_user_members = [
     "ana.rojas@sgb-smit.group",
     "extern.marina.surendra@sgb-smit.group",
   ]
   ```

   Expected result: `git diff infra/environments/prod.tfvars` shows only the intended `@sgb-smit.group` email addition or removal.

3. Format and validate the Terraform configuration locally:

   ```bash
   terraform -chdir=infra fmt -check
   terraform -chdir=infra init -backend=false
   terraform -chdir=infra validate
   ```

   Expected result: All commands exit with status `0`, no unformatted file output is reported, and Terraform prints `Success! The configuration is valid.`

4. Commit the change, push the feature branch, and open a Pull Request targeting `main` in `sgb-dp-platform` linked to `AB#<work_item_id>`:

   ```bash
   git add infra/environments/prod.tfvars
   git commit -m "feat(iam): update group membership for AB#<work_item_id>"
   git push -u origin feat/iam-group-membership-AB-<work_item_id>
   ```

   Expected result: Pull Request triggers Azure Pipelines `Stage 0 (Checks)` (`terraform fmt -check`, `tflint`, `gitleaks`, `checkov`) and `Stage 2 (PR Validation)`, displaying the planned `google_cloud_identity_group_membership.members["<user_email>"]` create or destroy action.

5. Obtain four-eyes peer review approval (`requesterCannotBeApprover: true`), merge the Pull Request to `main`, and approve the `Apply_Prod` stage gate in Azure Pipelines.
   - **Urgent 2-hour revocation fast-track**: For immediate security incidents or urgent offboarding ([Manage platform and data access §5](../playbooks/manage-platform-and-data-access.md#5-escalation)), any on-duty Platform Lead, Architect, or designated [Infosec](../components/infosec.md) reviewer may provide immediate four-eyes Pull Request and `Apply_Prod` approval (including out of hours). If Azure Pipelines is unavailable during an active incident, a designated Cloud Identity / Organization Administrator may immediately remove the member (`gcloud identity groups memberships delete`) or suspend the `@sgb-smit.group` account in Entra ID / Cloud Identity and reconcile `infra/environments/prod.tfvars` via a Pull Request on the next business day.

   Expected result: `Apply_Prod` completes `terraform apply` with `0` errors.

## 4. Verification

- Inspect the `Apply_Prod` pipeline log in Azure DevOps and confirm `google_cloud_identity_group_membership.members["<user_email>"]` reports `Creation complete` (for `add`) or `Destruction complete` (for `remove`).
- Run the Cloud Identity membership verification command for `<target_group_email>`:

  ```bash
  gcloud identity groups memberships list \
    --group-email="<target_group_email>" \
    --format="table(preferredMemberKey.id,roles.name)"
  ```

## 5. Rollback

1. Revert the membership commit on a new branch in `sgb-dp-platform`, open a Pull Request targeting `main`, and run `Apply_Prod` to restore the previous `google_cloud_identity_group_membership` state:

   ```bash
   git revert <commit_sha>
   ```

## 6. Used by

- Playbooks: [Manage platform and data access](../playbooks/manage-platform-and-data-access.md)
- Components: [Workforce identity & SCIM](../components/workforce-identity-scim.md), [Identity checkpoint](../components/checkpoint-identity.md), [Access control checkpoint](../components/checkpoint-access-control.md), [Platform team](../components/platform-team.md)
