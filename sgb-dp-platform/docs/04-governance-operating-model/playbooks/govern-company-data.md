---
type: Playbook
title: Govern company data
description: Business governance process for bringing SGB-SMIT operating-company data into shared data products, protecting sensitive fields by exception, defining company vs. group-wide visibility, and publishing to business users and AI agents.
owner_role: Data product owner
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T18:50:00Z
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - playbook
  - govern-company-data
  - data-governance
  - data-products
  - knowledge-catalog
---

# Govern company data

## 1. When this playbook is active

**Use this playbook when:**
- Data from an SGB-SMIT operating company (for example Regensburg or Netherlands) or a new source system is onboarded onto the platform.
- A new [Data product](../components/data-products.md) (such as Controlling, Supply Chain Management, or Sales & Operations Planning) is created for business reporting, analytics, or AI agents.
- An existing Data Product is updated with new business fields, changed sensitivity rules, or expanded to additional operating companies.

**Outcome when complete:**
The company data is quality-verified in the shared business model, sensitive fields (`Confidential` and `Restricted`) are masked or restricted to authorized groups, operating-company visibility rules (group-wide vs. single company) are enforced, and the Data Product is published in the [Google Knowledge Catalog](../../01-overview/glossary.md) for approved business users and AI agents.

## 2. Governance rules this playbook satisfies

| Governance rule | What the rule requires | How this playbook satisfies it | Standard / control |
| :--- | :--- | :--- | :--- |
| **One shared business model across companies** | Data from all SGB-SMIT operating companies (such as Regensburg and Netherlands) and source systems must be harmonized into one shared business model rather than isolated company silos. | Steps 1 and 2 validate incoming company records and combine them into shared domain tables with aligned master data (companies, plants, customers, suppliers, materials). | `ISO/IEC 38505-1`<br>`DAMA-DMBOK2` |
| **Internal by default (exception-based sensitivity)** | No platform data is `Public` outside SGB-SMIT; every field defaults to `Internal`. Only `Confidential` and `Restricted` fields require special protection. | Step 3 uses automated data profiling to highlight candidate sensitive fields (such as prices, margins, or personal data) so the [Data product owner](../components/data-product-owner.md) only reviews and confirms the `Confidential` and `Restricted` exceptions ([Infosec](../components/infosec.md) is informed and consulted only if classification is unclear). | `ISO/IEC 27001 A.5.12`<br>`ISO/IEC 27001 A.5.13`<br>`ISO/IEC 27001 A.8.11` |
| **Explicit company vs. group-wide visibility** | Cross-company data visibility must be an explicit business decision that respects legal and commercial boundaries between operating companies. | Step 4 requires the [Data product owner](../components/data-product-owner.md) to decide whether consumers see records across all SGB-SMIT companies or only their own operating company's records. | `ISO/IEC 27001 A.5.15` |
| **Role-based corporate access only** | Data access may only be granted to managed `@sgb-smit.group` user groups by business role, never to individual email accounts or external domains. | Step 5 assigns read access exclusively to approved corporate user groups (`Reader`, `Analyst`) and authorized AI agents. | `ISO/IEC 27001 A.5.15`<br>`ISO/IEC 27001 A.5.16`<br>`ISO/IEC 27001 A.5.18` |
| **Data retention, minimization, and lifecycle** | Personal and business data must be retained only for as long as required by SGB-SMIT corporate retention schedules and legal obligations, `Restricted` personal data must be minimized or masked by default, and obsolete data products must be cleanly retired. | Step 3 masks or omits `Restricted` personal fields by default for general readers, and Step 8 records the Data Product's retention schedule and lifecycle status in the [Google Knowledge Catalog](../../01-overview/glossary.md) while obsolete views are decommissioned through the [Standard release route](../components/release-route.md) (Step 7). | `ISO/IEC 27001 A.8.10`<br>`GDPR Art. 5(1)(c)&(e)` |
| **Four-eyes release and catalog registration** | No manual edits are permitted on production data (`Zero-Human-Write`), and every shared Data Product must be peer-reviewed and registered before business use. | Step 7 promotes the Data Product from `dev` to `prod` through the [Standard release route](../components/release-route.md) with independent four-eyes approval, and Step 8 publishes business descriptions in the [Google Knowledge Catalog](../../01-overview/glossary.md) and registers the asset in LeanIX. | `ISO/IEC 27001 A.5.3`<br>`ISO/IEC 27001 A.5.9`<br>`ISO/IEC 27001 A.8.32` |

