"""Tests for SGB Weld Inspection Agent Memory Bank integration."""

import os
from unittest.mock import patch

from google.adk.memory.in_memory_memory_service import InMemoryMemoryService
from google.adk.memory.vertex_ai_memory_bank_service import VertexAiMemoryBankService
from google.adk.tools.load_memory_tool import LoadMemoryTool
from google.adk.tools.preload_memory_tool import PreloadMemoryTool

from sgb_weld_inspection_agent.agent import get_memory_service, root_agent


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


def test_root_agent_has_no_memory_tools():
    """A remembered verdict must never steer a new inspection (dev repeated an old wrong answer, 2026-11-26)."""
    import sgb_weld_inspection_agent.agent as agent_module

    tool_types = [type(t) for t in root_agent.tools]
    assert PreloadMemoryTool not in tool_types
    assert LoadMemoryTool not in tool_types
    assert not hasattr(agent_module, "after_agent_memory_callback")
