"""Tests for SGB Contract Agent Memory Bank integration."""

import os
from unittest.mock import patch

import pytest
from google.adk.memory.in_memory_memory_service import InMemoryMemoryService
from google.adk.memory.vertex_ai_memory_bank_service import VertexAiMemoryBankService
from google.adk.runners import Runner
from google.adk.sessions.in_memory_session_service import InMemorySessionService
from google.adk.tools.load_memory_tool import LoadMemoryTool
from google.adk.tools.preload_memory_tool import PreloadMemoryTool

from sgb_contract_agent.agent import get_memory_service, root_agent


def test_get_memory_service_default():
    """Verify default fallback returns InMemoryMemoryService."""
    with patch.dict(os.environ, {}, clear=True):
        service = get_memory_service()
        assert isinstance(service, InMemoryMemoryService)


def test_get_memory_service_vertex_when_agent_engine_id_set():
    """Verify VertexAiMemoryBankService is returned when AGENT_ENGINE_ID and project are set."""
    env = {
        "AGENT_ENGINE_ID": "1234567890",
        "GOOGLE_CLOUD_PROJECT": "test-project",
        "GOOGLE_CLOUD_LOCATION": "europe-west1",
    }
    with patch.dict(os.environ, env):
        service = get_memory_service()
        assert isinstance(service, VertexAiMemoryBankService)


def test_root_agent_includes_memory_tools():
    """Verify root_agent includes built-in PreloadMemoryTool and LoadMemoryTool."""
    tool_types = [type(t) for t in root_agent.tools]
    assert PreloadMemoryTool in tool_types
    assert LoadMemoryTool in tool_types


@pytest.mark.anyio
async def test_cross_session_memory_flow():
    """Simulate a multi-session interaction with InMemoryMemoryService and verify recall."""
    session_service = InMemorySessionService()
    memory_service = InMemoryMemoryService()

    runner = Runner(
        agent=root_agent,
        session_service=session_service,
        memory_service=memory_service,
        app_name="sgb_contract_review",
    )

    app_name = "sgb_contract_review"
    user_id = "test_user_123"

    # Create Session 1
    session_1 = await session_service.create_session(app_name=app_name, user_id=user_id)
    session_1.state["review_stage"] = "1"

    # Add conversation event to session 1
    from google.genai import types as genai_types
    from google.adk.events import Event

    event = Event(
        author="user",
        content=genai_types.Content(
            role="user",
            parts=[genai_types.Part.from_text(text="Customer Acme Corp prefers liability cap at 1x contract value.")],
        ),
    )
    await session_service.append_event(session=session_1, event=event)

    # Save Session 1 to memory
    await memory_service.add_session_to_memory(session_1)

    # Verify search_memory returns the persisted fact
    search_res = await memory_service.search_memory(app_name=app_name, user_id=user_id, query="Acme Corp liability cap")
    assert search_res is not None
    assert len(search_res.memories) > 0
    extracted_text = search_res.memories[0].content.parts[0].text
    assert "Acme Corp" in extracted_text
    assert "liability cap" in extracted_text
