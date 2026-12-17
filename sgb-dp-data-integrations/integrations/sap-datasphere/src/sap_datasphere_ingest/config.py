"""Declarative YAML configuration loader and SAP HANA safety guardrail validators."""

from __future__ import annotations

import pathlib
import re
from datetime import date, datetime
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9_/]+$")
YYYYMMDD_RE = re.compile(r"^\d{8}$")

# Known high-volume SAP transactional tables that must never run unbounded full_refresh
PROTECTED_TRANSACTIONAL_TABLES = frozenset(
    {
        "acdoca",
        "bseg",
        "bkpf",
        "vbak",
        "vbap",
        "likp",
        "lips",
        "vbrk",
        "vbrp",
        "ekko",
        "ekpo",
        "mkpf",
        "mseg",
        "cdhdr",
        "cdpos",
    }
)


def parse_sap_date(val: str) -> date:
    """Parses a YYYYMMDD or YYYY-MM-DD date string into a Python date object."""
    cleaned = val.strip()
    if YYYYMMDD_RE.match(cleaned):
        return datetime.strptime(cleaned, "%Y%m%d").date()
    return date.fromisoformat(cleaned)


class CursorConfig(BaseModel):
    """Defines incremental watermark extraction and date-slicing rules for an SAP table."""

    strategy: Literal["sap_erdat_aedat", "single_date", "single_timestamp"] = Field(
        default="sap_erdat_aedat",
        description="Incremental predicate pushdown strategy.",
    )
    created_date_col: str | None = Field(
        default=None,
        description="SAP creation date column (e.g. erdat, ersda, cpudt) for sap_erdat_aedat strategy.",
    )
    changed_date_col: str | None = Field(
        default=None,
        description="SAP change date column (e.g. aedat, laeda) for sap_erdat_aedat strategy.",
    )
    cursor_col: str | None = Field(
        default=None,
        description="Single date or UTC timestamp column for single_date / single_timestamp strategy.",
    )
    start_date: str = Field(
        default="20240101",
        description="Initial watermark / backfill lower bound in YYYYMMDD or YYYY-MM-DD format.",
    )
    backfill_end_date: str | None = Field(
        default=None,
        description="Optional upper bound (YYYYMMDD or YYYY-MM-DD) for bounded historical backfills.",
    )
    batch_window_days: int = Field(
        default=30,
        ge=1,
        le=365,
        description="Maximum number of days queried per HANA SQL slice during initial/backfill loads.",
    )

    @field_validator("created_date_col", "changed_date_col", "cursor_col")
    @classmethod
    def validate_column_identifier(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not IDENTIFIER_RE.match(cleaned):
            raise ValueError(f"Invalid SAP column identifier: {value!r}")
        return cleaned

    @field_validator("start_date")
    @classmethod
    def validate_start_date(cls, value: str) -> str:
        parsed = parse_sap_date(value)
        if parsed.year < 1990:
            raise ValueError(
                f"start_date {value!r} is earlier than 1990-01-01; rejected to protect SAP HANA."
            )
        return parsed.strftime("%Y%m%d")

    @field_validator("backfill_end_date")
    @classmethod
    def validate_backfill_end_date(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        parsed = parse_sap_date(value)
        return parsed.strftime("%Y%m%d")

    @model_validator(mode="after")
    def validate_strategy_columns(self) -> CursorConfig:
        if self.strategy == "sap_erdat_aedat":
            if not self.created_date_col and not self.changed_date_col:
                raise ValueError(
                    "sap_erdat_aedat strategy requires at least one of created_date_col or changed_date_col."
                )
        else:
            if not self.cursor_col:
                raise ValueError(f"{self.strategy} strategy requires cursor_col.")

        if self.backfill_end_date is not None:
            start = parse_sap_date(self.start_date)
            end = parse_sap_date(self.backfill_end_date)
            if end < start:
                raise ValueError(
                    f"backfill_end_date ({self.backfill_end_date}) must be >= start_date ({self.start_date})."
                )
        return self


class ForeignKeyConfig(BaseModel):
    """Declarative BigQuery NOT ENFORCED foreign key constraint definition."""

    name: str
    columns: list[str]
    ref_table: str
    ref_columns: list[str]

    @field_validator("name", "ref_table")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not IDENTIFIER_RE.match(cleaned):
            raise ValueError(f"Invalid constraint or table identifier: {value!r}")
        return cleaned

    @field_validator("columns", "ref_columns")
    @classmethod
    def validate_cols(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("Foreign key column list cannot be empty.")
        normalized = [col.strip().lower() for col in value]
        for col in normalized:
            if not IDENTIFIER_RE.match(col):
                raise ValueError(f"Invalid column identifier in foreign key: {col!r}")
        return normalized


class IngestionDefaults(BaseModel):
    """Global defaults and HANA load protection guardrails."""

    target_dataset: str = Field(default="landing_sap")
    prelanding_dataset: str = Field(
        default="prelanding_sap",
        description="Dedicated EU BigQuery dataset for operational watermarks, run telemetry, and dlt staging.",
    )
    location: Literal["EU"] = Field(default="EU")
    connection_id: str = Field(default="eu.sgb-datasphere-bq-conn")
    materialize_data: bool = Field(
        default=False,
        description="Master gate: when False, no data is materialized into landing_sap; only Knowledge Catalog updates run.",
    )
    catalog_entry_group: str = Field(
        default="sap-datasphere-lpt-dm",
        description="Google Knowledge Catalog (Dataplex) EntryGroup ID for raw SAP Datasphere LPT_DM views.",
    )
    write_disposition: Literal["merge", "append", "replace"] = Field(default="merge")
    load_mode: Literal["incremental", "backfill", "full_refresh"] = Field(default="incremental")
    chunk_size: int = Field(default=50000, ge=1000, le=250000)
    max_parallel_tables: int = Field(
        default=1,
        ge=1,
        le=2,
        description="Hard cap on concurrent HANA table extractions (max 2) to prevent HANA overload.",
    )
    throttle_sleep_seconds: float = Field(default=2.0, ge=0.0, le=60.0)
    statement_timeout_seconds: int = Field(default=600, ge=30, le=3600)
    lookback_days: int = Field(default=1, ge=0, le=14)
    max_full_refresh_rows: int = Field(default=500000, ge=1000, le=5000000)
    register_in_knowledge_catalog: bool = Field(default=True)

    @field_validator("target_dataset")
    @classmethod
    def validate_target_dataset(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned != "landing_sap":
            raise ValueError(
                f"target_dataset must be 'landing_sap' for Cortex v7 compatibility, got {value!r}."
            )
        return cleaned


class TableConfig(BaseModel):
    """Declarative configuration for a single SAP Datasphere LPT_DM view or table."""

    name: str
    enabled: bool = False
    register_in_knowledge_catalog: bool = True
    source_schema: str = "LPT_DM"
    source_table: str
    description: str = ""
    domain: str = "general"
    sap_module: str = "sap_core"
    is_transactional: bool = False
    primary_key: list[str]
    foreign_keys: list[ForeignKeyConfig] = Field(default_factory=list)
    load_mode: Literal["incremental", "backfill", "full_refresh"] | None = None
    write_disposition: Literal["merge", "append", "replace"] | None = None
    cursor: CursorConfig | None = None
    columns: Literal["*"] | list[str] = "*"

    @field_validator("name")
    @classmethod
    def validate_table_name(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not IDENTIFIER_RE.match(cleaned):
            raise ValueError(f"Invalid target table name: {value!r}")
        return cleaned

    @field_validator("source_schema", "source_table")
    @classmethod
    def validate_source_identifier(cls, value: str) -> str:
        cleaned = value.strip()
        if not IDENTIFIER_RE.match(cleaned):
            raise ValueError(f"Invalid SAP source identifier: {value!r}")
        return cleaned

    @field_validator("primary_key")
    @classmethod
    def validate_primary_key(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("primary_key must contain at least one SAP key column.")
        normalized = [col.strip().lower() for col in value]
        for col in normalized:
            if not IDENTIFIER_RE.match(col):
                raise ValueError(f"Invalid primary key column: {col!r}")
        return normalized

    @field_validator("columns")
    @classmethod
    def validate_columns(cls, value: Literal["*"] | list[str]) -> Literal["*"] | list[str]:
        if value == "*":
            return "*"
        if not value:
            raise ValueError("columns must be '*' or a non-empty list of column names.")
        normalized = [col.strip() for col in value]
        for col in normalized:
            if not IDENTIFIER_RE.match(col):
                raise ValueError(f"Invalid column name: {col!r}")
        return normalized

    @model_validator(mode="after")
    def validate_hana_protection_rules(self) -> TableConfig:
        effective_mode = self.load_mode or "incremental"
        is_protected_tx = self.is_transactional or (self.name in PROTECTED_TRANSACTIONAL_TABLES)

        if effective_mode in ("incremental", "backfill") and self.cursor is None:
            raise ValueError(
                f"Table {self.name!r} uses load_mode={effective_mode!r} and must define a 'cursor' block."
            )

        if effective_mode == "full_refresh" and is_protected_tx:
            raise ValueError(
                f"Table {self.name!r} is a transactional table and cannot use load_mode='full_refresh' "
                "to protect SAP HANA from unbounded table scans. Configure 'incremental' or 'backfill' with a cursor."
            )

        if is_protected_tx and self.cursor and self.cursor.batch_window_days > 90:
            raise ValueError(
                f"Transactional table {self.name!r} has batch_window_days={self.cursor.batch_window_days}, "
                "which exceeds the 90-day HANA safety limit for transactional tables."
            )
        return self


class IngestionManifest(BaseModel):
    """Top-level manifest parsed from config/sap_datasphere_tables.yaml."""

    version: str = "1.0"
    defaults: IngestionDefaults = Field(default_factory=IngestionDefaults)
    tables: list[TableConfig]

    @model_validator(mode="after")
    def validate_unique_table_names(self) -> IngestionManifest:
        seen: set[str] = set()
        for tbl in self.tables:
            if tbl.name in seen:
                raise ValueError(f"Duplicate table name {tbl.name!r} in manifest.")
            seen.add(tbl.name)
            if tbl.load_mode is None:
                tbl.load_mode = self.defaults.load_mode
            if tbl.write_disposition is None:
                tbl.write_disposition = self.defaults.write_disposition
        return self

    def get_selected_tables(self, table_filter: list[str] | None = None) -> list[TableConfig]:
        """Returns enabled tables for materialization, or the subset requested via CLI --tables."""
        if table_filter:
            requested = {t.strip().lower() for t in table_filter if t.strip()}
            known = {t.name for t in self.tables}
            unknown = requested - known
            if unknown:
                raise ValueError(f"Requested table(s) not found in manifest: {sorted(unknown)}")
            return [t for t in self.tables if t.name in requested]
        return [t for t in self.tables if t.enabled]

    def get_catalog_tables(self, table_filter: list[str] | None = None) -> list[TableConfig]:
        """Returns tables configured for Google Knowledge Catalog registration (even when enabled=False)."""
        if table_filter:
            return self.get_selected_tables(table_filter)
        return [t for t in self.tables if t.register_in_knowledge_catalog]


def load_manifest(path: str | pathlib.Path) -> IngestionManifest:
    """Loads and validates the YAML ingestion manifest."""
    config_path = pathlib.Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"SAP Datasphere ingestion manifest not found: {config_path}")
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Manifest {config_path} must contain a top-level YAML mapping.")  # noqa: TRY004
    return IngestionManifest.model_validate(raw)
