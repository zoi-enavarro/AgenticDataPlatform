"""Unit tests for the canonical MCP starter template server.

Validates:
- Health check /healthz probe behavior (200 healthy vs 503 emergency disabled)
- ADR-010 §10 Fail-Closed Delegated OAuth Token Hopping
- Emergency kill-switch enforcement on tool execution
- Token bucket rate limiter enforcement
- ADR-011 telemetry emission
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

from sgb_mcp_core.exceptions import (
    AuthenticationRequiredError,
    RateLimitExceededError,
    ToolDisabledEmergencyError,
)


def _load_server_module():
    """Dynamically load server.py whether directory is {{name}} or instantiated name."""
    src_dir = Path(__file__).parent.parent / "src"
    candidates = list(src_dir.glob("*/server.py"))
    if not candidates:
        raise FileNotFoundError(f"Could not find server.py under {src_dir}")
    server_path = candidates[0]

    spec = importlib.util.spec_from_file_location("mcp_server", server_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def server_mod():
    return _load_server_module()


@pytest.fixture
def http_client(server_mod):
    app = server_mod.mcp.streamable_http_app()
    return TestClient(app)


def test_healthz_healthy(http_client, server_mod):
    """Verify /healthz returns 200 OK with service metadata when healthy."""
    with patch.dict(os.environ, {"SGB_MCP_ENABLED": "true"}, clear=False):
        response = http_client.get("/healthz")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == server_mod.SERVICE_NAME
        assert data["version"] == "1.0.0"
        assert "leanix_app_id" in data


def test_healthz_disabled_by_emergency_killswitch(http_client, server_mod):
    """Verify /healthz returns 503 when global kill-switch is active."""
    with patch.dict(os.environ, {"SGB_MCP_ENABLED": "false"}, clear=False):
        response = http_client.get("/healthz")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "disabled"
        assert data["error"] == "TOOL_DISABLED_EMERGENCY"


def test_sample_tool_fails_closed_without_delegated_token(server_mod):
    """Verify sample_tool immediately raises AuthenticationRequiredError without token."""
    with patch.dict(os.environ, {"SGB_MCP_ENABLED": "true"}, clear=False):
        with pytest.raises(AuthenticationRequiredError) as exc_info:
            server_mod.sample_tool(query="test_query")
        assert "AUTH_REQUIRED" in str(exc_info.value)


def test_sample_tool_succeeds_with_delegated_token(server_mod):
    """Verify sample_tool executes successfully when valid delegated token is provided."""
    with patch.dict(os.environ, {"SGB_MCP_ENABLED": "true"}, clear=False):
        result = server_mod.sample_tool(
            query="test_contract_search",
            delegated_token="ya29.test_valid_user_oauth_token",
            caller_identity="sa-agent-test@ssg-prj-agents-dev.iam.gserviceaccount.com",
        )
        assert "Governed tool execution successful" in result
        assert "test_contract_search" in result
        assert "sa-agent-test@ssg-prj-agents-dev.iam.gserviceaccount.com" in result


def test_sample_tool_fails_when_killswitch_active(server_mod):
    """Verify sample_tool raises ToolDisabledEmergencyError when kill-switch is active."""
    with patch.dict(os.environ, {"SGB_MCP_ENABLED": "false"}, clear=False):
        with pytest.raises(ToolDisabledEmergencyError) as exc_info:
            server_mod.sample_tool(
                query="test_query",
                delegated_token="valid_token",
            )
        assert "TOOL_DISABLED_EMERGENCY" in str(exc_info.value)


def test_sample_tool_rate_limiting(server_mod):
    """Verify sample_tool raises RateLimitExceededError when caller bursts over limit."""
    caller = "sa-spammer@ssg-prj-agents-dev.iam.gserviceaccount.com"
    server_mod.limiter.reset(caller)

    with patch.dict(os.environ, {"SGB_MCP_ENABLED": "true"}, clear=False):
        # Consume all burst tokens (default burst is 10)
        for _ in range(server_mod.RATE_LIMIT_BURST):
            server_mod.sample_tool(
                query="batch_query",
                delegated_token="valid_token",
                caller_identity=caller,
            )

        # 11th request must raise RateLimitExceededError
        with pytest.raises(RateLimitExceededError) as exc_info:
            server_mod.sample_tool(
                query="batch_query",
                delegated_token="valid_token",
                caller_identity=caller,
            )
        assert "RATE_LIMIT_EXCEEDED" in str(exc_info.value)

    # Clean up limiter state for caller
    server_mod.limiter.reset(caller)


def test_sample_tool_telemetry_emission(server_mod):
    """Verify sample_tool emits an ADR-011 mcp_tool_invocation telemetry event."""
    emitted_payloads = []

    def mock_sink(log_name, payload):
        emitted_payloads.append((log_name, payload))

    with patch.object(server_mod, "emit_mcp_tool_invocation", wraps=server_mod.emit_mcp_tool_invocation) as mock_emit:
        with patch.dict(os.environ, {"SGB_MCP_ENABLED": "true"}, clear=False):
            server_mod.sample_tool(
                query="telemetry_test_query",
                delegated_token="valid_token",
                caller_identity="sa-agent-test@ssg-prj-agents-dev.iam.gserviceaccount.com",
            )

        assert mock_emit.called
        call_kwargs = mock_emit.call_args.kwargs
        assert call_kwargs["tool_name"] == "sample_tool"
        assert call_kwargs["mcp_service"] == server_mod.SERVICE_NAME
        assert call_kwargs["success"] is True
        assert call_kwargs["risk_tier"] == "tier1_read"
        assert call_kwargs["agent_name"] == "sa-agent-test@ssg-prj-agents-dev.iam.gserviceaccount.com"
