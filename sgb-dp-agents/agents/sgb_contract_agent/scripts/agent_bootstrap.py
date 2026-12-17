"""Register sgb_contract_agent/ as importable package sgb_contract_agent."""

from __future__ import annotations

import sys
import types
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_AGENT_DIR = _REPO_ROOT / "sgb_contract_agent"


def register_agent_package() -> None:
    """Expose hyphenated agent directory under the legacy module name."""
    if "sgb_contract_agent" in sys.modules:
        return
    pkg = types.ModuleType("sgb_contract_agent")
    pkg.__path__ = [str(_AGENT_DIR)]
    pkg.__package__ = "sgb_contract_agent"
    sys.modules["sgb_contract_agent"] = pkg
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))


def agent_dir() -> Path:
    return _AGENT_DIR
