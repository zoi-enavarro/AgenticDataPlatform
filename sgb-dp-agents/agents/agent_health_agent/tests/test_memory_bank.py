"""Tests for Agent Health Agent Memory Bank integration."""

import os
from unittest.mock import patch

from google.adk.memory.in_memory_memory_service import InMemoryMemoryService
from google.adk.memory.vertex_ai_memory_bank_service import VertexAiMemoryBankService
from google.adk.tools.load_memory_tool import LoadMemoryTool
from google.adk.tools.preload_memory_tool import PreloadMemoryTool

from agent_health_agent.agent import get_memory_service, root_agent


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
