"""Make the agent package importable without running its __init__, so rule tests need no ADK."""

from __future__ import annotations

import sys
import types
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_PACKAGE = "sgb_weld_inspection_agent"

if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

if _PACKAGE not in sys.modules:
    pkg = types.ModuleType(_PACKAGE)
    pkg.__path__ = [str(_ROOT / _PACKAGE)]
    sys.modules[_PACKAGE] = pkg
