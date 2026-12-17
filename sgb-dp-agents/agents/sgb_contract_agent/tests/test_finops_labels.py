"""Behavioral tests for Vertex AI FinOps billing attribution labels and env parity."""

from __future__ import annotations

import importlib
import inspect
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.adk.models.llm_request import LlmRequest
from google.genai import types as genai_types

_AGENT_ROOT = Path(__file__).resolve().parents[1]

_FINOPS_ENV_KEYS = (
    "ADK_LOCAL_DEV",
    "AGENT_PROJECT_ID",
    "AGENT_VERSION",
    "DATA_PLATFORM_PROJECT",
    "DOCX_MCP_URL",
    "ENVIRONMENT",
    "GCS_BUCKET",
    "GOOGLE_API_USE_CLIENT_CERTIFICATE",
    "GOOGLE_CLOUD_LOCATION",
    "GOOGLE_CLOUD_PROJECT",
    "GOOGLE_GENAI_USE_VERTEXAI",
    "GRPC_DNS_RESOLVER",
    "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT",
    "OTEL_SEMCONV_STABILITY_OPT_IN",
    "SGB_AGENT_NAME",
    "SGB_CONTRACT_AGENT_MODEL",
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
        values[key.strip()] = val.strip().strip('"').strip("'")
    return values


def _apply_env_file(monkeypatch: pytest.MonkeyPatch, path: Path, **overrides: str | None) -> None:
    for key in _FINOPS_ENV_KEYS:
        monkeypatch.setenv(key, "")
        monkeypatch.delenv(key, raising=False)
    for key, val in _parse_env_file(path).items():
        monkeypatch.setenv(key, val)
    for key, val in overrides.items():
        if val is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, val)


def _reload_agent_module():
    import sgb_contract_agent
    import sgb_contract_agent.agent as agent_mod

    reloaded = importlib.reload(agent_mod)
    sgb_contract_agent.app = reloaded.app
    sgb_contract_agent.root_agent = reloaded.root_agent
    return reloaded


async def _invoke_before_model(callback, callback_context, llm_request):
    res = callback(callback_context, llm_request)
    if inspect.isawaitable(res):
        return await res
    return res


def _make_ctx_and_request() -> tuple[SimpleNamespace, LlmRequest]:
    async def _empty_artifacts():
        return []

    ctx = SimpleNamespace(
        state={},
        invocation_id="inv-finops-test",
        session=SimpleNamespace(id="sess-finops-test"),
        list_artifacts=_empty_artifacts,
    )
    req = LlmRequest(
        contents=[
            genai_types.Content(
                role="user",
                parts=[genai_types.Part.from_text(text="Review this transformer supply contract for BU DT.")],
            )
        ]
    )
    return ctx, req


@pytest.fixture(autouse=True)
def _restore_agent_module():
    saved_env = os.environ.copy()
    yield
    os.environ.clear()
    os.environ.update(saved_env)
    _reload_agent_module()


def test_env_files_key_parity_and_finops_defaults():
    env_example = _parse_env_file(_AGENT_ROOT / ".env.example")
    env_prod_example = _parse_env_file(_AGENT_ROOT / ".env.prod.example")
    dev_env = _parse_env_file(_AGENT_ROOT / "deploy" / "dev.env")
    prod_env = _parse_env_file(_AGENT_ROOT / "deploy" / "prod.env")

    missing_in_dev = set(env_example) - set(dev_env)
    missing_in_prod = set(env_example) - set(prod_env)
    assert not missing_in_dev, f"Keys missing from deploy/dev.env: {sorted(missing_in_dev)}"
    assert not missing_in_prod, f"Keys missing from deploy/prod.env: {sorted(missing_in_prod)}"

    assert "ADK_LOCAL_DEV" not in env_example
    assert "ADK_LOCAL_DEV" not in dev_env
    assert "ADK_LOCAL_DEV" not in prod_env

    assert dev_env.get("SGB_FEEDBACK_SALT") == ""
    assert prod_env.get("SGB_FEEDBACK_SALT") == ""

    assert dev_env.get("SGB_WORKLOAD") == "development"
    assert prod_env.get("SGB_WORKLOAD") == "production"
    assert env_prod_example.get("SGB_WORKLOAD") == "production"

    for env_map in (env_example, env_prod_example, dev_env, prod_env):
        assert env_map.get("SGB_TEAM") == "agent-engineering"
        assert env_map.get("SGB_COST_CENTER") == "sgb-dp"


