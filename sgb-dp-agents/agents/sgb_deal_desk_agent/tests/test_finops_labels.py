"""Behavioral tests for FinOps billing attribution across env files, root_agent, risk_news_agent, and adk eval."""

from __future__ import annotations

import importlib
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from google.adk.models.llm_request import LlmRequest

AGENT_DIR = Path(__file__).resolve().parents[1]

_FINOPS_ENV_KEYS = (
    "ADK_LOCAL_DEV",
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


def _parse_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


@contextmanager
def _fresh_deal_desk_modules(monkeypatch, env_vars: dict[str, str], argv: list[str] | None = None):
    """Import fresh agent/workflow modules under isolated env + argv, then restore sys.modules."""
    saved_env = os.environ.copy()
    for key in _FINOPS_ENV_KEYS:
        monkeypatch.setenv(key, "")
        monkeypatch.delenv(key, raising=False)
    for key, value in env_vars.items():
        monkeypatch.setenv(key, value)
    if argv is not None:
        monkeypatch.setattr(sys, "argv", argv)

    targets = (
        "sgb_deal_desk_agent.agent",
        "sgb_deal_desk_agent.workflow.risk_agent",
        "sgb_deal_desk_agent.llm",
    )
    pkg = sys.modules.get("sgb_deal_desk_agent")
    workflow_pkg = sys.modules.get("sgb_deal_desk_agent.workflow")
    saved_modules = {name: sys.modules.get(name) for name in targets}
    saved_pkg_attrs = {attr: getattr(pkg, attr, None) for attr in ("agent", "llm") if pkg is not None}
    saved_workflow_attr = getattr(workflow_pkg, "risk_agent", None) if workflow_pkg is not None else None

    for name in targets:
        sys.modules.pop(name, None)

    try:
        agent_mod = importlib.import_module("sgb_deal_desk_agent.agent")
        yield agent_mod, agent_mod.root_agent, agent_mod.risk_news_agent
    finally:
        for name, mod in saved_modules.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        if pkg is not None:
            for attr, mod in saved_pkg_attrs.items():
                if mod is not None:
                    setattr(pkg, attr, mod)
        if workflow_pkg is not None and saved_workflow_attr is not None:
            setattr(workflow_pkg, "risk_agent", saved_workflow_attr)
        os.environ.clear()
        os.environ.update(saved_env)


def test_env_files_finops_parity_and_safety():
    example = _parse_env(AGENT_DIR / ".env.example")
    dev_env = _parse_env(AGENT_DIR / "deploy" / "dev.env")
    prod_env = _parse_env(AGENT_DIR / "deploy" / "prod.env")

    assert set(example) <= set(dev_env)
    assert set(example) <= set(prod_env)
    assert set(dev_env) == set(prod_env)

    for env_map in (example, dev_env, prod_env):
        assert "ADK_LOCAL_DEV" not in env_map
        assert env_map["SGB_TEAM"] == "agent-engineering"
        assert env_map["SGB_COST_CENTER"] == "sgb-dp"

    assert dev_env["SGB_FEEDBACK_SALT"] == ""
    assert prod_env["SGB_FEEDBACK_SALT"] == ""
    assert example["SGB_WORKLOAD"] == "development"
    assert dev_env["SGB_WORKLOAD"] == "development"
    assert prod_env["SGB_WORKLOAD"] == "production"


def test_local_dev_env_example_attaches_development_labels_to_root_and_sub_agent(monkeypatch):
    env_vars = _parse_env(AGENT_DIR / ".env.example")
    expected = {
        "adk_agent_name": "sgb_deal_desk_agent",
        "environment": "dev",
        "workload": "development",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }

    with _fresh_deal_desk_modules(monkeypatch, env_vars, argv=["adk", "web"]) as (_, root, risk_agent):
        ctx = SimpleNamespace(state={}, session=SimpleNamespace(id="local-dev-session"))
        root_req = LlmRequest()
        risk_req = LlmRequest()

        root.before_model_callback(ctx, root_req)
        risk_agent.before_model_callback(ctx, risk_req)

        assert root.generate_content_config.labels == expected
        assert root_req.config.labels == expected
        assert risk_req.config.labels == expected


def test_adk_eval_cli_overrides_workload_and_tags_eval_agent_name(monkeypatch):
    env_vars = _parse_env(AGENT_DIR / "deploy" / "prod.env")
    env_vars["SGB_FEEDBACK_SALT"] = "ci-test-salt"
    expected = {
        "adk_agent_name": "sgb_deal_desk_agent_eval",
        "environment": "prod",
        "workload": "evaluation",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }

    eval_argv = [
        "/usr/local/bin/adk",
        "eval",
        "sgb_deal_desk_agent",
        "tests/eval/smoke.evalset.json",
    ]
    with _fresh_deal_desk_modules(monkeypatch, env_vars, argv=eval_argv) as (_, root, risk_agent):
        ctx = SimpleNamespace(state={}, session=SimpleNamespace(id="eval-session"))
        root_req = LlmRequest()
        risk_req = LlmRequest()

        root.before_model_callback(ctx, root_req)
        risk_agent.before_model_callback(ctx, risk_req)

        assert root.generate_content_config.labels == expected
        assert root_req.config.labels == expected
        assert risk_req.config.labels == expected


def test_configure_eval_finops_env_ignores_non_eval_adk_subcommands(monkeypatch):
    from sgb_deal_desk_agent.agent import configure_eval_finops_env

    monkeypatch.setenv("SGB_WORKLOAD", "development")
    monkeypatch.setenv("SGB_AGENT_NAME", "")
    monkeypatch.delenv("SGB_AGENT_NAME", raising=False)

    configure_eval_finops_env("sgb_deal_desk_agent", argv=["adk", "web"])

    assert os.environ.get("SGB_WORKLOAD") == "development"
    assert os.environ.get("SGB_AGENT_NAME") is None


def test_prod_env_attaches_production_labels_to_root_sub_agent_and_a2a_ge(monkeypatch):
    from sgb_deal_desk_agent import a2a_app

    env_vars = _parse_env(AGENT_DIR / "deploy" / "prod.env")
    env_vars["SGB_FEEDBACK_SALT"] = "ci-test-salt"
    expected = {
        "adk_agent_name": "sgb_deal_desk_agent",
        "environment": "prod",
        "workload": "production",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }

    with _fresh_deal_desk_modules(monkeypatch, env_vars, argv=["uvicorn", "sgb_deal_desk_agent.a2a_app:app"]) as (
        agent_mod,
        root,
        risk_agent,
    ):
        ctx = SimpleNamespace(state={}, session=SimpleNamespace(id="prod-session"))
        root_req = LlmRequest()
        risk_req = LlmRequest()

        root.before_model_callback(ctx, root_req)
        risk_agent.before_model_callback(ctx, risk_req)

        assert root.generate_content_config.labels == expected
        assert root_req.config.labels == expected
        assert risk_req.config.labels == expected

        a2a_req = LlmRequest()
        guard = a2a_app.header_token_guard(agent_mod._feedback_before_model_callback, lambda c, r: None)
        guard(ctx, a2a_req)
        assert a2a_req.config.labels == expected
