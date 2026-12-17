---
type: ArchitectureDecision
title: "ADR-002: Data Ingestion Orchestration via Cloud Run Jobs"
status: stable
---

# ADR-002: Data Ingestion Orchestration via Cloud Run Jobs

## Status
Accepted - 2026-09

## Context
Data ingestion into the SGB-SMIT platform requires extracting operational records from enterprise systems, with the active foundational scope focused strictly on discovering and ingesting the first 10 prioritized SAP ECC tables (with ongoing migration toward SAP S/4HANA), alongside prospective candidate systems (Salesforce CRM, Teamcenter) identified for subsequent phases. The initial delivery focuses on scheduled daily or hourly batch extraction of these core SAP tables.

In enterprise data platforms, Apache Airflow (managed as Google Cloud Composer) is frequently selected as the default orchestration engine. However, Cloud Composer requires running a dedicated Google Kubernetes Engine (GKE) cluster, Airflow webserver, scheduler, and backend database. This imposes a baseline infrastructure cost of several hundred euros per month continuously, alongside non-trivial operational complexity (cluster upgrades, DAG maintenance, worker sizing).

Given SGB-SMIT's greenfield status and desire for minimal operational overhead, an alternative serverless approach was evaluated.

## Decision
We decide to execute all batch data ingestion using containerized **Cloud Run Jobs** scheduled by **Cloud Scheduler**:
1. **Containerized Extraction**: Each data source extractor is packaged as a lightweight, stateless Python container image based on Python 3.11-slim.
2. **Serverless Execution**: Cloud Run Jobs run strictly for the duration of the extraction task, scaling to zero immediately upon completion.
3. **Decoupled Staging**: Extractors write extracted records as partitioned Apache Parquet files directly to Google Cloud Storage landing buckets before invoking the BigQuery Load API.
4. **Secure Credential Injection**: Upstream credentials (such as SAP technical user passwords) are retrieved dynamically at runtime from Cloud Secret Manager.
5. **Evolutionary Introduction of Cloud Composer**: Cloud Composer is excluded from the initial Phase 1 baseline. Cloud Composer will be introduced when there is a justified need for it when more integrations and complex multi-system dependency DAGs are planned across enterprise systems.

## Alternatives Considered

### Alternative 1: Google Cloud Composer (Managed Apache Airflow)
- **Advantages**: Rich visual DAG interface, native dependency handling, broad library of pre-built operators.
- **Disadvantages**: Continuous baseline cluster cost, high operational maintenance overhead, GKE troubleshooting requirements.
- **Rejection Rationale**: Disproportionate infrastructure burden for extracting the initial 10 scheduled SAP tables; contradicts the mandate to maintain a simple, low-maintenance platform. Cloud Composer will be introduced when there is a justified need for it when more integrations are planned.

### Alternative 2: Google Cloud Data Fusion (Managed CDAP)
- **Advantages**: Visual pipeline designer, dedicated SAP connectors.
- **Disadvantages**: Substantial continuous cluster infrastructure cost, proprietary pipeline format, limited developer flexibility.
- **Rejection Rationale**: High licensing and compute overhead; unnecessary complexity for structured table batch extraction.

### Alternative 3: Third-Party Managed SaaS (e.g. Fivetran, Airbyte Cloud)
- **Advantages**: Turnkey connectors, automated schema synchronization.
- **Disadvantages**: Additional third-party vendor contract, external SaaS data egress, consumption-based pricing that scales unpredictably with row volume.
- **Rejection Rationale**: Desired to keep the platform 100% Google-native and prevent external vendor sprawl.

## Consequences

### Positive
- **Cost Efficiency**: Zero idle compute spend. SGB-SMIT pays strictly for the vCPU-seconds consumed during active table extraction.
- **Operational Simplicity**: Simple container packaging. Junior engineers can run and debug the exact same extraction container locally using Docker without needing an Airflow environment.
- **Resilience and Isolation**: A failure in one extraction job (e.g. SAP network timeout) is isolated to that specific container and does not impact other table extractions.
- **Clean Decoupling**: Staging files in GCS creates an immutable archive and protects BigQuery from partial network disconnections during extraction.

### Negative
- **Dependency Management**: Complex cross-job dependencies must be coordinated via event notifications (Pub/Sub / Eventarc) or sequential scheduling rather than an Airflow DAG graph.
- **Monitoring Surface**: Job run history must be monitored through Cloud Logging and Cloud Monitoring dashboards rather than a specialized Airflow web UI.

### Neutral
- Containerized Python extraction code is completely standard and portable; if SGB later mandates an enterprise Airflow deployment, these containers can be converted into `KubernetesPodOperator` tasks with minimal modification.
