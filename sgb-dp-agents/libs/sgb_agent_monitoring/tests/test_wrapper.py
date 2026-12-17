import os
from types import SimpleNamespace

import pytest

from sgb_agent_monitoring import FeedbackPlugin, with_feedback


class FakeAgent:
    def __init__(self):
        self.tools = []
        self.instruction = "You are a helpful agent."
        self.before_model_callback = None


@pytest.fixture(autouse=True)
def _feedback_disabled(monkeypatch):
    monkeypatch.setenv("SGB_FEEDBACK_DISABLED", "true")
    monkeypatch.delenv("SGB_FEEDBACK_SALT", raising=False)
    yield


def test_with_feedback_adds_tool_callback_instruction_and_plugin():
    agent = FakeAgent()

    result = with_feedback(agent, agent_name="sgb_contract_agent", agent_version="0.1.0")

    assert result is agent
    assert len(agent.tools) == 1
    assert agent.tools[0].__name__ == "submit_feedback"
    assert agent.before_model_callback is not None
    assert "feedback" in agent.instruction.lower()
    assert isinstance(agent.sgb_feedback_plugin, FeedbackPlugin)


def test_with_feedback_requires_salt_unless_disabled(monkeypatch):
    monkeypatch.delenv("SGB_FEEDBACK_DISABLED", raising=False)
    monkeypatch.delenv("SGB_FEEDBACK_SALT", raising=False)
    agent = FakeAgent()

    with pytest.raises(RuntimeError):
        with_feedback(agent, agent_name="a", agent_version="0.1.0")


def test_with_feedback_uses_real_salt_when_provided(monkeypatch):
    monkeypatch.delenv("SGB_FEEDBACK_DISABLED", raising=False)
    monkeypatch.setenv("SGB_FEEDBACK_SALT", "prod-salt")
    agent = FakeAgent()

    with_feedback(agent, agent_name="a", agent_version="0.1.0", environment="prod")

    assert agent.sgb_feedback_plugin is not None


def test_submit_feedback_tool_is_end_to_end_wired():
    agent = FakeAgent()
    with_feedback(agent, agent_name="sgb_contract_agent", agent_version="0.1.0")
    submit_feedback = agent.tools[0]
    tool_context = SimpleNamespace(session=SimpleNamespace(id="s", user_id="u"), user_id="u")

    result = submit_feedback(rating="positive", category="other", comment="", tool_context=tool_context)

    assert result == {"status": "recorded"}


def test_fsm_callback_is_end_to_end_wired():
    agent = FakeAgent()
    with_feedback(agent, agent_name="sgb_contract_agent", agent_version="0.1.0")
    ctx = SimpleNamespace(state={}, session=SimpleNamespace(id="s"), user_id="u")
    part = SimpleNamespace(text="/feedback")
    content = SimpleNamespace(role="user", parts=[part])
    llm_request = SimpleNamespace(contents=[content])

    response = agent.before_model_callback(ctx, llm_request)

    assert response is not None
    assert "pseudonymized" in response.content.parts[0].text


def test_with_feedback_attaches_finops_labels_and_composes_callback(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "ssg-prj-agent-apps-prod")
    monkeypatch.setenv("SGB_FEEDBACK_SALT", "mock-prod-salt")
    monkeypatch.delenv("SGB_FEEDBACK_DISABLED", raising=False)
    monkeypatch.delenv("SGB_WORKLOAD", raising=False)
    # Fake existing callback to verify composition
    called_existing = []

    def mock_existing_callback(ctx, req):
        called_existing.append(True)
        return None

    agent = FakeAgent()
    agent.before_model_callback = mock_existing_callback

    with_feedback(agent, agent_name="sgb_deal_desk_agent", agent_version="0.2.0")

    # 1. Check generate_content_config labels
    assert hasattr(agent, "generate_content_config")
    assert agent.generate_content_config.labels["adk_agent_name"] == "sgb_deal_desk_agent"
    assert agent.generate_content_config.labels["environment"] == "prod"
    assert agent.generate_content_config.labels["workload"] == "production"

    # 2. Check composed callback execution on normal request
    ctx = SimpleNamespace(state={}, session=SimpleNamespace(id="s"), user_id="u")
    part = SimpleNamespace(text="Normal user query")
    content = SimpleNamespace(role="user", parts=[part])
    llm_request = SimpleNamespace(contents=[content], config=SimpleNamespace(labels={}))

    resp = agent.before_model_callback(ctx, llm_request)
    assert resp is None
    assert called_existing == [True]
    assert llm_request.config.labels["adk_agent_name"] == "sgb_deal_desk_agent"
    assert llm_request.config.labels["environment"] == "prod"


@pytest.mark.anyio
async def test_with_feedback_supports_list_of_sync_and_async_callbacks(monkeypatch):
    monkeypatch.setenv("SGB_FEEDBACK_SALT", "mock-prod-salt")
    monkeypatch.delenv("SGB_FEEDBACK_DISABLED", raising=False)
    call_order = []

    def sync_cb(ctx, req):
        call_order.append("sync")
        return None

    async def async_cb(ctx, req):
        call_order.append("async")
        return None

    agent = FakeAgent()
    agent.before_model_callback = [sync_cb, async_cb]

    with_feedback(agent, agent_name="sgb_contract_agent", agent_version="0.1.0")

    ctx = SimpleNamespace(state={}, session=SimpleNamespace(id="s"), user_id="u")
    part = SimpleNamespace(text="Normal user query")
    content = SimpleNamespace(role="user", parts=[part])
    llm_request = SimpleNamespace(contents=[content], config=SimpleNamespace(labels={}))

    res = agent.before_model_callback(ctx, llm_request)
    if hasattr(res, "__await__"):
        res = await res
    assert res is None
    assert call_order == ["sync", "async"]


def test_with_feedback_prevents_double_execution_when_caller_wraps_manually(monkeypatch):
    monkeypatch.setenv("SGB_FEEDBACK_SALT", "mock-prod-salt")
    monkeypatch.delenv("SGB_FEEDBACK_DISABLED", raising=False)
    call_order = []

    def existing_cb(ctx, req):
        call_order.append("existing")
        return None

    agent = FakeAgent()
    agent.before_model_callback = existing_cb

    with_feedback(agent, agent_name="sgb_contract_agent", agent_version="0.1.0")
    feedback_cb = agent.before_model_callback

    def manual_combined(ctx, req):
        resp = feedback_cb(ctx, req)
        if resp is not None:
            return resp
        return existing_cb(ctx, req)

    agent.before_model_callback = manual_combined

    ctx = SimpleNamespace(state={}, session=SimpleNamespace(id="s"), user_id="u")
    part = SimpleNamespace(text="Normal user query")
    content = SimpleNamespace(role="user", parts=[part])
    llm_request = SimpleNamespace(contents=[content], config=SimpleNamespace(labels={}))

    res = agent.before_model_callback(ctx, llm_request)
    assert res is None
    assert call_order == ["existing"]
    assert llm_request.config.labels["adk_agent_name"] == "sgb_contract_agent"

