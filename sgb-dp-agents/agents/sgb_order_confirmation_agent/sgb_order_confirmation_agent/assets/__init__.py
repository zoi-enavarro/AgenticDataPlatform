"""Static files shipped with the agent package."""

from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

LOGO_PNG = Path(__file__).with_name("sgb_smit_logo.png")
LOGO_ASPECT = 255 / 66


@lru_cache(maxsize=1)
def logo_data_uri() -> str:
    return "data:image/png;base64," + base64.b64encode(LOGO_PNG.read_bytes()).decode("ascii")
