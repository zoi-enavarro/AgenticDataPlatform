"""with_feedback(): wires FeedbackPlugin + submit_feedback + FSM + FinOps billing labels onto a root agent."""
from __future__ import annotations

import inspect
import os
from typing import Any

from .finops_labels import attach_finops_labels, get_finops_labels, resolve_environment, sync_config_labels
from .fsm import make_feedback_before_model_callback
from .plugin import FeedbackPlugin
from .tool import FEEDBACK_INSTRUCTION, make_submit_feedback


def with_feedback(
    root_agent: Any,
    *,
    agent_name: str,
    agent_version: str,
    environment: str | None = None,
) -> Any:
    """Attach ADR-011 feedback/telemetry and FinOps attribution labels to `root_agent`. Call once per agent.

    Returns the same `root_agent`, with:
    - `submit_feedback` tool appended
    - `before_model_callback` set to a composed callback that attaches FinOps billing attribution labels,
      processes the `/feedback` FSM, and executes any pre-existing `before_model_callback` (e.g. user OAuth)
    - `generate_content_config.labels` initialized/merged with FinOps billing attribution labels
    - `FEEDBACK_INSTRUCTION` appended to instruction
    - `sgb_feedback_plugin` attribute set for ADK Runner registration.
    """
    if "SGB_FEEDBACK_DISABLED" not in os.environ and "SGB_FEEDBACK_SALT" not in os.environ:
        try:
            from pathlib import Path
            from dotenv import find_dotenv, load_dotenv

            dotenv_path = find_dotenv(usecwd=True)
            if dotenv_path:
                load_dotenv(dotenv_path)
            else:
                for candidate in (Path.cwd() / ".env", Path.cwd() / ".env.example"):
                    if candidate.is_file():
                        load_dotenv(candidate)
                        break
        except Exception:
            pass

    disabled = os.environ.get("SGB_FEEDBACK_DISABLED", "").lower() == "true"
    salt = os.environ.get("SGB_FEEDBACK_SALT") or ("local-test-salt" if disabled else None)
    if salt is None:
        raise RuntimeError(
            "SGB_FEEDBACK_SALT is not set. Set it (deploy-time secret from Secret Manager) "
            "or set SGB_FEEDBACK_DISABLED=true for local development and tests."
        )
    env = environment or resolve_environment()

    tool = make_submit_feedback(agent_name=agent_name, agent_version=agent_version, environment=env, salt=salt)
    feedback_callback = make_feedback_before_model_callback(
        agent_name=agent_name, agent_version=agent_version, environment=env, salt=salt
    )
    plugin = FeedbackPlugin(agent_name=agent_name, agent_version=agent_version, environment=env, salt=salt)

    # 1. Wire FinOps billing labels onto generate_content_config
    finops_labels = get_finops_labels(agent_name, environment=env)
    config = getattr(root_agent, "generate_content_config", None)
    if config is None:
        try:
            from google.genai import types as genai_types

            root_agent.generate_content_config = genai_types.GenerateContentConfig()
        except ImportError:
            import types as py_types

            root_agent.generate_content_config = py_types.SimpleNamespace(labels={})
        config = root_agent.generate_content_config
    sync_config_labels(config, finops_labels)

    # 2. Preserve existing before_model_callback (single callable or list/tuple) and compose.
    # If a caller subsequently replaces root_agent.before_model_callback with a manual wrapper
    # that invokes this callback first and then runs existing callbacks itself, skip running
    # existing_callbacks inside composed_before_model_callback to prevent double-invocation.
    existing_before_model = getattr(root_agent, "before_model_callback", None)
    if existing_before_model is None:
        existing_callbacks: list[Any] = []
    elif isinstance(existing_before_model, (list, tuple)):
        existing_callbacks = [
            cb for cb in existing_before_model if cb is not None and not getattr(cb, "_is_sgb_feedback_composed", False)
        ]
    elif getattr(existing_before_model, "_is_sgb_feedback_composed", False):
        existing_callbacks = []
    else:
        existing_callbacks = [existing_before_model]

    async def _await_and_continue(
        first_awaitable: Any,
        remaining_callbacks: list[Any],
        callback_context: Any,
        llm_request: Any,
    ) -> Any:
        resp = await first_awaitable
        if resp is not None:
            return resp
        for cb in remaining_callbacks:
            res = cb(callback_context, llm_request)
            if inspect.isawaitable(res):
                res = await res
            if res is not None:
                return res
        return None

    def composed_before_model_callback(callback_context: Any, llm_request: Any) -> Any:
        attach_finops_labels(llm_request, agent_name, environment=env)
        run_existing = getattr(root_agent, "before_model_callback", None) is composed_before_model_callback
        if feedback_callback is not None:
            resp = feedback_callback(callback_context, llm_request)
            if inspect.isawaitable(resp):
                return _await_and_continue(
                    resp,
                    existing_callbacks if run_existing else [],
                    callback_context,
                    llm_request,
                )
            if resp is not None:
                return resp
        if run_existing:
            for idx, cb in enumerate(existing_callbacks):
                res = cb(callback_context, llm_request)
                if inspect.isawaitable(res):
                    return _await_and_continue(
                        res,
                        existing_callbacks[idx + 1 :],
                        callback_context,
                        llm_request,
                    )
                if res is not None:
                    return res
        return None

    object.__setattr__(composed_before_model_callback, "_is_sgb_feedback_composed", True)

    root_agent.tools = [*root_agent.tools, tool]
    root_agent.before_model_callback = composed_before_model_callback
    root_agent.instruction = f"{root_agent.instruction}\n\n{FEEDBACK_INSTRUCTION}"
    object.__setattr__(root_agent, "sgb_feedback_plugin", plugin)
    return root_agent
