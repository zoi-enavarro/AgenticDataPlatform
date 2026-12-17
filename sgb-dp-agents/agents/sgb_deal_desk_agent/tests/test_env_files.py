"""The pipeline's deploy step refuses an agent whose deploy/<env>.env lacks a key that .env.example has."""

import re
from pathlib import Path

import pytest

AGENT = Path(__file__).resolve().parents[1]
_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=", re.M)


def _keys(path: Path) -> set[str]:
    return set(_KEY.findall(path.read_text(encoding="utf-8")))


@pytest.mark.parametrize("env", ["dev", "prod"])
def test_every_env_example_key_is_in_the_deploy_env_file(env):
    missing = _keys(AGENT / ".env.example") - _keys(AGENT / "deploy" / f"{env}.env")
    assert not missing, f"deploy/{env}.env is missing {sorted(missing)}"


@pytest.mark.parametrize("env", ["dev", "prod"])
def test_the_feedback_salt_is_never_committed(env):
    text = (AGENT / "deploy" / f"{env}.env").read_text(encoding="utf-8")
    assert re.search(r"^SGB_FEEDBACK_SALT=\s*$", text, re.M), "the salt must stay empty in git (the pipeline injects it)"
