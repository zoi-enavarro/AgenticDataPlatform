"""CLI entrypoint for the Git-governed dlt SAP Datasphere (LPT_DM) to BigQuery landing_sap service."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from datetime import date

from google.cloud import bigquery

from sap_datasphere_ingest.catalog_registrar import KnowledgeCatalogRegistrar
from sap_datasphere_ingest.config import load_manifest, parse_sap_date
from sap_datasphere_ingest.dlt_pipeline import run_tables_ingestion
from sap_datasphere_ingest.observability import emit_structured_log
from sap_datasphere_ingest.query_builder import (
    build_hana_select_sql,
    compute_date_windows,
    wrap_external_query,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sap-datasphere-ingest",
        description=(
            "Git-configured dlthub (dlt) incremental SAP Datasphere (LPT_DM) to BigQuery "
            "landing_sap (EU) service with Knowledge Catalog-first registration."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    for cmd_name, help_text in (
        ("sync-catalog", "Register raw LPT_DM schemas, DDIC descriptions, PK/FKs, and Aspects in Knowledge Catalog without materializing data"),
        ("dry-run", "Validate manifest and print HANA-safe pushdown SQL windows without executing"),
        ("run", "Execute incremental/backfill dlt ingestion into landing_sap (EU) when materialize_data=True"),
    ):
        sub = subparsers.add_parser(cmd_name, help=help_text)
        sub.add_argument(
            "--config",
            type=pathlib.Path,
            default=pathlib.Path(
                os.environ.get(
                    "SAP_DATASPHERE_CONFIG_PATH",
                    "config/sap_datasphere_tables.yaml",
                )
            ),
            help="Path to declarative sap_datasphere_tables.yaml manifest",
        )
        sub.add_argument(
            "--project-id",
            type=str,
            default=os.environ.get("GCP_PROJECT_ID", "ssg-prj-data-dev"),
            help="Target GCP project ID (default: ssg-prj-data-dev)",
        )
        sub.add_argument(
            "--tables",
            type=str,
            default=os.environ.get("SAP_DATASPHERE_TABLES", ""),
            help="Optional comma-separated list of table names to process",
        )
        if cmd_name == "sync-catalog":
            sub.add_argument(
                "--discover-live-schema",
                action=argparse.BooleanOptionalAction,
                default=True,
                help="Query SYS.VIEW_COLUMNS in SAP Datasphere LPT_DM over EXTERNAL_QUERY during catalog sync (default: True)",
            )
        if cmd_name == "run":
            sub.add_argument(
                "--skip-catalog",
                action="store_true",
                default=False,
                help="Skip post-load Google Knowledge Catalog metadata registration",
            )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    manifest = load_manifest(args.config)
    table_filter = [t.strip() for t in args.tables.split(",") if t.strip()] if args.tables else None

    if args.command == "dry-run":
        catalog_tables = manifest.get_catalog_tables(table_filter)
        plan_output = []
        for tbl in catalog_tables:
            mode = tbl.load_mode or manifest.defaults.load_mode
            if mode == "full_refresh" or tbl.cursor is None:
                hana_sql = build_hana_select_sql(tbl)
                ext_sql = wrap_external_query(
                    project_id=args.project_id,
                    connection_id=manifest.defaults.connection_id,
                    hana_sql=hana_sql,
                )
                plan_output.append(
                    {
                        "table": tbl.name,
                        "source_view": f"{tbl.source_schema}.{tbl.source_table}",
                        "materialize_enabled": bool(manifest.defaults.materialize_data and tbl.enabled),
                        "register_in_knowledge_catalog": tbl.register_in_knowledge_catalog,
                        "load_mode": mode,
                        "write_disposition": tbl.write_disposition or manifest.defaults.write_disposition,
                        "primary_key": tbl.primary_key,
                        "windows": 1,
                        "sample_external_query": ext_sql,
                    }
                )
            else:
                end_dt = (
                    parse_sap_date(tbl.cursor.backfill_end_date)
                    if tbl.cursor.backfill_end_date
                    else date.today()
                )
                windows = compute_date_windows(
                    watermark_yyyymmdd=tbl.cursor.start_date,
                    end_date=end_dt,
                    batch_window_days=tbl.cursor.batch_window_days,
                    lookback_days=manifest.defaults.lookback_days,
                )
                first_hana_sql = build_hana_select_sql(tbl, window=windows[0])
                ext_sql = wrap_external_query(
                    project_id=args.project_id,
                    connection_id=manifest.defaults.connection_id,
                    hana_sql=first_hana_sql,
                )
                plan_output.append(
                    {
                        "table": tbl.name,
                        "source_view": f"{tbl.source_schema}.{tbl.source_table}",
                        "materialize_enabled": bool(manifest.defaults.materialize_data and tbl.enabled),
                        "register_in_knowledge_catalog": tbl.register_in_knowledge_catalog,
                        "load_mode": mode,
                        "write_disposition": tbl.write_disposition or manifest.defaults.write_disposition,
                        "primary_key": tbl.primary_key,
                        "batch_window_days": tbl.cursor.batch_window_days,
                        "windows_count": len(windows),
                        "first_window": {
                            "start": windows[0].start_yyyymmdd,
                            "end": windows[0].end_yyyymmdd,
                        },
                        "sample_external_query": ext_sql,
                    }
                )
        sys.stdout.write(
            json.dumps(
                {
                    "materialize_data_gate": manifest.defaults.materialize_data,
                    "connection_id": manifest.defaults.connection_id,
                    "dry_run_plan": plan_output,
                },
                indent=2,
            )
            + "\n"
        )
        return 0

    bq_client = bigquery.Client(project=args.project_id, location=manifest.defaults.location)
    registrar = KnowledgeCatalogRegistrar(
        bq_client=bq_client,
        project_id=args.project_id,
        defaults=manifest.defaults,
    )

    if args.command == "sync-catalog":
        catalog_tables = manifest.get_catalog_tables(table_filter)
        for tbl in catalog_tables:
            registrar.register_table(
                tbl,
                discover_live_schema=bool(getattr(args, "discover_live_schema", False)),
            )
        return 0

    # args.command == "run"
    if not manifest.defaults.materialize_data:
        emit_structured_log(
            "sap_ingestion_materialization_disabled",
            severity="INFO",
            message=(
                "defaults.materialize_data is False; skipping landing_sap data materialization "
                "and executing Knowledge Catalog registration only."
            ),
            project_id=args.project_id,
        )
        for tbl in manifest.get_catalog_tables(table_filter):
            registrar.register_table(tbl)
        return 0

    selected_tables = manifest.get_selected_tables(table_filter)
    metrics_list = run_tables_ingestion(
        project_id=args.project_id,
        defaults=manifest.defaults,
        tables=selected_tables,
        bq_client=bq_client,
    )

    failed = [m for m in metrics_list if m.status == "FAILED"]
    if manifest.defaults.register_in_knowledge_catalog and not args.skip_catalog:
        metrics_by_table = {m.table_name: m for m in metrics_list}
        for tbl in selected_tables:
            m = metrics_by_table.get(tbl.name)
            if m and m.status != "FAILED":
                registrar.register_table(tbl, m)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
