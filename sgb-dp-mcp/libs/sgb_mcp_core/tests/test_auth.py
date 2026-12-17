import os
import pytest
from sgb_mcp_core.auth import (
    extract_security_context,
    get_delegated_user_token,
    check_emergency_killswitch,
    is_emergency_killswitch_active,
    AuthenticationRequiredError,
    ToolDisabledEmergencyError,
)


def test_missing_delegated_token_fails_closed():
    headers = {"authorization": "Bearer agent-oidc-token"}
    ctx = extract_security_context(headers)
    assert ctx.transport_token == "agent-oidc-token"
    assert ctx.delegated_user_token is None

    # Must fail closed immediately; never fall back to ADC
    with pytest.raises(AuthenticationRequiredError) as exc_info:
        get_delegated_user_token(ctx)
    assert "AUTH_REQUIRED" in str(exc_info.value)
    assert exc_info.value.status_code == 401


def test_valid_delegated_token_extracted():
    headers = {
        "authorization": "Bearer agent-oidc-token",
        "x-delegated-authorization": "Bearer user-oauth-access-token",
    }
    ctx = extract_security_context(headers)
    token = get_delegated_user_token(ctx)
    assert token == "user-oauth-access-token"
    assert ctx.transport_token == "agent-oidc-token"


def test_case_insensitive_header_lookup():
    headers = {
        "Authorization": "Bearer agent-token-123",
        "X-Delegated-Authorization": "Bearer delegated-token-456",
        "X-Caller-Identity": "sa-agent-test@project.iam.gserviceaccount.com",
    }
    ctx = extract_security_context(headers)
    assert ctx.transport_token == "agent-token-123"
    assert ctx.delegated_user_token == "delegated-token-456"
    assert ctx.caller_identity == "sa-agent-test@project.iam.gserviceaccount.com"


def test_empty_or_whitespace_delegated_token_fails_closed():
    headers = {
        "authorization": "Bearer agent-oidc-token",
        "x-delegated-authorization": "Bearer    ",
    }
    ctx = extract_security_context(headers)
    with pytest.raises(AuthenticationRequiredError) as exc_info:
        get_delegated_user_token(ctx)
    assert "AUTH_REQUIRED" in str(exc_info.value)


def test_emergency_killswitch_global(monkeypatch):
    monkeypatch.setenv("SGB_MCP_ENABLED", "false")
    assert is_emergency_killswitch_active() is True
    with pytest.raises(ToolDisabledEmergencyError) as exc_info:
        check_emergency_killswitch()
    assert "TOOL_DISABLED_EMERGENCY" in str(exc_info.value)
    assert exc_info.value.status_code == 503


def test_emergency_killswitch_service_specific(monkeypatch):
    monkeypatch.setenv("SGB_MCP_ENABLED", "true")
    monkeypatch.setenv("SGB_MCP_ENABLED_LEGAL_DOCX", "false")
    assert is_emergency_killswitch_active("legal-docx") is True
    with pytest.raises(ToolDisabledEmergencyError) as exc_info:
        check_emergency_killswitch("legal-docx")
    assert "TOOL_DISABLED_EMERGENCY" in str(exc_info.value)

    # Other services still enabled
    assert is_emergency_killswitch_active("calc-engine") is False
    check_emergency_killswitch("calc-engine")  # Should not raise
