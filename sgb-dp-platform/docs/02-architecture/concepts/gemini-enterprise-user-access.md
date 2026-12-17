---
type: TechnicalConcept
title: "Granting User Access to Gemini Enterprise & Agents"
---

# Granting User Access to Gemini Enterprise & Agents

**Related Work Items**: AB#54689, AB#54936, AB#54937, AB#54938, AB#53559, AB#54784, AB#56274  
**Related ADRs**: [ADR-006](../../03-decisions/ADR-006-pragmatic-greenfield-governance-and-access-control.md), [ADR-008](../../03-decisions/ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md), [ADR-009](../../03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md), [ADR-010](../../03-decisions/ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md), [ADR-014](../../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md), [ADR-016](../../03-decisions/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)  
**Target Host Project**: `ssg-prj-agent-apps-prod` (`111908506219`, location `eu`)  
**Repository**: `sgb-dp-platform` (`infra/iam_groups.tf`, `infra/modules/iam_group`)

---

## 1. Access Control Model (Three-Layer Defense-in-Depth)

In accordance with **[ADR-006](../../03-decisions/ADR-006-pragmatic-greenfield-governance-and-access-control.md)**, **[ADR-009](../../03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md)**, and the **Zero Individual Grants** standard, human users are never granted direct `user:` IAM bindings on Google Cloud projects or BigQuery datasets. The only exception is `roles/discoveryengine.agentUser` on a single agent listing for the named `listing_users` of that environment slot (**[ADR-014](../../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)**). Access to the Gemini Enterprise workplace interface and published agents is governed through three decoupled layers:

```mermaid
flowchart LR
    U["Human User<br>(*@sgb-smit.group)"] --> G1["1. App-Level Group<br>grp-sgb-gemini-enterprise-users@sgb-smit.group"]
    U --> G2["2. Named Users per Listing<br>environments.&lt;env&gt;.&lt;slot&gt;.listing_users (agent.yaml)"]
    G1 -->|"roles/discoveryengine.agentspaceRestrictedUser<br>roles/aiplatform.user<br>(agentspaceUser per engine, prod app only)"| P["Host Project (eu)<br>ssg-prj-agent-apps-prod<br>• gemini-enterprise-app-prod<br>• gemini-enterprise-app-dev_1789459096736"]
    G2 -->|"roles/discoveryengine.agentUser<br>on the listing only (user:&lt;email&gt;)"| A["Agent Listing (eu)<br>in Gemini Enterprise<br>(sgb-dp-agents/agent.yaml)"]
    A -->|"Invokes Reasoning Engine<br>(europe-west3 / europe-west1)"| RE["Agent Runtime Identity<br>sa-&lt;agent&gt;@ssg-prj-agents-*.iam"]
    RE -->|"roles/bigquery.dataViewer"| SV["3. Data Layer (EU)<br>BigQuery serving_*<br>Authorized Views & Policy Tags"]
```

