---
type: Playbook
title: Manage platform and data access
description: Business governance process for requesting, approving, reviewing, and revoking employee and partner access to Gemini Enterprise, AI agents, and Data Products.
owner_role: Platform team
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T18:50:00Z
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - playbook
  - manage-platform-and-data-access
  - access-control
  - cloud-identity
  - bigquery
---

# Manage platform and data access

## 1. When this playbook is active

**Use this playbook when:**
- An SGB-SMIT employee or external partner needs access to [Gemini Enterprise](../../01-overview/glossary.md), a specific AI agent, a [Data product](../components/data-products.md), or a platform engineering role.
- A team member changes business role or requires access to additional company data or `Confidential` / `Restricted` fields.
- A colleague or external partner leaves the project or company and their access must be revoked (offboarding).
- The quarterly access review is conducted to verify that all active users still require their assigned permissions.

**Outcome when complete:**
The user's corporate `@sgb-smit.group` account is added to (or removed from) the appropriate business role group for platform and Data Product access—and, for specific AI agents, added to (or removed from) the per-environment `listing_users` list in `agent.yaml` ([ADR-014](../../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md))—following four-eyes approval, so their access to Gemini Enterprise, AI agents, or Data Products is immediately active (or revoked) with a complete audit trail.

## 2. Governance rules this playbook satisfies

| Governance rule | What the rule requires | How this playbook satisfies it | Standard / control |
| :--- | :--- | :--- | :--- |
| **Corporate `@sgb-smit.group` identity only** | Every employee and external partner must act under a managed `@sgb-smit.group` corporate account synchronized from SGB-SMIT Entra ID ([Workforce identity & SCIM](../components/workforce-identity-scim.md)). Personal or external email domains are never granted platform access. | Step 1 verifies that the person holds an active `@sgb-smit.group` account before any request can proceed. | `ISO/IEC 27001 A.5.16`<br>`NIS2` |
| **Group-based platform & data access; named-user agent listings** | Platform roles, Gemini Enterprise workplace app access, and BigQuery Data Product permissions must be assigned exclusively to role-based Cloud Identity groups (such as Gemini Enterprise Users or Data Analysts), never to individual `user:` grants on GCP projects or datasets. Per-agent consumer access in Gemini Enterprise is scoped to named `@sgb-smit.group` users per environment (`environments.<env>.<slot>.listing_users` in `agent.yaml`, [ADR-014](../../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)). | Steps 2, 3, and 4 assign platform and data entitlements through standardized corporate access groups while managing per-agent listing visibility via `listing_users` in `sgb-dp-agents`. | `ISO/IEC 27001 A.5.15`<br>`ISO/IEC 27001 A.5.18` |
| **Owner approval and least privilege** | Business users receive read-only access only to the specific AI agents and Data Products approved by the accountable business owner. | Step 1 and Step 4 require explicit business owner sign-off ([Data product owner](../components/data-product-owner.md) or Solution Owner) before a group is granted access, while [Infosec](../components/infosec.md) is informed and audits compliance quarterly. | `ISO/IEC 27001 A.5.15`<br>`ISO/IEC 27001 A.8.3` |
| **Mandatory four-eyes principle** | No single person may request and approve their own access. Every group change and permission grant requires independent peer approval before taking effect in production. | Steps 2, 3, and 4 execute through peer-reviewed changes along the [Standard release route](../components/release-route.md) where the requester cannot approve their own release. | `ISO/IEC 27001 A.5.3`<br>`ISO/IEC 27001 A.8.32` |
| **Quarterly access review and timely revocation** | All user group memberships and Data Product permissions must be reviewed every quarter to remove inactive or rotated users, and urgent revocations must execute within 2 hours. | Step 5 runs a scheduled quarterly review by [Infosec](../components/infosec.md) and [Data product owners](../components/data-product-owner.md), immediately removing any user who no longer requires access. | `ISO/IEC 27001 A.5.18`<br>`ISO/IEC 27001 A.5.24–A.5.28` |

## 3. Who is involved

| Role | Business responsibility and decision rights |
| :--- | :--- |
| [Data product owner](../components/data-product-owner.md) & Domain Owners (`process-owner`, `solution-owner`) | Request and approve business user access to [Gemini Enterprise](../../01-overview/glossary.md), domain-specific AI agents, and domain [Data products](../components/data-products.md), confirming the user's business need. |
| [Platform team](../components/platform-team.md) | Central engineering hub comprising two specialist roles:<br>• **Platform Engineers**: Verify that the user holds an active `@sgb-smit.group` corporate identity and execute user group creation and membership updates.<br>• **Data Engineers**: Execute approved read-only Data Product access grants for user groups. |
| [Infosec](../components/infosec.md) | Informed when a new access group or `Restricted` data access is provisioned, consulted on security policy questions, and leads the quarterly access review together with the [Data product owners](../components/data-product-owner.md). |

## 4. Process flow

