"""Tier 2 completions offload to Cloud Storage (ADR-011 section 4)."""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

_logger = logging.getLogger("sgb_agent_monitoring.completions")


class CompletionsOffloader:
    """Writes full turn payloads to GCS for offline eval; enabled by default in dev."""

    def __init__(
        self,
        *,
        bucket_name: str,
        environment: str,
        enabled: bool | None = None,
        gcs_client: Any = None,
    ) -> None:
        self._bucket_name = bucket_name
        self._environment = environment
        self._gcs_client = gcs_client

        if enabled is not None:
            self._enabled = enabled
        else:
            env_override = os.getenv("SGB_COMPLETIONS_ENABLED")
            if env_override is not None:
                self._enabled = env_override.strip().lower() in ("true", "1", "yes")
            else:
                self._enabled = environment == "dev"

    def offload(self, trace_id: str, payload: dict[str, Any]) -> None:
        if not self._enabled or self._gcs_client is None:
            return
        try:
            bucket = self._gcs_client.bucket(self._bucket_name)
            dt = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            blob = bucket.blob(f"agent_completions/dt={dt}/turn_{trace_id}.json")
            body = {"trace_id": trace_id, **payload}
            blob.upload_from_string(json.dumps(body) + "\n", content_type="application/json")
        except Exception:  # noqa: BLE001 - offload must never break a user turn
            _logger.warning("sgb_agent_monitoring: completions offload failed", exc_info=True)