## 3. Who is involved

| Role | Business responsibility and decision rights |
| :--- | :--- |
| [Data product owner](../components/data-product-owner.md) | Accountable business owner for the domain (for example Finance/Controlling or SCM). Confirms business definitions, decides which fields are `Confidential` or `Restricted` (from automated sensitivity recommendations), decides whether data is visible group-wide or per operating company, approves which user groups (`Reader`, `Analyst`) may access the Data Product, and signs off on production promotion and catalog descriptions. |
| [Platform team](../components/platform-team.md) | Central engineering hub comprising two specialist roles:<br>• **Platform Engineers**: Manage Cloud Identity access groups and platform infrastructure.<br>• **Data Engineers**: Build the data pipelines, configure automated data quality checks, implement the owner's field-sensitivity, company-filtering, and Data Product access decisions via the technical runbooks, and promote changes along the [Standard release route (`dev` → `prod`)](../components/release-route.md). |
| [Infosec](../components/infosec.md) | Defines SGB-SMIT's three data sensitivity policy tiers (`Internal` by default, `Confidential`, and `Restricted`), is informed when new access groups or `Restricted` fields are configured, is consulted on edge-case escalations, and verifies compliance in quarterly access reviews (without blocking day-to-day table releases). |
| [Architecture board](../components/architecture-board.md) | Consulted when a new source system pattern or cross-domain architectural standard is introduced, and ensures the Data Product is registered in SGB-SMIT's LeanIX enterprise architecture catalog. |

## 4. Process flow

```mermaid
flowchart TD
    classDef owner fill:#004899,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef gate fill:#EB6209,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef eng fill:#007695,stroke:#004558,color:#FFFFFF,stroke-width:1.5px;

    subgraph Lane1["Data Engineers"]
        direction LR
        s1["Step 1: Onboard & validate company data"]:::eng --> s2["Step 2: Harmonize into shared business model"]:::eng
    end

    subgraph Lane2["Data Product Owner"]
        direction LR
        s3["Step 3: Confirm Confidential / Restricted fields"]:::owner --> s4["Step 4: Set company vs. group visibility"]:::owner --> s5["Step 5: Approve consumer user groups"]:::owner
    end

    subgraph Lane3["Platform Team"]
        direction LR
        s6["Step 6: Grant group access to serving views"]:::eng --> s7["Step 7: Approve four-eyes release (dev to prod)"]:::gate --> s8["Step 8: Publish in Knowledge Catalog & LeanIX"]:::eng
    end

    Lane1 --> Lane2 --> Lane3

    style Lane1 fill:#F6F6F6,stroke:#007695,stroke-width:1.5px,color:#00316C
    style Lane2 fill:#F6F6F6,stroke:#004899,stroke-width:1.5px,color:#00316C
    style Lane3 fill:#F6F6F6,stroke:#EB6209,stroke-width:1.5px,color:#00316C
```

