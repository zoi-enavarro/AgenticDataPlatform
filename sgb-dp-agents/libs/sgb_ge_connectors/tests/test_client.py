import pytest
import httpx
from unittest.mock import patch, MagicMock

from sgb_ge_connectors.client import DiscoveryEngineConnectorClient
from sgb_ge_connectors.policy import ConnectorPolicy


def test_client_egress_guard():
    client = DiscoveryEngineConnectorClient(token_provider=lambda: "mock-token")
    # Allowed host
    assert client.is_allowed_url("https://eu-discoveryengine.googleapis.com/v1alpha/projects/123/locations/eu")
    # Disallowed host
    assert not client.is_allowed_url("https://graph.microsoft.com/v1.0/me")
    assert not client.is_allowed_url("https://evil.attacker.com/leak")

    with pytest.raises(PermissionError, match="External network egress blocked"):
        client._send_request("POST", "https://graph.microsoft.com/v1.0/me", json={})


def test_client_invoke_tool_blocked_by_policy():
    policy = ConnectorPolicy(connector_name="outlook", capabilities=["read_mail"])
    client = DiscoveryEngineConnectorClient(
        token_provider=lambda: "mock-token",
        policy=policy,
    )
    with pytest.raises(PermissionError, match="permanently blocked"):
        client.invoke_tool("outlook", "send_mail", {})


def test_client_invoke_tool_enforces_policy_even_when_none():
    client = DiscoveryEngineConnectorClient(token_provider=lambda: "mock-token", policy=None)
    # Blocked tool is rejected even when client.policy is None
    with pytest.raises(PermissionError, match="permanently blocked"):
        client.invoke_tool("outlook", "send_mail", {})
    # Write/stage tool is rejected by default read-only policy when client.policy is None
    with pytest.raises(PermissionError, match="not permitted under declared capabilities"):
        client.invoke_tool("outlook", "create_message", {"subject": "draft"})


def test_client_invoke_tool_blocks_calendar_attendees():
    policy = ConnectorPolicy(connector_name="outlook", capabilities=["stage_calendar_event"])
    client = DiscoveryEngineConnectorClient(token_provider=lambda: "mock-token", policy=policy)
    with pytest.raises(PermissionError, match="sends email invitations"):
        client.invoke_tool(
            "outlook",
            "create_calendar_event",
            {"subject": "Invite", "attendees": ["external@example.com"]},
        )


def test_client_invoke_tool_allowed(monkeypatch):
    policy = ConnectorPolicy(connector_name="outlook", capabilities=["read_mail"])
    client = DiscoveryEngineConnectorClient(
        token_provider=lambda: "mock-token",
        policy=policy,
    )

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "result": {
            "content": [{"type": "text", "text": "{\"messages\": []}"}]
        }
    }

    with patch.object(httpx.Client, "request", return_value=mock_resp) as mock_request:
        res = client.invoke_tool("outlook", "search_messages", {"query": "invoice"})
        assert "result" in res
        assert mock_request.called
        method, url = mock_request.call_args[0]
        assert method == "POST"
        assert "invokeConnectorMcp" in url
        kwargs = mock_request.call_args[1]
        assert kwargs["headers"]["Authorization"] == "Bearer mock-token"
        assert kwargs["json"]["method"] == "tools/call"
        assert kwargs["json"]["params"]["name"] == "search_messages"


def test_client_check_authorization():
    client = DiscoveryEngineConnectorClient(token_provider=lambda: "mock-token")

    # Authorized case
    mock_ok = MagicMock()
    mock_ok.status_code = 200
    mock_ok.json.return_value = {"accessToken": "secret-token", "expireTime": "2026-10-29T12:00:00Z"}
    with patch.object(httpx.Client, "request", return_value=mock_ok):
        res = client.check_authorization("outlook")
        assert res["authorized"] is True
        assert res["status"] == "AUTHORIZED"
        # Verify access token itself is NOT present in the returned dict
        assert "accessToken" not in res
        assert "secret-token" not in str(res)

    # Unauthorized case (404 NO_USER_AUTHORIZATION)
    mock_404 = MagicMock()
    mock_404.status_code = 404
    mock_404.text = "NO_USER_AUTHORIZATION"
    mock_404.headers = {"content-type": "application/json"}
    mock_404.json.return_value = {"error": {"message": "NO_USER_AUTHORIZATION"}}
    with patch.object(httpx.Client, "request", return_value=mock_404):
        res = client.check_authorization("outlook")
        assert res["authorized"] is False
        assert res["status"] == "NO_USER_AUTHORIZATION"

