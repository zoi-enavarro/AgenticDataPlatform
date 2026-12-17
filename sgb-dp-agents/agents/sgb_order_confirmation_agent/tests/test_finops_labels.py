"""Behavioral tests for FinOps billing attribution labels and env file parity."""

from __future__ import annotations

import asyncio
import importlib
import inspect
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from dotenv import dotenv_values
from google.genai import types

import sgb_order_confirmation_agent.agent as agent_mod
from sgb_order_confirmation_agent.rules.document_classifier import classify_document_llm_fallback
from sgb_order_confirmation_agent.rules.models import OrderDocumentArtifact

_AGENT_ROOT = Path(__file__).resolve().parents[1]
_ENV_EXAMPLE = _AGENT_ROOT / ".env.example"
_DEV_ENV = _AGENT_ROOT / "deploy" / "dev.env"
_PROD_ENV = _AGENT_ROOT / "deploy" / "prod.env"

_FINOPS_ENV_KEYS = (
    "SGB_WORKLOAD",
    "SGB_AGENT_NAME",
    "SGB_ENV",
    "ENVIRONMENT",
    "SGB_TEAM",
    "SGB_COST_CENTER",
    "ADK_LOCAL_DEV",
    "SGB_FEEDBACK_DISABLED",
    "SGB_FEEDBACK_SALT",
    "GOOGLE_CLOUD_PROJECT",
)


@pytest.fixture(autouse=True)
def _restore_agent_module_after_test(monkeypatch: pytest.MonkeyPatch):
    saved_env = os.environ.copy()
    yield
    monkeypatch.undo()
    os.environ.clear()
    os.environ.update(saved_env)
    importlib.reload(agent_mod)


def _uncommented_keys(path: Path) -> set[str]:
    return set(dotenv_values(path).keys())


def _apply_env_file(monkeypatch: pytest.MonkeyPatch, path: Path, overrides: dict[str, str] | None = None) -> None:
    for key in _FINOPS_ENV_KEYS:
        monkeypatch.setenv(key, "")
        monkeypatch.delenv(key, raising=False)
    for key, val in dotenv_values(path).items():
        if val is not None:
            monkeypatch.setenv(key, val)
    if overrides:
        for key, val in overrides.items():
            monkeypatch.setenv(key, val)


def _make_ctx() -> SimpleNamespace:
    async def _empty_artifacts() -> list[Any]:
        return []

    return SimpleNamespace(
        state={},
        invocation_id="inv-finops-test",
        session=SimpleNamespace(id="sess-finops-test"),
        list_artifacts=_empty_artifacts,
    )


def _invoke_before_model(callback: Any, callback_context: Any, llm_request: Any) -> Any:
    res = callback(callback_context, llm_request)
    if inspect.isawaitable(res):
        return asyncio.run(res)
    return res


def _capture_classifier_labels(monkeypatch: pytest.MonkeyPatch, *, vertexai: bool = True) -> dict[str, str] | None:
    captured: dict[str, Any] = {}

    class _FakeResponse:
        text = '{"role": "initial_po", "sub_category": "customer_po", "confidence": 0.91}'

    class _FakeModels:
        def generate_content(self, *, model: str, contents: Any, config: types.GenerateContentConfig) -> _FakeResponse:
            captured["model"] = model
            captured["labels"] = dict(config.labels) if config.labels is not None else None
            return _FakeResponse()

    class _FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            self.vertexai = vertexai
            self.models = _FakeModels()

    monkeypatch.setattr("google.genai.Client", _FakeClient)

    artifact = OrderDocumentArtifact(
        relative_path="ambiguous.pdf",
        filename="ambiguous.pdf",
        extracted_text="Sample purchase order text for classification.",
    )
    result = classify_document_llm_fallback(artifact, "212074266")
    assert result is not None
    assert result.role == "initial_po"
    return captured["labels"]


def test_env_files_parity_and_finops_defaults() -> None:
    """Every uncommented key in .env.example must exist in deploy/{dev,prod}.env with safe FinOps defaults."""
    example_keys = _uncommented_keys(_ENV_EXAMPLE)
    dev_values = dotenv_values(_DEV_ENV)
    prod_values = dotenv_values(_PROD_ENV)

    assert "ADK_LOCAL_DEV" not in example_keys
    assert "ADK_LOCAL_DEV" not in dev_values
    assert "ADK_LOCAL_DEV" not in prod_values

    missing_dev = example_keys - set(dev_values.keys())
    missing_prod = example_keys - set(prod_values.keys())
    assert not missing_dev, f"Keys in .env.example missing from deploy/dev.env: {sorted(missing_dev)}"
    assert not missing_prod, f"Keys in .env.example missing from deploy/prod.env: {sorted(missing_prod)}"

    assert dev_values.get("SGB_FEEDBACK_SALT", "") == ""
    assert prod_values.get("SGB_FEEDBACK_SALT", "") == ""

    assert dev_values.get("SGB_WORKLOAD") == "development"
    assert prod_values.get("SGB_WORKLOAD") == "production"
    assert dev_values.get("SGB_TEAM") == "agent-engineering"
    assert prod_values.get("SGB_TEAM") == "agent-engineering"
    assert dev_values.get("SGB_COST_CENTER") == "sgb-dp"
    assert prod_values.get("SGB_COST_CENTER") == "sgb-dp"


