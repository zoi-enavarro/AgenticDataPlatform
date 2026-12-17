"""Unit tests for Cortex v7 CDC column injection, incremental state tracking, and HANA throttling."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import MagicMock

from sap_datasphere_ingest.config import CursorConfig, IngestionDefaults, TableConfig
from sap_datasphere_ingest.dlt_pipeline import (
    build_dlt_table_resource,
    enrich_row_for_cortex_v7,
    resolve_operation_flag,
    run_tables_ingestion,
)
from sap_datasphere_ingest.query_builder import DateWindow


def test_enrich_row_for_cortex_v7_initial_and_delta_modes() -> None:
    ts = datetime(2026, 11, 5, 10, 0, 0, tzinfo=UTC)
    raw = {"MANDT": "100", "KUNNR": "0000100001", "NAME1": "SGB Regensburg", "ERDAT": "20261101"}

    initial_row = enrich_row_for_cortex_v7(raw, extraction_ts=ts, is_initial_load=True)
    assert initial_row["mandt"] == "100"
    assert initial_row["kunnr"] == "0000100001"
    assert initial_row["name1"] == "SGB Regensburg"
    assert initial_row["recordstamp"] == ts
    assert initial_row["operation_flag"] == "L"
    assert initial_row["is_deleted"] is False

    delta_row = enrich_row_for_cortex_v7(raw, extraction_ts=ts, is_initial_load=False)
    assert delta_row["operation_flag"] == "U"
    assert delta_row["is_deleted"] is False

    delete_row = enrich_row_for_cortex_v7(
        {**raw, "ODQ_CHANGEMODE": "D"},
        extraction_ts=ts,
        is_initial_load=False,
    )
    assert delete_row["operation_flag"] == "D"
    assert delete_row["is_deleted"] is True


def test_resolve_operation_flag_variants() -> None:
    assert resolve_operation_flag({"_change_type": "I"}, is_initial_load=False) == ("I", False)
    assert resolve_operation_flag({"_change_type": "D"}, is_initial_load=False) == ("D", True)
    assert resolve_operation_flag({}, is_initial_load=True) == ("L", False)
    assert resolve_operation_flag({}, is_initial_load=False) == ("U", False)


def test_dlt_resource_slices_windows_and_throttles_hana_queries() -> None:
    tbl = TableConfig(
        name="vbak",
        source_schema="SAP_ECC",
        source_table="VBAK",
        is_transactional=True,
        primary_key=["mandt", "vbeln"],
        load_mode="incremental",
        cursor=CursorConfig(
            strategy="sap_erdat_aedat",
            created_date_col="erdat",
            changed_date_col="aedat",
            start_date="20260101",
            batch_window_days=15,
        ),
    )
    defaults = IngestionDefaults(throttle_sleep_seconds=1.5, lookback_days=0)
    slept: list[float] = []
    queried_windows: list[DateWindow | None] = []

    def fake_fetcher(table: TableConfig, window: DateWindow | None):
        queried_windows.append(window)
        yield (
            [
                {
                    "MANDT": "100",
                    "VBELN": f"SO-{window.start_yyyymmdd if window else 'FULL'}",
                    "ERDAT": window.start_yyyymmdd if window else "20260101",
                    "AEDAT": window.end_yyyymmdd if window else "20260101",
                }
            ],
            0.25,
        )

    resource, tracker = build_dlt_table_resource(
        table=tbl,
        defaults=defaults,
        chunk_fetcher=fake_fetcher,
        initial_watermark="20260101",
        end_date=date(2026, 1, 25),
        sleep_fn=slept.append,
    )

    rows = list(resource)
    assert len(queried_windows) == 2
    assert len(slept) == 1
    assert slept[0] == 1.5
    assert tracker["rows_extracted"] == 2
    assert tracker["watermark_after"] == "20260125"
    assert rows[0]["operation_flag"] == "U"
    assert rows[0]["is_deleted"] is False
    assert isinstance(rows[0]["recordstamp"], datetime)


def test_run_tables_ingestion_records_observability() -> None:
    tbl = TableConfig(
        name="kna1",
        source_schema="SAP_ECC",
        source_table="KNA1",
        primary_key=["mandt", "kunnr"],
        load_mode="incremental",
        cursor=CursorConfig(
            strategy="sap_erdat_aedat",
            created_date_col="erdat",
            changed_date_col="aedat",
            start_date="20261101",
            batch_window_days=30,
        ),
    )
    defaults = IngestionDefaults(throttle_sleep_seconds=0.0)

    mock_bq = MagicMock()
    mock_obs = MagicMock()
    mock_obs.get_table_row_count.side_effect = [100, 115]
    mock_obs.get_last_watermark.return_value = "20261101"
    mock_obs.get_rolling_avg_extracted.return_value = 20.0

    fake_pipeline = MagicMock()
    fake_load_info = MagicMock()
    fake_load_info.loads_ids = ["load-12345"]

    def run_side_effect(res: Any) -> Any:
        # Consume generator so tracker populates
        list(res)
        return fake_load_info

    fake_pipeline.run.side_effect = run_side_effect

    metrics = run_tables_ingestion(
        project_id="ssg-prj-data-dev",
        defaults=defaults,
        tables=[tbl],
        bq_client=mock_bq,
        observability=mock_obs,
        pipeline_factory=lambda _: fake_pipeline,
    )

    assert len(metrics) == 1
    m = metrics[0]
    assert m.status == "SUCCESS"
    assert m.dlt_load_id == "load-12345"
    assert m.rows_before == 100
    assert m.rows_after == 115
    assert m.net_row_delta == 15
    assert m.volume_change_pct == 15.0
    mock_obs.record_table_run.assert_called_once()
