"""Structured Cloud Logging and BigQuery operational observability tables for SAP Datasphere ingestion."""

from __future__ import annotations

import json
import logging
import sys
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from google.cloud import bigquery

logger = logging.getLogger("sap_datasphere_ingest.observability")

INGESTION_RUNS_TABLE = "_ingestion_runs"
TABLE_REFRESH_STATUS_TABLE = "_table_refresh_status"


def emit_structured_log(
    event_type: str,
    *,
    severity: str = "INFO",
    message: str = "",
    **payload: Any,
) -> dict[str, Any]:
    """Emits a Cloud Logging compatible single-line JSON log record to stdout."""
    entry: dict[str, Any] = {
        "severity": severity.upper(),
        "timestamp": datetime.now(UTC).isoformat(),
        "event_type": event_type,
        "message": message or event_type,
        **payload,
    }
    sys.stdout.write(json.dumps(entry, default=str) + "\n")
    sys.stdout.flush()
    return entry


@dataclass
class TableRunMetrics:
    """Per-table execution, watermark, and volume delta telemetry."""

    run_id: str
    dlt_load_id: str
    table_name: str
    source_object: str
    load_mode: str
    status: str  # SUCCESS | FAILED | SKIPPED | ANOMALY_WARNING
    started_at: datetime
    completed_at: datetime
    duration_seconds: float
    hana_query_duration_seconds: float
    watermark_before: str | None
    watermark_after: str | None
    rows_extracted: int
    rows_before: int
    rows_after: int
    net_row_delta: int = 0
    volume_change_pct: float = 0.0
    rolling_7d_avg_extracted: float | None = None
    is_volume_anomaly: bool = False
    anomaly_reason: str | None = None
    schema_drift_columns_added: list[str] = field(default_factory=list)
    error_message: str | None = None

    def compute_volume_metrics(
        self,
        *,
        rolling_avg_extracted: float | None = None,
        is_transactional: bool = False,
    ) -> None:
        """Calculates net row delta, volume_change_pct, and anomaly flags."""
        self.net_row_delta = self.rows_after - self.rows_before
        if self.rows_before > 0:
            self.volume_change_pct = round(
                ((self.rows_after - self.rows_before) / float(self.rows_before)) * 100.0,
                4,
            )
        elif self.rows_after > 0:
            self.volume_change_pct = 100.0
        else:
            self.volume_change_pct = 0.0

        self.rolling_7d_avg_extracted = rolling_avg_extracted
        reasons: list[str] = []

        # 1. Unexpected net volume drop (> 5%) on a merge/append table
        if self.rows_before > 0 and self.volume_change_pct < -5.0:
            reasons.append(
                f"Table row count dropped by {self.volume_change_pct:.2f}% "
                f"({self.rows_before} -> {self.rows_after})."
            )

        # 2. Delta extraction spike (> 3x rolling 7-run average when baseline >= 100 rows)
        if (
            rolling_avg_extracted is not None
            and rolling_avg_extracted >= 100.0
            and self.rows_extracted > (rolling_avg_extracted * 3.0)
        ):
            reasons.append(
                f"Extracted {self.rows_extracted} rows, exceeding 3x rolling average "
                f"({rolling_avg_extracted:.1f})."
            )

        # 3. Zero rows extracted on a transactional table when historical average >= 50
        if (
            is_transactional
            and rolling_avg_extracted is not None
            and rolling_avg_extracted >= 50.0
            and self.rows_extracted == 0
        ):
            reasons.append(
                f"Zero delta rows extracted for active transactional table "
                f"(rolling average: {rolling_avg_extracted:.1f})."
            )

        if reasons:
            self.is_volume_anomaly = True
            self.anomaly_reason = " | ".join(reasons)
            if self.status == "SUCCESS":
                self.status = "ANOMALY_WARNING"

    def to_bigquery_row(self) -> dict[str, Any]:
        data = asdict(self)
        data["started_at"] = self.started_at.astimezone(UTC).isoformat()
        data["completed_at"] = self.completed_at.astimezone(UTC).isoformat()
        return data


