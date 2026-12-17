"""dlt (dlthub) incremental SAP Datasphere extractor with Cortex v7 CDC column injection and HANA throttling."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable, Iterable, Iterator
from datetime import UTC, date, datetime
from typing import Any

import dlt
from google.cloud import bigquery

from sap_datasphere_ingest.catalog_registrar import map_bigquery_type_to_dlt
from sap_datasphere_ingest.config import IngestionDefaults, TableConfig, parse_sap_date
from sap_datasphere_ingest.observability import (
    ObservabilityRecorder,
    TableRunMetrics,
    emit_structured_log,
)
from sap_datasphere_ingest.query_builder import (
    DateWindow,
    build_hana_count_sql,
    build_hana_select_sql,
    compute_date_windows,
    sanitize_sap_column_name,
    wrap_external_query,
)

# Source CDC change indicator column candidates from SAP ODP / SLT / Datasphere
CHANGE_MODE_COLUMNS = ("odq_changemode", "_change_type", "operation_flag", "changemode")


def resolve_operation_flag(
    raw_row: dict[str, Any],
    *,
    is_initial_load: bool,
) -> tuple[str, bool]:
    """Resolves Cortex v7 (operation_flag, is_deleted) from raw SAP row metadata.

    Cortex v7 (`includes/sap_cdc.js` and `definitions/staging/stg_*.sqlx`) expects:
      - `operation_flag`: 'L' (Initial Load), 'I' (Insert), 'U' (Update), or 'D' (Delete)
      - `is_deleted`: BOOL (`True` when deleted, `False` otherwise)
    """
    for col in CHANGE_MODE_COLUMNS:
        if col in raw_row and raw_row[col] is not None:
            flag = str(raw_row[col]).strip().upper()
            if flag in ("D", "DELETE", "X"):
                return "D", True
            if flag in ("I", "INSERT", "C"):
                return "I", False
            if flag in ("U", "UPDATE"):
                return "U", False
            if flag == "L":
                return "L", False

    # Check standard SAP central deletion indicator (`loevm == 'X'`) for soft-delete awareness
    if str(raw_row.get("loevm") or "").strip().upper() == "X":
        return ("L" if is_initial_load else "U"), False

    if is_initial_load:
        return "L", False
    return "U", False


def enrich_row_for_cortex_v7(
    raw_row: dict[str, Any],
    *,
    extraction_ts: datetime,
    is_initial_load: bool,
) -> dict[str, Any]:
    """Normalizes SAP DDIC field names to lowercase (sanitizing '/' prefixes) and injects Cortex v7 CDC columns."""
    normalized: dict[str, Any] = {
        sanitize_sap_column_name(str(k)): v for k, v in raw_row.items()
    }

    op_flag, is_deleted = resolve_operation_flag(
        normalized,
        is_initial_load=is_initial_load,
    )

    # Preserve source recordstamp if provided as a valid datetime, otherwise inject UTC batch timestamp
    existing_ts = normalized.get("recordstamp")
    if isinstance(existing_ts, datetime):
        recordstamp = (
            existing_ts.replace(tzinfo=UTC)
            if existing_ts.tzinfo is None
            else existing_ts.astimezone(UTC)
        )
    else:
        recordstamp = extraction_ts

    normalized["recordstamp"] = recordstamp
    normalized["operation_flag"] = op_flag
    normalized["is_deleted"] = is_deleted
    return normalized


def compute_row_cursor_value(row: dict[str, Any], table: TableConfig) -> str | None:
    """Extracts the highest date/timestamp watermark value from a normalized SAP row."""
    if table.cursor is None:
        return None
    if table.cursor.strategy == "sap_erdat_aedat":
        candidates: list[str] = []
        for col in (table.cursor.created_date_col, table.cursor.changed_date_col):
            if col and row.get(col):
                val = str(row[col]).strip().replace("-", "")
                if val and val != "00000000" and len(val) >= 8:
                    candidates.append(val[:8])
        return max(candidates) if candidates else None

    col = table.cursor.cursor_col
    if col and row.get(col) is not None:
        return str(row[col]).strip()
    return None


class SapDatasphereQueryExecutor:
    """Executes throttled BigQuery EXTERNAL_QUERY pushdown statements against SAP Datasphere."""

    def __init__(
        self,
        *,
        bq_client: bigquery.Client,
        project_id: str,
        defaults: IngestionDefaults,
    ) -> None:
        self._client = bq_client
        self._project_id = project_id
        self._defaults = defaults

    def verify_full_refresh_row_limit(self, table: TableConfig) -> int:
        """Runs a fast COUNT(*) check on SAP Datasphere before executing a full_refresh load."""
        count_hana_sql = build_hana_count_sql(table)
        ext_sql = wrap_external_query(
            project_id=self._project_id,
            connection_id=self._defaults.connection_id,
            hana_sql=count_hana_sql,
        )
        job_config = bigquery.QueryJobConfig(
            job_timeout_ms=self._defaults.statement_timeout_seconds * 1000
        )
        rows = list(
            self._client.query(
                ext_sql, job_config=job_config, location=self._defaults.location
            ).result()
        )
        row_cnt = int(rows[0][0]) if rows else 0
        if row_cnt > self._defaults.max_full_refresh_rows:
            raise RuntimeError(
                f"HANA protection guardrail triggered: table {table.name!r} has {row_cnt} rows, "
                f"exceeding max_full_refresh_rows ({self._defaults.max_full_refresh_rows}). "
                "Switch table load_mode to 'incremental' with a cursor."
            )
        return row_cnt

    def fetch_window_chunks(
        self,
        table: TableConfig,
        window: DateWindow | None = None,
    ) -> Iterator[tuple[list[dict[str, Any]], float]]:
        """Executes a single bounded window query and yields (chunk_of_rows, query_duration_sec)."""
        hana_sql = build_hana_select_sql(table, window=window)
        ext_sql = wrap_external_query(
            project_id=self._project_id,
            connection_id=self._defaults.connection_id,
            hana_sql=hana_sql,
        )
        job_config = bigquery.QueryJobConfig(
            job_timeout_ms=self._defaults.statement_timeout_seconds * 1000
        )
        t0 = time.monotonic()
        query_job = self._client.query(
            ext_sql,
            job_config=job_config,
            location=self._defaults.location,
        )
        row_iter = query_job.result(page_size=self._defaults.chunk_size)
        query_elapsed = time.monotonic() - t0

        batch: list[dict[str, Any]] = []
        first_chunk = True
        for row in row_iter:
            batch.append(dict(row.items()))
            if len(batch) >= self._defaults.chunk_size:
                yield batch, (query_elapsed if first_chunk else 0.0)
                first_chunk = False
                batch = []
        if batch or first_chunk:
            yield batch, (query_elapsed if first_chunk else 0.0)


def build_dlt_table_resource(
    *,
    table: TableConfig,
    defaults: IngestionDefaults,
    chunk_fetcher: Callable[[TableConfig, DateWindow | None], Iterable[tuple[list[dict[str, Any]], float]]],
    initial_watermark: str | None,
    end_date: date | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    existing_column_types: dict[str, str] | None = None,
) -> tuple[Any, dict[str, Any]]:
    """Constructs a Cortex v7-compatible `@dlt.resource` for a single SAP table and returns tracker state."""
    tracker: dict[str, Any] = {
        "rows_extracted": 0,
        "hana_query_duration_seconds": 0.0,
        "watermark_before": initial_watermark,
        "watermark_after": initial_watermark,
        "windows_executed": 0,
    }

    effective_mode = table.load_mode or defaults.load_mode
    is_initial = initial_watermark is None or effective_mode in ("backfill", "full_refresh")
    extraction_ts = datetime.now(UTC)

    resource_columns: dict[str, dict[str, Any]] = {}
    for col_name, dlt_dtype in (existing_column_types or {}).items():
        if col_name not in ("_dlt_load_id", "_dlt_id"):
            resource_columns[col_name] = {"data_type": dlt_dtype}
    resource_columns.update(
        {
            "recordstamp": {"data_type": "timestamp", "nullable": False},
            "operation_flag": {"data_type": "text", "nullable": False},
            "is_deleted": {"data_type": "bool", "nullable": False},
        }
    )

    @dlt.resource(
        name=table.name,
        write_disposition=table.write_disposition or defaults.write_disposition,
        primary_key=table.primary_key,
        columns=resource_columns,
    )
    def _sap_table_resource() -> Iterator[list[dict[str, Any]]]:
        if effective_mode == "full_refresh" or table.cursor is None:
            for raw_chunk, duration_s in chunk_fetcher(table, None):
                tracker["hana_query_duration_seconds"] += duration_s
                tracker["windows_executed"] += 1
                if not raw_chunk:
                    continue
                enriched = [
                    enrich_row_for_cortex_v7(
                        r,
                        extraction_ts=extraction_ts,
                        is_initial_load=True,
                    )
                    for r in raw_chunk
                ]
                tracker["rows_extracted"] += len(enriched)
                yield enriched
            return

        # Incremental or Backfill mode: slice date range into HANA-safe windows
        start_wm = (
            table.cursor.start_date
            if (effective_mode == "backfill" or not initial_watermark)
            else initial_watermark
        )
        target_end_date = (
            parse_sap_date(table.cursor.backfill_end_date)
            if table.cursor.backfill_end_date
            else (end_date or date.today())
        )
        lookback = 0 if is_initial else defaults.lookback_days

        windows = compute_date_windows(
            watermark_yyyymmdd=start_wm,
            end_date=target_end_date,
            batch_window_days=table.cursor.batch_window_days,
            lookback_days=lookback,
        )

        highest_wm = start_wm
        for idx, window in enumerate(windows):
            if idx > 0 and defaults.throttle_sleep_seconds > 0:
                sleep_fn(defaults.throttle_sleep_seconds)

            for raw_chunk, duration_s in chunk_fetcher(table, window):
                tracker["hana_query_duration_seconds"] += duration_s
                if not raw_chunk:
                    continue
                enriched_chunk: list[dict[str, Any]] = []
                for raw_row in raw_chunk:
                    enriched_row = enrich_row_for_cortex_v7(
                        raw_row,
                        extraction_ts=extraction_ts,
                        is_initial_load=is_initial,
                    )
                    row_wm = compute_row_cursor_value(enriched_row, table)
                    if row_wm and (highest_wm is None or row_wm > highest_wm):
                        highest_wm = row_wm
                    enriched_chunk.append(enriched_row)

                tracker["rows_extracted"] += len(enriched_chunk)
                yield enriched_chunk

            tracker["windows_executed"] += 1
            if window.end_yyyymmdd > (highest_wm or ""):
                highest_wm = window.end_yyyymmdd
            tracker["watermark_after"] = highest_wm

    return _sap_table_resource, tracker


def run_tables_ingestion(
    *,
    project_id: str,
    defaults: IngestionDefaults,
    tables: list[TableConfig],
    bq_client: bigquery.Client | None = None,
    observability: ObservabilityRecorder | None = None,
    pipeline_factory: Callable[..., Any] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[TableRunMetrics]:
    """Executes the sequential, HANA-throttled dlt ingestion loop across selected SAP tables."""
    client = bq_client or bigquery.Client(project=project_id, location=defaults.location)
    obs = observability or ObservabilityRecorder(
        client=client,
        project_id=project_id,
        dataset_id=defaults.prelanding_dataset,
        target_dataset_id=defaults.target_dataset,
        location=defaults.location,
    )
    obs.ensure_observability_tables()

    executor = SapDatasphereQueryExecutor(
        bq_client=client,
        project_id=project_id,
        defaults=defaults,
    )

    run_id = str(uuid.uuid4())
    results: list[TableRunMetrics] = []

    for idx, table in enumerate(tables):
        if idx > 0 and defaults.throttle_sleep_seconds > 0:
            sleep_fn(defaults.throttle_sleep_seconds)

        started_at = datetime.now(UTC)
        t0 = time.monotonic()
        rows_before = obs.get_table_row_count(table.name)
        watermark_before = obs.get_last_watermark(table.name)
        rolling_avg = obs.get_rolling_avg_extracted(table.name)

        emit_structured_log(
            "sap_ingestion_table_start",
            severity="INFO",
            message=f"Starting dlt ingestion for landing_sap.{table.name}",
            run_id=run_id,
            table_name=table.name,
            source_object=f"{table.source_schema}.{table.source_table}",
            load_mode=table.load_mode or defaults.load_mode,
            watermark_before=watermark_before,
            rows_before=rows_before,
        )

        try:
            if (table.load_mode or defaults.load_mode) == "full_refresh":
                executor.verify_full_refresh_row_limit(table)

            existing_column_types: dict[str, str] = {}
            try:
                existing_bq_table = client.get_table(
                    f"{project_id}.{defaults.target_dataset}.{table.name}"
                )
                for sf in getattr(existing_bq_table, "schema", []) or []:
                    existing_column_types[sf.name.lower()] = map_bigquery_type_to_dlt(
                        str(sf.field_type)
                    )
            except Exception:  # noqa: BLE001
                existing_column_types = {}

            resource, tracker = build_dlt_table_resource(
                table=table,
                defaults=defaults,
                chunk_fetcher=executor.fetch_window_chunks,
                initial_watermark=watermark_before,
                sleep_fn=sleep_fn,
                existing_column_types=existing_column_types,
            )

            if pipeline_factory is not None:
                pipeline = pipeline_factory(table)
            else:
                pipeline = dlt.pipeline(
                    pipeline_name=f"sap_datasphere_{table.name}",
                    destination=dlt.destinations.bigquery(location=defaults.location),
                    dataset_name=defaults.target_dataset,
                    staging_dataset_name=defaults.prelanding_dataset,
                )

            load_info = pipeline.run(resource)
            dlt_load_id = (
                str(load_info.loads_ids[0])
                if getattr(load_info, "loads_ids", None)
                else str(uuid.uuid4())
            )
            completed_at = datetime.now(UTC)
            rows_after = obs.get_table_row_count(table.name)

            metrics = TableRunMetrics(
                run_id=run_id,
                dlt_load_id=dlt_load_id,
                table_name=table.name,
                source_object=f"{table.source_schema}.{table.source_table}",
                load_mode=table.load_mode or defaults.load_mode,
                status="SUCCESS",
                started_at=started_at,
                completed_at=completed_at,
                duration_seconds=round(time.monotonic() - t0, 3),
                hana_query_duration_seconds=round(tracker["hana_query_duration_seconds"], 3),
                watermark_before=watermark_before,
                watermark_after=tracker["watermark_after"],
                rows_extracted=int(tracker["rows_extracted"]),
                rows_before=rows_before,
                rows_after=rows_after,
            )
            metrics.compute_volume_metrics(
                rolling_avg_extracted=rolling_avg,
                is_transactional=table.is_transactional,
            )
            obs.record_table_run(metrics)
            results.append(metrics)

        except Exception as exc:  # noqa: BLE001
            completed_at = datetime.now(UTC)
            metrics = TableRunMetrics(
                run_id=run_id,
                dlt_load_id="",
                table_name=table.name,
                source_object=f"{table.source_schema}.{table.source_table}",
                load_mode=table.load_mode or defaults.load_mode,
                status="FAILED",
                started_at=started_at,
                completed_at=completed_at,
                duration_seconds=round(time.monotonic() - t0, 3),
                hana_query_duration_seconds=0.0,
                watermark_before=watermark_before,
                watermark_after=watermark_before,
                rows_extracted=0,
                rows_before=rows_before,
                rows_after=rows_before,
                error_message=str(exc),
            )
            obs.record_table_run(metrics)
            results.append(metrics)

    return results
