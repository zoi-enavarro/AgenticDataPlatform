from unittest.mock import MagicMock
from sgb_mcp_core.registry import RegistryClient, is_caller_entitled


def test_is_caller_entitled_with_named_user():
    manifest = {
        "name": "sgb-docx-templater-mcp",
        "entitlements": {
            "visibility": {
                "audiences": ["pro_code_agents"],
                "allowed_users": ["alice@sgb-smit.group"],
            },
            "execution": {
                "allowed_invoker_service_accounts": [
                    "sa-agent-legal-dev@ssg-prj-agents-dev.iam.gserviceaccount.com"
                ]
            },
        },
    }

    # Match via named user (case-insensitive)
    assert (
        is_caller_entitled(
            manifest,
            caller_identity="Alice@sgb-smit.group",
            audience="pro_code_agents",
        )
        is True
    )

    # Match via invoker service account
    assert (
        is_caller_entitled(
            manifest,
            caller_identity="sa-agent-legal-dev@ssg-prj-agents-dev.iam.gserviceaccount.com",
            audience="pro_code_agents",
        )
        is True
    )

    # Rejection: other user
    assert (
        is_caller_entitled(
            manifest,
            caller_identity="sa-unknown@project.iam.gserviceaccount.com",
            audience="pro_code_agents",
        )
        is False
    )

    # Rejection: wrong audience
    assert (
        is_caller_entitled(
            manifest,
            caller_identity="alice@sgb-smit.group",
            audience="external_public",
        )
        is False
    )


def test_registry_client_search_filters_unentitled_servers():
    mock_agent_registry = MagicMock()
    mock_agent_registry.search_mcp_servers.return_value = [
        {"name": "sgb-docx-templater-mcp", "endpoint_url": "https://docx.a.run.app"},
        {"name": "confidential-hr-mcp", "endpoint_url": "https://hr.a.run.app"},
    ]

    manifests = {
        "sgb-docx-templater-mcp": {
            "name": "sgb-docx-templater-mcp",
            "entitlements": {
                "visibility": {
                    "audiences": ["pro_code_agents"],
                    "allowed_users": ["alice@sgb-smit.group"],
                }
            },
        },
        "confidential-hr-mcp": {
            "name": "confidential-hr-mcp",
            "entitlements": {
                "visibility": {
                    "audiences": ["pro_code_agents"],
                    "allowed_users": ["hr.lead@sgb-smit.group"],
                }
            },
        },
    }

    client = RegistryClient(
        agent_registry_tool=mock_agent_registry,
        manifest_provider=lambda name: manifests.get(name, {}),
    )

    # Legal agent search: should only get docx templater, NOT hr mcp
    results = client.search_mcp_servers(
        query="templater",
        caller_identity="alice@sgb-smit.group",
        audience="pro_code_agents",
    )

    assert len(results) == 1
    assert results[0]["name"] == "sgb-docx-templater-mcp"
    mock_agent_registry.search_mcp_servers.assert_called_once_with(query="templater")


def test_registry_client_list_mcp_servers():
    mock_agent_registry = MagicMock()
    mock_agent_registry.list_mcp_servers.return_value = [
        {"name": "public-tool", "endpoint_url": "https://public.a.run.app"},
    ]

    manifests = {
        "public-tool": {
            "name": "public-tool",
            "entitlements": {
                "visibility": {
                    "audiences": ["pro_code_agents", "gemini_enterprise_internal"],
                }
            },
        }
    }

    client = RegistryClient(
        agent_registry_tool=mock_agent_registry,
        manifest_provider=lambda name: manifests.get(name, {}),
    )

    results = client.list_mcp_servers(audience="pro_code_agents")
    assert len(results) == 1
    assert results[0]["name"] == "public-tool"
