"""Unit tests for declarative YAML manifest validation and SAP HANA load protection guardrails."""

from __future__ import annotations

import pathlib

import pytest
from pydantic import ValidationError

from sap_datasphere_ingest.config import (
    CursorConfig,
    IngestionDefaults,
    TableConfig,
    load_manifest,
)

REPO_MANIFEST_PATH = (
    pathlib.Path(__file__).resolve().parents[1] / "config" / "sap_datasphere_tables.yaml"
)


def test_load_default_manifest_succeeds() -> None:
    manifest = load_manifest(REPO_MANIFEST_PATH)
    assert manifest.defaults.target_dataset == "landing_sap"
    assert manifest.defaults.location == "EU"
    assert manifest.defaults.connection_id == "eu.sgb-datasphere-bq-conn"
    assert manifest.defaults.max_parallel_tables == 1
    assert manifest.defaults.materialize_data is False

    # Phase 1 gate: zero tables enabled for materialization by default
    assert manifest.get_selected_tables() == []

    # All grounded LPT_DM.V_* views are registered for Knowledge Catalog enrichment
    catalog_tables = manifest.get_catalog_tables()
    catalog_names = [t.name for t in catalog_tables]
    assert catalog_names == [
        "mara",
        "kna1",
        "makt",
        "t503t",
        "t001w",
        "vbak",
        "vbap",
        "bkpf",
        "acdoca",
        "dd03l",
    ]
    assert all(t.source_schema == "LPT_DM" for t in catalog_tables)
    assert all(t.source_table.startswith("V_") for t in catalog_tables)


def test_transactional_table_rejects_full_refresh() -> None:
    with pytest.raises(ValidationError, match="cannot use load_mode='full_refresh'"):
        TableConfig(
            name="acdoca",
            source_schema="SAP_ECC",
            source_table="ACDOCA",
            is_transactional=True,
            primary_key=["rclnt", "rldnr", "rbukrs", "gjahr", "belnr", "docln"],
            load_mode="full_refresh",
        )


def test_transactional_table_rejects_excessive_batch_window_days() -> None:
    with pytest.raises(ValidationError, match="exceeds the 90-day HANA safety limit"):
        TableConfig(
            name="vbap",
            source_schema="SAP_ECC",
            source_table="VBAP",
            is_transactional=True,
            primary_key=["mandt", "vbeln", "posnr"],
            load_mode="incremental",
            cursor=CursorConfig(
                strategy="sap_erdat_aedat",
                created_date_col="erdat",
                changed_date_col="aedat",
                start_date="20240101",
                batch_window_days=180,
            ),
        )


def test_incremental_table_requires_cursor() -> None:
    with pytest.raises(ValidationError, match="must define a 'cursor' block"):
        TableConfig(
            name="kna1",
            source_schema="SAP_ECC",
            source_table="KNA1",
            primary_key=["mandt", "kunnr"],
            load_mode="incremental",
            cursor=None,
        )


def test_max_parallel_tables_capped_at_two() -> None:
    with pytest.raises(ValidationError):
        IngestionDefaults(max_parallel_tables=5)


def test_rejects_start_date_before_1990() -> None:
    with pytest.raises(ValidationError, match="earlier than 1990-01-01"):
        CursorConfig(
            strategy="sap_erdat_aedat",
            created_date_col="erdat",
            start_date="19850101",
        )


def test_table_filter_selection() -> None:
    manifest = load_manifest(REPO_MANIFEST_PATH)
    subset_catalog = manifest.get_catalog_tables(["bkpf", "kna1"])
    assert [t.name for t in subset_catalog] == ["kna1", "bkpf"]

    with pytest.raises(ValueError, match="not found in manifest"):
        manifest.get_selected_tables(["non_existent_sap_table"])
