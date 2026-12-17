"""Non-destructive Google Knowledge Catalog (Dataplex Universal Catalog) schema & Aspect registrar.

Phase 1 (Zero-Data Materialization Mode):
- Discovers raw view structures from SAP Datasphere (`SYS.VIEW_COLUMNS` in `LPT_DM`)
  without materializing table data rows into `landing_sap`.
- Creates empty (0-row) Cortex v7- & dlt-compatible BigQuery table schemas in `landing_sap`,
  populates SAP DDIC descriptions, applies `PRIMARY KEY` / `FOREIGN KEY (NOT ENFORCED)`
  constraints, and attaches the `sap-raw-ingestion-metadata` Aspect on `@bigquery` Entries.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from google.cloud import bigquery

try:
    from google.cloud import dataplex_v1  # type: ignore[attr-defined]
    from google.protobuf import field_mask_pb2, struct_pb2
except ImportError:  # pragma: no cover
    dataplex_v1 = None  # type: ignore[assignment]
    field_mask_pb2 = None  # type: ignore[assignment]
    struct_pb2 = None  # type: ignore[assignment]

from sap_datasphere_ingest.config import IngestionDefaults, TableConfig
from sap_datasphere_ingest.observability import TableRunMetrics, emit_structured_log
from sap_datasphere_ingest.query_builder import (
    build_hana_select_sql,
    build_hana_view_columns_sql,
    sanitize_sap_column_name,
    wrap_external_query,
)

logger = logging.getLogger("sap_datasphere_ingest.catalog_registrar")

ASPECT_TYPE_ID = "sap-raw-ingestion-metadata"
DATAPLEX_LOCATION = "eu"

# Mapping from BigQuery column types to dlt (dlthub) column data_type hints
BQ_TO_DLT_DATA_TYPE: dict[str, str] = {
    "STRING": "text",
    "INT64": "bigint",
    "INTEGER": "bigint",
    "FLOAT64": "double",
    "FLOAT": "double",
    "NUMERIC": "decimal",
    "BIGNUMERIC": "wei",
    "BOOL": "bool",
    "BOOLEAN": "bool",
    "DATE": "date",
    "TIME": "time",
    "TIMESTAMP": "timestamp",
    "DATETIME": "timestamp",
    "BYTES": "binary",
    "JSON": "json",
}


def map_hana_type_to_bigquery(
    hana_type: str,
    *,
    length: int | None = None,
    scale: int | None = None,
) -> str:
    """Maps an SAP HANA / Datasphere `DATA_TYPE_NAME` to a dlt-compatible BigQuery type."""
    normalized = (hana_type or "NVARCHAR").strip().upper()
    if normalized in (
        "NVARCHAR",
        "VARCHAR",
        "ALPHANUM",
        "SHORTTEXT",
        "CLOB",
        "NCLOB",
        "TEXT",
        "BINTEXT",
        "CHAR",
        "NCHAR",
        "STRING",
    ):
        return "STRING"
    if normalized in ("TINYINT", "SMALLINT", "INTEGER", "INT", "BIGINT", "INT64"):
        return "INT64"
    if normalized in ("DECIMAL", "SMALLDECIMAL", "DEC", "NUMERIC"):
        if (
            (scale is not None and scale > 9)
            or (length is not None and length > 38)
            or (scale == 0 and length is not None and length > 29)
        ):
            return "BIGNUMERIC"
        return "NUMERIC"
    if normalized in ("BIGNUMERIC",):
        return "BIGNUMERIC"
    if normalized in ("REAL", "DOUBLE", "FLOAT", "FLOAT64"):
        return "FLOAT64"
    if normalized in ("BOOLEAN", "BOOL"):
        return "BOOL"
    if normalized == "DATE":
        return "DATE"
    if normalized == "TIME":
        return "TIME"
    if normalized in ("TIMESTAMP", "SECONDDATE", "DATETIME"):
        return "TIMESTAMP"
    if normalized in ("VARBINARY", "BINARY", "BLOB", "BYTES"):
        return "BYTES"
    return "STRING"


def map_bigquery_type_to_dlt(bq_type: str) -> str:
    """Maps a BigQuery `SchemaField.field_type` to a dlt `@dlt.resource` column `data_type`."""
    return BQ_TO_DLT_DATA_TYPE.get((bq_type or "STRING").strip().upper(), "text")

# Standard SAP DDIC & Cortex v7 Technical Column Descriptions
SAP_DDIC_COLUMN_DESCRIPTIONS: dict[str, str] = {
    # Client & Technical CDC Metadata
    "mandt": "SAP Client (Mandant)",
    "rclnt": "SAP Client (Mandant) in Universal Journal",
    "recordstamp": "Cortex v7 UTC Extraction/CDC High-Watermark Timestamp",
    "operation_flag": "Cortex v7 CDC Operation Flag ('L'=Initial Load, 'I'=Insert, 'U'=Update, 'D'=Delete)",
    "is_deleted": "Cortex v7 Soft/CDC Deletion Indicator (TRUE when deleted)",
    "last_refresh_ts": "SAP Datasphere LPT_DM LastRefreshTimeStamp",
    "_dlt_load_id": "dlthub (dlt) Load Package Lineage Identifier",
    "_dlt_id": "dlthub (dlt) Deterministic Row Identifier",
    # Customer Master (KNA1)
    "kunnr": "Customer Number",
    "name1": "Name 1",
    "name2": "Name 2",
    "land1": "Country Key",
    "ort01": "City",
    "pstlz": "Postal Code",
    "regio": "Region (State, Province, County)",
    "stras": "House Number and Street",
    "ktokd": "Customer Account Group",
    "loevm": "Central Deletion Flag for Master Record",
    # Material Master (MARA / MAKT)
    "matnr": "Material Number",
    "maktx": "Material Description (Short Text)",
    "spras": "Language Key",
    "mtart": "Material Type",
    "matkl": "Material Group",
    "meins": "Base Unit of Measure",
    "ersda": "Created On (Material Master)",
    "laeda": "Date of Last Change (Material Master)",
    "lvorm": "Deletion Indicator (Material Master)",
    "aenam": "Name of Person Who Changed Object",
    # HR / Organizational Master (T001 / T001W / T503T)
    "bukrs": "Company Code",
    "rbukrs": "Company Code in Universal Journal",
    "werks": "Plant",
    "sprsl": "Language Key",
    "persk": "Employee Subgroup",
    "ptext": "Name of Employee Subgroup",
    # Sales Documents (VBAK / VBAP)
    "vbeln": "Sales and Distribution Document Number",
    "posnr": "Sales Document Item",
    "erdat": "Date on Which Record Was Created",
    "erzet": "Entry Time",
    "ernam": "Name of Person Who Created the Object",
    "aedat": "Date of Last Change",
    "auart": "Sales Document Type",
    "vkorg": "Sales Organization",
    "vtweg": "Distribution Channel",
    "spart": "Division",
    "kwmeng": "Cumulative Order Quantity in Sales Units",
    "vrkme": "Sales Unit",
    "netwr": "Net Value of the Order Item in Document Currency",
    "waerk": "SD Document Currency",
    # Finance & Controlling (BKPF / BSEG / ACDOCA)
    "belnr": "Accounting Document Number",
    "gjahr": "Fiscal Year",
    "buzei": "Number of Line Item Within Accounting Document",
    "docln": "Six-Character Posting Item for Ledger",
    "rldnr": "Ledger in General Ledger Accounting",
    "cpudt": "Day On Which Accounting Document Was Entered",
    "budat": "Posting Date in the Document",
    "bldat": "Document Date in Document",
    "waers": "Currency Key",
    "racct": "Account Number",
    "kostl": "Cost Center",
    "prctr": "Profit Center",
    # SAP DDIC (DD03L)
    "tabname": "Table Name",
    "fieldname": "Field Name",
    "as4local": "Activation Status of a Repository Object",
    "as4vers": "Version of the Entry (not used)",
    "position": "Position of the Field in the Table",
    "keyflag": "Identifies a Key Field of a Table",
    "rollname": "Data Element (Semantic Domain)",
    "datatype": "ABAP Dictionary Data Type",
}


@dataclass
class AspectSyncRequest:
    """Normalized Dataplex Entry Aspect update request envelope."""

    entry_name: str
    aspect_key: str
    aspect_type: str
    payload: dict[str, Any]
    update_mask_paths: list[str] = field(default_factory=lambda: ["aspects"])
    allow_missing: bool = False
    delete_missing_aspects: bool = False
    aspect_keys: list[str] = field(default_factory=list)


class KnowledgeCatalogRegistrar:
    """Registers raw SAP Datasphere LPT_DM schemas and Aspects in Google Knowledge Catalog."""

    def __init__(
        self,
        *,
        bq_client: bigquery.Client,
        project_id: str,
        defaults: IngestionDefaults,
        catalog_client: Any | None = None,
    ) -> None:
        self._bq = bq_client
        self._project_id = project_id
        self._defaults = defaults
        self._catalog = catalog_client

    def discover_live_view_columns(self, table: TableConfig) -> list[dict[str, Any]]:
        """Queries SYS.VIEW_COLUMNS in SAP Datasphere (zero table data scan) to inspect raw schema.

        Falls back to a zero-row `SELECT ... WHERE 1 = 0` schema probe if `SYS.VIEW_COLUMNS`
        returns no rows for the target object.
        """
        hana_sql = build_hana_view_columns_sql(table.source_schema, table.source_table)
        ext_sql = wrap_external_query(
            project_id=self._project_id,
            connection_id=self._defaults.connection_id,
            hana_sql=hana_sql,
        )
        discovered: list[dict[str, Any]] = []
        try:
            rows = list(self._bq.query(ext_sql, location=self._defaults.location).result())
            for r in rows:
                raw_col = str(r["COLUMN_NAME"])
                sanitized_col = sanitize_sap_column_name(raw_col)
                hana_type = str(r.get("DATA_TYPE_NAME") or "NVARCHAR")
                length = int(r["LENGTH"]) if r.get("LENGTH") is not None else None
                scale = int(r["SCALE"]) if r.get("SCALE") is not None else None
                discovered.append(
                    {
                        "raw_column_name": raw_col,
                        "landing_column_name": sanitized_col,
                        "hana_data_type": hana_type,
                        "bq_data_type": map_hana_type_to_bigquery(
                            hana_type, length=length, scale=scale
                        ),
                        "length": length,
                        "scale": scale,
                        "position": int(r["POSITION"]) if r.get("POSITION") is not None else 0,
                        "description": (
                            str(r["COMMENTS"])
                            if r.get("COMMENTS")
                            else SAP_DDIC_COLUMN_DESCRIPTIONS.get(sanitized_col, "")
                        ),
                    }
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "SYS.VIEW_COLUMNS query failed for %s.%s (%s); falling back to zero-row schema probe.",
                table.source_schema,
                table.source_table,
                exc,
            )

        if discovered:
            return discovered

        # Fallback: zero-row schema probe (`WHERE 1 = 0`) over EXTERNAL_QUERY
        probe_hana_sql = f"{build_hana_select_sql(table)} WHERE 1 = 0"
        probe_ext_sql = wrap_external_query(
            project_id=self._project_id,
            connection_id=self._defaults.connection_id,
            hana_sql=probe_hana_sql,
        )
        query_res = self._bq.query(probe_ext_sql, location=self._defaults.location).result()
        schema_fields = getattr(query_res, "schema", None) or []
        for idx, sf in enumerate(schema_fields, start=1):
            raw_col = str(sf.name)
            sanitized_col = sanitize_sap_column_name(raw_col)
            bq_type = map_hana_type_to_bigquery(str(sf.field_type or "STRING"))
            discovered.append(
                {
                    "raw_column_name": raw_col,
                    "landing_column_name": sanitized_col,
                    "hana_data_type": str(sf.field_type or "STRING"),
                    "bq_data_type": bq_type,
                    "length": None,
                    "scale": None,
                    "position": idx,
                    "description": SAP_DDIC_COLUMN_DESCRIPTIONS.get(sanitized_col, ""),
                }
            )
        return discovered

    def build_landing_table_schema(
        self,
        table: TableConfig,
        discovered_cols: list[dict[str, Any]] | None = None,
    ) -> list[bigquery.SchemaField]:
        """Constructs a Cortex v7- and dlt-compatible BigQuery schema for `landing_sap.<table.name>`."""
        fields_by_name: dict[str, bigquery.SchemaField] = {}

        for col in discovered_cols or []:
            col_name = sanitize_sap_column_name(
                str(col.get("landing_column_name") or col.get("raw_column_name") or "")
            )
            if not col_name or col_name in fields_by_name:
                continue
            bq_type = str(
                col.get("bq_data_type")
                or map_hana_type_to_bigquery(
                    str(col.get("hana_data_type") or "NVARCHAR"),
                    length=col.get("length"),
                    scale=col.get("scale"),
                )
            )
            desc = str(col.get("description") or SAP_DDIC_COLUMN_DESCRIPTIONS.get(col_name, ""))
            fields_by_name[col_name] = bigquery.SchemaField(
                name=col_name,
                field_type=bq_type,
                mode="NULLABLE",
                description=desc,
            )

        # Ensure primary key, foreign key, and cursor columns are always present
        required_config_cols: list[str] = list(table.primary_key)
        for fk in table.foreign_keys:
            for fk_col in fk.columns:
                if fk_col not in required_config_cols:
                    required_config_cols.append(fk_col)
        if table.cursor:
            for c_col in (
                table.cursor.created_date_col,
                table.cursor.changed_date_col,
                table.cursor.cursor_col,
            ):
                if c_col and c_col not in required_config_cols:
                    required_config_cols.append(c_col)

        for col_name in required_config_cols:
            norm_col = sanitize_sap_column_name(col_name)
            if norm_col not in fields_by_name:
                fields_by_name[norm_col] = bigquery.SchemaField(
                    name=norm_col,
                    field_type="STRING",
                    mode="NULLABLE",
                    description=SAP_DDIC_COLUMN_DESCRIPTIONS.get(norm_col, ""),
                )

        # Append Cortex v7 CDC columns and dlt lineage columns
        for tech_col, tech_type in (
            ("recordstamp", "TIMESTAMP"),
            ("operation_flag", "STRING"),
            ("is_deleted", "BOOL"),
            ("_dlt_load_id", "STRING"),
            ("_dlt_id", "STRING"),
        ):
            if tech_col not in fields_by_name:
                fields_by_name[tech_col] = bigquery.SchemaField(
                    name=tech_col,
                    field_type=tech_type,
                    mode="NULLABLE",
                    description=SAP_DDIC_COLUMN_DESCRIPTIONS.get(tech_col, ""),
                )

        return list(fields_by_name.values())

    def ensure_empty_landing_table(
        self,
        table: TableConfig,
        discovered_cols: list[dict[str, Any]] | None = None,
    ) -> bool:
        """Creates a 0-row BigQuery table in `landing_sap` (or appends newly discovered columns).

        When `enabled: true` and `materialize_data: true` are turned on later, `dlt` detects
        the existing table via `INFORMATION_SCHEMA.COLUMNS`, skips `CREATE TABLE`, preserves
        descriptions/PK/FK/Aspects, and merges staged delta rows directly into `landing_sap.<table.name>`.
        """
        fqn = f"{self._project_id}.{self._defaults.target_dataset}.{table.name}"
        target_schema = self.build_landing_table_schema(table, discovered_cols)
        target_description = (
            f"{table.description} (Raw SAP Datasphere view {table.source_schema}.{table.source_table}; "
            "Cortex v7 compatible)"
            if table.description
            else ""
        )

        try:
            existing_table = self._bq.get_table(fqn)
        except Exception:  # noqa: BLE001
            new_table = bigquery.Table(fqn, schema=target_schema)
            if target_description:
                new_table.description = target_description
            self._bq.create_table(new_table, exists_ok=True)
            logger.info(
                "Created 0-row schema table %s with %d columns for Knowledge Catalog registration.",
                fqn,
                len(target_schema),
            )
            return True

        existing_names = {f.name.lower() for f in existing_table.schema}
        missing_fields = [f for f in target_schema if f.name.lower() not in existing_names]
        if missing_fields:
            existing_table.schema = list(existing_table.schema) + missing_fields
            self._bq.update_table(existing_table, ["schema"])
            logger.info(
                "Added %d newly discovered columns to existing table %s.",
                len(missing_fields),
                fqn,
            )
        return True

    def patch_table_and_column_descriptions(
        self,
        table: TableConfig,
        discovered_cols: list[dict[str, Any]] | None = None,
    ) -> int:
        """Non-destructively populates missing table and SAP DDIC column descriptions in BigQuery.

        If `landing_sap.<table.name>` does not exist, returns 0 without modifying BigQuery.
        """
        fqn = f"{self._project_id}.{self._defaults.target_dataset}.{table.name}"
        try:
            bq_table = self._bq.get_table(fqn)
        except Exception:  # noqa: BLE001
            logger.info(
                "Table %s does not exist in %s yet; skipping BigQuery schema patch.",
                table.name,
                self._defaults.target_dataset,
            )
            return 0

        discovered_desc_map: dict[str, str] = {
            sanitize_sap_column_name(
                str(c.get("landing_column_name") or c.get("raw_column_name") or "")
            ): str(c.get("description") or "")
            for c in (discovered_cols or [])
            if c.get("description")
        }

        updated_fields: list[bigquery.SchemaField] = []
        patched_count = 0

        for field_obj in bq_table.schema:
            col_lower = field_obj.name.lower()
            target_desc = discovered_desc_map.get(col_lower) or SAP_DDIC_COLUMN_DESCRIPTIONS.get(
                col_lower
            )
            if not field_obj.description and target_desc:
                patched_count += 1
                updated_fields.append(
                    bigquery.SchemaField(
                        name=field_obj.name,
                        field_type=field_obj.field_type,
                        mode=field_obj.mode,
                        description=target_desc,
                        fields=field_obj.fields,
                        policy_tags=field_obj.policy_tags,
                    )
                )
            else:
                updated_fields.append(field_obj)

        needs_update = False
        if not bq_table.description and table.description:
            bq_table.description = (
                f"{table.description} (Raw SAP Datasphere view {table.source_schema}.{table.source_table}; "
                "Cortex v7 compatible)"
            )
            needs_update = True

        if patched_count > 0:
            bq_table.schema = updated_fields
            needs_update = True

        if needs_update:
            self._bq.update_table(bq_table, ["description", "schema"])

        return patched_count

    def build_primary_key_ddl(self, table: TableConfig) -> str:
        """Generates idempotent BigQuery PRIMARY KEY (NOT ENFORCED) DDL statement."""
        dataset = self._defaults.target_dataset
        table_ref = f"`{self._project_id}.{dataset}.{table.name}`"
        pk_cols = ", ".join(table.primary_key)
        return f"ALTER TABLE {table_ref} ADD PRIMARY KEY IF NOT EXISTS ({pk_cols}) NOT ENFORCED;"

    def build_foreign_key_ddl_statements(self, table: TableConfig) -> list[str]:
        """Generates idempotent BigQuery FOREIGN KEY (NOT ENFORCED) DDL statements."""
        dataset = self._defaults.target_dataset
        table_ref = f"`{self._project_id}.{dataset}.{table.name}`"
        statements: list[str] = []
        for fk in table.foreign_keys:
            ref_table_ref = f"`{self._project_id}.{dataset}.{fk.ref_table}`"
            fk_cols = ", ".join(fk.columns)
            ref_cols = ", ".join(fk.ref_columns)
            statements.append(
                f"ALTER TABLE {table_ref} ADD CONSTRAINT IF NOT EXISTS {fk.name} "
                f"FOREIGN KEY ({fk_cols}) REFERENCES {ref_table_ref}({ref_cols}) NOT ENFORCED;"
            )
        return statements

    def build_constraint_ddl_statements(self, table: TableConfig) -> list[str]:
        """Generates idempotent BigQuery PRIMARY KEY and FOREIGN KEY (NOT ENFORCED) DDL statements."""
        return [
            self.build_primary_key_ddl(table),
            *self.build_foreign_key_ddl_statements(table),
        ]

    def apply_table_constraints(
        self,
        table: TableConfig,
        *,
        include_foreign_keys: bool = True,
    ) -> bool:
        """Applies NOT ENFORCED primary (and optionally foreign) key constraints on landing_sap.<table>."""
        fqn = f"{self._project_id}.{self._defaults.target_dataset}.{table.name}"
        try:
            self._bq.get_table(fqn)
        except Exception:  # noqa: BLE001
            return False

        ddls = (
            self.build_constraint_ddl_statements(table)
            if include_foreign_keys
            else [self.build_primary_key_ddl(table)]
        )
        success = True
        for ddl in ddls:
            try:
                self._bq.query(ddl, location=self._defaults.location).result()
            except Exception as exc:  # noqa: BLE001
                logger.warning("Constraint DDL warning on %s: %s", table.name, exc)
                success = False
        return success

    def apply_foreign_key_constraints(self, table: TableConfig) -> bool:
        """Applies NOT ENFORCED foreign key constraints on landing_sap.<table> after parent tables exist."""
        if not table.foreign_keys:
            return True
        fqn = f"{self._project_id}.{self._defaults.target_dataset}.{table.name}"
        try:
            self._bq.get_table(fqn)
        except Exception:  # noqa: BLE001
            return False

        success = True
        for ddl in self.build_foreign_key_ddl_statements(table):
            try:
                self._bq.query(ddl, location=self._defaults.location).result()
            except Exception as exc:  # noqa: BLE001
                logger.warning("Foreign key DDL warning on %s: %s", table.name, exc)
                success = False
        return success

    def build_aspect_payload(
        self,
        table: TableConfig,
        metrics: TableRunMetrics | None = None,
    ) -> dict[str, Any]:
        """Builds the structured payload for the `sap-raw-ingestion-metadata` Knowledge Catalog Aspect."""
        cursor_cols = ""
        start_date = ""
        if table.cursor:
            start_date = table.cursor.start_date
            if table.cursor.strategy == "sap_erdat_aedat":
                cursor_cols = ",".join(
                    c for c in (table.cursor.created_date_col, table.cursor.changed_date_col) if c
                )
            elif table.cursor.cursor_col:
                cursor_cols = table.cursor.cursor_col

        default_status = (
            "MATERIALIZATION_DISABLED_CATALOG_ONLY"
            if not (self._defaults.materialize_data and table.enabled)
            else "REGISTERED"
        )

        return {
            "source_system": "SAP Datasphere",
            "source_schema_table": f"{table.source_schema}.{table.source_table}",
            "domain": table.domain,
            "sap_module": table.sap_module,
            "load_mode": table.load_mode or self._defaults.load_mode,
            "write_disposition": table.write_disposition or self._defaults.write_disposition,
            "primary_keys": ",".join(table.primary_key),
            "cursor_columns": cursor_cols,
            "configured_start_date": start_date,
            "cortex_v7_compatible": True,
            "last_refresh_status": metrics.status if metrics else default_status,
            "current_watermark": (metrics.watermark_after or "") if metrics else start_date,
            "total_rows": metrics.rows_after if metrics else 0,
            "last_rows_extracted": metrics.rows_extracted if metrics else 0,
            "last_volume_change_pct": metrics.volume_change_pct if metrics else 0.0,
        }

    def build_aspect_sync_request(
        self,
        table: TableConfig,
        metrics: TableRunMetrics | None = None,
    ) -> AspectSyncRequest:
        """Constructs the non-destructive Dataplex AspectSyncRequest envelope."""
        dataset = self._defaults.target_dataset
        entry_name = (
            f"projects/{self._project_id}/locations/{DATAPLEX_LOCATION}/entryGroups/@bigquery/"
            f"entries/bigquery.googleapis.com/projects/{self._project_id}/datasets/{dataset}/tables/{table.name}"
        )
        aspect_key = f"{self._project_id}.{DATAPLEX_LOCATION}.{ASPECT_TYPE_ID}"
        aspect_type = (
            f"projects/{self._project_id}/locations/{DATAPLEX_LOCATION}/"
            f"aspectTypes/{ASPECT_TYPE_ID}"
        )
        payload = self.build_aspect_payload(table, metrics)
        return AspectSyncRequest(
            entry_name=entry_name,
            aspect_key=aspect_key,
            aspect_type=aspect_type,
            payload=payload,
            update_mask_paths=["aspects"],
            allow_missing=False,
            delete_missing_aspects=False,
            aspect_keys=[aspect_key],
        )

    def sync_dataplex_aspect(
        self,
        table: TableConfig,
        metrics: TableRunMetrics | None = None,
        *,
        max_attempts: int = 4,
        retry_delay_seconds: float = 2.0,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> str:
        """Upserts ONLY the `sap-raw-ingestion-metadata` Aspect on the table's Dataplex Entry.

        Uses `aspect_keys=[aspect_key]` and `delete_missing_aspects=False` so any business
        context (`dataplex-types.global.overview`, `contacts`, glossary links) authored in
        Knowledge Studio is preserved without conflict. Retries briefly if a newly created
        BigQuery table is still propagating into the `@bigquery` Dataplex EntryGroup.
        """
        sync_req = self.build_aspect_sync_request(table, metrics)

        if self._catalog is not None and dataplex_v1 is None:
            self._catalog.update_entry(request=sync_req)
            return sync_req.entry_name

        if dataplex_v1 is None:
            raise RuntimeError(
                "google-cloud-dataplex is not installed in the current Python environment."
            )

        client = self._catalog or dataplex_v1.CatalogServiceClient()
        data_struct = struct_pb2.Struct()
        data_struct.update(sync_req.payload)

        entry = dataplex_v1.Entry(
            name=sync_req.entry_name,
            aspects={
                sync_req.aspect_key: dataplex_v1.Aspect(
                    aspect_type=sync_req.aspect_type,
                    data=data_struct,
                )
            },
        )
        request = dataplex_v1.UpdateEntryRequest(
            entry=entry,
            update_mask=field_mask_pb2.FieldMask(paths=sync_req.update_mask_paths),
            allow_missing=sync_req.allow_missing,
            delete_missing_aspects=sync_req.delete_missing_aspects,
            aspect_keys=sync_req.aspect_keys,
        )

        last_exc: Exception | None = None
        for attempt in range(1, max(1, max_attempts) + 1):
            try:
                client.update_entry(request=request)
                return sync_req.entry_name
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt < max_attempts and retry_delay_seconds > 0:
                    sleep_fn(retry_delay_seconds * attempt)
        if last_exc is not None:
            raise last_exc
        return sync_req.entry_name

    def register_table(
        self,
        table: TableConfig,
        metrics: TableRunMetrics | None = None,
        *,
        discover_live_schema: bool = True,
        ensure_landing_table: bool = True,
    ) -> dict[str, Any]:
        """Executes non-destructive Knowledge Catalog registration with 0-row landing_sap table creation."""
        discovered_cols: list[dict[str, Any]] = []
        if discover_live_schema:
            try:
                discovered_cols = self.discover_live_view_columns(table)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Live SYS.VIEW_COLUMNS discovery skipped for %s.%s: %s",
                    table.source_schema,
                    table.source_table,
                    exc,
                )

        landing_table_ready = False
        if ensure_landing_table:
            try:
                landing_table_ready = self.ensure_empty_landing_table(table, discovered_cols)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Failed to ensure 0-row landing_sap.%s table: %s",
                    table.name,
                    exc,
                )

        patched_cols = self.patch_table_and_column_descriptions(table, discovered_cols)
        constraints_ok = self.apply_table_constraints(table)
        aspect_synced = False
        try:
            self.sync_dataplex_aspect(table, metrics)
            aspect_synced = True
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Dataplex aspect sync warning for %s (descriptions & PKs still applied): %s",
                table.name,
                exc,
            )

        summary = {
            "table_name": table.name,
            "source_view": f"{table.source_schema}.{table.source_table}",
            "landing_table_ready": landing_table_ready,
            "discovered_live_columns": len(discovered_cols),
            "patched_column_descriptions": patched_cols,
            "constraints_applied": constraints_ok,
            "dataplex_aspect_synced": aspect_synced,
        }
        emit_structured_log(
            "sap_ingestion_catalog_registered",
            severity="INFO",
            message=(
                f"Registered {table.source_schema}.{table.source_table} -> "
                f"landing_sap.{table.name} in Google Knowledge Catalog"
            ),
            **summary,
        )
        return summary
