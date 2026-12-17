---
type: ArchitectureDecision
title: "ADR-006: Pragmatic Greenfield Governance and Access Control"
status: stable
---

# ADR-006: Pragmatic Greenfield Governance and Access Control

## Status
Accepted - 2026-09

## Context
SGB-SMIT is starting from an absolute greenfield condition with respect to cloud data governance. The organization has no pre-existing cloud data roles, no formal data stewardship model, no established cloud security guardrails, and very thin initial data literacy across business departments.

Implementing an exhaustive, multi-dimensional Attribute-Based Access Control (ABAC) system or deploying heavy enterprise data governance tools from day one presents severe risks: it would introduce bureaucratic friction, overwhelm the newly forming data team, and stall business value delivery for the flagship use cases (Controlling, SCM, DRY).

Conversely, adopting an overly permissive posture is unacceptable because upstream SAP data contains sensitive commercial pricing, supplier terms, and plant operations metrics. A balanced, pragmatic baseline is required that secures sensitive assets immediately while providing a smooth evolutionary path toward mature enterprise governance.

## Decision
We propose establishing a **Pragmatic Four-Role Baseline** enforced via **BigQuery Authorized Serving Views**, **Column-Level Policy Tags**, and a **Two-Tier IAM Repository Split**:

1. **Four Baseline IAM Roles (Zero-Human-Write on Managed Datasets)**:
   - **Platform Engineer (`grp-sgb-platform-engineers@sgb-smit.group`)**: Infrastructure provisioning via automated Terraform CI/CD pipelines; predefined read-only console, logging (`roles/logging.viewer`), monitoring (`roles/monitoring.viewer`), IAM security auditing (`roles/iam.securityReviewer`), Cloud Hub / App Optimize / Cloud Run cost and utilization visibility (`roles/appoptimize.viewer`, `roles/cloudhub.operator`, `roles/recommender.viewer`, `roles/run.viewer`), and BigQuery metadata/data viewer across `host`, `dev`, and `prod` projects.
   - **Data Engineer (`grp-sgb-data-engineers@sgb-smit.group`)**: Dataform workspace development (`roles/dataform.editor`) and `sa-dataform-runner` impersonation (`roles/iam.serviceAccountUser`) in `ssg-prj-data-dev`; read-only BigQuery `dataViewer` and `dataform.viewer` across `landing_*`, `staging`, and `mart` datasets in `ssg-prj-data-prod` (all table DDL/DML writes execute exclusively via `sa-dataform-runner` and `sa-ado-data-*`).
   - **Data / Domain Analyst (`grp-sgb-data-analysts@sgb-smit.group`)**: BigQuery Job User (`roles/bigquery.user`) and Data Viewer (`roles/bigquery.dataViewer`) scoped strictly to curated `mart` / `serving_*` datasets in `ssg-prj-data-prod`. Direct access to raw `landing_*` or `staging` tables in production is blocked.
   - **AI Consumer / Agent Runtime (`grp-sgb-agent-developers@sgb-smit.group` & `sa-<agent>`)**: Agent developers hold runtime development roles in `ssg-prj-agents-dev`. In production, conversational data queries execute under end-user OAuth delegation (`ge_authorized_tool`) or strictly scoped `serving_*` views.
2. **Two-Tier IAM Repository Ownership Split**:
   - **Central Identity Control Plane (`sgb-dp-platform`)**: Because Google Cloud Identity Groups (`google_cloud_identity_group`) and their memberships (`google_cloud_identity_group_membership`) are organization-level resources (`customers/C01hjkk6r`) rather than project-level resources, **all** `@sgb-smit.group` groups, owners, and member lists are defined and managed once in `sgb-dp-platform/infra/iam_groups.tf` and `infra/environments/prod.tfvars`.
   - **Workload Project & Dataset IAM (`sgb-dp-data-modelling`, `sgb-dp-agents`, `sgb-dp-mcp`)**: Workload repositories never create Cloud Identity groups or maintain user email lists. Their `infra/` modules (`dev.tfvars` and `prod.tfvars`) reference existing group emails (`group:grp-sgb-*@sgb-smit.group`) to bind project-level roles (`google_project_iam_member`), BigQuery dataset roles (`google_bigquery_dataset_iam_member`), and service account impersonation roles (`google_service_account_iam_member`).
