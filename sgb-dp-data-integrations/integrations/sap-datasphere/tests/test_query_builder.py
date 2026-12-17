"""Unit tests for HANA-safe SQL query builder and date-window slicing."""

from __future__ import annotations

from datetime import date

from sap_datasphere_ingest.config import CursorConfig, TableConfig
from sap_datasphere_ingest.query_builder import (
    DateWindow,
    build_hana_count_sql,
    build_hana_select_sql,
    build_hana_view_columns_sql,
    compute_date_windows,
    sanitize_sap_column_name,
    wrap_external_query,
)


def test_compute_date_windows_slices_range_into_bounded_chunks() -> None:
    windows = compute_date_windows(
        watermark_yyyymmdd="20260101",
        end_date=date(2026, 2, 15),
        batch_window_days=30,
        lookback_days=0,
    )
    assert len(windows) == 2
    assert windows[0] == DateWindow(start_yyyymmdd="20260101", end_yyyymmdd="20260130")
    assert windows[1] == DateWindow(start_yyyymmdd="20260131", end_yyyymmdd="20260215")


def test_compute_date_windows_applies_lookback_overlap() -> None:
    windows = compute_date_windows(
        watermark_yyyymmdd="20260310",
        end_date=date(2026, 3, 12),
        batch_window_days=30,
        lookback_days=2,
    )
    assert len(windows) == 1
    assert windows[0] == DateWindow(start_yyyymmdd="20260308", end_yyyymmdd="20260312")


def test_build_hana_select_sql_with_erdat_aedat_pushdown_and_slash_column_sanitization() -> None:
    tbl = TableConfig(
        name="vbap",
        source_schema="LPT_DM",
        source_table="V_VBAP",
        is_transactional=True,
        primary_key=["mandt", "vbeln", "posnr"],
        load_mode="incremental",
        cursor=CursorConfig(
            strategy="sap_erdat_aedat",
            created_date_col="erdat",
            changed_date_col="aedat",
            start_date="20260101",
            batch_window_days=30,
        ),
        columns=["mandt", "vbeln", "posnr", "/DMBE/OPTIONALITYKEY", "erdat", "aedat"],
    )
    win = DateWindow(start_yyyymmdd="20260101", end_yyyymmdd="20260130")
    hana_sql = build_hana_select_sql(tbl, window=win)
    assert hana_sql == (
        'SELECT "MANDT", "VBELN", "POSNR", '
        '"/DMBE/OPTIONALITYKEY" AS "_DMBE_OPTIONALITYKEY", "ERDAT", "AEDAT" '
        'FROM "LPT_DM"."V_VBAP" '
        'WHERE (("ERDAT" >= \'20260101\' AND "ERDAT" <= \'20260130\') '
        'OR ("AEDAT" >= \'20260101\' AND "AEDAT" <= \'20260130\'))'
    )

    ext_sql = wrap_external_query(
        project_id="ssg-prj-data-dev",
        connection_id="eu.sgb-datasphere-bq-conn",
        hana_sql=hana_sql,
    )
    assert ext_sql.startswith(
        'SELECT * FROM EXTERNAL_QUERY("ssg-prj-data-dev.eu.sgb-datasphere-bq-conn", '
    )
    assert '\\"LPT_DM\\".\\"V_VBAP\\"' in ext_sql


def test_sanitize_sap_column_name_and_view_columns_sql() -> None:
    assert sanitize_sap_column_name("/DMBE/OPTIONALITYKEY") == "_dmbe_optionalitykey"
    assert sanitize_sap_column_name("MATNR") == "matnr"
    meta_sql = build_hana_view_columns_sql("LPT_DM", "V_MARA")
    assert "FROM SYS.VIEW_COLUMNS" in meta_sql
    assert "SCHEMA_NAME = 'LPT_DM'" in meta_sql
    assert "VIEW_NAME = 'V_MARA'" in meta_sql


def test_build_hana_count_sql() -> None:
    tbl = TableConfig(
        name="t503t",
        source_schema="LPT_DM",
        source_table="V_T503T",
        primary_key=["mandt", "sprsl", "persk"],
        load_mode="full_refresh",
    )
    assert build_hana_count_sql(tbl) == 'SELECT COUNT(*) AS ROW_CNT FROM "LPT_DM"."V_T503T"'
