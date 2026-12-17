---
type: Component
title: Data products
description: Source-agnostic analytical fact and dimension tables in the BigQuery mart dataset and authorized serving views (serving_*) built via Dataform and published in Google Knowledge Catalog.
kind: capability
layer: L3-data-api-products
owner_role: Data product owner
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T14:02:00Z
sources:
  - id: bq-authorized-views
    resource: https://cloud.google.com/bigquery/docs/authorized-views
    title: "Authorized views in BigQuery (Google Cloud Documentation)"
  - id: bq-column-masking
    resource: https://cloud.google.com/bigquery/docs/column-data-masking-intro
    title: "Introduction to BigQuery dynamic data masking (Google Cloud Documentation)"
  - id: bq-row-level-security
    resource: https://cloud.google.com/bigquery/docs/managing-row-level-security
    title: "Introduction to BigQuery row-level security (Google Cloud Documentation)"
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - data-products
  - medallion
  - mart
  - knowledge-catalog
  - bigquery
---

# Data products

## 1. What it is

Data products are source-agnostic, curated analytical fact and dimension tables in the BigQuery `mart` dataset and governed consumption views (`serving_*`) in `sgb-dp-data-modelling` that consolidate data across SGB-SMIT operating companies (for example Regensburg and Netherlands) into group-level business domains (`Controlling`, `SCM`, `S&OP`). They are built on top of the unified `staging` layer via Dataform and published in [Google Knowledge Catalog](../../01-overview/glossary.md) for business analysts, BI dashboards, and AI agents.

## 2. Google best practice