| # | Step | Who | Business decision / approval | Runbook |
| :--- | :--- | :--- | :--- | :--- |
| 1 | **Onboard and validate company data**: Load source records from the operating company (for example Regensburg or Netherlands) and verify completeness, freshness, and primary-key quality rules. | [Platform team](../components/platform-team.md) (Data Engineers) | Data passes automated quality checks before entering the shared model. | None |
| 2 | **Harmonize into the shared business model**: Combine the company records into the domain's shared business tables alongside aligned master data (companies, plants, customers, suppliers, materials). | [Data product owner](../components/data-product-owner.md), [Platform team](../components/platform-team.md) (Data Engineers) | [Data product owner](../components/data-product-owner.md) confirms business definitions and metrics; [Architecture board](../components/architecture-board.md) is consulted only if a new source pattern is introduced. | None |
| 3 | **Confirm sensitive fields (`Confidential` / `Restricted`)**: All fields default to `Internal`. Automated data profiling highlights candidate sensitive fields (such as prices, margins, or personal data). The [Data product owner](../components/data-product-owner.md) reviews the suggestions and confirms which fields require `Confidential` or `Restricted` protection. | [Data product owner](../components/data-product-owner.md), [Platform team](../components/platform-team.md) (Data Engineers) | [Data product owner](../components/data-product-owner.md) approves the list of `Confidential` and `Restricted` fields ([Infosec](../components/infosec.md) is informed for `Restricted` fields and consulted only if classification is unclear). | `Mask or attach policy tags in Dataform` (planned in `sgb-dp-data-modelling`) |
| 4 | **Define operating-company vs. group-wide visibility**: Decide whether consumers of this Data Product may view records across all SGB-SMIT operating companies (for group-level reporting) or must be filtered to their own operating company (for example restricting a local team to Netherlands records). | [Data product owner](../components/data-product-owner.md), [Platform team](../components/platform-team.md) (Data Engineers) | [Data product owner](../components/data-product-owner.md) approves group-wide vs. company-specific row visibility. | `Mask or attach policy tags in Dataform` (planned in `sgb-dp-data-modelling`) |
| 5 | **Approve consumer user groups**: Confirm which corporate user groups (such as domain `Reader` or `Analyst` groups) and AI agents are permitted to read the Data Product. If a new group is needed for a specific company or domain team, request its creation. | [Data product owner](../components/data-product-owner.md), [Platform team](../components/platform-team.md) (Platform Engineers) | [Data product owner](../components/data-product-owner.md) approves the consumer groups ([Infosec](../components/infosec.md) is informed when a new group is created). | [Provision Cloud Identity access group](../runbooks/provision-cloud-identity-access-group.md) |
| 6 | **Grant group access to serving views**: Bind the approved corporate user groups and AI agent service accounts to the Data Product's governed `serving_*` views in `dev` and `prod` ([Access control checkpoint](../components/checkpoint-access-control.md)). | [Platform team](../components/platform-team.md) (Data Engineers) | Read access matches the consumer groups approved by the [Data product owner](../components/data-product-owner.md) in Step 5. | `Grant BigQuery dataset and serving view access` (planned in `sgb-dp-data-modelling`) |
| 7 | **Approve four-eyes release (`dev` to `prod`)**: Run automated Dataform compilation and data quality checks in `dev`, obtain independent peer Pull Request review (`requesterCannotBeApprover: true`), and approve the production release gate along the [Standard release route `dev` to `prod`](../components/release-route.md). | [Data product owner](../components/data-product-owner.md), [Platform team](../components/platform-team.md) (Data Engineers) | Independent four-eyes Pull Request and production release approval ([Standard release route](../components/release-route.md)). | None |
| 8 | **Publish in Google Knowledge Catalog and LeanIX**: Publish business descriptions, sensitivity labels, and retention metadata for the production `serving_*` views in the [Google Knowledge Catalog](../../01-overview/glossary.md) so business users and AI agents can discover the Data Product, and record the asset in LeanIX. | [Data product owner](../components/data-product-owner.md), [Platform team](../components/platform-team.md) (Data Engineers), [Architecture board](../components/architecture-board.md) | [Data product owner](../components/data-product-owner.md) confirms catalog business descriptions; [Architecture board](../components/architecture-board.md) confirms LeanIX registration. | None |

## 5. Escalation

- **Disagreement on business definitions across operating companies**: Escalate to the accountable [Data product owner](../components/data-product-owner.md) and [Architecture board](../components/architecture-board.md); resolution within 2 business days.
- **Uncertainty whether a field is `Internal`, `Confidential`, or `Restricted`**: Escalate to [Infosec](../components/infosec.md) and the [Data product owner](../components/data-product-owner.md); classification decision within 2 business days.
- **Legal or commercial restriction between operating companies (for example Regensburg vs. Netherlands)**: Escalate to [Infosec](../components/infosec.md) and SGB-SMIT Legal/Compliance before go-live to confirm mandatory company row filtering.
