---
type: TechnicalConcept
title: Conversational CSV Data Ingestion Architecture
description: Design pattern for utilizing AI agents as conversational interfaces for business users to securely upload, validate, and merge CSV datasets into BigQuery.
resource: https://docs.google.com/document/d/1ynvOO-qzmwRFCOW5wX8WKnM3i-93aO-uIZXM635ajoY
tags:
  - bigquery
  - data-ingestion
  - csv-upload
  - agent-interface
  - validation
  - data-quality
  - deduplication
timestamp: 2026-10-02T00:00:00Z
---

# Conversational CSV Data Ingestion Architecture

Business users frequently maintain operational spreadsheets, monthly forecast adjustments, and supplier schedules in CSV or Excel formats that need consolidation into the analytical BigQuery platform. This concept establishes an agent-mediated interface for ingesting tabular data into BigQuery safely.

---

## 1. Ingestion Flow and Architectural Sequence

```text
Business User (Gemini Enterprise)
       │
       │ 1. Upload CSV with target description
       ▼
┌──────────────────────────────────────────┐
│ Ingestion Agent Runtime (Google ADK)     │
│ - Inspect file headers & data types      │
│ - Call Knowledge Catalog to get schema   │
│ - Verify column match & validate formats │
└──────────────────────────────────────────┘
       │
       │ 2. Stage verified file
       ▼
┌──────────────────────────────────────────┐
│ Cloud Storage Staging Bucket             │
│ gs://ssg-prj-data-landing-upload/        │
└──────────────────────────────────────────┘
       │
       │ 3. Batch load job
       ▼
┌──────────────────────────────────────────┐
│ BigQuery Landing Zone                    │
│ landing_user_uploads.<target_table>      │
└──────────────────────────────────────────┘
       │
       │ 4. Dataform scheduled pipeline
       ▼
┌──────────────────────────────────────────┐
│ BigQuery Medallion Staging / Mart        │
│ staging_* -> mart_*                      │
└──────────────────────────────────────────┘
```

---

## 2. Risk Evaluation and Mitigation Safeguards

Allowing conversational file uploads introduces data integrity and security risks that require deliberate architectural controls:

| Risk Factor | Threat Description | Architectural Mitigation |
| :--- | :--- | :--- |
| **Formula Injection** | Malicious `=cmd\|...` payloads in CSV cells designed to execute on export. | Strip leading `=`, `+`, `-`, and `@` characters during ingestion parsing. |
| **Schema Drift & Pollution** | User modifies column names or uploads incompatible types, breaking downstream pipelines. | Strict pre-validation: agent queries Knowledge Catalog for target schema and rejects non-conforming structures before staging. |
| **Denial of Service (DoS)** | Massive file uploads exhausting memory or container limits. | Enforce 50 MB file size limit on conversational uploads; direct larger files to Cloud Storage batch transfer. |
| **Silent Overwriting** | Accidental overwriting of existing historical production records. | Append-only landing policy with mandatory batch run ID and upload timestamp metadata columns. |
| **Access Control Violations** | Unauthorized upload into restricted financial or personnel datasets. | Verify user IAM permissions against target BigQuery dataset before initiating upload. |
| **Duplicate Business Records** | Two uploads (e.g. a full file and a later correction) describe overlapping records, creating duplicates in `mart_*`. | Catalog-declared business key per target table + Dataform incremental `uniqueKey` merge (see §4, [ADR-012](../../03-decisions/ADR-012-conversational-upload-dedup-and-promotion-model.md)). |

---

## 3. Post-Upload Feedback Loop

To ensure user confidence and auditing transparency:
1. **Interactive Validation Summary**: The agent responds with a summary card detailing total rows processed, rejected rows with explanation, and target BigQuery table destination.
2. **Dataform Integration**: Dataform assertions automatically run data quality tests (uniqueness, null checks) and quarantine failing records before merging into `mart_*`.

---

## 4. Deduplication, Key Registration, and Promotion ([ADR-012](../../03-decisions/ADR-012-conversational-upload-dedup-and-promotion-model.md))

Append-only landing (§2) prevents silent overwrites of raw uploads, but does not by itself prevent the same business record from existing twice in `mart_*` once two overlapping uploads are promoted. This is resolved with a catalog-declared business key and a two-path promotion model:

### Registered-table path
Each target mart table's Knowledge Catalog entry declares, alongside its schema and policy tags, a **business key** (natural key columns) and owning domain. The agent reads this to validate and route uploads — it never infers or hard-codes the key itself. Dataform's `mart_<domain>` tables are configured as **incremental tables with `uniqueKey: [<business key columns>]`**, ordered by `uploaded_at`; Dataform's native merge behavior ensures the latest upload for a given key supersedes the previous one. A correction is simply a re-upload: it lands as a new, additional row in append-only `landing_*` (full audit history preserved) and supersedes the prior value in `mart_*` on the next scheduled run. An exact duplicate re-upload is a no-op in `mart_*` by construction. Promotion from `staging_*` to `mart_*` is automatic once Dataform assertions (uniqueness on the business key, not-null, referential checks, declared range/sanity checks) pass; failing rows are quarantined in a `_quarantine` suffix table with a reason column rather than failing the whole batch.

### Unregistered-table path (quarantine)
An upload targeting a table with no catalog entry is not rejected. The agent asks the user to name the intended target and propose candidate key columns (a non-binding hint), applies only the safety checks that don't require a schema (size cap, injection stripping), and loads the file via BigQuery schema auto-detection into `landing_user_uploads_quarantine.<inferred_table>`. No Dataform pipeline processes this data until an engineer registers the table and business key in the Knowledge Catalog. The agent files an Azure DevOps task (proposed table name + candidate key) routed to the Analytics Engineer persona, so the request surfaces in the normal backlog rather than the agent self-serving schema creation.

---

## Related Concepts

- **Collaboration Model**: [Pro-Code and Citizen Collaboration Model](pro-code-collaboration.md)
- **Infrastructure Baseline**: [Platform Infrastructure Specification](platform-infrastructure.md)
- **Dataform Medallion**: [Dataform Medallion Architecture (ADR-003)](../../03-decisions/ADR-003-dataform-medallion-and-multi-project-deployment.md)
- **Catalog Metadata**: [Pragmatic Greenfield Governance (ADR-006)](../../03-decisions/ADR-006-pragmatic-greenfield-governance-and-access-control.md)
- **Deduplication & Promotion Model**: [Conversational Upload Deduplication, Quarantine, and Promotion Model (ADR-012)](../../03-decisions/ADR-012-conversational-upload-dedup-and-promotion-model.md)