def test_finops_labels_local_dev_env_example(monkeypatch: pytest.MonkeyPatch) -> None:
    """Local dev (.env.example, SGB_FEEDBACK_DISABLED=true, ADK_LOCAL_DEV unset) tags workload=development."""
    _apply_env_file(monkeypatch, _ENV_EXAMPLE)
    assert os.environ.get("SGB_FEEDBACK_DISABLED") == "true"
    assert "ADK_LOCAL_DEV" not in os.environ

    reloaded = importlib.reload(agent_mod)
    assert callable(reloaded.root_agent.before_model_callback)

    llm_request = SimpleNamespace(contents=[], config=types.GenerateContentConfig())
    _invoke_before_model(reloaded.root_agent.before_model_callback, _make_ctx(), llm_request)

    expected = {
        "adk_agent_name": "sgb_order_confirmation_agent",
        "environment": "dev",
        "workload": "development",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }
    assert llm_request.config.labels == expected
    assert _capture_classifier_labels(monkeypatch) == expected


def test_finops_labels_adk_eval_cli_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """`adk eval` overrides SGB_WORKLOAD=production and tags evaluation workload + _eval agent name."""
    _apply_env_file(
        monkeypatch,
        _PROD_ENV,
        overrides={"SGB_FEEDBACK_SALT": "eval-test-salt"},
    )
    assert os.environ["SGB_WORKLOAD"] == "production"

    # Non-eval ADK CLI commands leave SGB_WORKLOAD untouched.
    agent_mod.configure_eval_finops_env("sgb_order_confirmation_agent", argv=["adk", "web"])
    assert os.environ["SGB_WORKLOAD"] == "production"
    assert "SGB_AGENT_NAME" not in os.environ

    # Explicit argv invocation overrides SGB_WORKLOAD=production and sets _eval agent name.
    eval_argv = ["/usr/local/bin/adk", "eval", "sgb_order_confirmation_agent", "tests/eval/smoke.evalset.json"]
    agent_mod.configure_eval_finops_env("sgb_order_confirmation_agent", argv=eval_argv)
    assert os.environ["SGB_WORKLOAD"] == "evaluation"
    assert os.environ["SGB_AGENT_NAME"] == "sgb_order_confirmation_agent_eval"

    # Reset and verify module-level reload under `adk eval` sys.argv wires both paths.
    _apply_env_file(
        monkeypatch,
        _PROD_ENV,
        overrides={"SGB_FEEDBACK_SALT": "eval-test-salt"},
    )
    monkeypatch.setattr("sys.argv", eval_argv)
    reloaded = importlib.reload(agent_mod)
    assert os.environ["SGB_WORKLOAD"] == "evaluation"
    assert os.environ["SGB_AGENT_NAME"] == "sgb_order_confirmation_agent_eval"
    assert callable(reloaded.root_agent.before_model_callback)

    llm_request = SimpleNamespace(contents=[], config=types.GenerateContentConfig())
    _invoke_before_model(reloaded.root_agent.before_model_callback, _make_ctx(), llm_request)
    assert llm_request.config.labels["workload"] == "evaluation"
    assert llm_request.config.labels["adk_agent_name"] == "sgb_order_confirmation_agent_eval"

    classifier_labels = _capture_classifier_labels(monkeypatch)
    assert classifier_labels is not None
    assert classifier_labels["workload"] == "evaluation"
    assert classifier_labels["adk_agent_name"] == "sgb_order_confirmation_agent_eval"


def test_finops_labels_prod_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """deploy/prod.env tags environment=prod, workload=production, and agent name on both paths."""
    _apply_env_file(
        monkeypatch,
        _PROD_ENV,
        overrides={"SGB_FEEDBACK_SALT": "prod-test-salt"},
    )

    reloaded = importlib.reload(agent_mod)
    assert callable(reloaded.root_agent.before_model_callback)

    llm_request = SimpleNamespace(contents=[], config=types.GenerateContentConfig())
    _invoke_before_model(reloaded.root_agent.before_model_callback, _make_ctx(), llm_request)

    expected = {
        "adk_agent_name": "sgb_order_confirmation_agent",
        "environment": "prod",
        "workload": "production",
        "team": "agent-engineering",
        "cost_center": "sgb-dp",
    }
    assert llm_request.config.labels == expected
    assert _capture_classifier_labels(monkeypatch) == expected


def test_classifier_llm_fallback_omits_labels_in_non_vertex_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-Vertex Gemini Developer API clients reject Vertex billing labels, so fallback omits them."""
    _apply_env_file(monkeypatch, _ENV_EXAMPLE)
    assert _capture_classifier_labels(monkeypatch, vertexai=False) is None