### Layer 1: Application-Level Access (`ssg-prj-agent-apps-prod`)
To log into the Gemini Enterprise web application (`gemini-enterprise-app-prod` and `gemini-enterprise-app-dev_1789459096736` in `ssg-prj-agent-apps-prod`, multi-region `eu`) and invoke underlying Agent Platform runtimes, a user must belong to the central application group:
- **Cloud Identity Group**: `grp-sgb-gemini-enterprise-users@sgb-smit.group`
- **Target GCP Project**: `ssg-prj-agent-apps-prod` (`111908506219`)
- **Bound IAM Roles**:
  - **Gemini Enterprise Restricted User** (`roles/discoveryengine.agentspaceRestrictedUser`): Project-level role that grants no access to any app on its own. Access to an app comes from `roles/discoveryengine.agentspaceUser` granted on that engine (`infra/scripts/grant_engine_user.sh`), so the main group opens the prod app only (AB#56274).
  - **Agent Platform / Vertex AI User** (`roles/aiplatform.user`): Grants permission to invoke Vertex AI / Agent Platform reasoning engines and foundation models.
  - `roles/discoveryengine.agentspaceUser` is **not** bound at project level. Bound on the project, it opens every app in the project and overrides the per-engine grants. Terraform rejects it in `gemini_enterprise_user_roles` (`validation` block).
  - `roles/discoveryengine.agentUser` is **not** bound at project level. Bound on the project, it shares every agent listing in both apps with the whole group. It is granted only per listing, to the named users in `listing_users` (ADR-014). Terraform rejects it in `gemini_enterprise_user_roles` (`validation` block) and a plan test (`infra/tests/agent_identity_iam.tftest.hcl`) asserts that the group holds only `agentspaceRestrictedUser` and `aiplatform.user` at project level.
  - **Workload roles** (`roles/aiplatform.user`, `roles/serviceusage.serviceUsageConsumer`, ADR-016) are bound for the main group on `ssg-prj-agents-prod` only. The dev agents project is covered by the dev users group (ADR-009 environment isolation; amendment in ADR-016 §2.2).

**Dev app (`gemini-enterprise-app-dev_*`)**: access is limited to `grp-sgb-gemini-enterprise-dev-users@sgb-smit.group` (engineers only, see section 5). Until phase 2 of AB#54784 is applied, the main group still opens both apps through its project-level `agentspaceUser`; afterwards it opens only the prod app through an engine-level grant. Dev-only engineers do not need to be in the main group, but then need a Gemini Enterprise license of their own.

### Layer 2: Agent-Level Visibility & Ownership (`sgb-dp-agents`)
Per **[ADR-014](../../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)** (which replaced the per-agent group model of **[ADR-010](../../03-decisions/ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md)** and **AB#53559**), visibility of an individual agent in Gemini Enterprise is scoped by named users declared per environment slot in `agents/<name>/agent.yaml`. No per-agent Google Cloud Identity groups are created:
- **Listing users (`environments.<env>.<slot>.listing_users`)**: a list of `@sgb-smit.group` addresses. The `sgb-dp-agents` pipeline (`agent_deploy.py publish`) grants each of them `roles/discoveryengine.agentUser` as `user:<email>` on the specific agent listing resource (`projects/111908506219/locations/eu/collections/default_collection/engines/<app>/assistants/default_assistant/agents/<listing_id>`), in the dev app for the `dev` slot and in the prod app for the `prod` slot.
- **Agent owner (`owner`)**: free text in `agent.yaml` (a named person or team, no group). The owner signs off the business approval at the Azure DevOps production promotion gate.
- A user sees and can use an agent only if both hold: the user is in `grp-sgb-gemini-enterprise-users` (Layer 1) and is named in the listing's `listing_users`.

### Layer 3: Data-Layer Separation of Duties (Zero Direct Data Grants)
Granting a user access to Gemini Enterprise (`Layer 1`) and an agent listing (`Layer 2`) **never** grants that human user direct read permissions on BigQuery `landing_*`, `staging_*`, or `mart_*` datasets:
- Conversational queries executed by the agent run under the agent's dedicated service account (`sa-<agent>@ssg-prj-agents-{dev,prod}.iam.gserviceaccount.com`) or governed OAuth delegation (`user_authorization`), strictly restricted to **BigQuery Authorized Serving Views (`serving_*`)** in multi-region `EU`.
- **Confidential** and **Restricted** columns (e.g., unit purchase prices, profit margins, personal data) remain protected by **Dataplex Universal Catalog Policy Tags** (`roles/datacatalog.categoryFineGrainedReader`).

---

## 2. Identity & Governance Guardrails

1. **Strict `@sgb-smit.group` Domain Boundary**:
   - Every member added to `grp-sgb-gemini-enterprise-users@sgb-smit.group` must use an `@sgb-smit.group` corporate email address:
     - Internal SGB-SMIT employees: `<firstname>.<lastname>@sgb-smit.group`
     - External partners/contractors: `extern.<firstname>.<lastname>@sgb-smit.group`
     - Documented exception: `ajmal@sgb-smit.group` is a verified primary user account with an assigned Gemini Enterprise license (checked against the license export of 2026-11-19, AB#56368). Any further single-name address needs the same verification and an entry here.
   - External partner domains (such as `@zoi.tech`) or Azure DevOps login domains (`@sgb-trafo.de`) are prohibited in GCP Cloud Identity and rejected by Terraform input validation.
2. **Separation of Duties & Approval Authority**:
   - **Platform Engineering (`WS3`)** maintains the Terraform modules (`infra/modules/iam_group`) and CI/CD pipelines (`sgb-dp-platform`).
   - **Governance & Project Leadership (`WS6` / Lead PM)** approves which business users are onboarded into `grp-sgb-gemini-enterprise-users@sgb-smit.group`.
   - **Domain Owners (`WS4` / `WS5`)** approve which named users are added to the `listing_users` of an agent in `sgb-dp-agents` (pull request on `agents/<name>/agent.yaml`).
3. **Enterprise Traceability (LeanIX & ServiceNow)**:
   - Production access group definitions align with the application entitlements cataloged in SGB's corporate **LeanIX** EAM repository, and production pipeline executions adhere to standard **ServiceNow** change management controls.

---

## 3. How to Onboard or Offboard Users (Step-by-Step)

All group creation, role bindings, and user memberships for `grp-sgb-gemini-enterprise-users@sgb-smit.group` are managed declaratively in `sgb-dp-platform/infra/`.

```mermaid
sequenceDiagram
    autonumber
    actor Requester as Domain Owner / PM
    participant Git as sgb-dp-platform (prod.tfvars)
    participant ADO as Azure Pipelines (CI/CD)
    participant CI as Google Cloud Identity (@sgb-smit.group)
    participant GCP as ssg-prj-agent-apps-prod (IAM)

    Requester->>Git: 1. Submit PR adding user@sgb-smit.group to gemini_enterprise_user_members
    Git->>ADO: 2. Trigger Stage 0 (fmt/tflint/checkov) & Stage 2 (PR Validation Plan)
    ADO-->>Requester: 3. 4-Eyes Peer Review & PR Merge to main
    ADO->>CI: 4. Apply_Prod: Create/update google_cloud_identity_group_membership
    ADO->>GCP: 5. Ensure group IAM bindings (agentspaceRestrictedUser, aiplatform.user; workload roles on ssg-prj-agents-prod)
```

### Prerequisites
1. Verify the user's exact `@sgb-smit.group` email address in Google Cloud Identity (`<firstname>.<lastname>@sgb-smit.group` or `extern.<firstname>.<lastname>@sgb-smit.group`).
2. Ensure the `sgb-dp-platform` CI/CD control-plane runner service account (`sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com`) holds `roles/resourcemanager.projectIamAdmin` on `ssg-prj-agent-apps-prod` and is registered as a group `OWNER` under customer `C01hjkk6r` so it can manage `google_cloud_identity_group_membership` resources (`AB#55168`).

### Step 1: Update `infra/environments/prod.tfvars`
Open [`infra/environments/prod.tfvars`](../../../infra/environments/prod.tfvars) in `sgb-dp-platform` and add (or remove, when offboarding) the user's `@sgb-smit.group` email address in `gemini_enterprise_user_members` (or `gemini_enterprise_user_owners` for platform administrators requiring group `OWNER` access in Cloud Identity):

```hcl
gemini_enterprise_user_group_email = "grp-sgb-gemini-enterprise-users@sgb-smit.group"
gemini_enterprise_user_owners = [
  "extern.emerson.navarro@sgb-smit.group",
]
gemini_enterprise_user_members = [
  "extern.marina.surendra@sgb-smit.group",
  # Add additional @sgb-smit.group users here
]
```

Engineers who need the dev app are added to `gemini_enterprise_dev_user_members` in the same file (see section 5); this is separate from the business-user onboarding above.

### Step 2: Open a Pull Request
1. Commit the change on a feature branch (`feat(iam): onboard users to gemini enterprise group AB#<work-item-id>`).
2. Open a Pull Request targeting `main` in `sgb-dp-platform`.
3. Verify that **Stage 0 (Checks)** (`terraform fmt -check`, `tflint`, `gitleaks`, `checkov`) and **Stage 2 (PR Validation)** succeed and display the expected `google_cloud_identity_group_membership` resource additions or removals in the speculative `terraform plan`.

### Step 3: Approve & Apply via CI/CD
1. Obtain 4-eyes peer review approval and merge the Pull Request.
2. Approve the production deployment gate in Azure Pipelines (`Apply_Prod` stage) to apply the membership changes to Google Cloud Identity and `ssg-prj-agent-apps-prod`.

---

## 4. Provisioning Additional Access Groups

Agent visibility does not use groups (see Layer 2). To provision other Cloud Identity groups (for example domain analyst groups) with custom project role bindings, instantiate `module "iam_group"` ([`infra/modules/iam_group`](../../../infra/modules/iam_group/main.tf)) in [`infra/iam_groups.tf`](../../../infra/iam_groups.tf). Never bind `roles/discoveryengine.agentUser` at project level in such a group: it would share every agent listing with all its members.

```hcl
module "custom_access_group" {
  source = "./modules/iam_group"

  project_id    = var.host_project_id
  customer_id   = local.resolved_customer_id
  group_email   = "grp-sgb-<purpose>@sgb-smit.group"
  display_name  = "SGB <Purpose>"
  description   = "<What the group is for>"
  project_roles = [
    "roles/discoveryengine.viewer",
  ]
  members = [
    "user.one@sgb-smit.group",
  ]
}
```

---

## 5. Restricting the Dev App to Engineers (AB#54784)

The dev and prod apps live in the same project, and a project-level `roles/discoveryengine.agentspaceUser` grants access to **every** app in it, overriding app-level policies. To limit the dev app (`<dev_engine_id>`) to engineers, access is therefore granted per app. The table shows the **target state after phase 2**; during phase 1 the main group still holds `agentspaceUser` at project level:

| Principal | Project level (`ssg-prj-agent-apps-prod`) | Prod engine | Dev engine |
|---|---|---|---|
| `grp-sgb-gemini-enterprise-users@sgb-smit.group` | `agentspaceRestrictedUser`, `aiplatform.user` | `agentspaceUser` | none |
| `grp-sgb-gemini-enterprise-dev-users@sgb-smit.group` | `agentspaceRestrictedUser`, `aiplatform.user` | none | `agentspaceUser` |

The dev group also holds the ADR-016 workload roles (`aiplatform.user`, `serviceusage.serviceUsageConsumer`) on `ssg-prj-agents-dev`, so engineers who are not in the main group can still use user-delegated tokens against dev agents.

> **Note**: `roles/discoveryengine.agentUser` is granted only per-agent via `listing_users` (Agent Listing ACLs) per ADR-014.

Members of the dev group are listed in `gemini_enterprise_dev_user_members` in `infra/environments/prod.tfvars`. The pinned `google-beta` provider has no engine IAM resource, so the engine-level grants are applied with `engines.setIamPolicy` (REST). Each user also needs a valid Gemini Enterprise license.

### Rollout order (do not reorder, prod access depends on it)

1. **Phase 1 (additive):** merge and apply the dev group (`Apply_Prod`). The main group's project roles are unchanged.
2. **Engine grants (manual, requires `roles/discoveryengine.agentspaceAdmin`):** use [`infra/scripts/grant_engine_user.sh`](../../../infra/scripts/grant_engine_user.sh). `engines.setIamPolicy` replaces the whole policy, so the script reads the current policy, keeps every existing binding, adds the group and writes it back with the current `etag`. It only accepts `grp-sgb-*@sgb-smit.group` groups, is idempotent, and does a dry run unless `--apply` is passed.

   ```bash
   # Prod engine gets the main group, dev engine gets the dev group.
   infra/scripts/grant_engine_user.sh gemini-enterprise-app-prod grp-sgb-gemini-enterprise-users@sgb-smit.group
   infra/scripts/grant_engine_user.sh gemini-enterprise-app-prod grp-sgb-gemini-enterprise-users@sgb-smit.group --apply

   infra/scripts/grant_engine_user.sh <dev_engine_id> grp-sgb-gemini-enterprise-dev-users@sgb-smit.group
   infra/scripts/grant_engine_user.sh <dev_engine_id> grp-sgb-gemini-enterprise-dev-users@sgb-smit.group --apply
   ```

   `<dev_engine_id>` is `dev_engine_id` in `sgb-dp-agents/infra/terraform/environments/apps-project/terraform.tfvars`. It carries a creation timestamp suffix and changes if the engine is recreated, so read it from there instead of copying it from this page.

   Check that both grants are in place (exit code 0 means OK). Run this after every deploy and after any engine recreation, because a missing prod grant silently removes access for all prod users:

   ```bash
   infra/scripts/grant_engine_user.sh gemini-enterprise-app-prod grp-sgb-gemini-enterprise-users@sgb-smit.group --check
   infra/scripts/grant_engine_user.sh <dev_engine_id> grp-sgb-gemini-enterprise-dev-users@sgb-smit.group --check
   ```

3. **Verify before phase 2.** Run both `--check` commands. Then test with a dev-group-only user (for example the data engineer who is not in the main group): dev opens and prod returns 403, until the prod grant is in place for the main group. A main-group-only user still opens dev at this point, because the project-level `agentspaceUser` overrides engine-level policies until phase 2. Allow a few minutes for propagation. Also confirm that every dev-group member has a valid Gemini Enterprise license; for a user who is only in the dev group, check this explicitly.
4. **Phase 2 (switch):** change `gemini_enterprise_user_roles` from `agentspaceUser` to `agentspaceRestrictedUser`, drop the main group's workload roles on `ssg-prj-agents-dev` (ADR-009), and apply. This removes dev access for everyone outside the dev group. **Verify after phase 2:** a main-group-only user opens prod and gets 403 on dev; a user in both groups opens both.

Rollback: re-add `roles/discoveryengine.agentspaceUser` to `gemini_enterprise_user_roles` and apply.

### Operational note: engine recreation

Engine-level grants live on the engine itself. If the dev engine is recreated by the `sgb-dp-agents` pipeline, it gets a new ID and an empty IAM policy, so dev access (including for engineers) is lost until `infra/scripts/grant_engine_user.sh` is run again for the new ID. After any engine recreation, rerun step 2 and update `dev_engine_id` in the agents repo.