3. **Authorized Serving Views**:
   - All consumption by analysts and AI agents is funneled through BigQuery authorized views in the `serving` dataset.
   - Serving views encapsulate row-filtering logic and decouple consumers from physical storage tables.
4. **Column-Level Security via Policy Tags**:
   - Sensitive financial and commercial columns (e.g. unit purchase prices, margin percentages, employee rates) are tagged with Dataplex Policy Tags managed via Google Knowledge Catalog.
   - Only explicitly authorized financial roles are granted the `Fine-Grained Reader` role; unauthorized users and general agents receive masked or null values.
5. **Central Metadata & Knowledge Catalog**:
   - Google Knowledge Catalog (Dataplex Universal Catalog) serves as the central platform directory for automated asset discovery, business glossaries, end-to-end data lineage, and policy tag taxonomies.
6. **Open Architectural Milestone**:
   - This baseline is established as a pragmatic starting framework. An open architectural review item (documented in arc42 Chapter 10) is maintained to collaboratively refine and evolve this model with SGB enterprise architects as the Center of Excellence matures. See [access-control.md](../02-architecture/concepts/access-control.md) for the complete operational specification.
   - **Addendum (2026-12, `AB#57242`)**: Knowledge Catalog Data Products (`config/governance/data_products.yaml`, `sgb-kc-products`) use `grp-sgb-data-internal-readers@sgb-smit.group` and `grp-sgb-data-conf-controlling@sgb-smit.group` ([ADR-026](ADR-026-dataform-governance-application-layers-and-cortex-v7.md)) with `00_governance` AD-backed RLS (`SESSION_USER()`), regional Dataplex Lakes/Zones in `europe-west3`, and AspectType `staging-governance-metadata` in `eu`. Named-user exceptions (`user:<email>`) apply strictly per [ADR-011](ADR-011-standard-agent-feedback-and-telemetry.md) and [ADR-014](ADR-014-named-user-sharing-for-gemini-enterprise-listings.md).

## Alternatives Considered

### Alternative 1: Full Enterprise ABAC & Heavy Governance from Day One
- **Advantages**: Theoretically comprehensive security classification across every single data field.
- **Disadvantages**: Requires months of policy drafting and security approvals before any data can be ingested; paralyzes initial project delivery.
- **Rejection Rationale**: Mismatched with SGB-SMIT's current maturity level; introduces excessive bureaucracy before any data value is proven.

### Alternative 2: Permissive Two-Role Model (Admin / Viewer)
- **Advantages**: Maximum simplicity; zero initial access friction.
- **Disadvantages**: Exposes raw and sensitive SAP records to general users; fails basic audit and data confidentiality standards.
- **Rejection Rationale**: Incompatible with enterprise data protection requirements.

### Alternative 3: API Gateway Enforcement Layer (e.g. Apigee)
- **Advantages**: Centralized policy enforcement point in front of data services.
- **Disadvantages**: Substantial licensing cost and operational burden; requires wrapping every BigQuery table in REST APIs.
- **Rejection Rationale**: Rejected per ADR-001 in favor of BigQuery-native access control.

## Consequences

### Positive
- **Immediate Security Posture**: Prevents unauthorized viewing of confidential commercial data from day one without blocking delivery.
- **Cognitive Simplicity**: Easy to explain to business stakeholders, management, and incoming junior engineers.
- **Clean Abstraction**: The `serving` layer prevents consumers from becoming tightly coupled to raw table structures.
- **Audit Compliance**: All access requests and query executions are recorded in Google Cloud Audit Logs.

### Negative
- **Evolutionary Overhead**: The four baseline roles will require decomposition into more granular domain-specific roles as SGB-SMIT expands the platform across additional manufacturing sites.
- **Manual Policy Tag Tagging**: Until automated data discovery tooling is established, policy tags must be declared explicitly in Dataform SQLX configs.

### Neutral
- Authorized views in BigQuery provide an open architectural foundation that can seamlessly support future dynamic data masking and row-level security policies without modifying consumer queries.
