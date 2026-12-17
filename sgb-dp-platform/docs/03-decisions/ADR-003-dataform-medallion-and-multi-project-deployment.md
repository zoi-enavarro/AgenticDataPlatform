---
type: ArchitectureDecision
title: "ADR-003: Dataform Medallion Architecture and Multi-Project Deployment"
status: stable
---

# ADR-003: Dataform Medallion Architecture and Multi-Project Deployment

## Status
Accepted - 2026-09

## Context
Data loaded from raw extraction sources must be transformed, validated, tested, and presented to downstream consumers (business analysts, dashboards, and AI agents). In traditional data engineering architectures, transformation is performed either using dbt (data build tool) or Google Cloud Dataform.

In previous architectural explorations, dbt was evaluated. However, deploying dbt in a Google-native architecture requires provisioning and maintaining external compute runners (e.g. running dbt in Docker containers on Cloud Run or maintaining a third-party dbt Cloud subscription).

Furthermore, the data organization must clearly distinguish between raw data, intermediate transformations, persistent business marts, and governed serving views across development (`dev-ssg-prj-data`) and production (`prod-ssg-prj-data`) environments.

## Decision
We decide to adopt **Google Cloud Dataform** as the primary data modeling and transformation engine, structured according to a four-tier **Medallion Architecture**:

1. **Tooling Choice**: Dataform is selected over dbt to maintain a 100% Google-native stack with zero external infrastructure runners. dbt will only be introduced if future enterprise requirements explicitly mandate it.
2. **Four-Tier Dataset Layering**:
   - `landing_<source>`: Physical tables holding unaltered raw source data loaded from GCS. Retained for 180 days with daily partitions.
   - `staging_<domain>`: Intermediate models that cast data types, standardize string formatting, rename technical SAP fields to English business terms, and apply automated quality assertions.
   - `mart_<domain>`: Materialized, high-performance dimensional tables containing curated business facts and aggregations (e.g. market segment sales, lead buyer supplier metrics).
   - `serving_<domain>`: Governed logical SQL views exposed to end-users, Data Studio, and AI agents. Enforces column masking and prevents consumers from directly coupling to physical storage tables.
3. **Multi-Project Deployment**:
   - A single central Dataform repository is version-controlled in Git.
   - **Development**: Engineers develop in Dataform workspaces compiling against `dev-ssg-prj-data`.
   - **Production**: Merged code in the `main` branch is compiled via Dataform Release Configurations and executed via scheduled Workflow Invocations targeting `prod-ssg-prj-data`.

## Alternatives Considered

### Alternative 1: dbt (data build tool) Core / Cloud
- **Advantages**: Large open-source community, wide package ecosystem (dbt-utils, dbt-expectations).
- **Disadvantages**: Requires provisioning custom container runners, managing Python environments, or paying for external dbt Cloud seat licenses.
- **Rejection Rationale**: Adds unnecessary operational maintenance for a new data team; violates the Google-native simplicity principle.

### Alternative 2: BigQuery Scheduled Queries
- **Advantages**: Simple to configure in the GCP Console.
- **Disadvantages**: No native version control, no automated dependency graph (DAG), no integrated schema testing or data quality assertions.
- **Rejection Rationale**: Becomes unmaintainable rapidly as the number of data models expands beyond trivial numbers.

## Consequences

### Positive
- **Zero Infrastructure Maintenance**: Fully serverless Google managed service with zero containers, virtual machines, or runner clusters to maintain.
- **Integrated Quality Assertions**: Automatic testing for uniqueness, non-null values, and custom data rules before tables are published to downstream marts.
- **Clean Abstraction**: The `serving` layer completely decouples consumers (agents, reports) from physical table schema migrations.
- **Environment Isolation**: Production data is strictly isolated from development testing through Google Cloud IAM boundaries.

### Negative
- **Proprietary Dialect Extensions**: Dataform uses SQLX, which combines BigQuery SQL with JavaScript configuration blocks, requiring initial familiarization.
- **Ecosystem Size**: The community package ecosystem for Dataform is smaller than dbt's open-source package ecosystem.

### Neutral
- The core SQL queries inside SQLX files remain standard BigQuery SQL. If business needs ever require migrating to dbt in the future, the transformation logic transfers with minimal syntactic conversion.
