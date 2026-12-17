"""Vertex AI EU Model Scanner with regex filtering."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import re
from typing import Any, Dict, List, Optional, Tuple
import urllib.error
import urllib.request

from scripts.model_catalog import ModelCatalog, ModelEntry

MODEL_PATTERN = re.compile(r"^gemini-(\d+(?:\.\d+)?)-(flash|pro)$")
EU_ENDPOINT = "https://aiplatform.eu.rep.googleapis.com/v1beta1/projects/{project}/locations/eu/publishers/google/models"


@dataclass
class ScanResult:
    newly_discovered: List[str] = field(default_factory=list)
    existing_pending: List[str] = field(default_factory=list)
    eligible_upgrades: List[ModelEntry] = field(default_factory=list)


def parse_model_id(model_id: str) -> Optional[Tuple[str, float]]:
    """
    Parse model ID using MODEL_PATTERN.
    Returns (family, version_rank) if matching, or None if experimental / unsupported.
    Example:
        'gemini-3.8-flash' -> ('flash', 3.8)
        'gemini-3.5-pro' -> ('pro', 3.5)
        'gemini-2.0-flash-exp' -> None
        'claude-3-sonnet' -> None
    """
    # Vertex AI models sometimes come with resource path prefixes like 'publishers/google/models/gemini-2.5-flash'
    # Extract only the base name if a path is provided
    clean_id = model_id.split("/")[-1]
    match = MODEL_PATTERN.match(clean_id)
    if not match:
        return None

    version_str, family = match.group(1), match.group(2)
    try:
        version_rank = float(version_str)
    except ValueError:
        return None

    return family, version_rank


def _fetch_json(url: str, headers: Dict[str, str]) -> Dict[str, Any]:
    """Fetch JSON from a URL with specified headers."""
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req) as resp:
        data = resp.read().decode("utf-8")
        return json.loads(data)


def scan_eu_models(
    project_id: str,
    auth_token: str,
    catalog: ModelCatalog,
    now: Optional[datetime] = None,
) -> ScanResult:
    """
    Scans Vertex AI EU models endpoint, registers newly discovered models into the catalog,
    and identifies eligible upgrades whose 7-day bake period has elapsed.
    """
    if now is None:
        now = datetime.now(timezone.utc)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    endpoint = EU_ENDPOINT.format(project=project_id)
    headers = {
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json",
    }

    payload = _fetch_json(endpoint, headers)
    models_list = payload.get("models", [])

    result = ScanResult()
    now_iso = now.isoformat()

    for item in models_list:
        raw_name = item.get("name", "")
        # The model ID might be in 'name' or 'modelId' or the last part of resource name
        model_id = raw_name.split("/")[-1] if raw_name else item.get("modelId", "")
        if not model_id:
            continue

        parsed = parse_model_id(model_id)
        if parsed is None:
            continue

        family, version_rank = parsed
        existing_model = catalog.get_model(model_id)

        if existing_model is None:
            catalog.record_discovered_model(
                model_id=model_id,
                family=family,
                version_rank=version_rank,
                first_seen_in_eu_utc=now_iso,
                status="pending_bake",
            )
            result.newly_discovered.append(model_id)
        else:
            if existing_model.status == "pending_bake":
                result.existing_pending.append(model_id)

    # Check eligible upgrades across recognized families ('flash', 'pro')
    for family in ("flash", "pro"):
        eligible = catalog.get_eligible_upgrade(family, current_time_utc=now)
        if eligible:
            result.eligible_upgrades.append(eligible)

    return result
