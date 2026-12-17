"""Path B Dynamic Discovery Client via Google Cloud Agent Registry.

Queries Agent Registry's MCP discovery server (agentregistry.googleapis.com/mcp)
and filters candidate servers in-process against each service's mcp.yaml entitlements.
Enforces design spec §2 and §3: Agent Registry is the single catalog, with client-side
entitlement ACL evaluation.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping

__all__ = ["RegistryClient", "is_caller_entitled"]


def is_caller_entitled(
    manifest: Mapping[str, Any],
    *,
    caller_identity: str | None = None,
    audience: str | None = None,
) -> bool:
    """Evaluate whether the given caller identity and audience match manifest entitlements.

    Enforces the following rules:
    1. Audience Check: If `entitlements.visibility.audiences` is specified, the caller's
       `audience` must be in the allowed audiences list.
    2. Identity Check (named users only, ADR-014; no groups):
       - If `allowed_users` is specified, `caller_identity` matching one of the named users
         (case-insensitive email) grants entitlement.
       - If `allowed_invoker_service_accounts` is specified, `caller_identity` matching grants entitlement.
       - If any restriction is defined and the caller matches none, access is denied.
    3. Open Access: If no users, accounts, or audiences are restricted, access is granted.
    """
    entitlements = manifest.get("entitlements", {})
    if not entitlements:
        return True

    visibility = entitlements.get("visibility", {})
    execution = entitlements.get("execution", {})

    # 1. Audience validation
    allowed_audiences = visibility.get("audiences", [])
    if allowed_audiences and audience:
        if audience not in allowed_audiences:
            return False
    elif allowed_audiences and not audience:
        # If audiences are restricted and caller specified no audience, reject
        return False

    allowed_users = {u.lower() for u in visibility.get("allowed_users", [])}

    allowed_service_accounts = set(execution.get("allowed_invoker_service_accounts", []))

    # If neither users nor service accounts are restricted, audience check was sufficient
    if not allowed_users and not allowed_service_accounts:
        return True

    # Check named users
    if allowed_users and caller_identity and caller_identity.lower() in allowed_users:
        return True

    # Check caller identity
    if allowed_service_accounts and caller_identity in allowed_service_accounts:
        return True

    return False


class RegistryClient:
    """Client for discovering MCP servers via Google Cloud Agent Registry with entitlement filtering."""

    def __init__(
        self,
        agent_registry_tool: Any = None,
        manifest_provider: Callable[[str], Mapping[str, Any]] | None = None,
    ):
        """Initialize RegistryClient.

        Args:
            agent_registry_tool: MCP client or object exposing search_mcp_servers and list_mcp_servers.
            manifest_provider: Function that resolves service name to its parsed mcp.yaml manifest.
        """
        self.registry_tool = agent_registry_tool
        self.manifest_provider = manifest_provider or (lambda _: {})

    def search_mcp_servers(
        self,
        query: str,
        *,
        caller_identity: str | None = None,
        audience: str | None = None,
    ) -> list[dict[str, Any]]:
        """Search Agent Registry for candidate MCP servers and filter by caller entitlements."""
        if self.registry_tool is None:
            return []

        if hasattr(self.registry_tool, "search_mcp_servers"):
            candidates = self.registry_tool.search_mcp_servers(query=query)
        elif callable(self.registry_tool):
            candidates = self.registry_tool("search_mcp_servers", query=query)
        else:
            candidates = []

        return self._filter_candidates(
            candidates,
            caller_identity=caller_identity,
            audience=audience,
        )

    def list_mcp_servers(
        self,
        *,
        caller_identity: str | None = None,
        audience: str | None = None,
    ) -> list[dict[str, Any]]:
        """List all MCP servers from Agent Registry and filter by caller entitlements."""
        if self.registry_tool is None:
            return []

        if hasattr(self.registry_tool, "list_mcp_servers"):
            candidates = self.registry_tool.list_mcp_servers()
        elif callable(self.registry_tool):
            candidates = self.registry_tool("list_mcp_servers")
        else:
            candidates = []

        return self._filter_candidates(
            candidates,
            caller_identity=caller_identity,
            audience=audience,
        )

    def _filter_candidates(
        self,
        candidates: list[dict[str, Any]],
        *,
        caller_identity: str | None,
        audience: str | None,
    ) -> list[dict[str, Any]]:
        filtered: list[dict[str, Any]] = []
        for candidate in candidates:
            service_name = candidate.get("name") or candidate.get("service_name")
            if not service_name:
                continue

            manifest = self.manifest_provider(service_name)
            if is_caller_entitled(
                manifest,
                caller_identity=caller_identity,
                audience=audience,
            ):
                filtered.append(candidate)

        return filtered
