"""Discovery Engine v1alpha client with zero-egress enforcement and token handling."""

from __future__ import annotations
import os
from typing import Any, Callable, Dict, Optional
from urllib.parse import urlparse

import httpx

from sgb_ge_connectors.config import (
    DEFAULT_LOCATION,
    DEFAULT_PROJECT_ID,
    DEFAULT_PROJECT_NUMBER,
    get_connector_by_name,
    get_discovery_engine_base_url,
    get_parent_path,
    resolve_engine_id,
)
from sgb_ge_connectors.policy import (
    BLOCKED_TOOLS,
    ConnectorPolicy,
    default_readonly_policy,
)

# Strict allowlist of target domains permitted for connector operations.
# Under no circumstances should agent credentials or requests be routed outside Google Cloud.
ALLOWED_HOSTS = frozenset({
    "eu-discoveryengine.googleapis.com",
    "discoveryengine.googleapis.com",
})


class DiscoveryEngineConnectorClient:
    """Client for invoking Gemini Enterprise Discovery Engine connector tools and search."""

    def __init__(
        self,
        token_provider: Callable[[], str],
        policy: Optional[ConnectorPolicy] = None,
        project_id: str | None = None,
        project_number: str | None = None,
        location: str | None = None,
        engine_id: str | None = None,
        timeout: float = 60.0,
    ):
        self.token_provider = token_provider
        self.policy = policy
        self.project_id = project_id or os.getenv("GE_PROJECT_ID", DEFAULT_PROJECT_ID)
        self.project_number = project_number or os.getenv("GE_PROJECT_NUMBER", DEFAULT_PROJECT_NUMBER)
        self.location = location or os.getenv("GE_LOCATION", DEFAULT_LOCATION)
        self.engine_id = resolve_engine_id(engine_id=engine_id, project_id=project_id)
        self.timeout = timeout

        self.base_url = get_discovery_engine_base_url(self.location)
        self.parent_path = get_parent_path(self.project_number, self.location)

    def is_allowed_url(self, url: str) -> bool:
        parsed = urlparse(url)
        return parsed.scheme == "https" and parsed.hostname in ALLOWED_HOSTS

    def _get_headers(self) -> Dict[str, str]:
        token = self.token_provider()
        if not token:
            raise RuntimeError("No OAuth/Bearer token provided to DiscoveryEngineConnectorClient.")
        return {
            "Authorization": f"Bearer {token}",
            "x-goog-user-project": self.project_id,
            "Content-Type": "application/json",
        }

    def _send_request(self, method: str, url: str, **kwargs) -> Dict[str, Any]:
        if not self.is_allowed_url(url):
            raise PermissionError(
                f"External network egress blocked: target URL '{url}' is outside allowed Discovery Engine domains."
            )
        headers = self._get_headers()
        if "headers" in kwargs:
            headers.update(kwargs.pop("headers"))

        with httpx.Client(timeout=self.timeout) as client:
            resp = client.request(method, url, headers=headers, **kwargs)

            # Special case for 404 NO_USER_AUTHORIZATION
            if resp.status_code == 404 and "NO_USER_AUTHORIZATION" in resp.text:
                return {
                    "error": "NO_USER_AUTHORIZATION",
                    "status_code": 404,
                    "message": "User OAuth token not found or consent not yet granted in Gemini Enterprise UI.",
                    "details": resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text,
                }
            resp.raise_for_status()
            return resp.json()

    def list_tools(self, connector_name: str) -> Dict[str, Any]:
        """Lists MCP tools exposed by a specific Gemini Enterprise connector."""
        cfg = get_connector_by_name(connector_name)
        url = f"{self.base_url}/{self.parent_path}/collections/{cfg.collection_id}/dataConnector:invokeConnectorMcp"
        data = self._send_request("POST", url, json={"method": "tools/list"})
        tools = data.get("result", {}).get("tools", [])

        # Fallback to dynamicTools on collection if tools/list empty
        if not tools:
            dc_url = f"{self.base_url}/{self.parent_path}/collections/{cfg.collection_id}/dataConnector"
            dc_resp = self._send_request("GET", dc_url)
            dyn_tools = [
                {
                    "name": t.get("name"),
                    "displayName": t.get("displayName"),
                    "description": t.get("description"),
                    "inputSchema": t.get("schema"),
                }
                for t in dc_resp.get("dynamicTools", [])
                if t.get("enabled", True)
            ]
            if dyn_tools:
                data["result"] = {"tools": dyn_tools, "source": "dataConnector.dynamicTools"}

        return data

    def check_authorization(self, connector_name: str) -> Dict[str, Any]:
        """Checks if active user OAuth authorization exists for this connector without exposing tokens."""
        cfg = get_connector_by_name(connector_name)
        url = f"{self.base_url}/{self.parent_path}/collections/{cfg.collection_id}/dataConnector:acquireAccessToken"
        try:
            resp = self._send_request("POST", url, json={})
            if isinstance(resp, dict) and resp.get("error") == "NO_USER_AUTHORIZATION":
                return {
                    "authorized": False,
                    "connector": connector_name,
                    "status": "NO_USER_AUTHORIZATION",
                    "hint": f"Authorize this connector in Gemini Enterprise web UI for '{connector_name}'.",
                }
            return {
                "authorized": True,
                "connector": connector_name,
                "status": "AUTHORIZED",
            }
        except Exception as e:
            return {
                "authorized": False,
                "connector": connector_name,
                "error": str(e),
            }

    def invoke_tool(
        self,
        connector_name: str,
        tool_name: str,
        arguments: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Executes a tool on the connector via dataConnector:invokeConnectorMcp."""
        cfg = get_connector_by_name(connector_name)

        # Unconditionally enforce platform blocklist and capability policy
        if tool_name in BLOCKED_TOOLS:
            raise PermissionError(
                f"Tool '{tool_name}' is permanently blocked by SGB platform security policy."
            )
        active_policy = self.policy or default_readonly_policy(cfg.name)
        active_policy.assert_tool_arguments_allowed(tool_name, arguments)

        cleaned_args = dict(arguments)

        url = f"{self.base_url}/{self.parent_path}/collections/{cfg.collection_id}/dataConnector:invokeConnectorMcp"
        payload = {
            "method": "tools/call",
            "engine": f"{self.parent_path}/collections/default_collection/engines/{self.engine_id}",
            "params": {
                "name": tool_name,
                "arguments": cleaned_args,
            },
        }
        return self._send_request("POST", url, json=payload)

    def search_enterprise(
        self,
        query: str,
        data_store_id: Optional[str] = None,
        page_size: int = 10,
    ) -> Dict[str, Any]:
        """Searches across Discovery Engine federated DataStores or the unified Engine."""
        if self.policy:
            self.policy.assert_search_allowed(data_store_id)

        if data_store_id:
            serving_config = (
                f"{self.parent_path}/collections/default_collection/"
                f"dataStores/{data_store_id}/servingConfigs/default_search"
            )
        else:
            serving_config = (
                f"{self.parent_path}/collections/default_collection/"
                f"engines/{self.engine_id}/servingConfigs/default_search"
            )

        url = f"{self.base_url}/{serving_config}:search"
        payload = {
            "query": query,
            "pageSize": page_size,
            "contentSearchSpec": {
                "snippetSpec": {"returnSnippet": True},
                "extractiveContentSpec": {
                    "maxExtractiveAnswerCount": 5,
                    "maxExtractiveSegmentCount": 5,
                },
                "summarySpec": {
                    "summaryResultCount": 5,
                    "includeCitations": True,
                },
            },
        }
        return self._send_request("POST", url, json=payload)
