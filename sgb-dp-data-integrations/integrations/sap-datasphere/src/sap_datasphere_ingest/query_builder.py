"""Safe SQL query builder for BigQuery EXTERNAL_QUERY pushdown to SAP Datasphere (LPT_DM)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

from sap_datasphere_ingest.config import CursorConfig, TableConfig, parse_sap_date


@dataclass(frozen=True)
class DateWindow:
    """Represents an inclusive [start_date, end_date] extraction window in YYYYMMDD format."""

    start_yyyymmdd: str
    end_yyyymmdd: str

    @property
    def start_ts_str(self) -> str:
        return f"{self.start_yyyymmdd}000000"

    @property
    def end_ts_str(self) -> str:
        return f"{self.end_yyyymmdd}235959"


def sanitize_sap_column_name(col_name: str) -> str:
    """Sanitizes SAP namespace column names (e.g. '/DMBE/OPTIONALITYKEY' -> '_dmbe_optionalitykey').

    BigQuery EXTERNAL_QUERY rejects column names starting with '/' (as seen on LPT_DM.V_VBAP).
    """
    cleaned = col_name.strip()
    if cleaned == "LastRefreshTimeStamp":
        return "last_refresh_ts"
    sanitized = re.sub(r"[^A-Za-z0-9_]", "_", cleaned).lower()
    sanitized = re.sub(r"_+", "_", sanitized)
    if sanitized and sanitized[0].isdigit():
        sanitized = f"_{sanitized}"
    return sanitized


def format_hana_column_projection(col_name: str) -> str:
    """Formats a HANA column selector, aliasing slash-prefixed or mixed-case columns for BigQuery."""
    raw = col_name.strip()
    if "/" in raw or raw == "LastRefreshTimeStamp":
        alias = sanitize_sap_column_name(raw).upper()
        return f'"{raw}" AS "{alias}"'
    return f'"{raw.upper()}"'


def compute_date_windows(
    *,
    watermark_yyyymmdd: str,
    end_date: date | None = None,
    batch_window_days: int = 30,
    lookback_days: int = 0,
) -> list[DateWindow]:
    """Splits a [watermark - lookback_days, end_date] interval into bounded HANA-safe slices."""
    target_end = end_date or date.today()
    raw_start = parse_sap_date(watermark_yyyymmdd)
    effective_start = raw_start - timedelta(days=max(0, lookback_days))
    effective_start = min(effective_start, target_end)

    windows: list[DateWindow] = []
    cursor = effective_start
    step = timedelta(days=max(1, batch_window_days) - 1)

    while cursor <= target_end:
        slice_end = min(cursor + step, target_end)
        windows.append(
            DateWindow(
                start_yyyymmdd=cursor.strftime("%Y%m%d"),
                end_yyyymmdd=slice_end.strftime("%Y%m%d"),
            )
        )
        cursor = slice_end + timedelta(days=1)

    return windows


def build_hana_where_clause(cursor: CursorConfig, window: DateWindow) -> str:
    """Builds the SAP HANA SQL WHERE predicate pushed down inside EXTERNAL_QUERY."""
    if cursor.strategy == "sap_erdat_aedat":
        predicates: list[str] = []
        if cursor.created_date_col:
            c_col = cursor.created_date_col.upper()
            predicates.append(
                f'("{c_col}" >= \'{window.start_yyyymmdd}\' AND "{c_col}" <= \'{window.end_yyyymmdd}\')'
            )
        if cursor.changed_date_col:
            u_col = cursor.changed_date_col.upper()
            predicates.append(
                f'("{u_col}" >= \'{window.start_yyyymmdd}\' AND "{u_col}" <= \'{window.end_yyyymmdd}\')'
            )
        return "(" + " OR ".join(predicates) + ")"

    if cursor.strategy == "single_date":
        col = (cursor.cursor_col or "").upper()
        return f'("{col}" >= \'{window.start_yyyymmdd}\' AND "{col}" <= \'{window.end_yyyymmdd}\')'

    if cursor.strategy == "single_timestamp":
        col = (cursor.cursor_col or "").upper()
        return f'("{col}" >= \'{window.start_ts_str}\' AND "{col}" <= \'{window.end_ts_str}\')'

    raise ValueError(f"Unsupported cursor strategy: {cursor.strategy!r}")


def build_hana_select_sql(
    table: TableConfig,
    window: DateWindow | None = None,
    limit: int | None = None,
) -> str:
    """Constructs the inner SAP HANA SQL query executed inside SAP Datasphere."""
    if table.columns == "*":
        projection = "*"
    else:
        projection = ", ".join(format_hana_column_projection(col) for col in table.columns)

    qualified_source = f'"{table.source_schema}"."{table.source_table}"'
    sql = f"SELECT {projection} FROM {qualified_source}"

    if window is not None and table.cursor is not None:
        where_clause = build_hana_where_clause(table.cursor, window)
        sql += f" WHERE {where_clause}"

    if limit is not None and limit > 0:
        sql += f" LIMIT {int(limit)}"

    return sql


def build_hana_count_sql(table: TableConfig, window: DateWindow | None = None) -> str:
    """Constructs a lightweight COUNT(*) query to verify table/window row volume before extraction."""
    qualified_source = f'"{table.source_schema}"."{table.source_table}"'
    sql = f"SELECT COUNT(*) AS ROW_CNT FROM {qualified_source}"
    if window is not None and table.cursor is not None:
        where_clause = build_hana_where_clause(table.cursor, window)
        sql += f" WHERE {where_clause}"
    return sql


def build_hana_view_columns_sql(source_schema: str, source_table: str) -> str:
    """Constructs a metadata-only query against SAP HANA SYS.VIEW_COLUMNS (zero table scan)."""
    return (
        "SELECT COLUMN_NAME, DATA_TYPE_NAME, LENGTH, SCALE, IS_NULLABLE, POSITION, COMMENTS "
        f"FROM SYS.VIEW_COLUMNS WHERE SCHEMA_NAME = '{source_schema}' "
        f"AND VIEW_NAME = '{source_table}' ORDER BY POSITION"
    )


def wrap_external_query(
    *,
    project_id: str,
    connection_id: str,
    hana_sql: str,
) -> str:
    """Wraps a HANA SQL query in BigQuery EXTERNAL_QUERY('<project_id>.<connection_id>', ...)."""
    full_conn = (
        connection_id
        if connection_id.startswith(f"{project_id}.")
        else f"{project_id}.{connection_id}"
    )
    escaped_hana_sql = hana_sql.replace("\\", "\\\\").replace('"', '\\"')
    return f'SELECT * FROM EXTERNAL_QUERY("{full_conn}", "{escaped_hana_sql}")'
