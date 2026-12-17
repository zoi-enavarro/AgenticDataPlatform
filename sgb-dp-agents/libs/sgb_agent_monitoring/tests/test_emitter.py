from types import SimpleNamespace

from sgb_agent_monitoring.emitter import emit_feedback_event, emit_interaction_event


class _FakeContext:
    def __init__(self):
        self.session = SimpleNamespace(id="session-abc")
        self.user_id = "user-123"


def _kwargs(**overrides):
    base = dict(
        agent_name="demo_agent", agent_version="0.1.0", environment="dev", salt="",
        ctx=_FakeContext(),
    )
    base.update(overrides)
    return base


def test_disabled_emission_never_touches_gcp_but_still_returns_an_event_id(monkeypatch):
    monkeypatch.setenv("SGB_FEEDBACK_DISABLED", "true")
    # If this imported google.cloud.logging it would raise without credentials;
    # it must return cleanly instead.
    event_id = emit_feedback_event(**_kwargs(event_type="agent_feedback", rating="neutral", category="other", comment="x"))
    assert event_id


def test_emission_failure_is_caught_not_raised_but_still_returns_an_event_id(monkeypatch):
    monkeypatch.delenv("SGB_FEEDBACK_DISABLED", raising=False)
    import sgb_agent_monitoring.emitter as emitter_module

    def _boom():
        raise RuntimeError("no credentials")

    monkeypatch.setattr(emitter_module, "_client", _boom)
    event_id = emit_feedback_event(**_kwargs(event_type="agent_feedback", rating="neutral", category="other", comment="x"))
    assert event_id


def test_log_name_is_shared_by_all_agents(monkeypatch):
    monkeypatch.delenv("SGB_FEEDBACK_DISABLED", raising=False)
    captured = {}

    class _FakeLogger:
        def log_struct(self, payload):
            captured["payload"] = payload

    class _FakeClient:
        def logger(self, name):
            captured["log_name"] = name
            return _FakeLogger()

    import sgb_agent_monitoring.emitter as emitter_module

    monkeypatch.setattr(emitter_module, "_client", lambda: _FakeClient())
    emit_feedback_event(**_kwargs(agent_name="legal_agent", event_type="agent_feedback", rating="neutral", category="other", comment="x"))
    assert captured["log_name"] == "sgb-agent-feedback"


def test_emit_interaction_event_uses_the_same_shared_log_name(monkeypatch):
    monkeypatch.delenv("SGB_FEEDBACK_DISABLED", raising=False)
    captured = {}

    class _FakeLogger:
        def log_struct(self, payload):
            captured["payload"] = payload

    class _FakeClient:
        def logger(self, name):
            captured["log_name"] = name
            return _FakeLogger()

    import sgb_agent_monitoring.emitter as emitter_module

    monkeypatch.setattr(emitter_module, "_client", lambda: _FakeClient())
    event_id = emit_interaction_event(
        **_kwargs(
            agent_name="legal_agent", latency_ms=1, model="m", input_tokens=0,
            output_tokens=0, error=False, tool_calls=[],
        )
    )
    assert event_id
    assert captured["log_name"] == "sgb-agent-feedback"
    assert captured["payload"]["event_type"] == "agent_interaction"
