---
type: Component
title: Data product owner
description: Named business domain lead accountable for a group-level functional data domain at SGB-SMIT, deciding what is published from mart and serving_*, flagging Confidential and Restricted columns (Internal by default), setting operating-company row visibility, and approving consumer group access.
kind: role
layer: L3-data-api-products
owner_role: Data product owner
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T14:02:00Z
sources:
  - id: gcp-data-mesh
    resource: https://cloud.google.com/architecture/data-mesh
    title: "Architecture and functions in a data mesh (Google Cloud Architecture Center)"
  - id: gcp-dataplex-governance
    resource: https://cloud.google.com/dataplex/docs/introduction
    title: "Google Knowledge Catalog (Dataplex Universal Catalog) overview (Google Cloud Documentation)"
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - data-product-owner
  - role
  - data-governance
  - domain-ownership
---

# Data product owner

## 1. What it is

The Data product owner is the named SGB-SMIT business domain lead accountable for a group-level functional data domain (`Controlling`, `SCM`, or `S&OP`). While the [Platform team](platform-team.md) (Platform Engineers and Data Engineers) governs *how* data from any source system is ingested into `landing_<source>`, cleansed in `staging`, and modeled into `mart`, the Data product owner decides *what* gets published as a [Data product](data-products.md), *which* specific columns are `Confidential` or `Restricted` (with all other columns defaulting to `Internal`), *whether* operating-company row filters apply, and *which* consumer groups may access the data.

## 2. Google best practice

- Assign a single accountable business Data Product Owner per functional domain who owns business definitions, data quality expectations, sensitivity classification, and access approvals ([Architecture and functions in a data mesh](https://cloud.google.com/architecture/data-mesh)).
- Govern domain datasets through a central catalog where domain owners attach business glossary terms, exception-based sensitivity tags, and group-based consumer entitlements ([Google Knowledge Catalog overview](https://cloud.google.com/dataplex/docs/introduction)).

## 3. SGB realization (simplest possible today)

At SGB-SMIT, data ownership is organized by **business function at the SGB-SMIT Group level** across the shared `mart` dataset and `serving_*` views, not by individual operating company (for example Regensburg and Netherlands) or individual ERP source system:

1. **Named group-level functional owners**:
   - **Controlling**: Kevin Gichimu (Finance & Controlling).
   - **Supply Chain Management**: Ferdinand Legat (Purchasing & SCM).
   - **Sales & Operations Planning**: Daniel Voit and Girish Jois (S&OP).
2. **Four decision rights per domain**:
   - **What is published**: Selects which curated `mart` tables and [Authorized Serving Views](../../01-overview/glossary.md) (`serving_*`) are registered as a Data Product in [Google Knowledge Catalog](../../01-overview/glossary.md) and maps key KPIs to business glossary terms (`Margin`, `Order Intake`, `On-Time Delivery`).
   - **Exception-based column classification (`Internal` by default, grounded by Cloud DLP)**: All columns in `staging`, `mart`, and `serving_*` default to `Internal` (`Public` is not used because no platform data leaves the `@sgb-smit.group` perimeter). Rather than classifying every column manually, **Google Cloud Sensitive Data Protection (Cloud DLP) BigQuery Discovery** scans the tables to produce a first-draft profile of candidate sensitive columns, and the Data product owner confirms the specific exception columns that require `Confidential` or `Restricted` protection (which Data engineers then enforce in Dataform `.sqlx`).
   - **Company vs. group-wide row visibility**: Decides whether consumers see rows across all SGB-SMIT operating companies (for example Regensburg and Netherlands) or are restricted to their legal entity or plant via a filtered `serving_*` view or a BigQuery [Row-Level Access Policy](../../01-overview/glossary.md).
   - **Consumer access group approval**: Approves which `@sgb-smit.group` Cloud Identity groups map to the Data Product's consumer access groups (`Reader`, `Analyst` — up to 3 access groups per Knowledge Catalog Data Product) in [Tier 2 (`sgb-dp-data-modelling`)](../../02-architecture/concepts/access-control.md).

## 4. Responsibilities

| Accountable | Responsible | Consulted / Informed |
| :--- | :--- | :--- |
| [Data product owner](data-product-owner.md) (Kevin Gichimu, Ferdinand Legat, Daniel Voit, Girish Jois) | [Platform team](platform-team.md) — Data Engineers (`grp-sgb-data-engineers@sgb-smit.group`) and Platform Engineers (`grp-sgb-platform-engineers@sgb-smit.group`) | [Infosec](infosec.md) (informed on `Restricted` columns and new access groups; consulted on classification escalations) |

## 5. Evidence

How to verify this is in place:
- Inspect the domain ownership table in the [Architectural Two-Pager](../../01-overview/two-pager.md) and [Google Knowledge Catalog](../../01-overview/glossary.md) entries in `ssg-prj-data-prod`.
- Inspect Dataform models in `sgb-dp-data-modelling` confirming sensitive exception columns are protected via `serving_*` views or [Dataplex Policy Tags](../../01-overview/glossary.md).
- Inspect dataset IAM bindings in `sgb-dp-data-modelling/infra/environments/prod.tfvars` and Pull Request approvals signed off by the domain's Data product owner.

## 6. Used in

- Playbooks: [Govern company data](../playbooks/govern-company-data.md), [Manage platform and data access](../playbooks/manage-platform-and-data-access.md)
- Runbooks: `Mask or attach policy tags in Dataform` (planned in `sgb-dp-data-modelling`), `Grant BigQuery dataset and serving view access` (planned in `sgb-dp-data-modelling`)
- Related components: [Data products](data-products.md), [Governance enforcement](governance-enforcement.md), [Access control checkpoint](checkpoint-access-control.md), [Infosec](infosec.md), [Platform team](platform-team.md)
