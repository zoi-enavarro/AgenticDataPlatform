import ast
from pathlib import Path
import pytest

from sgb_ge_connectors.toolset import (
    build_connector_tools_local,
    build_connector_tools_ge,
)
from sgb_ge_connectors.policy import ConnectorPolicy


def test_build_connector_tools_local():
    tools = build_connector_tools_local(
        connector_name="outlook",
        capabilities=["read_mail"],
        token_provider=lambda: "mock-token",
    )
    assert len(tools) > 0
    names = [getattr(t, "__name__", getattr(t, "name", str(t))) for t in tools]
    assert any("search_messages" in n for n in names)
    assert any("get_message" in n for n in names)
    assert "outlook_search" in names
    assert not any("send_mail" in n for n in names)


def test_build_connector_tools_ge():
    tools = build_connector_tools_ge(
        connector_name="outlook",
        capabilities=["read_mail"],
    )
    assert len(tools) > 0
    # Tools should be GeminiEnterpriseUserAuthorizedTool instances and match local tool count/names
    local_tools = build_connector_tools_local(
        connector_name="outlook",
        capabilities=["read_mail"],
        token_provider=lambda: "mock-token",
    )
    assert len(tools) == len(local_tools)
    for t in tools:
        assert hasattr(t, "run_async") or callable(t)


def test_search_tool_omitted_without_read_capability():
    local_tools = build_connector_tools_local(
        connector_name="onedrive",
        capabilities=["stage_files"],
        token_provider=lambda: "mock-token",
    )
    ge_tools = build_connector_tools_ge(
        connector_name="onedrive",
        capabilities=["stage_files"],
    )
    local_names = [getattr(t, "__name__", getattr(t, "name", str(t))) for t in local_tools]
    assert "onedrive_search" not in local_names
    assert len(local_tools) == len(ge_tools)


def test_outlook_search_uses_capability_data_store(monkeypatch):
    from sgb_ge_connectors.config import OUTLOOK_CONNECTOR
    from sgb_ge_connectors.client import DiscoveryEngineConnectorClient

    captured_stores = []

    def mock_search(self, query: str, data_store_id=None, page_size=10):
        captured_stores.append(data_store_id)
        return {"results": []}

    monkeypatch.setattr(DiscoveryEngineConnectorClient, "search_enterprise", mock_search)

    # Local builder with read_calendar only
    tools = build_connector_tools_local(
        connector_name="outlook",
        capabilities=["read_calendar"],
        token_provider=lambda: "mock-token",
    )
    search_tool = next(t for t in tools if getattr(t, "__name__", "") == "outlook_search")
    search_tool(query="team sync")
    assert captured_stores[-1] == OUTLOOK_CONNECTOR.data_stores["calendar"]

    # Local builder with read_contacts only
    tools_cnt = build_connector_tools_local(
        connector_name="outlook",
        capabilities=["read_contacts"],
        token_provider=lambda: "mock-token",
    )
    search_tool_cnt = next(t for t in tools_cnt if getattr(t, "__name__", "") == "outlook_search")
    search_tool_cnt(query="John Doe")
    assert captured_stores[-1] == OUTLOOK_CONNECTOR.data_stores["contact"]


def test_outlook_search_omitted_for_staging_only():
    local_tools = build_connector_tools_local(
        connector_name="outlook",
        capabilities=["stage_calendar_event"],
        token_provider=lambda: "mock-token",
    )
    ge_tools = build_connector_tools_ge(
        connector_name="outlook",
        capabilities=["stage_calendar_event"],
    )
    local_names = [getattr(t, "__name__", getattr(t, "name", str(t))) for t in local_tools]
    ge_names = [getattr(t, "__name__", getattr(t, "name", str(t))) for t in ge_tools]
    assert "outlook_search" not in local_names
    assert "outlook_search" not in ge_names


def test_no_mixed_auth_in_toolset_module():
    """Verify strictly via AST scan that local and delegated auth are never mixed in any function."""
    toolset_path = Path(__file__).parent.parent / "src" / "sgb_ge_connectors" / "toolset.py"
    tree = ast.parse(toolset_path.read_text(encoding="utf-8"))

    local_auth_symbols = {"google.auth", "gcloud", "is_adk_local_dev", "token_provider"}
    delegated_auth_symbols = {"GeminiEnterpriseUserAuthorizedTool", "get_delegated_access_token", "credential"}

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names = set()
            for child in ast.walk(node):
                if isinstance(child, ast.Name):
                    names.add(child.id)
                elif isinstance(child, ast.Attribute):
                    names.add(child.attr)

            has_local = any(s in names for s in local_auth_symbols)
            has_delegated = any(s in names for s in delegated_auth_symbols)

            assert not (has_local and has_delegated), (
                f"Function '{node.name}' violates ADR-016 by mixing local auth and delegated auth!"
            )
