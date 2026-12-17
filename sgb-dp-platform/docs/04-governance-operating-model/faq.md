---
type: Reference
title: Frequently asked questions (Governance & Operating Model)
description: Plain-language business answers to common questions about how SGB-SMIT governs company data, sensitive fields, user access, AI agents, and regulatory compliance without slowing down delivery.
owner_role: Platform team
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-03T12:45:00Z
stale_after: 2027-05-03T00:00:00Z
tags:
  - governance
  - faq
  - operating-model
  - business-questions
  - sgb-smit
---

# Frequently asked questions (Governance & Operating Model)

This page answers the most common questions from SGB-SMIT business leaders, [Data product owners](components/data-product-owner.md), operating-company teams (such as Regensburg and Netherlands), and [Infosec](components/infosec.md). Click any question below to expand its answer and links to the authoritative Component Card, Playbook, or Runbook.

---

## 1. Governance model & speed of delivery

<details>
<summary><strong>1.1 Does every new Data Product, report, or AI agent need committee approval before we can start building?</strong></summary>

**No.** In our Hub-and-Spoke model, business units and project teams can build, test, and iterate freely in the development environment without asking for central permission. Governance rules are checked at the six mandatory checkpoints only when promoting a solution from development to production.
- **See**: [Governance enforcement](components/governance-enforcement.md), [Standard release route](components/release-route.md)

</details>

<details>
<summary><strong>1.2 Does Infosec have to approve every table release or user access request?</strong></summary>

**No.** To make sure day-to-day business delivery is never bottlenecked, [Infosec](components/infosec.md) defines the group security rules up front, is **informed** when a new access group or `Restricted` field is configured, and is **consulted** only when a sensitivity classification is unclear. Routine data and access approvals are made by the accountable [Data product owner](components/data-product-owner.md), while Infosec verifies compliance through automated controls and quarterly access reviews.
- **See**: [Infosec](components/infosec.md), [Govern company data](playbooks/govern-company-data.md), [Manage platform and data access](playbooks/manage-platform-and-data-access.md)

</details>

<details>
<summary><strong>1.3 What is the division of responsibility between the Business and the Platform Team?</strong></summary>

The [Platform team](components/platform-team.md) (Platform Engineers and Data Engineers) is responsible for **how** the platform works technically: cloud infrastructure, automated data pipelines, security enforcement, and executing technical runbooks. Business owners ([Data product owner](components/data-product-owner.md), Process Owner, Solution Owner) decide **what** the data means, **which** fields are sensitive, **whether** records are visible group-wide or per operating company, and **which** business roles receive access.
- **See**: [Data product owner](components/data-product-owner.md), [Platform team](components/platform-team.md), [Governance enforcement](components/governance-enforcement.md)

</details>

<details>
<summary><strong>1.4 What are the supported business domains and who is responsible for each?</strong></summary>

At SGB-SMIT, data domains are organized by **group-level business function** across the four Medallion layers (`landing_*` -> `staging` -> `mart` -> `serving_*`) so that figures from Regensburg, Netherlands, Neumark, and other sites can be compared in one shared model:

| Business Domain | Scope & Key Data Products | Medallion Layers (`landing_*`, `staging`, `mart`, `serving_*`) | Accountable Owner ([Data product owner](components/data-product-owner.md)) |
| :--- | :--- | :--- | :--- |
| **Order Intake & Revenue Controlling (`Controlling`)** | Order intake, revenue recognition, project margins, cost centers, financial variance analysis | `mart` -> `serving_controlling` (`serving_*`) | **Kevin Gichimu** (Finance & Controlling) |
| **Supply Chain Management & Procurement (`SCM`)** | Purchase orders, supplier spend, supplier lead times, material groups, procurement terms | `mart` -> `serving_scm` (`serving_*`) | **Ferdinand Legat** (Purchasing & SCM) |
| **Sales & Operations Planning / Production Planning (`S&OP`)** | Production capacity, order backlog, shop-floor scheduling, delivery dates, plant utilization | `mart` -> `serving_sop` (`serving_*`) | **Daniel Voit** & **Girish Jois** (S&OP / Production Planning) |
| **Platform & Data Foundation (`Platform`)** | Raw source ingestion (`landing_*`), AD/Workspace-governed `staging` views, and conformed foundation tables in `mart` | `landing_*` -> `staging` -> `mart` | **Data Engineers** (`grp-sgb-data-engineers@sgb-smit.group` — [Platform team](components/platform-team.md)) |

