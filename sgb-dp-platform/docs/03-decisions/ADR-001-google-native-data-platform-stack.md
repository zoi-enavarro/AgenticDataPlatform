---
type: ArchitectureDecision
title: "ADR-001: Google-Native Data Platform Stack"
status: stable
---

# ADR-001: Google-Native Data Platform Stack

## Status
Accepted - 2026-09

## Context
SGB-SMIT is modernizing its enterprise data analytics to support both conventional reporting and next-generation agentic AI workflows. The organization is starting from an absolute greenfield state with no pre-existing cloud data warehouse, no active internal data community, and an internal data team currently being recruited under Dr. René Külheim.

The primary organizational requirement is that the platform must be simple to operate, easy to maintain, and self-service, so that newly hired SGB engineers and analysts can operate the platform autonomously without enduring dependency on external consulting partners.

Evaluating architectural patterns required weighing a best-of-breed multi-vendor stack against an integrated, managed hyperscaler stack on Google Cloud Platform.

## Decision
We decide to adopt a 100% Google-native managed services foundation for the core data platform:
1. **Google Cloud Storage (GCS)**: Scalable, immutable object storage for raw file staging and ingestion archives in `europe-west1` (Belgium, selected for lower GCP regional storage and compute pricing within the EU data residency perimeter).
2. **Google BigQuery**: Fully managed, serverless analytics data engine for raw landing, cleansed staging, and materialized dimensional data marts in the `EU` multi-region.
3. **Google Cloud Dataform**: Managed SQL transformation, version control, and data quality testing framework embedded natively inside BigQuery.
4. **Google Knowledge Catalog (Dataplex)**: Fully managed enterprise metadata discovery, searchable business glossary, data lineage, and column-level policy tag governance.
5. **Google Data Studio**: Serverless semantic reporting and visualization tool for business analytics and central FinOps cost monitoring.

Third-party data platforms (e.g. Snowflake, Databricks), external data movement tools (e.g. Fivetran), and custom virtual machine clusters are excluded from the baseline architecture.

## Alternatives Considered

### Alternative 1: Multi-Vendor Best-of-Breed Stack (Snowflake + dbt Cloud + Fivetran)
- **Advantages**: Mature ecosystem, broad market familiarity, platform-agnostic tooling.
- **Disadvantages**: Requires managing multiple vendor agreements, separate billing accounts, disparate user directories, and complex network interconnects. Significant operational burden for a newly formed data team.
- **Rejection Rationale**: Directly contradicts the core requirement for extreme operational simplicity and single-pane-of-glass management.

### Alternative 2: Hybrid Cloud Architecture (AWS Compute + GCP Data)
- **Advantages**: Reuses existing enterprise AWS infrastructure where present in parts of the organization.
- **Disadvantages**: Introduces cross-cloud egress latency, dual-cloud IAM federation overhead, dual billing streams, and increased security perimeter complexity.
- **Rejection Rationale**: Proven to introduce unnecessary maintenance friction in comparable enterprise deployments.

## Consequences

### Positive
- **Operational Simplicity**: Zero operating system patching, zero virtual machine fleet sizing, and zero cluster provisioning.
- **Unified Security Model**: All access is governed uniformly through Google Cloud IAM and Google Workspace domain identities (`*@sgb-smit.group`).
- **Single Billing Source**: All infrastructure and compute expenditures consolidate onto a single Google Cloud invoice, enabling frictionless FinOps tracking.
- **Rapid Team Onboarding**: New hires focus on SQL modeling and business definitions rather than managing infrastructure runtimes.

### Negative
- **Vendor Coupling**: Platform pipelines and models are closely coupled to Google Cloud's feature set and service roadmap.
- **Specialized Syntax**: Dataform uses SQLX (SQL with JavaScript extensions), which requires minor initial learning for analysts familiar strictly with ANSI SQL.

### Neutral
- SQL transformation logic remains largely standard BigQuery SQL, preserving portability should future business needs mandate platform evolution.
