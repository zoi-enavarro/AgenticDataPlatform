"""Unit tests for ingestion observability metrics and volume anomaly detection."""

from __future__ import annotations

from datetime import UTC, datetime

from sap_datasphere_ingest.observability import TableRunMetrics


def _make_metrics(
    *,
    rows_extracted: int,
    rows_before: int,
    rows_after: int,
) -> TableRunMetrics:
    now = datetime.now(UTC)
    return TableRunMetrics(
        run_id="run-1",
        dlt_load_id="load-1",
        table_name="vbak",
        source_object="SAP_ECC.VBAK",
        load_mode="incremental",
        status="SUCCESS",
        started_at=now,
        completed_at=now,
        duration_seconds=4.2,
        hana_query_duration_seconds=1.8,
        watermark_before="20261101",
        watermark_after="20261105",
        rows_extracted=rows_extracted,
        rows_before=rows_before,
        rows_after=rows_after,
    )


def test_normal_volume_change_is_healthy() -> None:
    m = _make_metrics(rows_extracted=120, rows_before=10000, rows_after=10100)
    m.compute_volume_metrics(rolling_avg_extracted=110.0, is_transactional=True)
    assert m.net_row_delta == 100
    assert m.volume_change_pct == 1.0
    assert m.is_volume_anomaly is False
    assert m.status == "SUCCESS"


def test_volume_drop_triggers_anomaly_warning() -> None:
    m = _make_metrics(rows_extracted=10, rows_before=10000, rows_after=9000)
    m.compute_volume_metrics(rolling_avg_extracted=100.0, is_transactional=True)
    assert m.volume_change_pct == -10.0
    assert m.is_volume_anomaly is True
    assert m.status == "ANOMALY_WARNING"
    assert "dropped by -10.00%" in (m.anomaly_reason or "")


def test_extraction_spike_triggers_anomaly_warning() -> None:
    m = _make_metrics(rows_extracted=800, rows_before=10000, rows_after=10800)
    m.compute_volume_metrics(rolling_avg_extracted=150.0, is_transactional=True)
    assert m.is_volume_anomaly is True
    assert m.status == "ANOMALY_WARNING"
    assert "exceeding 3x rolling average" in (m.anomaly_reason or "")


def test_zero_rows_on_active_transactional_table_triggers_anomaly() -> None:
    m = _make_metrics(rows_extracted=0, rows_before=10000, rows_after=10000)
    m.compute_volume_metrics(rolling_avg_extracted=200.0, is_transactional=True)
    assert m.is_volume_anomaly is True
    assert m.status == "ANOMALY_WARNING"
    assert "Zero delta rows extracted" in (m.anomaly_reason or "")