@pytest.mark.anyio
async def test_local_dev_env_example_attaches_finops_labels_and_preserves_base_config(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["pytest"])
    _apply_env_file(
        monkeypatch,
        _AGENT_ROOT / ".env.example",
        SGB_FEEDBACK_DISABLED="true",
        ADK_LOCAL_DEV=None,
    )
    agent_mod = _reload_agent_module()

    expected_labels = {
        "adk_agent_name": "sgb_contract_agent",
        "environment": "dev",
        "workload": "development",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }

    # Single callable invariant (AGT-FEEDBACK-001)
    assert callable(agent_mod.root_agent.before_model_callback)

    # generate_content_config preserves _BASE_CONFIG properties alongside FinOps labels
    gen_cfg = agent_mod.root_agent.generate_content_config
    assert gen_cfg.temperature == 0.0
    assert gen_cfg.seed == agent_mod._AGENT_SEED
    assert gen_cfg.http_options == agent_mod._HTTP_OPTIONS
    assert gen_cfg.labels == expected_labels

    # Real callback execution attaches FinOps labels on LlmRequest
    ctx, req = _make_ctx_and_request()
    await _invoke_before_model(agent_mod.root_agent.before_model_callback, ctx, req)
    assert req.config.labels == expected_labels


@pytest.mark.anyio
async def test_local_dev_flag_callback_path_attaches_finops_labels(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["adk", "web"])
    _apply_env_file(
        monkeypatch,
        _AGENT_ROOT / ".env.example",
        SGB_FEEDBACK_DISABLED="true",
        ADK_LOCAL_DEV="1",
    )
    agent_mod = _reload_agent_module()

    assert agent_mod._ADK_LOCAL_DEV is True
    assert callable(agent_mod.root_agent.before_model_callback)

    ctx, req = _make_ctx_and_request()
    await _invoke_before_model(agent_mod.root_agent.before_model_callback, ctx, req)
    assert req.config.labels == {
        "adk_agent_name": "sgb_contract_agent",
        "environment": "dev",
        "workload": "development",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }


@pytest.mark.anyio
async def test_adk_eval_overrides_workload_and_agent_name(monkeypatch):
    import sgb_contract_agent.agent as agent_mod

    # 1. Direct helper behavior: adk web leaves SGB_WORKLOAD untouched
    monkeypatch.setenv("SGB_WORKLOAD", "production")
    monkeypatch.setenv("SGB_AGENT_NAME", "")
    monkeypatch.delenv("SGB_AGENT_NAME", raising=False)
    agent_mod.configure_eval_finops_env("sgb_contract_agent", argv=["adk", "web"])
    assert os.environ["SGB_WORKLOAD"] == "production"
    assert "SGB_AGENT_NAME" not in os.environ

    # 2. Direct helper behavior: adk eval overrides SGB_WORKLOAD and sets SGB_AGENT_NAME
    monkeypatch.setenv("SGB_WORKLOAD", "production")
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setenv("SGB_AGENT_NAME", "")
    monkeypatch.delenv("SGB_AGENT_NAME", raising=False)
    agent_mod.configure_eval_finops_env(
        "sgb_contract_agent",
        argv=["/usr/local/bin/adk", "eval", "sgb_contract_agent", "tests/eval/smoke.evalset.json"],
    )
    assert os.environ["SGB_WORKLOAD"] == "evaluation"
    assert os.environ["SGB_AGENT_NAME"] == "sgb_contract_agent_eval"

    # 3. End-to-end module wiring on adk eval CLI invocation
    monkeypatch.setattr(
        sys,
        "argv",
        ["/usr/local/bin/adk", "eval", "sgb_contract_agent", "tests/eval/smoke.evalset.json"],
    )
    _apply_env_file(
        monkeypatch,
        _AGENT_ROOT / "deploy" / "prod.env",
        SGB_FEEDBACK_DISABLED="true",
    )
    reloaded = _reload_agent_module()
    ctx, req = _make_ctx_and_request()
    await _invoke_before_model(reloaded.root_agent.before_model_callback, ctx, req)
    assert req.config.labels["workload"] == "evaluation"
    assert req.config.labels["adk_agent_name"] == "sgb_contract_agent_eval"


@pytest.mark.anyio
async def test_deploy_prod_env_attaches_production_finops_labels(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["uvicorn", "sgb_contract_agent.fast_api_app:app"])
    _apply_env_file(
        monkeypatch,
        _AGENT_ROOT / "deploy" / "prod.env",
        SGB_FEEDBACK_SALT="prod-ci-test-salt",
    )
    agent_mod = _reload_agent_module()

    ctx, req = _make_ctx_and_request()
    await _invoke_before_model(agent_mod.root_agent.before_model_callback, ctx, req)
    assert req.config.labels == {
        "adk_agent_name": "sgb_contract_agent",
        "environment": "prod",
        "workload": "production",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }
