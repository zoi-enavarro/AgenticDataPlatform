"""Manifest validation helper for M365 connectors declared in tools.connectors."""

from __future__ import annotations

from typing import Any

from sgb_ge_connectors.config import KNOWN_CONNECTORS
from sgb_ge_connectors.policy import (
    BLOCKED_TOOLS,
    CAPABILITY_TOOL_CATALOG,
    ConnectorPolicy,
)

CONNECTOR_NAMES = set(KNOWN_CONNECTORS.keys())


def validate_connector_manifest(manifest: dict[str, Any]) -> list[str]:
    """Validate tools.connectors in an agent manifest dict.

    Returns a list of validation problem strings (empty if valid).
    """
    problems: list[str] = []
    tools = manifest.get("tools")
    if not isinstance(tools, dict):
        return ["manifest 'tools' must be a mapping"]

    connectors = tools.get("connectors")
    if connectors is None:
        return []

    if not isinstance(connectors, list):
        return ["tools.connectors must be a list"]

    for conn in connectors:
        if not isinstance(conn, dict) or not isinstance(conn.get("name"), str) or not conn.get("name"):
            problems.append("tools.connectors entries need a non-empty name")
            continue

        name = conn["name"]
        if name not in CONNECTOR_NAMES:
            problems.append(
                f"tools.connectors '{name}' must be one of: {', '.join(sorted(CONNECTOR_NAMES))}"
            )
            continue

        caps = conn.get("capabilities")
        if not isinstance(caps, list) or not caps or not all(isinstance(c, str) and c for c in caps):
            problems.append(f"tools.connectors '{name}' needs a non-empty capabilities list")
            continue

        # Check for blocked tools or capabilities
        for cap in caps:
            if cap in BLOCKED_TOOLS:
                problems.append(
                    f"tools.connectors '{name}': capability '{cap}' is blocked by platform policy"
                )

        # Validate with ConnectorPolicy
        try:
            ConnectorPolicy(connector_name=name, capabilities=caps)
        except ValueError as exc:
            problems.append(f"tools.connectors '{name}': {exc}")

    return problems
