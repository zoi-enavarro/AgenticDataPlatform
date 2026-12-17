---
type: ArchitectureDecision
title: "ADR-012: Conversational Upload Deduplication, Quarantine, and Promotion Model"
status: stable
---

# ADR-012: Conversational Upload Deduplication, Quarantine, and Promotion Model

## Status
Accepted - 2026-10

## Context
ADR-002 and ADR-003 establish how the platform ingests and promotes data from enterprise systems (SAP, etc.) through the `landing_ -> staging_ -> mart_ -> serving_` medallion progression. A parallel, business-user-facing ingestion path is also needed: `okf/data/agent-csv-ingestion.md` documents a conversational agent pattern (Google ADK, Gemini Enterprise) for business users to upload CSV/Excel extracts of operational spreadsheets (supplier schedules, forecast adjustments) directly into BigQuery.

That concept already specifies structural safety controls (formula-injection stripping, schema-drift rejection, a 50 MB size cap, IAM checks, append-only landing with batch run ID and upload timestamp). It deliberately left one mechanism unresolved: beyond "append-only," there was no defined strategy for recognizing that two uploads describe the same underlying business record (e.g. a corrected version of a previously uploaded supplier schedule) and merging them without creating duplicate rows downstream. There was also no defined behavior for an upload targeting a table that does not yet exist in the governed schema.

Resolving both is required before this pattern can be built, since "agents are thin orchestrators with zero business logic" (AGENTS.md guardrail) means the merge/dedup logic must live in Dataform, driven by catalog-declared configuration, not in agent code.

## Decision
We extend the conversational ingestion pattern with a **catalog-declared business key** and a **two-path promotion model**:

1. **Business key as catalog metadata**: Each registered target mart table gains a declared business key (natural key columns) and owning domain in the Google Knowledge Catalog entry alongside its existing schema and policy tags. This is the single source of truth the agent reads to validate uploads and the only input Dataform needs to generate merge logic — no key inference or business logic lives in the agent.
2. **Registered-table path**: An upload matching a catalog-registered table is structurally validated (headers/types/size/injection) and IAM-checked by the agent, then loaded append-only into `landing_user_uploads.<target_table>` with `batch_run_id`, `uploaded_by`, and `uploaded_at`. The scheduled Dataform pipeline cleanses it into `staging_<domain>`, runs assertions (not-null, uniqueness on the business key, referential checks against dimension tables, declared range/sanity checks), quarantines failing rows with a reason in a `_quarantine` suffix table, and promotes passing rows into a `mart_<domain>` **incremental table configured with `uniqueKey: [<business key columns>]`**, ordered by `uploaded_at`. Dataform's native incremental-merge behavior ensures the latest upload for a given key supersedes the prior one in `mart_*`, while `landing_*` remains an immutable, append-only audit trail of every raw upload. Promotion is automatic on validation success; there is no separate human approval gate.
3. **Unregistered-table path (quarantine)**: An upload with no catalog match is not rejected outright. The agent asks the user to name the intended target and identify candidate key columns (a non-binding hint, not a commitment), applies only the safety checks that don't depend on a schema (size cap, injection stripping), and loads it via BigQuery schema auto-detection into a parallel `landing_user_uploads_quarantine.<inferred_table>` dataset. No Dataform pipeline processes this data until an engineer registers the table and its business key in the Knowledge Catalog, at which point subsequent uploads for that target flow through the registered-table path. The agent creates an Azure DevOps task carrying the proposed table name and candidate key, routed to the Analytics Engineer persona, so this request surfaces in the normal backlog rather than requiring the agent to self-serve schema creation.

## Alternatives Considered

### Alternative 1: File-level or exact-duplicate detection only (hash/checksum the upload)
- **Advantages**: Simple to implement; catches accidental double-submission of an identical file.
- **Disadvantages**: Does not address the actual risk this ADR targets — two different uploads (e.g. a full file and a later correction) describing overlapping business records. Row-level duplication would persist in `mart_*` indefinitely.
- **Rejection Rationale**: Solves a narrower problem than the one business users actually hit (corrections and re-submissions of overlapping, not identical, data).

### Alternative 2: Agent infers the merge key per upload via data profiling
- **Advantages**: No upfront catalog registration needed; works immediately for any file shape.
- **Disadvantages**: Puts business-rule inference (what uniquely identifies a record) inside agent code, directly violating the "agents are thin orchestrators, business logic lives in Dataform" guardrail. An inferred key is also unauditable and can silently change between uploads if the data shape shifts.
- **Rejection Rationale**: Conflicts with an existing architectural guardrail rather than extending it.

### Alternative 3: Gate every promotion behind human reviewer approval
- **Advantages**: Maximum safety; a person confirms every merge before it reaches `mart_*`.
- **Disadvantages**: Breaks the fast feedback loop business users need for routine recurring uploads (e.g. monthly forecast adjustments) and adds a standing operational burden to data owners for data that already passed structural and assertion-based validation.
- **Rejection Rationale**: Validation (structural + Dataform assertions) is treated as sufficient gate for registered tables; reserving human review for the genuinely novel case (a brand-new, unregistered table) is a better-targeted use of reviewer attention.

### Alternative 4: Reject uploads to unregistered tables outright
- **Advantages**: Simplest; no quarantine dataset or inferred-schema handling needed.
- **Disadvantages**: Forces business users into a pure request-and-wait cycle with no visibility that their data was received, and gives engineers no queryable artifact to inspect when deciding on a schema/key.
- **Rejection Rationale**: The quarantine path costs little extra (the same stage-to-GCS-then-load mechanism already in use) and meaningfully improves both user confidence and reviewer efficiency.

## Consequences

### Positive
- **No duplicate business records**: The catalog-declared business key plus Dataform's native incremental `uniqueKey` merge guarantees `mart_*` always reflects the latest upload per key, with zero custom merge SQL to maintain.
- **Full audit trail preserved**: `landing_*` is never mutated, so every historical upload remains inspectable even as `mart_*` only shows current values.
- **Guardrail-consistent**: All business logic (key definition, merge strategy, assertions) lives in catalog configuration and Dataform, not agent code.
- **Graceful handling of the unknown**: A request for a table that doesn't exist yet degrades to a reviewable, queryable quarantine artifact and an auto-filed backlog task, rather than a hard rejection or an ungoverned schema creation.

### Negative
- **Catalog onboarding dependency**: A target table must be registered (schema + business key) before it can receive automatically-merged uploads; this is additional upfront work for engineers onboarding each new table, beyond what ADR-003's medallion pattern already required.
- **Quarantine dataset lifecycle**: Unregistered-table quarantine entries have no automatic expiry in this decision; an abandoned request ages only as a visible, unresolved Azure DevOps task. This may need revisiting if quarantine volume grows.

### Neutral
- This decision only adds configuration (business key, merge strategy) to the catalog entries and Dataform table configs already mandated by ADR-003 and ADR-006; it introduces no new infrastructure component beyond the existing GCS staging bucket, BigQuery datasets, and Dataform pipeline.
