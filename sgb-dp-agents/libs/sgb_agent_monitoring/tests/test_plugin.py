import asyncio
from types import SimpleNamespace

from sgb_agent_monitoring.plugin import FeedbackPlugin


def _invocation_context(invocation_id="inv-1", session_id="sess-1", user_id="user-1"):
    session = SimpleNamespace(id=session_id, user_id=user_id)
    return SimpleNamespace(invocation_id=invocation_id, session=session, user_id=user_id)


def _tool(name):
    return SimpleNamespace(name=name)


def _usage(prompt_tokens, candidate_tokens):
    return SimpleNamespace(prompt_token_count=prompt_tokens, candidates_token_count=candidate_tokens)


def _make_plugin(monkeypatch, captured):
    monkeypatch.delenv("SGB_FEEDBACK_DISABLED", raising=False)

    class _FakeLogger:
        def log_struct(self, payload):
            captured.setdefault("entries", []).append(payload)

    class _FakeClient:
        def logger(self, name):
            captured["log_name"] = name
            return _FakeLogger()

    import sgb_agent_monitoring.emitter as emitter_module

    monkeypatch.setattr(emitter_module, "_client", lambda: _FakeClient())
    return FeedbackPlugin(agent_name="sgb_contract_agent", agent_version="0.1.0", environment="dev", salt="test-salt")


def test_full_turn_emits_one_interaction_event_with_tool_calls_and_tokens(monkeypatch):
    captured: dict = {}
    plugin = _make_plugin(monkeypatch, captured)
    ctx = _invocation_context()

    async def run_turn():
        await plugin.before_run_callback(invocation_context=ctx)
        tool = _tool("search_contracts")
        await plugin.before_tool_callback(tool=tool, tool_args={}, tool_context=ctx)
        await plugin.after_tool_callback(tool=tool, tool_args={}, tool_context=ctx, result={})
        await plugin.after_model_callback(
            callback_context=ctx,
            llm_response=SimpleNamespace(
                model_version="gemini-3.8-flash", usage_metadata=_usage(100, 40), error_code=None
            ),
        )
        await plugin.after_run_callback(invocation_context=ctx)

    asyncio.run(run_turn())

    assert captured["log_name"] == "sgb-agent-feedback"
    assert len(captured["entries"]) == 1
    event = captured["entries"][0]
    assert event["event_type"] == "agent_interaction"
    assert event["interaction"]["model"] == "gemini-3.8-flash"
    assert event["interaction"]["input_tokens"] == 100
    assert event["interaction"]["output_tokens"] == 40
    assert event["interaction"]["error"] is False
    assert len(event["interaction"]["tool_calls"]) == 1
    assert event["interaction"]["tool_calls"][0]["name"] == "search_contracts"
    assert event["interaction"]["tool_calls"][0]["success"] is True


def test_tool_error_is_recorded_as_unsuccessful(monkeypatch):
    captured: dict = {}
    plugin = _make_plugin(monkeypatch, captured)
    ctx = _invocation_context()

    async def run_turn():
        await plugin.before_run_callback(invocation_context=ctx)
        tool = _tool("flaky_tool")
        await plugin.before_tool_callback(tool=tool, tool_args={}, tool_context=ctx)
        await plugin.on_tool_error_callback(tool=tool, tool_args={}, tool_context=ctx, error=RuntimeError("boom"))
        await plugin.after_run_callback(invocation_context=ctx)

    asyncio.run(run_turn())

    assert captured["entries"][0]["interaction"]["tool_calls"][0]["success"] is False


def test_run_error_marks_event_as_error_and_still_emits_exactly_once(monkeypatch):
    captured: dict = {}
    plugin = _make_plugin(monkeypatch, captured)
    ctx = _invocation_context()

    async def run_turn():
        await plugin.before_run_callback(invocation_context=ctx)
        await plugin.on_run_error_callback(invocation_context=ctx, error=RuntimeError("boom"))
        # ADK may still call after_run_callback once the error has propagated; must not double-emit.
        await plugin.after_run_callback(invocation_context=ctx)

    asyncio.run(run_turn())

    assert len(captured["entries"]) == 1
    assert captured["entries"][0]["interaction"]["error"] is True


def test_emission_failure_does_not_raise(monkeypatch):
    monkeypatch.delenv("SGB_FEEDBACK_DISABLED", raising=False)

    class _ExplodingClient:
        def logger(self, name):
            raise RuntimeError("Cloud Logging is down")

    import sgb_agent_monitoring.emitter as emitter_module

    monkeypatch.setattr(emitter_module, "_client", lambda: _ExplodingClient())
    plugin = FeedbackPlugin(agent_name="a", agent_version="0.1.0", environment="dev", salt="s")
    ctx = _invocation_context()

    async def run_turn():
        await plugin.before_run_callback(invocation_context=ctx)
        await plugin.after_run_callback(invocation_context=ctx)

    asyncio.run(run_turn())  # must not raise


def test_no_content_leakage_in_event(monkeypatch):
    captured: dict = {}
    plugin = _make_plugin(monkeypatch, captured)
    ctx = _invocation_context()
    canary = "CANARY-PROMPT-TEXT-MUST-NEVER-APPEAR"

    async def run_turn():
        await plugin.before_run_callback(invocation_context=ctx)
        await plugin.after_model_callback(
            callback_context=ctx,
            llm_response=SimpleNamespace(
                model_version="gemini-3.8-flash",
                usage_metadata=_usage(10, 5),
                error_code=None,
                content=SimpleNamespace(parts=[SimpleNamespace(text=canary)]),
            ),
        )
        await plugin.after_run_callback(invocation_context=ctx)

    asyncio.run(run_turn())

    import json

    assert canary not in json.dumps(captured["entries"][0])


def test_disabled_env_var_skips_emission_without_raising(monkeypatch):
    monkeypatch.setenv("SGB_FEEDBACK_DISABLED", "true")
    plugin = FeedbackPlugin(agent_name="a", agent_version="0.1.0", environment="dev", salt="s")
    ctx = _invocation_context()

    async def run_turn():
        await plugin.before_run_callback(invocation_context=ctx)
        await plugin.after_run_callback(invocation_context=ctx)

    asyncio.run(run_turn())  # must not raise even with no Cloud Logging credentials