INGESTION_RUNS_SCHEMA: list[bigquery.SchemaField] = [
    bigquery.SchemaField("run_id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("dlt_load_id", "STRING", mode="NULLABLE"),
    bigquery.SchemaField("table_name", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("source_object", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("load_mode", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("status", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("started_at", "TIMESTAMP", mode="REQUIRED"),
    bigquery.SchemaField("completed_at", "TIMESTAMP", mode="REQUIRED"),
    bigquery.SchemaField("duration_seconds", "FLOAT64", mode="REQUIRED"),
    bigquery.SchemaField("hana_query_duration_seconds", "FLOAT64", mode="REQUIRED"),
    bigquery.SchemaField("watermark_before", "STRING", mode="NULLABLE"),
    bigquery.SchemaField("watermark_after", "STRING", mode="NULLABLE"),
    bigquery.SchemaField("rows_extracted", "INT64", mode="REQUIRED"),
    bigquery.SchemaField("rows_before", "INT64", mode="REQUIRED"),
    bigquery.SchemaField("rows_after", "INT64", mode="REQUIRED"),
    bigquery.SchemaField("net_row_delta", "INT64", mode="REQUIRED"),
    bigquery.SchemaField("volume_change_pct", "FLOAT64", mode="REQUIRED"),
    bigquery.SchemaField("rolling_7d_avg_extracted", "FLOAT64", mode="NULLABLE"),
    bigquery.SchemaField("is_volume_anomaly", "BOOL", mode="REQUIRED"),
    bigquery.SchemaField("anomaly_reason", "STRING", mode="NULLABLE"),
    bigquery.SchemaField("schema_drift_columns_added", "STRING", mode="REPEATED"),
    bigquery.SchemaField("error_message", "STRING", mode="NULLABLE"),
]


class ObservabilityRecorder:
    """Manages BigQuery _ingestion_runs and _table_refresh_status tables in prelanding_sap (EU)."""

    def __init__(
        self,
        *,
        client: bigquery.Client,
        project_id: str,
        dataset_id: str = "prelanding_sap",
        target_dataset_id: str = "landing_sap",
        location: str = "EU",
    ) -> None:
        self._client = client
        self._project_id = project_id
        self._dataset_id = dataset_id
        self._target_dataset_id = target_dataset_id
        self._location = location

    @property
    def runs_table_fqn(self) -> str:
        return f"{self._project_id}.{self._dataset_id}.{INGESTION_RUNS_TABLE}"

    @property
    def status_table_fqn(self) -> str:
        return f"{self._project_id}.{self._dataset_id}.{TABLE_REFRESH_STATUS_TABLE}"

    def ensure_observability_tables(self) -> None:
        """Creates _ingestion_runs table and _table_refresh_status view/table in prelanding_sap if not present."""
        runs_table = bigquery.Table(self.runs_table_fqn, schema=INGESTION_RUNS_SCHEMA)
        runs_table.description = (
            "Operational audit log of SAP Datasphere dlt ingestion runs, watermark progression, "
            "and table volume delta anomalies."
        )
        runs_table.time_partitioning = bigquery.TimePartitioning(
            type_=bigquery.TimePartitioningType.DAY,
            field="started_at",
        )
        runs_table.clustering_fields = ["table_name", "status"]
        self._client.create_table(runs_table, exists_ok=True)

        status_view_sql = f"""
        CREATE OR REPLACE VIEW `{self.status_table_fqn}`
        OPTIONS(
          description="Current refresh status, watermark, row count, and volume delta per landing_sap table."
        ) AS
        WITH latest_run AS (
          SELECT
            *,
            ROW_NUMBER() OVER (PARTITION BY table_name ORDER BY completed_at DESC) AS rn
          FROM `{self.runs_table_fqn}`
        ),
        last_success AS (
          SELECT
            table_name,
            MAX(completed_at) AS last_successful_refresh_at
          FROM `{self.runs_table_fqn}`
          WHERE status IN ('SUCCESS', 'ANOMALY_WARNING')
          GROUP BY table_name
        )
        SELECT
          r.table_name,
          r.source_object,
          r.load_mode,
          r.status AS last_run_status,
          s.last_successful_refresh_at,
          r.completed_at AS last_attempt_at,
          TIMESTAMP_DIFF(CURRENT_TIMESTAMP(), s.last_successful_refresh_at, HOUR) AS freshness_lag_hours,
          r.watermark_after AS current_watermark,
          r.rows_after AS current_row_count,
          r.rows_extracted AS last_rows_extracted,
          r.net_row_delta AS last_net_row_delta,
          r.volume_change_pct AS last_volume_change_pct,
          r.is_volume_anomaly,
          r.anomaly_reason,
          (r.status = 'SUCCESS' AND NOT r.is_volume_anomaly) AS is_healthy,
          r.error_message AS last_error_message
        FROM latest_run AS r
        LEFT JOIN last_success AS s
          ON r.table_name = s.table_name
        WHERE r.rn = 1
        """
        self._client.query(status_view_sql, location=self._location).result()

    def get_table_row_count(self, table_name: str) -> int:
        """Returns current row count of landing_sap.<table_name>, or 0 if table does not exist yet."""
        fqn = f"{self._project_id}.{self._target_dataset_id}.{table_name}"
        try:
            tbl = self._client.get_table(fqn)
            return int(tbl.num_rows or 0)
        except Exception:  # noqa: BLE001
            return 0

    def get_last_watermark(self, table_name: str) -> str | None:
        """Reads the latest successful watermark_after from _ingestion_runs."""
        sql = f"""
        SELECT watermark_after
        FROM `{self.runs_table_fqn}`
        WHERE table_name = @table_name
          AND status IN ('SUCCESS', 'ANOMALY_WARNING')
          AND watermark_after IS NOT NULL
        ORDER BY completed_at DESC
        LIMIT 1
        """
        job_config = bigquery.QueryJobConfig(
            query_parameters=[bigquery.ScalarQueryParameter("table_name", "STRING", table_name)]
        )
        try:
            rows = list(
                self._client.query(sql, job_config=job_config, location=self._location).result()
            )
            if rows and rows[0].watermark_after:
                return str(rows[0].watermark_after)
        except Exception:  # noqa: BLE001
            return None
        return None

    def get_rolling_avg_extracted(self, table_name: str) -> float | None:
        """Computes the rolling 7-run average of rows_extracted for volume anomaly detection."""
        sql = f"""
        SELECT AVG(CAST(rows_extracted AS FLOAT64)) AS avg_rows
        FROM (
          SELECT rows_extracted
          FROM `{self.runs_table_fqn}`
          WHERE table_name = @table_name
            AND status IN ('SUCCESS', 'ANOMALY_WARNING')
            AND load_mode = 'incremental'
          ORDER BY completed_at DESC
          LIMIT 7
        )
        """
        job_config = bigquery.QueryJobConfig(
            query_parameters=[bigquery.ScalarQueryParameter("table_name", "STRING", table_name)]
        )
        try:
            rows = list(
                self._client.query(sql, job_config=job_config, location=self._location).result()
            )
            if rows and rows[0].avg_rows is not None:
                return float(rows[0].avg_rows)
        except Exception:  # noqa: BLE001
            return None
        return None

    def record_table_run(self, metrics: TableRunMetrics) -> None:
        """Writes a TableRunMetrics record into _ingestion_runs and emits structured Cloud Logs."""
        errors = self._client.insert_rows_json(
            self.runs_table_fqn,
            [metrics.to_bigquery_row()],
        )
        if errors:
            logger.error("Failed inserting observability row into %s: %s", self.runs_table_fqn, errors)

        if metrics.is_volume_anomaly:
            emit_structured_log(
                "sap_ingestion_volume_anomaly",
                severity="WARNING",
                message=f"Volume anomaly detected on landing_sap.{metrics.table_name}: {metrics.anomaly_reason}",
                **metrics.to_bigquery_row(),
            )

        if metrics.status == "FAILED":
            emit_structured_log(
                "sap_ingestion_table_error",
                severity="ERROR",
                message=f"Failed ingesting landing_sap.{metrics.table_name}: {metrics.error_message}",
                **metrics.to_bigquery_row(),
            )
        else:
            emit_structured_log(
                "sap_ingestion_table_complete",
                severity="INFO",
                message=(
                    f"Completed landing_sap.{metrics.table_name} ({metrics.status}): "
                    f"extracted={metrics.rows_extracted}, net_delta={metrics.net_row_delta}, "
                    f"volume_change_pct={metrics.volume_change_pct}%"
                ),
                **metrics.to_bigquery_row(),
            )