- Organize analytical data across a source-agnostic Medallion progression (`landing_<source>` -> `staging` -> `mart` -> `serving_*`) where automated service accounts build conformed models in `mart` and consumers query governed `serving_*` views ([Authorized views in BigQuery](https://cloud.google.com/bigquery/docs/authorized-views)).
- Treat internal enterprise columns as `Internal` by default and apply column-level security or dynamic data masking (`NULL` masking via policy tags or column omission in authorized views) only to the specific columns classified as `Confidential` or `Restricted` ([Introduction to BigQuery dynamic data masking](https://cloud.google.com/bigquery/docs/column-data-masking-intro)).
- Consolidate multi-company records into shared functional tables in `mart` and enforce legal-entity or plant boundaries via filtered `serving_*` views or BigQuery Row-Level Access Policies rather than duplicating datasets per company ([Introduction to BigQuery row-level security](https://cloud.google.com/bigquery/docs/managing-row-level-security)).

## 3. SGB realization (simplest possible today)

SGB-SMIT realizes company and group-level data products in `ssg-prj-data-dev` and `ssg-prj-data-prod` through the declarative Medallion datasets in `sgb-dp-data-modelling` (`infra/environments/{dev,prod}.tfvars`):

1. **Source-agnostic Medallion progression (Platform team — Data Engineers decide *how*)**:
   - **Ingestion & unified staging (`landing_<source>` -> `staging`)**: Raw extracts from any enterprise source system (ERP, PLM, SharePoint, or file uploads) land in source-specific landing datasets (`pre_landing_<source>`, `landing_<source>`) and are cleansed, deduplicated, and standardized into the unified `staging` dataset (validated by `staging_assertions`). End-users have zero direct access to `landing_<source>` or `staging`. In `staging`, models are exposed as **views governed by Active Directory (AD) / Google Workspace tenant identity dumps** mapped onto the views (`SESSION_USER()` joined against the AD/Workspace tenant directory dump to resolve the data engineer's operating company code and location):
     - **Selective company row filtering in `staging` based on confidentiality**: Not every `staging` view is row-filtered by company if confidentiality does not require it. Shared, non-confidential domain entities (such as **Product / Material master data**) are visible across all locations so data engineers from Netherlands, Regensburg, and other sites see the complete dataset, whereas company-confidential entities (such as **Customer data** or commercial terms) are row-filtered in the `staging` view to the specific company code from which the data engineer comes.
   - **Analytical Mart Layer (`mart`)**: Conformed master dimensions (companies, plants, customers, suppliers, materials, cost centers) and domain fact tables are materialized in the `mart` dataset exclusively by `sa-dataform-runner` and the Dataform service agent (`Zero-Human-Write`).
2. **Pragmatic domain governance on `mart` and `serving_*` (Data product owner decides *what* and *which*)**:
   - **Exception-based column sensitivity (`Internal` by default, grounded by Cloud DLP)**: `Public` is not used on the platform because all data remains inside the `@sgb-smit.group` boundary. Every column is `Internal` by default without manual tagging. **Google Cloud Sensitive Data Protection (Cloud DLP) BigQuery Discovery** automatically profiles columns to surface candidate PII and financial attributes; the [Data product owner](data-product-owner.md) confirms the handful of `Confidential` or `Restricted` columns (such as purchase prices, margins, labour rates, or personal data), and Data engineers enforce them in Dataform `.sqlx`.
   - **Two implementation options for `Confidential` / `Restricted` columns & company row filtering (`Regensburg`, `Netherlands`)**:
     - **Option 1 — Authorized Serving Views (`serving_*`, simplest when consumer groups are distinct)**: Expose a standard `serving_*` view that omits (or `NULL`s) the `Confidential`/`Restricted` columns for general `Internal` readers, and an elevated `serving_*` view for authorized domain users.
     - **Option 2 — Single view/table with Dynamic Data Masking & Row-Level Access Policy (best when AI agents and multiple roles query the same table name)**: Attach a [Dataplex Policy Tag](../../01-overview/glossary.md) with a `NULL` default masking rule to the 2–5 `Confidential`/`Restricted` columns and a [Row-Level Access Policy](../../01-overview/glossary.md) on the company/plant identifier (`Regensburg` vs. `Netherlands`) so `SELECT *` against a single table/view name works for every caller without view proliferation.
   - **Federated company data engineering & non-IT domain contribution**:
     - **Independent development with AD/Workspace-mapped `staging` views**: Every engineer authenticates with their `@sgb-smit.group` identity. Because `staging` views map the caller's identity (`SESSION_USER()`) against the AD / Google Workspace tenant dump, a data engineer from an operating company (for example, the Netherlands) sees all raw data of their own company code, sees shared non-confidential `staging` views (such as Product master data) across all locations, and sees only their own company code's rows on confidential `staging` views (such as Customer data). They develop and test SQLX transformations in isolated Dataform development workspaces and Git feature branches in `ssg-prj-data-dev`.
     - **Contributing to the central group model (pro-code & AI-assisted non-IT contributors)**: Contributors map source and `staging` views to the shared domain schema in `sgb-dp-data-modelling` (with non-IT domain specialists using AI coding assistants in BigQuery Studio / Antigravity, conversational CSV/Excel uploads via [Conversational CSV Data Ingestion](../../02-architecture/concepts/agent-csv-ingestion.md), and business glossary/rule definitions in Google Knowledge Catalog) and open a Pull Request. Automated CI (`dataform compile`, `staging_assertions`, and unit tests) validates schema compatibility, a central [Platform team](platform-team.md) Data Engineer and [Data product owner](data-product-owner.md) perform four-eyes review, and the central pipeline service account (`sa-dataform-runner`) materializes the unified `mart` tables in `ssg-prj-data-prod` (`Zero-Human-Write`).
3. **Data retention, minimization, and AI grounding lifecycle (`ISO/IEC 27001 A.8.10`, `ISO/IEC 42001 B.7`, `GDPR Art. 5(1)(c)&(e)`)**:
   - **Retention and storage limitation**: Datasets and tables follow SGB-SMIT corporate retention and archival policies; `Restricted` personal attributes are masked (`NULL`) or omitted in general `serving_*` views by default, and obsolete `serving_*` views or tables are retired through a four-eyes Pull Request in `sgb-dp-data-modelling` ([Standard release route](release-route.md)).
   - **Governed AI grounding (`ISO/IEC 42001 B.7` Data for AI systems)**: AI agents and MCP tools never query raw `landing_<source>` or `staging` tables (`Agent Separation`); they consume only quality-verified, access-controlled `serving_*` views and published Data Products.

## 4. Responsibilities

| Accountable | Responsible | Consulted |
| :--- | :--- | :--- |
| [Data product owner](data-product-owner.md) | [Platform team](platform-team.md) — Data Engineers (`grp-sgb-data-engineers@sgb-smit.group`) and Platform Engineers (`grp-sgb-platform-engineers@sgb-smit.group`) | [Infosec](infosec.md), [Architecture board](architecture-board.md) |

## 5. Evidence

How to verify this is in place:
- Inspect `datasets` and `Zero-Human-Write` IAM bindings in `sgb-dp-data-modelling/infra/environments/prod.tfvars`.
- Inspect Dataform models and assertions in `sgb-dp-data-modelling`.
- Inspect published Data Products, business glossary terms, and Dataplex Policy Tag taxonomies in Google Knowledge Catalog.

## 6. Used in

- Playbooks: [Govern company data](../playbooks/govern-company-data.md), [Manage platform and data access](../playbooks/manage-platform-and-data-access.md)
- Runbooks: `Mask or attach policy tags in Dataform` (planned in `sgb-dp-data-modelling`), `Grant BigQuery dataset and serving view access` (planned in `sgb-dp-data-modelling`)
- Related components: [Data product owner](data-product-owner.md), [Access control checkpoint](checkpoint-access-control.md), [Governance enforcement](governance-enforcement.md), [Platform team](platform-team.md), [Infosec](infosec.md)
