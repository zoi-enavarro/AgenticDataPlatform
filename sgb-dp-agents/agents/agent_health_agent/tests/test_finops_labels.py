"""Behavioral tests for FinOps Vertex AI billing attribution in agent_health_agent."""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.adk.models.llm_request import LlmRequest

_AGENT_DIR = Path(__file__).resolve().parents[1]
_ENV_EXAMPLE = _AGENT_DIR / ".env.example"
_DEV_ENV = _AGENT_DIR / "deploy" / "dev.env"
_PROD_ENV = _AGENT_DIR / "deploy" / "prod.env"

_FINOPS_MANAGED_KEYS = (
    "ENVIRONMENT",
    "SGB_ENV",
    "SGB_WORKLOAD",
    "SGB_AGENT_NAME",
    "SGB_TEAM",
    "SGB_COST_CENTER",
    "ADK_LOCAL_DEV",
    "SGB_FEEDBACK_DISABLED",
    "SGB_FEEDBACK_SALT",
    "GOOGLE_CLOUD_PROJECT",
    "AGENT_VERSION",
)


def _parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def _reload_agent_with_env(
    monkeypatch: pytest.MonkeyPatch,
    env_values: dict[str, str],
    argv: list[str] | None = None,
):
    for key in _FINOPS_MANAGED_KEYS:
        monkeypatch.setenv(key, "")
        monkeypatch.delenv(key, raising=False)
    for key, value in env_values.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(sys, "argv", argv if argv is not None else ["pytest"])

    import agent_health_agent.agent as agent_mod

    return importlib.reload(agent_mod)


@pytest.fixture(autouse=True)
def _restore_agent_module_after_test():
    saved_env = os.environ.copy()
    yield
    os.environ.clear()
    os.environ.update(saved_env)
    import agent_health_agent.agent as agent_mod

    importlib.reload(agent_mod)


def test_env_files_finops_parity_and_isolation():
    example = _parse_env_file(_ENV_EXAMPLE)
    dev = _parse_env_file(_DEV_ENV)
    prod = _parse_env_file(_PROD_ENV)

    missing_in_dev = sorted(set(example) - set(dev))
    missing_in_prod = sorted(set(example) - set(prod))
    assert not missing_in_dev, f"Keys in .env.example missing from deploy/dev.env: {missing_in_dev}"
    assert not missing_in_prod, f"Keys in .env.example missing from deploy/prod.env: {missing_in_prod}"

    assert "ADK_LOCAL_DEV" not in example
    assert "ADK_LOCAL_DEV" not in dev
    assert "ADK_LOCAL_DEV" not in prod

    assert dev.get("SGB_FEEDBACK_SALT") == ""
    assert prod.get("SGB_FEEDBACK_SALT") == ""

    assert example.get("SGB_WORKLOAD") == "development"
    assert dev.get("SGB_WORKLOAD") == "development"
    assert prod.get("SGB_WORKLOAD") == "production"

    for env_map in (example, dev, prod):
        assert env_map.get("SGB_TEAM") == "agent-engineering"
        assert env_map.get("SGB_COST_CENTER") == "sgb-dp"


def test_local_dev_callback_attaches_development_finops_labels(monkeypatch: pytest.MonkeyPatch):
    example_env = _parse_env_file(_ENV_EXAMPLE)
    example_env["SGB_FEEDBACK_DISABLED"] = "true"
    example_env.pop("ADK_LOCAL_DEV", None)

    agent_mod = _reload_agent_with_env(monkeypatch, example_env)
    cb = agent_mod.root_agent.before_model_callback
    assert callable(cb)
    assert not isinstance(cb, list)

    req = LlmRequest()
    cb(SimpleNamespace(state={}), req)

    assert req.config is not None
    assert req.config.labels == {
        "adk_agent_name": "agent_health_agent",
        "environment": "dev",
        "workload": "development",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }


def test_adk_local_dev_flag_preserves_single_feedback_callback_with_labels(monkeypatch: pytest.MonkeyPatch):
    example_env = _parse_env_file(_ENV_EXAMPLE)
    example_env["SGB_FEEDBACK_DISABLED"] = "true"
    example_env["ADK_LOCAL_DEV"] = "1"

    agent_mod = _reload_agent_with_env(monkeypatch, example_env)
    assert agent_mod._ADK_LOCAL_DEV is True
    cb = agent_mod.root_agent.before_model_callback
    assert callable(cb)
    assert not isinstance(cb, list)

    req = LlmRequest()
    result = cb(SimpleNamespace(state={}), req)

    assert result is None
    assert req.config is not None
    assert req.config.labels == {
        "adk_agent_name": "agent_health_agent",
        "environment": "dev",
        "workload": "development",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }


def test_configure_eval_finops_env_overrides_for_adk_eval_and_ignores_adk_web(monkeypatch: pytest.MonkeyPatch):
    import agent_health_agent.agent as agent_mod

    monkeypatch.setenv("SGB_WORKLOAD", "production")
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setenv("SGB_AGENT_NAME", "")
    monkeypatch.delenv("SGB_AGENT_NAME", raising=False)

    agent_mod.configure_eval_finops_env("agent_health_agent", argv=["adk", "web"])
    assert os.environ["SGB_WORKLOAD"] == "production"
    assert "SGB_AGENT_NAME" not in os.environ

    eval_argv = ["/usr/local/bin/adk", "eval", "agent_health_agent", "tests/eval/smoke.evalset.json"]
    agent_mod.configure_eval_finops_env("agent_health_agent", argv=eval_argv)
    assert os.environ["SGB_WORKLOAD"] == "evaluation"
    assert os.environ["SGB_AGENT_NAME"] == "agent_health_agent_eval"

    eval_env = _parse_env_file(_PROD_ENV)
    eval_env["SGB_FEEDBACK_DISABLED"] = "true"
    reloaded = _reload_agent_with_env(monkeypatch, eval_env, argv=eval_argv)

    req = LlmRequest()
    reloaded.root_agent.before_model_callback(SimpleNamespace(state={}), req)

    assert req.config is not None
    assert req.config.labels["workload"] == "evaluation"
    assert req.config.labels["adk_agent_name"] == "agent_health_agent_eval"


def test_prod_env_callback_attaches_production_finops_labels(monkeypatch: pytest.MonkeyPatch):
    prod_env = _parse_env_file(_PROD_ENV)
    prod_env["SGB_FEEDBACK_SALT"] = "ci-test-salt"
    prod_env.pop("ADK_LOCAL_DEV", None)

    agent_mod = _reload_agent_with_env(monkeypatch, prod_env)
    cb = agent_mod.root_agent.before_model_callback
    assert callable(cb)
    assert not isinstance(cb, list)

    req = LlmRequest()
    cb(SimpleNamespace(state={}), req)

    assert req.config is not None
    assert req.config.labels == {
        "adk_agent_name": "agent_health_agent",
        "environment": "prod",
        "workload": "production",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }
