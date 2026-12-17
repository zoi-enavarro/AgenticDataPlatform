"""Behavioral tests for Vertex AI FinOps billing attribution labels and env parity."""

from __future__ import annotations

import asyncio
import importlib
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import sgb_weld_inspection_agent.agent as agent_mod

_AGENT_ROOT = Path(__file__).resolve().parents[1]
_ENV_EXAMPLE = _AGENT_ROOT / ".env.example"
_DEV_ENV = _AGENT_ROOT / "deploy" / "dev.env"
_PROD_ENV = _AGENT_ROOT / "deploy" / "prod.env"

_CLEAR_ENV_KEYS = (
    "ADK_LOCAL_DEV",
    "AGENT_VERSION",
    "ENVIRONMENT",
    "GOOGLE_CLOUD_PROJECT",
    "SGB_AGENT_NAME",
    "SGB_COST_CENTER",
    "SGB_ENV",
    "SGB_FEEDBACK_DISABLED",
    "SGB_FEEDBACK_SALT",
    "SGB_TEAM",
    "SGB_WORKLOAD",
)


def _parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        values[key.strip()] = val.strip()
    return values


@pytest.fixture
def reload_agent_with_env(monkeypatch: pytest.MonkeyPatch):
    saved_env = os.environ.copy()

    def _reload(env_values: dict[str, str]):
        for key in _CLEAR_ENV_KEYS:
            monkeypatch.setenv(key, "")
            monkeypatch.delenv(key, raising=False)
        for key, val in env_values.items():
            monkeypatch.setenv(key, val)
        return importlib.reload(agent_mod)

    yield _reload
    monkeypatch.undo()
    os.environ.clear()
    os.environ.update(saved_env)
    if (
        os.environ.get("SGB_FEEDBACK_DISABLED")
        or os.environ.get("SGB_FEEDBACK_SALT")
        or (Path.cwd() / ".env.example").is_file()
    ):
        importlib.reload(agent_mod)


def test_env_files_have_finops_keys_and_deploy_parity():
    example = _parse_env_file(_ENV_EXAMPLE)
    dev = _parse_env_file(_DEV_ENV)
    prod = _parse_env_file(_PROD_ENV)

    missing_in_dev = sorted(set(example) - set(dev))
    missing_in_prod = sorted(set(example) - set(prod))
    assert not missing_in_dev, f"deploy/dev.env missing keys from .env.example: {missing_in_dev}"
    assert not missing_in_prod, f"deploy/prod.env missing keys from .env.example: {missing_in_prod}"

    assert "ADK_LOCAL_DEV" not in example
    assert "ADK_LOCAL_DEV" not in dev
    assert "ADK_LOCAL_DEV" not in prod

    assert dev["SGB_FEEDBACK_SALT"] == ""
    assert prod["SGB_FEEDBACK_SALT"] == ""

    assert dev["SGB_WORKLOAD"] == "development"
    assert prod["SGB_WORKLOAD"] == "production"
    assert dev["SGB_TEAM"] == "agent-engineering"
    assert prod["SGB_TEAM"] == "agent-engineering"
    assert dev["SGB_COST_CENTER"] == "sgb-dp"
    assert prod["SGB_COST_CENTER"] == "sgb-dp"


def test_local_dev_env_example_sets_development_finops_labels(
    monkeypatch: pytest.MonkeyPatch,
    reload_agent_with_env,
):
    env = _parse_env_file(_ENV_EXAMPLE)
    assert env["SGB_FEEDBACK_DISABLED"] == "true"
    assert "ADK_LOCAL_DEV" not in env

    reloaded = reload_agent_with_env(env)
    assert "ADK_LOCAL_DEV" not in os.environ
    monkeypatch.setattr(reloaded, "_ADK_LOCAL_DEV", True)

    ctx = SimpleNamespace(state={}, session=SimpleNamespace(id="s1"))
    req = SimpleNamespace(contents=[], config=None)
    resp = asyncio.run(reloaded.root_agent.before_model_callback(ctx, req))

    assert resp is None
    assert req.config.labels == {
        "adk_agent_name": "sgb_weld_inspection_agent",
        "environment": "dev",
        "workload": "development",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }


def test_adk_eval_overrides_workload_and_agent_name_and_ignores_adk_web(
    monkeypatch: pytest.MonkeyPatch,
    reload_agent_with_env,
):
    env = _parse_env_file(_ENV_EXAMPLE)
    reloaded = reload_agent_with_env(env)

    monkeypatch.setenv("SGB_WORKLOAD", "development")
    monkeypatch.setenv("SGB_AGENT_NAME", "")
    monkeypatch.delenv("SGB_AGENT_NAME", raising=False)
    reloaded.configure_eval_finops_env("sgb_weld_inspection_agent", argv=["adk", "web"])
    assert os.environ.get("SGB_WORKLOAD") == "development"
    assert "SGB_AGENT_NAME" not in os.environ

    monkeypatch.setenv("SGB_WORKLOAD", "production")
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setattr(reloaded, "_ADK_LOCAL_DEV", True)
    reloaded.configure_eval_finops_env(
        "sgb_weld_inspection_agent",
        argv=["/usr/local/bin/adk", "eval", "sgb_weld_inspection_agent", "tests/eval/smoke.evalset.json"],
    )

    ctx = SimpleNamespace(state={}, session=SimpleNamespace(id="s1"))
    req = SimpleNamespace(contents=[], config=None)
    resp = asyncio.run(reloaded.root_agent.before_model_callback(ctx, req))

    assert resp is None
    assert req.config.labels["workload"] == "evaluation"
    assert req.config.labels["adk_agent_name"] == "sgb_weld_inspection_agent_eval"


def test_prod_env_sets_production_finops_labels(reload_agent_with_env):
    prod_env = _parse_env_file(_PROD_ENV)
    prod_env["SGB_FEEDBACK_SALT"] = "test-prod-salt"

    reloaded = reload_agent_with_env(prod_env)
    assert reloaded._ADK_LOCAL_DEV is False

    ctx = SimpleNamespace(
        state={"google_oauth": {"access_token": "test-user-token"}},
        session=SimpleNamespace(id="s1"),
    )
    req = SimpleNamespace(contents=[], config=None)
    resp = asyncio.run(reloaded.root_agent.before_model_callback(ctx, req))

    assert resp is None
    assert req.config.labels == {
        "adk_agent_name": "sgb_weld_inspection_agent",
        "environment": "prod",
        "workload": "production",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }
