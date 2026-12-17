from types import SimpleNamespace

import pytest

from sgb_agent_monitoring.fsm import _AWAITING_COMMENT, _FEEDBACK_FSM_KEY, make_feedback_before_model_callback
from sgb_agent_monitoring.tool import make_submit_feedback


def _llm_request(text: str):
    part = SimpleNamespace(text=text)
    content = SimpleNamespace(role="user", parts=[part])
    return SimpleNamespace(contents=[content])


class _FakeContext:
    def __init__(self):
        self.state: dict = {}
        self.session = SimpleNamespace(id="session-abc")
        self.user_id = "user-123"


def _make_callback(**overrides):
    kwargs = dict(agent_name="demo_agent", agent_version="0.1.0", environment="dev", salt="")
    kwargs.update(overrides)
    return make_feedback_before_model_callback(**kwargs)


def _make_tool(**overrides):
    kwargs = dict(agent_name="demo_agent", agent_version="0.1.0", environment="dev", salt="")
    kwargs.update(overrides)
    return make_submit_feedback(**kwargs)


# --- tool.py ----------------------------------------------------------------


def test_submit_feedback_returns_recorded_status(monkeypatch):
    monkeypatch.setenv("SGB_FEEDBACK_DISABLED", "true")
    submit_feedback = _make_tool()
    result = submit_feedback(rating="positive", category="other", comment="nice", tool_context=_FakeContext())
    assert result == {"status": "recorded"}


def test_submit_feedback_docstring_forbids_self_reporting():
    # The model sees the docstring as the tool description. It must not invite calls after a finished task.
    doc = _make_tool().__doc__ or ""
    assert "CRITICAL: Never use this tool" in doc
    assert "completed task" in doc and "on your own initiative" in doc
    assert "offer it once" not in doc


def test_feedback_instruction_only_allows_real_user_sentiment():
    from sgb_agent_monitoring.tool import FEEDBACK_INSTRUCTION

    assert "themselves" in FEEDBACK_INSTRUCTION
    assert "Never call it to report on your own work" in FEEDBACK_INSTRUCTION
    assert "offer it once" not in FEEDBACK_INSTRUCTION


# --- fsm.py -------------------------------------------------------------------


def test_feedback_trigger_asks_the_fixed_question(monkeypatch):
    monkeypatch.setenv("SGB_FEEDBACK_DISABLED", "true")
    callback = _make_callback()
    ctx = _FakeContext()
    response = callback(ctx, _llm_request("/feedback"))
    assert response is not None
    assert "pseudonymized" in response.content.parts[0].text
    assert "not anonymous" in response.content.parts[0].text
    assert ctx.state[_FEEDBACK_FSM_KEY] == _AWAITING_COMMENT


def test_comment_while_awaiting_is_recorded_and_resets_state(monkeypatch):
    monkeypatch.setenv("SGB_FEEDBACK_DISABLED", "true")
    callback = _make_callback()
    ctx = _FakeContext()
    ctx.state[_FEEDBACK_FSM_KEY] = _AWAITING_COMMENT
    response = callback(ctx, _llm_request("the button was missing"))
    assert "recorded" in response.content.parts[0].text
    assert ctx.state[_FEEDBACK_FSM_KEY] is None


def test_recorded_ref_is_derived_from_the_real_event_id(monkeypatch):
    import sgb_agent_monitoring.fsm as fsm_module

    monkeypatch.setattr(fsm_module, "emit_feedback_event", lambda **_: "11112222-3333-4444-5555-666677778888")
    callback = _make_callback()
    ctx = _FakeContext()
    ctx.state[_FEEDBACK_FSM_KEY] = _AWAITING_COMMENT
    response = callback(ctx, _llm_request("the button was missing"))
    assert "ref FB-11112222" in response.content.parts[0].text


def test_cancel_while_awaiting_resets_without_recording(monkeypatch):
    monkeypatch.setenv("SGB_FEEDBACK_DISABLED", "true")
    callback = _make_callback()
    ctx = _FakeContext()
    ctx.state[_FEEDBACK_FSM_KEY] = _AWAITING_COMMENT
    response = callback(ctx, _llm_request("/cancel"))
    assert response.content.parts[0].text == "Feedback cancelled."
    assert ctx.state[_FEEDBACK_FSM_KEY] is None


def test_second_feedback_trigger_while_awaiting_is_treated_as_the_comment(monkeypatch):
    monkeypatch.setenv("SGB_FEEDBACK_DISABLED", "true")
    callback = _make_callback()
    ctx = _FakeContext()
    ctx.state[_FEEDBACK_FSM_KEY] = _AWAITING_COMMENT
    response = callback(ctx, _llm_request("/feedback"))
    assert "recorded" in response.content.parts[0].text
    assert ctx.state[_FEEDBACK_FSM_KEY] is None


def test_normal_message_is_not_intercepted():
    callback = _make_callback()
    ctx = _FakeContext()
    assert callback(ctx, _llm_request("what is clause 12.3?")) is None
