"""Keeps data between runs: weekly values of sources that publish only their newest value, and the last good read of
reference tables. Nothing the agent shows is stored in the repository; this is the only place data accumulates.

Two backends, chosen by environment variable:
- SGB_STORE_BUCKET=<bucket>: Cloud Storage, object `deal_desk_store/<name>.json`. This is the production backend. A
  deployed engine has no persistent disk, so without it the history would restart empty after every redeploy.
- otherwise local files under SGB_HISTORY_DIR (default: the system temp folder), for laptops and tests.

The daily collector (`python -m sgb_deal_desk_agent.collector`) writes to the same store, so the history keeps growing
even when nobody talks to the agent.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path

from sgb_agent_auth import is_adk_local_dev

logger = logging.getLogger("sgb_deal_desk")

ENV = "SGB_HISTORY_DIR"
ENV_BUCKET = "SGB_STORE_BUCKET"
PREFIX = "deal_desk_store/"


def _gcs_client_local():
    """Laptop (ADK_LOCAL_DEV=1) and the scheduled collector: the credentials of whoever runs the code."""
    from google.cloud import storage

    return storage.Client()


def _gcs_client_ge():
    """Deployed engine: Cloud Storage is reached with the engine's own Agent Identity (ADR-010 §10).

    The engine reads the RFQ workbook and keeps its store in its own bucket. Access is granted to the per-engine
    principal in infra/ (Terraform), so no user needs a binding on the bucket and no service account reads data.
    """
    from google.cloud import storage

    return storage.Client(project=os.environ.get("GOOGLE_CLOUD_PROJECT"))


# One path or the other, chosen once at import time, never mixed inside a function. Tests replace `_gcs_client`.
_gcs_client = _gcs_client_local if is_adk_local_dev() else _gcs_client_ge


def _local_path(name: str) -> Path:
    base = Path(os.environ.get(ENV) or Path(tempfile.gettempdir()) / "deal_desk_history")
    return base / f"{name}.json"


def backend() -> str:
    """'gcs:<bucket>' or 'local:<folder>', so a run can say where it keeps its data."""
    bucket = os.environ.get(ENV_BUCKET, "").strip()
    return f"gcs:{bucket}" if bucket else f"local:{_local_path('x').parent}"


def _read(name: str) -> str | None:
    bucket = os.environ.get(ENV_BUCKET, "").strip()
    if bucket:
        try:
            blob = _gcs_client().bucket(bucket).blob(f"{PREFIX}{name}.json")
            return blob.download_as_text() if blob.exists() else None
        except Exception as exc:  # any storage failure is an I/O problem for the caller
            raise OSError(f"store: could not read {name} from gs://{bucket}: {exc}") from exc
    try:
        return _local_path(name).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def _write(name: str, text: str) -> None:
    bucket = os.environ.get(ENV_BUCKET, "").strip()
    if bucket:
        try:
            _gcs_client().bucket(bucket).blob(f"{PREFIX}{name}.json").upload_from_string(text, content_type="application/json")
        except Exception as exc:
            raise OSError(f"store: could not write {name} to gs://{bucket}: {exc}") from exc
        return
    target = _local_path(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(target)


def load_json(name: str):
    """The stored JSON value, or None when there is none or it cannot be read (a broken store must not stop an answer)."""
    try:
        text = _read(name)
        return None if text is None else json.loads(text)
    except (OSError, ValueError) as exc:
        logger.warning("store: %s unreadable: %s", name, exc)
        return None


def save_json(name: str, value) -> None:
    """Write a JSON value. Raises OSError when the store cannot be written; callers treat that as a warning."""
    _write(name, json.dumps(value, indent=1))


def load(name: str) -> list[dict]:
    data = load_json(name)
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def save(name: str, records: list[dict], key: str = "date") -> None:
    """Merge `records` into the stored list by `key` (newer wins) and write it back."""
    merged = {r[key]: r for r in load(name) if key in r}
    merged.update({r[key]: r for r in records if key in r})
    save_json(name, [merged[k] for k in sorted(merged)])
