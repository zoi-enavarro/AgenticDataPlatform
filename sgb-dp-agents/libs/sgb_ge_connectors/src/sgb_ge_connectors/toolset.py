"""ADK Tool builders for Gemini Enterprise M365 connectors adhering to ADR-016 dual-path auth."""

from __future__ import annotations
from typing import Any, Callable, Dict, List, Optional
import functools

from sgb_agent_auth.ge_authorized_tool import GeminiEnterpriseUserAuthorizedTool
from sgb_ge_connectors.client import DiscoveryEngineConnectorClient
from sgb_ge_connectors.config import get_connector_by_name
from sgb_ge_connectors.policy import (
    ConnectorPolicy,
    has_read_capability,
    resolve_allowed_tools,
    resolve_search_data_store,
)


def _create_raw_tool(
    connector_name: str,
    tool_name: str,
    invoke_fn: Callable[[str, str, Dict[str, Any]], Dict[str, Any]],
) -> Callable[..., Any]:
    """Creates a base callable tool function for a specific connector tool."""
    cfg = get_connector_by_name(connector_name)

    @functools.wraps(_create_raw_tool)
    def tool_func(**kwargs: Any) -> Dict[str, Any]:
        return invoke_fn(cfg.name, tool_name, kwargs)

    tool_func.__name__ = f"{cfg.name}_{tool_name}"
    tool_func.__doc__ = f"Executes {tool_name} on the {cfg.name} connector in Gemini Enterprise."
    return tool_func


def build_connector_tools_local(
    connector_name: str,
    capabilities: List[str],
    token_provider: Callable[[], str],
    project_id: str | None = None,
    project_number: str | None = None,
    location: str | None = None,
    engine_id: str | None = None,
) -> List[Callable[..., Any]]:
    """Builds ADK-compatible tools for local development using local bearer token provider."""
    policy = ConnectorPolicy(connector_name=connector_name, capabilities=capabilities)
    client = DiscoveryEngineConnectorClient(
        token_provider=token_provider,
        policy=policy,
        project_id=project_id,
        project_number=project_number,
        location=location,
        engine_id=engine_id,
    )
    allowed_tools = resolve_allowed_tools(policy)
    tools: List[Callable[..., Any]] = []

    for t_name in sorted(allowed_tools):
        t = _create_raw_tool(connector_name, t_name, client.invoke_tool)
        tools.append(t)

    # Add search tool for this connector only when capabilities grant read access to a data store
    target_data_store_id = resolve_search_data_store(policy)
    if target_data_store_id:
        cfg = get_connector_by_name(connector_name)
        search_tool_name = f"{cfg.name}_search"

        def search_func(query: str, page_size: int = 10) -> Dict[str, Any]:
            return client.search_enterprise(
                query=query, data_store_id=target_data_store_id, page_size=page_size
            )

        search_func.__name__ = search_tool_name
        search_func.__doc__ = (
            f"Federated semantic search across {cfg.name} documents and items."
        )
        tools.append(search_func)

    return tools


def _extract_delegated_token(credential: Any) -> str:
    """Extracts the user access token from a delegated session credential."""
    access_token = None
    if isinstance(credential, dict):
        access_token = credential.get("access_token") or credential.get("accessToken")
    elif hasattr(credential, "access_token"):
        access_token = getattr(credential, "access_token")

    if not access_token or not isinstance(access_token, str):
        raise RuntimeError("No delegated user access token found in session credential.")
    return access_token


def _invoke_ge_tool_with_credential(
    connector_name: str,
    tool_name: str,
    kwargs: Dict[str, Any],
    credential: Any,
    project_id: str | None = None,
    project_number: str | None = None,
    location: str | None = None,
    engine_id: str | None = None,
    policy: ConnectorPolicy | None = None,
) -> Dict[str, Any]:
    """Helper that unpacks user delegation token from credential and invokes client."""
    access_token = _extract_delegated_token(credential)
    client = DiscoveryEngineConnectorClient(
        lambda: access_token,
        policy=policy,
        project_id=project_id,
        project_number=project_number,
        location=location,
        engine_id=engine_id,
    )
    return client.invoke_tool(connector_name, tool_name, kwargs)


def _search_ge_with_credential(
    connector_name: str,
    query: str,
    page_size: int,
    credential: Any,
    project_id: str | None = None,
    project_number: str | None = None,
    location: str | None = None,
    engine_id: str | None = None,
    policy: ConnectorPolicy | None = None,
) -> Dict[str, Any]:
    """Helper that unpacks user delegation token from credential and runs federated search."""
    access_token = _extract_delegated_token(credential)
    target_data_store_id = resolve_search_data_store(policy) if policy else None
    if not target_data_store_id:
        cfg = get_connector_by_name(connector_name)
        target_data_store_id = list(cfg.data_stores.values())[0] if cfg.data_stores else None
    client = DiscoveryEngineConnectorClient(
        lambda: access_token,
        policy=policy,
        project_id=project_id,
        project_number=project_number,
        location=location,
        engine_id=engine_id,
    )
    return client.search_enterprise(
        query=query, data_store_id=target_data_store_id, page_size=page_size
    )


def build_connector_tools_ge(
    connector_name: str,
    capabilities: List[str],
    project_id: str | None = None,
    project_number: str | None = None,
    location: str | None = None,
    engine_id: str | None = None,
    delegated_auth_id: str | None = None,
) -> List[Any]:
    """Builds ADK-compatible tools for deployed Cloud Run agents using GeminiEnterpriseUserAuthorizedTool."""
    policy = ConnectorPolicy(connector_name=connector_name, capabilities=capabilities)
    cfg = get_connector_by_name(connector_name)
    allowed_tools = resolve_allowed_tools(policy)
    tools: List[Any] = []

    for t_name in sorted(allowed_tools):
        def _target_fn(credential: Any = None, _t_name: str = t_name, **kwargs: Any) -> Dict[str, Any]:
            return _invoke_ge_tool_with_credential(
                connector_name=cfg.name,
                tool_name=_t_name,
                kwargs=kwargs,
                credential=credential,
                project_id=project_id,
                project_number=project_number,
                location=location,
                engine_id=engine_id,
                policy=policy,
            )

        _target_fn.__name__ = f"{cfg.name}_{t_name}"
        _target_fn.__doc__ = f"Executes {t_name} on {cfg.name} using user delegated credentials."

        tool_wrapper = GeminiEnterpriseUserAuthorizedTool(
            func=_target_fn,
            forward_credential=True,
            delegated_auth_id=delegated_auth_id,
        )
        tools.append(tool_wrapper)

    target_data_store_id = resolve_search_data_store(policy)
    if target_data_store_id:
        def _search_target_fn(
            query: str,
            page_size: int = 10,
            credential: Any = None,
        ) -> Dict[str, Any]:
            return _search_ge_with_credential(
                connector_name=cfg.name,
                query=query,
                page_size=page_size,
                credential=credential,
                project_id=project_id,
                project_number=project_number,
                location=location,
                engine_id=engine_id,
                policy=policy,
            )

        _search_target_fn.__name__ = f"{cfg.name}_search"
        _search_target_fn.__doc__ = (
            f"Federated semantic search across {cfg.name} documents and items."
        )

        search_wrapper = GeminiEnterpriseUserAuthorizedTool(
            func=_search_target_fn,
            forward_credential=True,
            delegated_auth_id=delegated_auth_id,
        )
        tools.append(search_wrapper)

    return tools
