"""Guards for how the agent is wired. Each one is a failure that only showed up on the deployed engine."""

from google.adk.tools.agent_tool import AgentTool

from sgb_deal_desk_agent.agent import root_agent


def test_risk_agent_tool_does_not_propagate_grounding_metadata():
    # With propagate_grounding_metadata=True the Vertex AI session service of the deployed engine fails with
    # "AttributeError: 'dict' object has no attribute 'model_dump'" and the buyer gets no answer.
    tools = [t for t in root_agent.tools if isinstance(t, AgentTool)]
    assert [t.agent.name for t in tools] == ["risk_news_agent"]
    assert all(not t.propagate_grounding_metadata for t in tools)


def test_no_session_is_written_to_memory_and_the_prompt_does_not_mention_it():
    # Spec section 7: buyer inputs (volumes, prices, news text) are not stored beyond the session.
    assert not root_agent.after_agent_callback
    from pathlib import Path

    prompt = (Path(__file__).resolve().parents[1] / "sgb_deal_desk_agent" / "instructions" / "agent.md").read_text(encoding="utf-8")
    assert "memory" not in prompt.lower()


def test_feedback_is_wired_into_the_app():
    # ADR-011: /feedback is handled by the plugin and submit_feedback is a tool, or nothing is ever collected.
    from sgb_deal_desk_agent.agent import app

    assert root_agent.sgb_feedback_plugin in app.plugins
    assert "submit_feedback" in [getattr(t, "__name__", getattr(t, "name", "")) for t in root_agent.tools]


def test_model_calls_use_the_delegated_user_token_outside_local_dev(monkeypatch):
    # ADR-016: deployed, every model call (root and news sub-agent, both built by llm.build_llm) runs under the
    # connected user's OAuth token, and the root agent blocks model calls that have no token.
    from sgb_agent_auth import DelegatedUserCredentials

    from sgb_deal_desk_agent import llm

    captured: dict = {}
    monkeypatch.setattr(llm, "Gemini", lambda **kw: captured.update(kw))
    llm._build_ge_llm()
    assert isinstance(captured["client_kwargs"]["credentials"], DelegatedUserCredentials)

    captured.clear()
    llm._build_local_llm()
    assert "client_kwargs" not in captured

    assert root_agent.before_model_callback is not None