```mermaid
flowchart TD
    classDef owner fill:#004899,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef gate fill:#EB6209,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef eng fill:#007695,stroke:#004558,color:#FFFFFF,stroke-width:1.5px;

    subgraph Lane1["Business Owner"]
        direction LR
        s1["Step 1: Request & approve access or offboarding"]:::owner
    end

    subgraph Lane2["Platform Team"]
        direction LR
        s2["Step 2: Provision new role group if needed"]:::eng --> s3["Step 3: Add or remove user in group (Four-eyes)"]:::eng --> s4["Step 4: Grant Data Product access if needed"]:::eng
    end

    subgraph Lane3["Infosec & Owners"]
        direction LR
        s5["Step 5: Conduct quarterly access review"]:::gate
    end

    Lane1 --> Lane2 --> Lane3

    style Lane1 fill:#F6F6F6,stroke:#004899,stroke-width:1.5px,color:#00316C
    style Lane2 fill:#F6F6F6,stroke:#007695,stroke-width:1.5px,color:#00316C
    style Lane3 fill:#F6F6F6,stroke:#EB6209,stroke-width:1.5px,color:#00316C
```

| # | Step | Who | Business decision / approval | Runbook |
| :--- | :--- | :--- | :--- | :--- |
| 1 | **Request access or offboarding**: Submit an access request (or offboarding notice) stating the person's `@sgb-smit.group` corporate email and which AI agent, Data Product, or platform role they need (or are leaving). | [Data product owner](../components/data-product-owner.md), Solution Owner (`solution-owner`) | Accountable business owner approves the business need; confirm the user has an active `@sgb-smit.group` account ([Workforce identity & SCIM](../components/workforce-identity-scim.md)). | None |
| 2 | **Check if a new user group is required**: Standard roles (such as Gemini Enterprise Users or Data Analysts) already have established groups. Only when onboarding a new business domain or a new operating-company data team is a new access group created (per-agent consumer access uses `listing_users` in `agent.yaml` per [ADR-014](../../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md) rather than per-agent groups). | [Data product owner](../components/data-product-owner.md), [Platform team](../components/platform-team.md) (Platform Engineers) | Accountable owner and Platform Lead approve creating the new group ([Infosec](../components/infosec.md) is informed; skip if using an existing group). | [Provision Cloud Identity access group](../runbooks/provision-cloud-identity-access-group.md) |
| 3 | **Add or remove the user in the access group (and agent `listing_users` if applicable)**: Add the user to (or remove them from) the approved Cloud Identity group under the four-eyes principle. For specific AI agent access in Gemini Enterprise, also add or remove the user's `@sgb-smit.group` email under `environments.<env>.<slot>.listing_users` in `agents/<name>/agent.yaml` ([ADR-014](../../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)). | [Platform team](../components/platform-team.md) (Platform Engineers) | Independent four-eyes approval before the membership or `listing_users` change takes effect ([Standard release route](../components/release-route.md)). | [Update Cloud Identity group membership](../runbooks/update-cloud-identity-group-membership.md) |
| 4 | **Connect the group to a Data Product (if needed)**: If an access group needs permission to read a new [Data product](../components/data-products.md) or view `Confidential` / `Restricted` fields, grant read-only access to the group. | [Data product owner](../components/data-product-owner.md), [Platform team](../components/platform-team.md) (Data Engineers) | [Data product owner](../components/data-product-owner.md) approves Data Product access ([Infosec](../components/infosec.md) is informed when `Restricted` fields are included). | `Grant BigQuery dataset and serving view access` (planned in `sgb-dp-data-modelling`) |
| 5 | **Conduct quarterly access review**: Every quarter, [Infosec](../components/infosec.md) and the [Data product owners](../components/data-product-owner.md) review current group members, agent `listing_users`, and Data Product permissions and revoke access for anyone who no longer needs it. | [Infosec](../components/infosec.md), [Data product owner](../components/data-product-owner.md), [Platform team](../components/platform-team.md) (Platform Engineers) | Sign off on active memberships or trigger user removal via Step 3. | [Update Cloud Identity group membership](../runbooks/update-cloud-identity-group-membership.md) |

## 5. Escalation

- **Person does not yet have an `@sgb-smit.group` corporate account**: Request corporate identity provisioning from SGB-SMIT Corporate IT before platform access is granted; personal or external company emails cannot be added as temporary exceptions.
- **Urgent access revocation (security incident or immediate departure)**: Contact the [Platform team](../components/platform-team.md) Lead and [Infosec](../components/infosec.md) directly to fast-track the removal within 2 hours. Any on-duty Platform Lead, Architect, or designated [Infosec](../components/infosec.md) reviewer can immediately approve the Pull Request and `Apply_Prod` gate (including out of hours); if Azure Pipelines is unavailable during an active incident, a designated Cloud Identity / Organization Administrator immediately removes the group membership (`gcloud identity groups memberships delete`) or suspends the `@sgb-smit.group` account in Entra ID / Cloud Identity and reconciles `infra/environments/prod.tfvars` via a Pull Request on the next business day.
