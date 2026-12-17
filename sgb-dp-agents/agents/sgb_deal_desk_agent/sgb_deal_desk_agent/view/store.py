"""Where chart images go and which URL the client uses to fetch them.

Local runs write PNG files to a folder and use relative URLs, which is what the local preview page needs. The
deployed A2A agent has no web folder the buyer's browser can reach (Cloud Run is only open to Gemini Enterprise), so
its charts travel inside the message as data URLs. Whether Gemini Enterprise renders data URLs is to be tested; if it
does not, a short-lived signed Cloud Storage link is the next store to write.
"""

from __future__ import annotations

import base64
import os
import re
import tempfile
from pathlib import Path

ENV_STORE = "SGB_CHART_STORE"  # "data_url" (deployed A2A agent) or "local" (default: a folder, for the preview page)


class LocalChartStore:
    def __init__(self, directory: str | Path, url_prefix: str = "charts/"):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.url_prefix = url_prefix
        self.saved: list[str] = []

    def save(self, name: str, png: bytes) -> str:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_") or "chart"
        (self.directory / f"{safe}.png").write_bytes(png)
        self.saved.append(safe)
        return f"{self.url_prefix}{safe}.png"


class DataUrlChartStore:
    """Returns each chart as a data URL, so the message carries its own images."""

    def __init__(self):
        self.saved: list[str] = []

    def save(self, name: str, png: bytes) -> str:
        self.saved.append(name)
        return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def chart_store_from_env(base: str | Path | None = None):
    """The store the environment asks for: SGB_CHART_STORE=data_url, otherwise a local folder under `base`."""
    if os.environ.get(ENV_STORE, "").strip().lower() == "data_url":
        return DataUrlChartStore()
    folder = Path(base) if base else Path(tempfile.gettempdir()) / "deal_desk_view"
    return LocalChartStore(folder / "charts")
