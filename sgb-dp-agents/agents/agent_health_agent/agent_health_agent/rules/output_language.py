"""Which language the agent answers in. Code decides; the prompt never does."""

from __future__ import annotations

from pathlib import Path

import yaml

_LANGUAGES_PATH = Path(__file__).resolve().parents[1] / "knowledge" / "output_languages.yaml"


def load_languages(path: Path = _LANGUAGES_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def output_language(requested: str | None, config: dict | None = None) -> str:
    """Return a supported two-letter language code, or the default."""
    config = config or load_languages()
    code = (requested or "").strip().lower()[:2]
    return code if code in config["supported"] else config["default"]
