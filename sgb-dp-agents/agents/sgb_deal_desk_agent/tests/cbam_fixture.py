"""A frozen copy of the Commission's CBAM default values, used ONLY as test data. The agent never reads this file:
at runtime the values come live from the Commission, or from the last successful live read kept in the store."""

from pathlib import Path

import yaml

PATH = Path(__file__).parent / "fixtures" / "cbam_defaults.yaml"


def load() -> dict:
    return yaml.safe_load(PATH.read_text(encoding="utf-8"))
