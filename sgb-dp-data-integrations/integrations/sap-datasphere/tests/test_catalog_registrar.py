"""Unit tests for non-destructive Google Knowledge Catalog schema & Aspect registration."""

from __future__ import annotations

from unittest.mock import MagicMock

from google.cloud import bigquery

from sap_datasphere_ingest.catalog_registrar import (
    ASPECT_TYPE_ID,
    KnowledgeCatalogRegistrar,
    map_bigquery_type_to_dlt,
    map_hana_type_to_bigquery,
)
from sap_datasphere_ingest.config import (
    CursorConfig,
    ForeignKeyConfig,
    IngestionDefaults,
    TableConfig,
)
from sap_datasphere_ingest.dlt_pipeline import build_dlt_table_resource


def test_patch_descriptions_preserves_existing_steward_descriptions() -> None:
    mock_bq = MagicMock()
    existing_table = MagicMock()
    existing_table.description = ""
    existing_table.schema = [
        bigquery.SchemaField("mandt", "STRING", description=""),
        bigquery.SchemaField("kunnr", "STRING", description="Custom Steward Description"),
        bigquery.SchemaField("recordstamp", "TIMESTAMP", description=""),
    ]
    mock_bq.get_table.return_value = existing_table

    registrar = KnowledgeCatalogRegistrar(
        bq_client=mock_bq,
        project_id="ssg-prj-data-dev",
        defaults=IngestionDefaults(),
    )
    tbl = TableConfig(
        name="kna1",
        source_schema="SAP_ECC",
        source_table="KNA1",
        description="General Data in Customer Master",
        primary_key=["mandt", "kunnr"],
        load_mode="full_refresh",
    )

    patched = registrar.patch_table_and_column_descriptions(tbl)
    assert patched == 2
    mock_bq.update_table.assert_called_once()
    new_schema = existing_table.schema
    assert new_schema[0].description == "SAP Client (Mandant)"
    assert new_schema[1].description == "Custom Steward Description"
    assert "Cortex v7" in new_schema[2].description


def test_build_constraint_ddl_statements() -> None:
    registrar = KnowledgeCatalogRegistrar(
        bq_client=MagicMock(),
        project_id="ssg-prj-data-dev",
        defaults=IngestionDefaults(),
    )
    tbl = TableConfig(
        name="vbap",
        source_schema="SAP_ECC",
        source_table="VBAP",
        is_transactional=True,
        primary_key=["mandt", "vbeln", "posnr"],
        foreign_keys=[
            ForeignKeyConfig(
                name="fk_vbap_vbak",
                columns=["mandt", "vbeln"],
                ref_table="vbak",
                ref_columns=["mandt", "vbeln"],
            )
        ],
        load_mode="incremental",
        cursor=CursorConfig(
            strategy="sap_erdat_aedat",
            created_date_col="erdat",
            changed_date_col="aedat",
            start_date="20240101",
            batch_window_days=30,
        ),
    )

    ddls = registrar.build_constraint_ddl_statements(tbl)
    assert len(ddls) == 2
    assert ddls[0] == (
        "ALTER TABLE `ssg-prj-data-dev.landing_sap.vbap` "
        "ADD PRIMARY KEY IF NOT EXISTS (mandt, vbeln, posnr) NOT ENFORCED;"
    )
    assert ddls[1] == (
        "ALTER TABLE `ssg-prj-data-dev.landing_sap.vbap` "
        "ADD CONSTRAINT IF NOT EXISTS fk_vbap_vbak FOREIGN KEY (mandt, vbeln) "
        "REFERENCES `ssg-prj-data-dev.landing_sap.vbak`(mandt, vbeln) NOT ENFORCED;"
    )


