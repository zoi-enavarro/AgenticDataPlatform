"""Model catalog state tracker and 7-day bake logic for LLM upgrades."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ModelEntry:
    id: str
    family: str
    version_rank: float
    first_seen_in_eu_utc: str
    status: str = "pending_bake"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ModelEntry:
        return cls(
            id=data["id"],
            family=data["family"],
            version_rank=float(data["version_rank"]),
            first_seen_in_eu_utc=data["first_seen_in_eu_utc"],
            status=data.get("status", "pending_bake"),
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @property
    def first_seen_dt(self) -> datetime:
        dt = datetime.fromisoformat(self.first_seen_in_eu_utc)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt


class ModelCatalog:
    def __init__(
        self,
        config_path: Path | str,
        version: str = "1.0",
        active_models: Optional[Dict[str, str]] = None,
        discovered_models: Optional[List[ModelEntry]] = None,
    ) -> None:
        self.config_path = Path(config_path)
        self.version = version
        self.active_models: Dict[str, str] = active_models or {}
        self.discovered_models: List[ModelEntry] = discovered_models or []

    @classmethod
    def load(cls, config_path: Path | str) -> ModelCatalog:
        path = Path(config_path)
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        discovered = [ModelEntry.from_dict(m) for m in data.get("discovered_models", [])]
        return cls(
            config_path=path,
            version=data.get("version", "1.0"),
            active_models=dict(data.get("active_models", {})),
            discovered_models=discovered,
        )

    def save(self, target_path: Optional[Path | str] = None) -> None:
        path = Path(target_path) if target_path is not None else self.config_path
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self.version,
            "active_models": self.active_models,
            "discovered_models": [m.to_dict() for m in self.discovered_models],
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")

    def get_model(self, model_id: str) -> Optional[ModelEntry]:
        for model in self.discovered_models:
            if model.id == model_id:
                return model
        return None

    def record_discovered_model(
        self,
        model_id: str,
        family: str,
        version_rank: float,
        first_seen_in_eu_utc: Optional[str] = None,
        status: str = "pending_bake",
    ) -> ModelEntry:
        existing = self.get_model(model_id)
        if existing:
            return existing

        if first_seen_in_eu_utc is None:
            first_seen_in_eu_utc = datetime.now(timezone.utc).isoformat()

        entry = ModelEntry(
            id=model_id,
            family=family,
            version_rank=float(version_rank),
            first_seen_in_eu_utc=first_seen_in_eu_utc,
            status=status,
        )
        self.discovered_models.append(entry)
        return entry

    def get_eligible_upgrade(
        self,
        family: str,
        current_time_utc: Optional[datetime] = None,
    ) -> Optional[ModelEntry]:
        """
        Check if an upgrade is eligible for the specified family.
        Requirements:
        1. now - first_seen_in_eu_utc >= 7 days (168 hours).
        2. version_rank > current active model rank.
        Returns the eligible candidate with highest version_rank, or None.
        """
        if current_time_utc is None:
            current_time_utc = datetime.now(timezone.utc)
        elif current_time_utc.tzinfo is None:
            current_time_utc = current_time_utc.replace(tzinfo=timezone.utc)

        current_active_id = self.active_models.get(family)
        current_rank = 0.0
        if current_active_id:
            active_entry = self.get_model(current_active_id)
            if active_entry:
                current_rank = active_entry.version_rank

        candidates: List[ModelEntry] = []
        for model in self.discovered_models:
            if model.family != family:
                continue
            if model.version_rank <= current_rank:
                continue

            age_seconds = (current_time_utc - model.first_seen_dt).total_seconds()
            bake_threshold_seconds = 7 * 24 * 3600  # 168 hours

            if age_seconds >= bake_threshold_seconds:
                candidates.append(model)

        if not candidates:
            return None

        # Return candidate with the highest version_rank
        candidates.sort(key=lambda m: m.version_rank, reverse=True)
        return candidates[0]
