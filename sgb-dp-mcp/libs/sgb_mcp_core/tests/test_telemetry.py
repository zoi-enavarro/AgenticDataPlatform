import uuid
from unittest.mock import MagicMock
from sgb_mcp_core.telemetry import (
    _log_name,
    emit_mcp_tool_invocation,
    build_mcp_tool_invocation_payload,
)


def test_log_name_per_entity_routing():
    # Known pro-code agent routes to agent's own log name
    assert (
        _log_name(agent_name="sgb_contract_agent", mcp_service="docx-templater")
        == "sgb-agent-feedback-sgb_contract_agent"
    )

    # Gemini Enterprise / citizen user (unknown caller) routes to MCP service's log name
    assert (
        _log_name(agent_name="unknown_caller", mcp_service="docx-templater")
        == "sgb-agent-feedback-mcp-docx-templater"
    )

    # Empty caller string routes to MCP service's log name
    assert (
        _log_name(agent_name="", mcp_service="enterprise-calc")
        == "sgb-agent-feedback-mcp-enterprise-calc"
    )


def test_payload_schema_conformance():
    payload = build_mcp_tool_invocation_payload(
        mcp_service="sgb-docx-templater-mcp",
        tool_name="generate_contract_report",
        tool_version="1.0.0",
        latency_ms=142,
        success=True,
        risk_tier="tier2_mutate",
        leanix_app_id="LX-SGB-DOCX-001",
        source_system="cloud_storage",
        user_hash="u_hash_123",
        session_hash="s_hash_456",
        agent_name="sgb_contract_agent",
        environment="dev",
    )

    assert payload["schema_version"] == 1
    assert payload["event_type"] == "mcp_tool_invocation"
    assert payload["agent_name"] == "sgb_contract_agent"
    assert payload["environment"] == "dev"
    assert payload["user_hash"] == "u_hash_123"
    assert payload["session_hash"] == "s_hash_456"

    # Valid UUID event_id
    uuid_obj = uuid.UUID(payload["event_id"])
    assert str(uuid_obj) == payload["event_id"]

    invocation = payload["mcp_invocation"]
    assert invocation["mcp_service"] == "sgb-docx-templater-mcp"
    assert invocation["tool_name"] == "generate_contract_report"
    assert invocation["tool_version"] == "1.0.0"
    assert invocation["latency_ms"] == 142
    assert invocation["success"] is True
    assert invocation["error_code"] is None
    assert invocation["risk_tier"] == "tier2_mutate"
    assert invocation["leanix_app_id"] == "LX-SGB-DOCX-001"
    assert invocation["source_system"] == "cloud_storage"


def test_emit_with_sink_fn():
    recorded = []

    def test_sink(log_name: str, payload: dict):
        recorded.append((log_name, payload))

    payload = emit_mcp_tool_invocation(
        mcp_service="sgb-docx-templater-mcp",
        tool_name="generate_contract_report",
        tool_version="1.0.0",
        latency_ms=85,
        success=True,
        risk_tier="tier2_mutate",
        agent_name="sgb_contract_agent",
        sink_fn=test_sink,
    )

    assert len(recorded) == 1
    log_name, logged_payload = recorded[0]
    assert log_name == "sgb-agent-feedback-sgb_contract_agent"
    assert logged_payload["mcp_invocation"]["latency_ms"] == 85
    assert payload == logged_payload


def test_emit_with_mock_cloud_logging_client():
    mock_client = MagicMock()
    mock_logger = MagicMock()
    mock_client.logger.return_value = mock_logger

    emit_mcp_tool_invocation(
        mcp_service="docx-templater",
        tool_name="check_status",
        tool_version="1.0.0",
        latency_ms=25,
        success=False,
        risk_tier="tier1_read",
        error_code="NOT_FOUND",
        client=mock_client,
    )

    mock_client.logger.assert_called_once_with("sgb-agent-feedback-mcp-docx-templater")
    mock_logger.log_struct.assert_called_once()
    args, kwargs = mock_logger.log_struct.call_args
    assert args[0]["event_type"] == "mcp_tool_invocation"
    assert kwargs.get("severity") == "ERROR"


def test_emit_fire_and_forget_handles_exceptions():
    def exploding_sink(log_name: str, payload: dict):
        raise RuntimeError("Cloud logging failure simulated")

    # Should not raise an exception
    payload = emit_mcp_tool_invocation(
        mcp_service="docx-templater",
        tool_name="test_tool",
        tool_version="1.0.0",
        latency_ms=10,
        success=True,
        risk_tier="tier1_read",
        sink_fn=exploding_sink,
    )
    assert payload["event_type"] == "mcp_tool_invocation"