- **See**: [Data product owner](components/data-product-owner.md), [Data products](components/data-products.md), [Architectural Two-Pager — Governance](../01-overview/two-pager.md#governance)

</details>

<details>
<summary><strong>1.5 What is the difference between a Component Card, a Playbook, and a Runbook?</strong></summary>

- **Component Card**: Explains *what* one building block or role of the blueprint is and how SGB-SMIT realizes it today (for everyone).
- **Playbook**: Explains *who does what, in what order, and who approves* during a business governance process (for business owners and leads).
- **Runbook**: Contains the exact, verifiable technical instructions to execute one step from a playbook (for Platform Engineers, Data Engineers, and AI agents).
- **See**: [Governance & Operating Model — How to read this](index.md#how-to-read-this), [ADR-020](../03-decisions/ADR-020-governance-and-operating-model-knowledge-structure-on-okf.md)

</details>

---

## 2. Operating companies, `staging` governance & central `mart` contributions

<details>
<summary><strong>2.1 Why do we combine data from different operating companies into one shared business model instead of keeping separate company databases?</strong></summary>

Group-level functions such as Controlling, Supply Chain Management (SCM), and Sales & Operations Planning (S&OP) need comparable figures across all SGB-SMIT sites without manually merging spreadsheets. Harmonizing company data into one shared business model enables group-wide reporting and cross-company AI analytics while still supporting local company filtering where needed.
- **See**: [Data products](components/data-products.md), [Govern company data](playbooks/govern-company-data.md)

</details>

<details>
<summary><strong>2.2 Can we restrict a Data Product so a local operating company (for example, the Netherlands team) only sees its own company's records?</strong></summary>

**Yes.** In Step 4 of [Govern company data](playbooks/govern-company-data.md), the [Data product owner](components/data-product-owner.md) explicitly decides whether a Data Product is visible across the entire SGB-SMIT group or filtered by operating company or plant. Users in a company-scoped group (such as the Netherlands team) automatically see only Netherlands records, whereas group-level roles see the consolidated group view.
- **See**: [Data products](components/data-products.md), [Govern company data](playbooks/govern-company-data.md)

</details>

<details>
<summary><strong>2.3 Can Regensburg users see Netherlands data (and vice versa)?</strong></summary>

Being located in Regensburg does not automatically grant access to Netherlands data—visibility depends on whether the user holds a **local operating-company role** or a **Group-level role**, and on the [Data product owner](components/data-product-owner.md)'s visibility decision (Step 4 of [Govern company data](playbooks/govern-company-data.md)):
- **Local Regensburg operating-company role (e.g., local plant operations, local sales, or local controlling)**: **No, unless the Data Product is explicitly marked group-wide.** When a Data Product is company-restricted, local Regensburg users (`grp-sgb-regensburg-*@sgb-smit.group`) see **only Regensburg records** and cannot see Netherlands data—the exact same isolation rule applies in both directions. They only see Netherlands rows on datasets where the [Data product owner](components/data-product-owner.md) has explicitly approved group-wide visibility (for example, shared material/product master data).
- **SGB-SMIT Group role (e.g., Group Controlling, Group SCM, Group S&OP, or Group Management, even if physically seated in Regensburg)**: **Yes.** Because their business mandate covers the entire SGB-SMIT Group, they are assigned to a **group-level access group** approved by the [Data product owner](components/data-product-owner.md), which grants consolidated visibility across both Regensburg and Netherlands records.
- **See**: [Data product owner](components/data-product-owner.md), [Data products](components/data-products.md), [Govern company data](playbooks/govern-company-data.md)

</details>

<details>
<summary><strong>2.4 Can a local operating-company data team (for example, the Netherlands team) see raw data on <code>staging</code>?</strong></summary>

- **Standard business users and AI agents**: **No.** Business consumers and AI agents never query `landing_*` or `staging` directly; they only query governed Data Products (`serving_*` views and published `mart` views).
- **Data Engineers (`grp-sgb-data-engineers@sgb-smit.group`, including Data Engineers from an operating company such as the Netherlands)**: **Yes—governed via Active Directory (AD) / Google Workspace tenant dumps with selective row filtering based on confidentiality.**
  - `staging` models are **views** mapped to **AD / Google Workspace tenant identity dumps** (`SESSION_USER()` resolved against the user's company code and location from the directory dump).
  - **Raw data of their own company**: A Data Engineer from the Netherlands sees all the raw data belonging to their particular operating company.
  - **Selective row filtering on `staging` views**: Not every `staging` view is row-filtered by company if it does not make sense from a confidentiality perspective:
    - **Shared / Non-confidential views (e.g., Product / Material master data)**: Generally non-confidential across the group and are **not** row-filtered by company—Data Engineers from all locations (Netherlands, Regensburg, etc.) can see the full dataset.
    - **Company-confidential views (e.g., Customer data, commercial terms)**: **Are** row-filtered in the `staging` view so the Data Engineer only sees records belonging to the specific company code from which they come (via the AD / Google Workspace tenant mapping).
- **See**: [Data products — Ingestion & unified staging](components/data-products.md#3-sgb-realization-simplest-possible-today), [Manage platform and data access](playbooks/manage-platform-and-data-access.md)

</details>

<details>
<summary><strong>2.5 How can the Netherlands Data Engineering team work independently while contributing to the central group data model?</strong></summary>

Our Hub-and-Spoke model lets a local operating-company data team (such as the Netherlands Data Engineering team) work autonomously on their own data while contributing directly to the shared SGB-SMIT data model in `sgb-dp-data-modelling`:
1. **Independent local work (Spoke autonomy)**:
   - **AD/Workspace-governed `staging` access**: When a Netherlands data engineer queries `staging` views using their `@sgb-smit.group` identity, the AD / Google Workspace tenant mapping automatically grants them full visibility into their own company's raw/staging data (including confidential Netherlands customer records) plus group-wide non-confidential views (such as product data), while keeping other companies' confidential customer records hidden.
   - **Isolated development workspaces**: In `ssg-prj-data-dev`, Netherlands data engineers work in their own isolated **Dataform development workspaces** and Git feature branches. They can profile Netherlands data, test transformations, and build local Netherlands views at their own pace without waiting for the central team or impacting production.
2. **Contributing to the central model (Hub integration)**:
   - **Mapping to the shared contract**: To integrate Netherlands data into group-wide domains (`Controlling`, `SCM`, `S&OP`), the Netherlands engineer writes `.sqlx` transformations that map Netherlands `staging` views into the shared `mart` table schemas agreed with the [Data product owner](components/data-product-owner.md).
   - **Automated validation & four-eyes merge**: When the Netherlands engineer opens a Pull Request in `sgb-dp-data-modelling`, the CI pipeline automatically checks that the SQL compiles and passes all data quality assertions (`staging_assertions`). After four-eyes approval from a central [Platform team](components/platform-team.md) Data Engineer and the [Data product owner](components/data-product-owner.md), the automated production pipeline (`sa-dataform-runner`) merges the Netherlands and Regensburg records into the central `mart` tables in `ssg-prj-data-prod`.
- **See**: [Data products — Federated company data engineering](components/data-products.md#3-sgb-realization-simplest-possible-today), [Govern company data](playbooks/govern-company-data.md), [Standard release route](components/release-route.md)

</details>

<details>
<summary><strong>2.6 How do people without an IT background (domain specialists, controllers, planners) contribute to the central <code>mart</code>?</strong></summary>

Because SGB-SMIT is a lean organization where domain knowledge sits with business specialists (finance controllers, supply chain buyers, production planners) rather than large IT departments, non-IT contributors can enrich and shape the central `mart` without having to master manual software engineering:
1. **Conversational CSV & Excel Uploads via AI Agents ([Conversational CSV Data Ingestion](../02-architecture/concepts/agent-csv-ingestion.md))**:
   - Business users who maintain budgets, monthly forecast adjustments, manual mappings, or supplier schedules in Excel/CSV simply upload the file in **Gemini Enterprise** through the **Conversational Ingestion Agent**.
   - The agent automatically checks the file against the business key and schema registered in **Google Knowledge Catalog**, strips unsafe formulas, loads the verified records into `landing_user_uploads`, and lets the scheduled Dataform pipeline automatically deduplicate and merge them into the central `mart` (with invalid rows quarantined and reported back in plain language).
2. **AI-Assisted Modeling in Dataform ([Architectural Two-Pager](../01-overview/two-pager.md#building-block-view) & [Pro-Code and Citizen Collaboration](../02-architecture/concepts/pro-code-collaboration.md))**:
   - Domain contributors who want to propose a new KPI calculation or business view do not need to write SQL from scratch. They use AI-assisted tooling (**Gemini in BigQuery Studio** or the **Antigravity IDE** with the `analytics-engineer` agent) to describe the business rule in plain English (for example, *"Calculate net order backlog excluding cancelled line items"*).
   - The AI assistant generates the Dataform `.sqlx` model and data quality assertions against the governed `staging` views in `dev`. A Data Engineer (`grp-sgb-data-engineers@sgb-smit.group`) then reviews the generated Pull Request under the four-eyes principle before the automated pipeline publishes it to the central `mart` (`Zero-Human-Write` in production).
3. **Defining Business Logic, Glossary Terms, and Governance Rules in Google Knowledge Catalog**:
   - Non-IT [Data product owners](components/data-product-owner.md) and domain stewards define business KPI formulas, maintain business glossary terms (`Margin`, `Order Intake`, `On-Time Delivery`), confirm which fields are `Confidential` or `Restricted`, and approve consumer access directly in the **Google Knowledge Catalog** console—without ever writing SQL, IAM bindings, or Terraform code.
- **See**: [Conversational CSV Data Ingestion](../02-architecture/concepts/agent-csv-ingestion.md), [Pro-Code and Citizen Collaboration Model](../02-architecture/concepts/pro-code-collaboration.md), [Govern company data](playbooks/govern-company-data.md)

</details>

<details>
<summary><strong>2.7 What happens if two operating companies define a business metric or master data attribute differently?</strong></summary>

The group-level [Data product owner](components/data-product-owner.md) for that domain (for example Finance/Controlling or SCM) is accountable for aligning the business definition across the operating companies. If a cross-domain standard is affected, the [Architecture board](components/architecture-board.md) is consulted to resolve the definition within 2 business days.
- **See**: [Data product owner](components/data-product-owner.md), [Govern company data — Escalation](playbooks/govern-company-data.md#5-escalation)

</details>

---

## 3. Data sensitivity & protection (`Internal`, `Confidential`, `Restricted`)

<details>
<summary><strong>3.1 Why is there no <code>Public</code> data classification level on the platform?</strong></summary>

No data on the SGB-SMIT Data and AI Platform is ever exposed to the public internet or outside the `@sgb-smit.group` corporate boundary. Because every user must authenticate with a managed SGB-SMIT corporate identity, **`Internal` is the baseline default for all platform data**, and only sensitive exceptions (`Confidential` and `Restricted`) require special flagging.
- **See**: [Infosec](components/infosec.md), [Data product owner](components/data-product-owner.md)

</details>

<details>
<summary><strong>3.2 Do Data Product Owners have to manually classify every single column in every table?</strong></summary>

**No.** Every field defaults to `Internal` automatically so domain owners never spend time labelling hundreds of standard operational fields. Automated sensitivity profiling scans tables and highlights candidate sensitive fields (such as purchase prices, margins, labour rates, or personal data); the [Data product owner](components/data-product-owner.md) simply reviews and confirms those `Confidential` and `Restricted` exceptions.
- **See**: [Data products](components/data-products.md), [Govern company data](playbooks/govern-company-data.md)

</details>

<details>
<summary><strong>3.3 What happens when a business user queries a table that contains <code>Confidential</code> or <code>Restricted</code> fields they are not authorized to see?</strong></summary>

The user can still query the Data Product for their daily work without being blocked from the entire table. The sensitive columns are automatically hidden (replaced with `NULL` values) or omitted from their view, while authorized specialists who have explicit owner approval see the real values.
- **See**: [Data products](components/data-products.md), [Access control checkpoint](components/checkpoint-access-control.md), `Mask or attach policy tags in Dataform` (planned in `sgb-dp-data-modelling`)

</details>

<details>
<summary><strong>3.4 Where is our data stored, and how is personal data protected under GDPR?</strong></summary>

All platform data, AI models, and catalogs are hosted **100% within the European Union** (`EU` multi-region, Frankfurt, and Belgium). Personal data (`Restricted`) is masked or omitted by default for general readers, user interaction analytics are pseudonymized, and Data Products follow SGB-SMIT corporate retention and deletion schedules.
- **See**: [Data products](components/data-products.md), [Infosec](components/infosec.md), [Standards and regulatory compliance](index.md#standards-and-regulatory-compliance)

</details>

---

## 4. User access, onboarding & offboarding

<details>
<summary><strong>4.1 How does an employee or external partner get access to Gemini Enterprise, an AI agent, or a Data Product?</strong></summary>

Their business manager, Solution Owner, or [Data product owner](components/data-product-owner.md) requests access by providing the person's `@sgb-smit.group` corporate email address and the business role or agent they need. Once approved by the owner and peer-reviewed under the four-eyes principle, the [Platform team](components/platform-team.md) adds the user to the corresponding corporate access group (and, for specific AI agents in Gemini Enterprise, to the per-environment `listing_users` list in `agent.yaml` per [ADR-014](../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)).
- **See**: [Manage platform and data access](playbooks/manage-platform-and-data-access.md), [Update Cloud Identity group membership](runbooks/update-cloud-identity-group-membership.md), [ADR-014](../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)

</details>

<details>
<summary><strong>4.2 Can we grant temporary access to a personal email or an external partner's company email address?</strong></summary>

**No.** Permissions are never granted to external email domains or as individual `user:` IAM bindings on GCP projects or BigQuery datasets. Every employee and external partner must hold an active `@sgb-smit.group` corporate account synchronized from SGB-SMIT Entra ID, belong to a role-based corporate user group for platform and data access, and be listed under `listing_users` ([ADR-014](../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)) for specific AI agent listings.
- **See**: [Workforce identity & SCIM](components/workforce-identity-scim.md), [Identity checkpoint](components/checkpoint-identity.md)

</details>

<details>
<summary><strong>4.3 Can an engineer or business owner manually edit production data or approve their own access request?</strong></summary>

**No.** Production data tables are strictly read-only for all humans (`Zero-Human-Write`)—only automated, tested data pipelines can write to production datasets. In addition, every production release and access change enforces the **four-eyes principle**: the person who requests or authors a change can never approve their own release.
- **See**: [Access control checkpoint](components/checkpoint-access-control.md), [Standard release route](components/release-route.md)

</details>

<details>
<summary><strong>4.4 How is access removed when someone changes role or leaves the project?</strong></summary>

When notified of a role change or departure, the [Platform team](components/platform-team.md) removes the user's `@sgb-smit.group` account from the relevant access groups (within 2 hours for urgent security or departure notifications). Additionally, [Infosec](components/infosec.md) and the [Data product owners](components/data-product-owner.md) audit all active group memberships every quarter.
- **See**: [Manage platform and data access](playbooks/manage-platform-and-data-access.md)

</details>

---

## 5. AI agents & regulatory compliance

<details>
<summary><strong>5.1 Can an AI agent expose sensitive data that a user would not be allowed to see in a report?</strong></summary>

**No.** AI agents are never connected to raw, uncurated source data. They only query governed Data Products (`serving_*` views) where field-sensitivity masking and operating-company visibility rules are already enforced, and each shared agent listing is accessible only to its approved `@sgb-smit.group` named users (`listing_users`, [ADR-014](../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)).
- **See**: [Data products](components/data-products.md), [Access control checkpoint](components/checkpoint-access-control.md)

</details>

<details>
<summary><strong>5.2 Can an AI agent automatically change records in SAP or trigger external actions without human oversight?</strong></summary>

**No.** Every shared AI agent has a named human Solution Owner (`solution-owner`), passes automated quality evaluation (`EvalGate`) and runtime safety screening before release, and requires explicit human-in-the-loop confirmation before executing any write action in an external business system.
- **See**: [Mandatory checkpoints](index.md#mandatory-checkpoints), [Standards and regulatory compliance](index.md#standards-and-regulatory-compliance)

</details>

<details>
<summary><strong>5.3 How do we demonstrate compliance to internal or external auditors (ISO 27001, GDPR, NIS2, EU AI Act)?</strong></summary>

Every governance control is mapped to **ISO/IEC 27001:2022**, **ISO/IEC 27017 & 27018**, **ISO/IEC 38505-1 & DAMA-DMBOK2**, **ISO/IEC 42001:2023 & the EU AI Act**, and **EU GDPR & NIS2**. Because all user group memberships, Data Product permissions, sensitivity tags, and four-eyes approvals are managed in version-controlled configuration files and recorded in Cloud Audit Logs, auditors can verify compliance at any time without manual evidence gathering.
- **See**: [Standards and regulatory compliance](index.md#standards-and-regulatory-compliance), [Infosec](components/infosec.md)

</details>

---

## 6. Knowledge Catalog Data Products, Google Groups & BigQuery IAM

<details>
<summary><strong>6.1 What read and write access do Platform Engineers, Data Engineers, and business consumers have in production?</strong></summary>

Production (`ssg-prj-data-prod`) enforces **Zero-Human-Write (ADR-006)**: only automated service accounts (`sa-dataform-runner`, the Google-managed Dataform service agent, and ingestion service accounts) hold `roles/bigquery.dataEditor` on managed datasets.
- **Platform Engineers (`grp-sgb-platform-engineers@sgb-smit.group`) and Data Engineers (`grp-sgb-data-engineers@sgb-smit.group`)**: hold read-only BigQuery, Dataform (`roles/dataform.viewer`), and Catalog roles plus `roles/bigquery.dataViewer` across all managed datasets in `ssg-prj-data-prod` for operations and troubleshooting. Rows on `staging` and `serving` views remain filtered by `SESSION_USER()` against `governance.effective_org_access`.
- **Business consumers (for example Controlling and Looker/Data Studio users)**: strictly read-only. They receive `roles/bigquery.dataViewer` on governed `serving` views and `app_*` datasets via Knowledge Catalog Data Products (`sgb-shared-master-data`, `sgb-order-intake`, `sgb-timesheet-hours`, `sgb-production-output`), never write access (`dataEditor`) on managed or Authorized Datasets.
- **See**: [Access control checkpoint](components/checkpoint-access-control.md), [Platform Identity, Group Taxonomy, and Access Control](../02-architecture/concepts/access-control.md)

</details>

<details>
<summary><strong>6.2 If someone works in both Controlling and Finance, do they need to be in <code>internal</code>, <code>conf-controlling</code>, and <code>conf-finance</code>?</strong></summary>

**Yes.** SGB follows a `1 + Domains` scaling model for Data Product access:
- `grp-sgb-data-internal-readers@sgb-smit.group` provides baseline Knowledge Catalog discovery (`roles/dataplex.catalogViewer`, `roles/dataplex.dataProductsConsumer`), BigQuery query execution (`roles/bigquery.jobUser`), and access to Internal Data Products (`sgb-shared-master-data`, `sgb-production-output`). Once SGB IT provides an AD-synced all-employees group nested inside it, users inherit `internal` automatically.
- `grp-sgb-data-conf-controlling@sgb-smit.group` unlocks all Confidential Controlling Data Products (`sgb-order-intake`, `sgb-timesheet-hours`).
- `grp-sgb-data-conf-finance@sgb-smit.group` (once provisioned) unlocks Confidential Finance Data Products.

Confidential Google Groups are only shared within one domain (enforced by `sgb-kc-products`), so approving access to Controlling never opens Finance data.
- **See**: [Data products](components/data-products.md), [Access control checkpoint](components/checkpoint-access-control.md)

</details>

<details>
<summary><strong>6.3 Can a single BigQuery asset be shared with multiple Google Groups?</strong></summary>

**Yes, within a Knowledge Catalog Data Product (up to 3 access groups per product).** Each `DataAsset` in Knowledge Catalog holds an `access_group_configs` map keyed by the parent Data Product's access groups. Each access group maps to its own `@sgb-smit.group` Google Group and can grant a different IAM role on the same BigQuery table, view, or dataset. Our `sgb-kc-products` CLI supports multiple access groups per asset in `config/governance/data_products.yaml`.

Note that `sgb-kc-products` intentionally prevents reusing the same non-internal Google Group across two *different* Confidential Data Products so approvals remain isolated by domain.
- **See**: [Data products](components/data-products.md)

</details>

<details>
<summary><strong>6.4 Where are Knowledge Catalog asset permission mappings managed in code?</strong></summary>

All Data Product and IAM permission mappings are version-controlled declaratively across two repositories:
- **Data Product definitions and Google Group asset bindings**: `config/governance/data_products.yaml` in `sgb-dp-data-modelling`, synced automatically to `ssg-prj-data-dev` and `ssg-prj-data-prod` (`eu`) by `src/sgb/kc_data_products_sync.py` (`sgb-kc-products`) in `.azuredevops/azure-pipelines.yml`.
- **Staging table governance metadata aspects**: `config/governance/staging_governance.yaml` in `sgb-dp-data-modelling`, synced by `src/sgb/kc_governance_sync.py` (`sgb-kc-sync`).
- **Cloud Identity Group creation and engineering memberships**: `infra/iam_groups.tf` and `infra/environments/prod.tfvars` in `sgb-dp-platform`.
- **Project and dataset IAM bindings**: `infra/iam_groups.tf` and `infra/environments/{dev,prod}.tfvars` in `sgb-dp-data-modelling`.
- **See**: [Platform Identity, Group Taxonomy, and Access Control](../02-architecture/concepts/access-control.md)

</details>

<details>
<summary><strong>6.5 What happens when a BigQuery table, view, or dataset is deleted or renamed?</strong></summary>

- **BigQuery IAM**: Deleting or renaming (copy plus drop) a table or view drops any view-level or table-level IAM bindings attached to it. Dataform view rebuilds (`CREATE OR REPLACE VIEW`) can also drop view-level grants written by Knowledge Catalog; dataset-level grants (such as on `app_*`) survive view renames inside the dataset.
- **Knowledge Catalog (`DataAsset` pointers)**: Knowledge Catalog does not automatically remove or rename `DataAsset` pointers when an underlying BigQuery resource is deleted or renamed. The old `DataAsset` remains a dangling reference until deleted manually.
- **`sgb-kc-products` sync behavior**: On each run, `sgb-kc-products` automatically prunes stale, deleted, or retired `DataAsset` entries (assets no longer declared in `data_products.yaml` or pointing to deleted/foreign BigQuery resources) before updating Data Products and creating new assets, while skipping unmaterialized resources with a `404` warning until Dataform creates them.
- **See**: [Data products](components/data-products.md)

</details>

<details>
<summary><strong>6.6 How are users added to and removed from Google Groups automatically?</strong></summary>

Three mechanisms govern Cloud Identity group memberships (`@sgb-smit.group`):
1. **Knowledge Catalog Governance Workflows (consumer additions)**: For `grp-sgb-data-internal-readers@sgb-smit.group` and `grp-sgb-data-conf-controlling@sgb-smit.group`, approving a request in the Google Cloud Console automatically adds the requester to the group (Terraform keeps `members = []` to avoid drift). Approvals do not auto-expire and REST API approvals do not auto-add members, so offboarding uses periodic access reviews or CLI/IT sync.
2. **Terraform GitOps and `gcloud` CLI**: Engineering and Gemini Enterprise group memberships are managed via Pull Requests to `sgb-dp-platform/infra/environments/prod.tfvars`. For pilot consumer onboarding into workflow-managed groups (`members = []`), administrators can also add members directly via `gcloud identity groups memberships add`.
3. **Entra ID / Active Directory group sync (target automated joiner/mover/leaver model)**: Syncing corporate AD security groups into Cloud Identity via Microsoft Entra ID provisioning or Google Cloud Directory Sync (GCDS) and nesting them inside `grp-sgb-data-internal-readers` and `grp-sgb-data-conf-*` automates both onboarding and offboarding when roles change in AD.
- **See**: [Workforce identity & SCIM](components/workforce-identity-scim.md), [Update Cloud Identity group membership](runbooks/update-cloud-identity-group-membership.md)

</details>

<details>
<summary><strong>6.7 Can BigQuery Resource Manager IAM Tags be used for access control?</strong></summary>

**Yes, for dataset-level and table-level conditional IAM (ABAC), with specific Google Cloud limitations.** Resource Manager IAM Tags (key-value pairs, up to 50 per dataset or table, distinct from BigQuery labels and Dataplex Policy Tags) can be evaluated in IAM Conditions (`resource.matchTag(...)`, `resource.hasTagKey(...)`) to grant or deny BigQuery roles dynamically.

Key limitations to account for on the SGB platform:
- **No row-level or column-level control**: IAM Tag conditions cannot replace `SESSION_USER()` row filtering (`governance.effective_org_access`) or Dataplex Policy Tags for column masking.
- **No Authorized Views or Authorized Datasets**: IAM Conditions cannot grant authorized view, routine, or dataset access (`app_views_read_serving`).
- **Console and SQL restrictions**: Users granted access only through conditional tag policies cannot modify permissions in the Cloud Console (CLI/API only), may not be able to query `INFORMATION_SCHEMA` views, and cannot run table wildcard functions (wildcard queries also require identical tags across all matched tables).
- **External service evaluation**: Services outside BigQuery may not evaluate tag conditions (positive tag conditions are denied; negative tag conditions are ignored, so only positive `matchTag` conditions are safe).
- **See**: [Access control checkpoint](components/checkpoint-access-control.md)

</details>
