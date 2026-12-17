"""Make the agent package importable without running its __init__, so rule tests need no ADK."""

from __future__ import annotations

import os
import sys
import types
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_PACKAGE = "sgb_deal_desk_agent"

if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

if _PACKAGE not in sys.modules:
    pkg = types.ModuleType(_PACKAGE)
    pkg.__path__ = [str(_ROOT / _PACKAGE)]
    sys.modules[_PACKAGE] = pkg

# Unit tests must never emit feedback events to Cloud Logging, whatever the local .env says.
os.environ["SGB_FEEDBACK_DISABLED"] = "true"
os.environ.pop("SGB_STORE_BUCKET", None)
os.environ.setdefault("SGB_FEEDBACK_SALT", "local-test-salt")


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    """Every test keeps its data in its own folder and never touches a real bucket or another test's history."""
    monkeypatch.setenv("SGB_HISTORY_DIR", str(tmp_path / "store"))
    monkeypatch.delenv("SGB_STORE_BUCKET", raising=False)
