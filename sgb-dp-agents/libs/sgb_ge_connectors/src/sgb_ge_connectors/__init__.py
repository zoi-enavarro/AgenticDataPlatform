"""Governed Gemini Enterprise M365 connector bridge for pro-code ADK agents."""

from sgb_ge_connectors.config import (
    ConnectorConfig,
    OUTLOOK_CONNECTOR,
    ONEDRIVE_CONNECTOR,
    SHAREPOINT_CONNECTOR,
    get_connector_by_name,
    resolve_engine_id,
)
from sgb_ge_connectors.manifest import validate_connector_manifest
from sgb_ge_connectors.policy import (
    ConnectorPolicy,
    BLOCKED_TOOLS,
    READ_CAPABILITIES,
    default_readonly_policy,
    has_read_capability,
    is_tool_allowed,
    resolve_allowed_tools,
    resolve_search_data_store,
)

__all__ = [
    "ConnectorConfig",
    "OUTLOOK_CONNECTOR",
    "ONEDRIVE_CONNECTOR",
    "SHAREPOINT_CONNECTOR",
    "get_connector_by_name",
    "resolve_engine_id",
    "ConnectorPolicy",
    "BLOCKED_TOOLS",
    "READ_CAPABILITIES",
    "default_readonly_policy",
    "has_read_capability",
    "is_tool_allowed",
    "resolve_allowed_tools",
    "resolve_search_data_store",
    "validate_connector_manifest",
]
