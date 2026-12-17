"""Reads the RFQ workbook (pilot: a local copy). Later this module reads the same rows from BigQuery.

The rest of the agent only sees a list of plain dicts, so swapping the source changes nothing else.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path

import yaml

from ._http import SourceError

_RFQ_PATH = Path(__file__).resolve().parents[1] / "knowledge" / "rfq.yaml"
# Made-up workbook in the real layout (tests/eval/make_rfq_sample.py); not part of the deployed image.
SAMPLE_WORKBOOK = Path(__file__).resolve().parents[2] / "tests" / "eval" / "rfq_sample.xlsx"


def load_rfq_config(path: Path = _RFQ_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _norm(text) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def resolve_rfq(cfg: dict, text) -> tuple[str, dict] | None:
    """(ID, config) of the RFQ the buyer named, by its ID or by one of its aliases; case and spacing do not matter."""
    wanted = _norm(text).casefold()
    for key, rfq in cfg["rfqs"].items():
        if wanted in {_norm(name).casefold() for name in [key, *rfq.get("aliases", [])]}:
            return key, rfq
    return None


def _number(value):
    """A cell as a float, or None for blanks and text such as 'TBD'. Decimal commas in text cells are accepted."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.strip().replace(" ", "")
        if re.fullmatch(r"-?\d+(,\d+)?", cleaned):
            return float(cleaned.replace(",", "."))
        if re.fullmatch(r"-?\d+(\.\d+)?", cleaned):
            return float(cleaned)
    return None


def _map_columns(header: list, columns: dict) -> dict[str, int]:
    heads = [_norm(h) for h in header]
    found: dict[str, int] = {}
    missing = []
    for field, wanted in columns.items():
        wanted_norm = _norm(wanted)
        index = next((i for i, h in enumerate(heads) if h == wanted_norm), None)
        if index is None:
            index = next((i for i, h in enumerate(heads) if h.startswith(wanted_norm)), None)
        if index is None:
            missing.append(wanted)
        else:
            found[field] = index
    if missing:
        raise SourceError(f"RFQ workbook: column(s) not found in the header row: {', '.join(missing)}")
    return found


_NUMERIC = {"first_offer", "cbam_included", "price", "allocated"}


def _download(uri: str) -> Path:
    """A gs://bucket/object workbook copied to a temporary file (the deployed agent reads it from Cloud Storage)."""
    bucket, _, blob = uri[len("gs://"):].partition("/")
    if not bucket or not blob:
        raise SourceError(f"RFQ workbook: {uri!r} is not a gs://bucket/object path")
    target = Path(tempfile.mkdtemp(prefix="rfq_")) / (Path(blob).name or "rfq.xlsx")
    try:
        from .history_store import _gcs_client

        _gcs_client().bucket(bucket).blob(blob).download_to_filename(str(target))
    except Exception as exc:  # any storage failure means the source is not readable
        shutil.rmtree(target.parent, ignore_errors=True)
        raise SourceError(f"RFQ workbook cannot be read from {uri}: {exc}") from exc
    return target


def read_rows(path: str | Path, cfg: dict | None = None) -> list[dict]:
    """All data rows of the configured sheet as dicts with the field names from rfq.yaml.

    `path` is a local file or a gs://bucket/object path; a bucket file is copied to a temporary file for the read.
    """
    text = str(path)
    if text.startswith("gs://"):
        local = _download(text)
        try:
            return _read_local(local, cfg)
        finally:
            shutil.rmtree(local.parent, ignore_errors=True)
    return _read_local(Path(path), cfg)


def _read_local(path: Path, cfg: dict | None) -> list[dict]:
    import openpyxl

    cfg = cfg or load_rfq_config()
    source = cfg["source"]
    if not path.is_file():
        raise SourceError(f"RFQ workbook not found: {path}")
    try:
        workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises several types for broken files
        raise SourceError(f"RFQ workbook cannot be opened: {exc}") from exc
    try:
        if source["sheet"] not in workbook.sheetnames:
            raise SourceError(f"RFQ workbook: sheet {source['sheet']!r} not found")
        sheet = workbook[source["sheet"]]
        iterator = sheet.iter_rows(values_only=True)
        header = None
        for number, values in enumerate(iterator, start=1):
            if number == int(source["header_row"]):
                header = list(values)
                break
        if header is None:
            raise SourceError(f"RFQ workbook: the sheet has fewer than {source['header_row']} rows")
        index = _map_columns(header, cfg["columns"])
        rows = []
        for values in iterator:
            row = {}
            for field, i in index.items():
                value = values[i] if i < len(values) else None
                row[field] = _number(value) if field in _NUMERIC else (_norm(value) or None)
            if row.get("period") and row.get("supplier"):
                rows.append(row)
        return rows
    finally:
        workbook.close()


def configured_path(cfg: dict | None = None) -> str:
    """The workbook path (local file or gs:// object) from the environment variable named in rfq.yaml. Raises SourceError when it is not set."""
    cfg = cfg or load_rfq_config()
    env = cfg["source"]["file_env"]
    value = os.environ.get(env, "").strip()
    local = os.environ.get("ADK_LOCAL_DEV", "").strip() == "1"
    in_pipeline = bool(os.environ.get("TF_BUILD"))  # set by Azure Pipelines
    if local and (not value or in_pipeline) and SAMPLE_WORKBOOK.is_file():
        # The made-up sample workbook for the pipeline's eval (always, even though deploy/<env>.env names the real
        # file) and for `adk web` on a laptop without the real file. The deployed agent never sets ADK_LOCAL_DEV, so
        # it always reads the real workbook.
        return str(SAMPLE_WORKBOOK)
    if not value:
        raise SourceError(f"RFQ data source is not configured: set {env} to the path of the RFQ workbook")
    return value
