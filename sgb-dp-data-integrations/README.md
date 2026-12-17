# SGB-SMIT Data Integrations (`sgb-dp-data-integrations`)

Repository for source connectivity infrastructure, ingestion containers, and Cloud Run v2 batch/incremental jobs feeding the `landing_*` tier in `ssg-prj-data-dev` and `ssg-prj-data-prod`.

---

## Active Integrations

### 1. SAP Datasphere Incremental `dlt` Ingestion ([`integrations/sap-datasphere/`](./integrations/sap-datasphere))
- **Connectivity (ADR-019, AB#55718)**: Federated BigQuery `saphana` connections (`eu.sap-datasphere` over Private Service Connect Network Attachment `na-hub-sap-ew4` and allowlisted `MANUAL_ONLY` Cloud NAT static IP `34.34.91.81` in `ssg-prj-networking-hub` `europe-west4`, and `eu.sgb-datasphere-bq-conn` direct) querying SAP Datasphere space `LPT_DM` (`V_*` views) via SAP Datasphere database user `LPT_DM#GCP_AI_READ`.
- **Phase 1 Gate (Knowledge Catalog First)**: `defaults.materialize_data` is set to `false` and all tables default to `enabled: false` (`register_in_knowledge_catalog: true`) so Google Knowledge Catalog schema & Aspect registration runs first without materializing data rows onto `landing_sap`.
- **Incremental Engine (AB#55755)**: `dlthub` (`dlt[bigquery]`) pipeline landing 100% raw SAP DDIC schemas into `landing_sap` (`EU`) with Cortex v7 CDC technical columns (`recordstamp` `TIMESTAMP`, `operation_flag` `STRING` `'L'`/`'I'`/`'U'`/`'D'`, and `is_deleted` `BOOL`).
- **Git Control Plane**: [`integrations/sap-datasphere/config/sap_datasphere_tables.yaml`](./integrations/sap-datasphere/config/sap_datasphere_tables.yaml) is the single source of truth for table selection (`enabled`), `load_mode` (`incremental`, `backfill`, `full_refresh`), `start_date`, `batch_window_days`, primary keys, and HANA throttling parameters.
- **Observability**: Structured JSON Cloud Logging, Cloud Monitoring log-based metrics (`sap_datasphere_ingest_table_failures`, `sap_datasphere_ingest_volume_anomalies`), and BigQuery audit tables (`landing_sap._ingestion_runs` and `landing_sap._table_refresh_status`).
- **Google Knowledge Catalog Registration**: Non-destructively patches SAP DDIC table/column descriptions, applies `PRIMARY KEY (...) NOT ENFORCED` and `FOREIGN KEY (...) NOT ENFORCED` constraints, and syncs the `sap-raw-ingestion-metadata` Aspect into Google Knowledge Catalog while preserving steward business context in Knowledge Studio.
