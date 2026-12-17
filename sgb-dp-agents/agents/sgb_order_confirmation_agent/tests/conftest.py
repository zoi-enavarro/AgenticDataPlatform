"""Pytest bootstrap for sgb_order_confirmation_agent tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]

if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

# Unit tests must never emit feedback events to Cloud Logging, whatever the local .env says.
os.environ["SGB_FEEDBACK_DISABLED"] = "true"
os.environ.setdefault("SGB_FEEDBACK_SALT", "local-test-salt")
# Unit tests must never write reports to a real GCS bucket from a developer machine or CI.
os.environ["GCS_BUCKET"] = ""
