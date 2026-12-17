# SAP Datasphere to BigQuery `landing_sap` (`dlt` Incremental Ingestion)

Git-governed, incremental `dlthub` (`dlt`) ingestion service extracting raw SAP Datasphere (`LPT_DM.V_*`) views (via SAP Datasphere database user `LPT_DM#GCP_AI_READ`) over the BigQuery Federated `saphana` connections (`eu.sgb-datasphere-bq-conn` direct / `eu.sap-datasphere` via NAT) into `landing_sap` (`EU`).

## Key Capabilities

1. **Phase 1 Gate — Knowledge Catalog Registration First (`materialize_data: false`)**:
   - By default, [`config/sap_datasphere_tables.yaml`](./config/sap_datasphere_tables.yaml) sets `defaults.materialize_data: false` and `enabled: false` (`register_in_knowledge_catalog: true`) on all tables, and the container defaults to `sync-catalog`.
   - Zero rows are materialized onto `landing_sap` until Knowledge Catalog enrichment is verified and individual tables are enabled via Pull Request.
2. **Git as Single Source of Truth ([`config/sap_datasphere_tables.yaml`](./config/sap_datasphere_tables.yaml))**:
   - Declaratively controls table materialization (`enabled`), `load_mode` (`incremental`, `backfill`, `full_refresh`), `start_date`, `backfill_end_date`, `batch_window_days`, primary keys, and foreign keys under ADR-009 Pull Request governance.
2. **Cortex v7 Raw Schema Compatibility**:
   - Preserves 100% raw lowercase SAP DDIC column names and values (`mandt`, `kunnr`, `matnr`, `vbeln`, `posnr`, etc.) without premature business transformations.
   - Injects mandatory Cortex v7 CDC technical columns (`recordstamp` `TIMESTAMP`, `operation_flag` `STRING` `'L'`/`'I'`/`'U'`/`'D'`, and `is_deleted` `BOOL`) required by `sgb-dp-data-modelling/includes/sap_cdc.js`.
3. **SAP HANA Load Protection Guardrails**:
   - Pushes incremental watermark predicates (`ERDAT`/`AEDAT` or `TIMESTMP`) directly into SAP Datasphere via `EXTERNAL_QUERY`.
   - Slices initial loads and historical backfills into bounded date windows (`batch_window_days`).
   - Enforces sequential table execution (`max_parallel_tables = 1`), chunked row streaming (`chunk_size`), inter-query cooldowns (`throttle_sleep_seconds`), and blocks unbounded full scans on transactional fact tables.
4. **End-to-End Observability**:
   - Structured JSON logs for Cloud Logging and Cloud Monitoring log-based alert metrics.
   - BigQuery operational audit tables `landing_sap._ingestion_runs` and `landing_sap._table_refresh_status` tracking refresh status, watermarks, row counts, and `volume_change_pct` anomaly detection.
5. **Non-Destructive Google Knowledge Catalog Registration**:
   - Patches SAP DDIC table and column descriptions onto `landing_sap` tables, applies `PRIMARY KEY (...) NOT ENFORCED` and `FOREIGN KEY (...) NOT ENFORCED` relational constraints, and syncs a read-only `sap-raw-ingestion-metadata` Aspect into Google Knowledge Catalog while preserving steward-authored business context in Knowledge Studio.