def test_sync_dataplex_aspect_uses_non_destructive_aspect_keys() -> None:
    mock_catalog = MagicMock()
    registrar = KnowledgeCatalogRegistrar(
        bq_client=MagicMock(),
        project_id="ssg-prj-data-dev",
        defaults=IngestionDefaults(),
        catalog_client=mock_catalog,
    )
    tbl = TableConfig(
        name="kna1",
        source_schema="LPT_DM",
        source_table="V_KNA1",
        domain="sales",
        sap_module="sap_sd",
        enabled=False,
        primary_key=["mandt", "kunnr"],
        load_mode="incremental",
        cursor=CursorConfig(
            strategy="sap_erdat_aedat",
            created_date_col="erdat",
            changed_date_col="aedat",
            start_date="20200101",
        ),
    )

    payload = registrar.build_aspect_payload(tbl)
    assert payload["last_refresh_status"] == "MATERIALIZATION_DISABLED_CATALOG_ONLY"
    assert payload["source_schema_table"] == "LPT_DM.V_KNA1"

    entry_name = registrar.sync_dataplex_aspect(tbl)
    assert entry_name == (
        "projects/ssg-prj-data-dev/locations/eu/entryGroups/@bigquery/entries/"
        "bigquery.googleapis.com/projects/ssg-prj-data-dev/datasets/landing_sap/tables/kna1"
    )
    mock_catalog.update_entry.assert_called_once()
    req = mock_catalog.update_entry.call_args.kwargs["request"]
    assert req.delete_missing_aspects is False
    assert list(req.aspect_keys) == [f"ssg-prj-data-dev.eu.{ASPECT_TYPE_ID}"]
    mask_paths = (
        list(req.update_mask.paths)
        if hasattr(req, "update_mask")
        else list(req.update_mask_paths)
    )
    assert mask_paths == ["aspects"]


def test_ensure_empty_landing_table_creates_zero_row_dlt_compatible_table() -> None:
    mock_bq = MagicMock()
    mock_bq.get_table.side_effect = RuntimeError("404 Not found: Table ssg-prj-data-dev:landing_sap.mara")

    registrar = KnowledgeCatalogRegistrar(
        bq_client=mock_bq,
        project_id="ssg-prj-data-dev",
        defaults=IngestionDefaults(),
    )
    tbl = TableConfig(
        name="mara",
        source_schema="LPT_DM",
        source_table="V_MARA",
        description="General Material Data",
        primary_key=["mandt", "matnr"],
        load_mode="incremental",
        cursor=CursorConfig(
            strategy="sap_erdat_aedat",
            created_date_col="ersda",
            changed_date_col="laeda",
            start_date="20200101",
        ),
    )
    discovered = [
        {
            "raw_column_name": "MANDT",
            "landing_column_name": "mandt",
            "hana_data_type": "NVARCHAR",
            "bq_data_type": "STRING",
            "description": "",
        },
        {
            "raw_column_name": "MATNR",
            "landing_column_name": "matnr",
            "hana_data_type": "NVARCHAR",
            "bq_data_type": "STRING",
            "description": "",
        },
        {
            "raw_column_name": "BRGEW",
            "landing_column_name": "brgew",
            "hana_data_type": "DECIMAL",
            "bq_data_type": map_hana_type_to_bigquery("DECIMAL", length=13, scale=3),
            "description": "Gross Weight",
        },
    ]

    ok = registrar.ensure_empty_landing_table(tbl, discovered)
    assert ok is True
    mock_bq.create_table.assert_called_once()
    created_tbl = mock_bq.create_table.call_args.args[0]
    col_map = {f.name: f for f in created_tbl.schema}

    assert col_map["mandt"].field_type == "STRING"
    assert col_map["mandt"].description == "SAP Client (Mandant)"
    assert col_map["brgew"].field_type == "NUMERIC"
    assert col_map["brgew"].description == "Gross Weight"
    assert col_map["ersda"].field_type == "STRING"
    assert col_map["recordstamp"].field_type == "TIMESTAMP"
    assert col_map["operation_flag"].field_type == "STRING"
    assert col_map["is_deleted"].field_type == "BOOL"
    assert col_map["_dlt_load_id"].field_type == "STRING"
    assert col_map["_dlt_id"].field_type == "STRING"

    # Verify dlt resource accepts existing_column_types from the 0-row table schema
    existing_col_types = {
        f.name: map_bigquery_type_to_dlt(f.field_type) for f in created_tbl.schema
    }
    resource, _ = build_dlt_table_resource(
        table=tbl,
        defaults=IngestionDefaults(),
        chunk_fetcher=lambda _t, _w: [],
        initial_watermark=None,
        existing_column_types=existing_col_types,
    )
    assert resource.name == "mara"
