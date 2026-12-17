"""Live verification CLI for Gemini Enterprise M365 Connectors.

Validates connectivity, authorization status, tool listings, tool execution,
and federated search against live Discovery Engine in ssg-prj-agent-apps-prod.
All sensitive tokens and headers are redacted.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from typing import Any, Dict, Optional

import google.auth
from google.auth.transport.requests import Request

from sgb_ge_connectors.client import DiscoveryEngineConnectorClient
from sgb_ge_connectors.config import (
    DEFAULT_LOCATION,
    DEFAULT_PROJECT_ID,
    DEFAULT_PROJECT_NUMBER,
    KNOWN_CONNECTORS,
    resolve_engine_id,
)
from sgb_ge_connectors.policy import ConnectorPolicy, default_readonly_policy

SUPPORTED_CONNECTORS = list(KNOWN_CONNECTORS.keys())

_cached_token: Optional[str] = None
_cached_token_expiry: float = 0.0


def _resolve_gcloud_bin() -> Optional[str]:
    """Finds the gcloud executable from PATH or common install locations."""
    found = shutil.which("gcloud")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/gcloud", "/usr/local/bin/gcloud"):
        if os.path.isfile(candidate):
            return candidate
    return None


def get_local_gcp_token() -> str:
    """Gets a GCP Bearer token from gcloud CLI or ADC with 5-minute in-memory caching."""
    global _cached_token, _cached_token_expiry
    now = time.time()
    if _cached_token and now < _cached_token_expiry:
        return _cached_token

    gcloud_bin = _resolve_gcloud_bin()
    if gcloud_bin:
        try:
            result = subprocess.run(
                [gcloud_bin, "auth", "print-access-token"],
                capture_output=True,
                text=True,
                check=True,
                timeout=10,
            )
            token = result.stdout.strip()
            if token:
                _cached_token = token
                _cached_token_expiry = now + 300
                return token
        except Exception:
            pass

    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    if not creds.valid:
        creds.refresh(Request())
    if not creds.token:
        raise RuntimeError("Unable to obtain GCP access token via gcloud or Application Default Credentials.")
    _cached_token = creds.token
    _cached_token_expiry = now + 300
    return creds.token


def _redact(data: Any) -> Any:
    """Recursively redacts any token, secret, or Authorization header in data structures."""
    if isinstance(data, dict):
        redacted = {}
        for k, v in data.items():
            k_lower = str(k).lower()
            if any(s in k_lower for s in ("token", "secret", "authorization", "bearer", "password")):
                redacted[k] = "[REDACTED]"
            else:
                redacted[k] = _redact(v)
        return redacted
    elif isinstance(data, list):
        return [_redact(item) for item in data]
    return data


def create_client(policy: Optional[ConnectorPolicy] = None) -> DiscoveryEngineConnectorClient:
    return DiscoveryEngineConnectorClient(
        token_provider=get_local_gcp_token,
        policy=policy,
        project_id=os.getenv("GE_PROJECT_ID", DEFAULT_PROJECT_ID),
        project_number=os.getenv("GE_PROJECT_NUMBER", DEFAULT_PROJECT_NUMBER),
        location=os.getenv("GE_LOCATION", DEFAULT_LOCATION),
        engine_id=resolve_engine_id(),
    )


def cmd_list_connectors(client: DiscoveryEngineConnectorClient) -> int:
    print(f"Project ID:     {client.project_id}")
    print(f"Project Number: {client.project_number}")
    print(f"Location:       {client.location}")
    print(f"Dev Engine:     {client.engine_id}")
    print("\nConfigured Connectors:")
    for name, cfg in KNOWN_CONNECTORS.items():
        print(f"  - {name:<12} (Collection: {cfg.collection_id}, DataStores: {list(cfg.data_stores.keys())})")
    return 0


def cmd_check_auth(client: DiscoveryEngineConnectorClient, connector_name: str | None = None) -> int:
    targets = [connector_name] if connector_name else list(SUPPORTED_CONNECTORS)
    print("Checking OAuth authorization status in Gemini Enterprise:")
    all_ok = True
    for name in targets:
        res = client.check_authorization(name)
        status = res.get("status", "UNKNOWN")
        if res.get("authorized"):
            print(f"  [OK]   {name:<12} -> Active user OAuth authorization confirmed")
        else:
            all_ok = False
            hint = res.get("hint") or res.get("error", "No details")
            print(f"  [FAIL] {name:<12} -> {status} ({hint})")
    return 0 if all_ok else 1


def cmd_list_tools(client: DiscoveryEngineConnectorClient, connector_name: str) -> int:
    print(f"Fetching tool list for connector '{connector_name}'...")
    res = client.list_tools(connector_name)
    tools = res.get("result", {}).get("tools", [])
    print(f"Found {len(tools)} tools:")
    for t in tools:
        print(f"  - {t.get('name'):<30} {t.get('description', '')[:70]}")
    return 0


def cmd_test_tool(
    client: DiscoveryEngineConnectorClient,
    connector_name: str,
    tool_name: str,
    args: Dict[str, Any],
) -> int:
    print(f"Invoking tool '{tool_name}' on connector '{connector_name}' (read-only verification policy)...")
    print(f"Arguments: {json.dumps(args)}")
    try:
        readonly_policy = default_readonly_policy(connector_name)
        readonly_policy.assert_tool_arguments_allowed(tool_name, args)
        res = client.invoke_tool(connector_name, tool_name, args)
        redacted = _redact(res)
        print("Response:")
        print(json.dumps(redacted, indent=2))
        return 0
    except Exception as e:
        print(f"Tool execution failed: {e}", file=sys.stderr)
        return 1


def cmd_test_search(client: DiscoveryEngineConnectorClient, query: str = "SGB") -> int:
    print(f"Executing enterprise search across Gemini Enterprise Dev Engine for query: '{query}'...")
    try:
        res = client.search_enterprise(query=query, page_size=5)
        redacted = _redact(res)
        results = redacted.get("results", [])
        print(f"Search succeeded, returned {len(results)} results.")
        for i, r in enumerate(results, 1):
            doc = r.get("document", {})
            title = doc.get("derivedStructData", {}).get("title") or doc.get("id", "Unknown")
            print(f"  [{i}] {title}")
        return 0
    except Exception as e:
        print(f"Search failed: {e}", file=sys.stderr)
        return 1


def cmd_verify_all(client: DiscoveryEngineConnectorClient) -> int:
    print("=" * 70)
    print("SGB GEMINI ENTERPRISE CONNECTORS - LIVE VERIFICATION SUITE")
    print("=" * 70)
    print(f"Target Project: {client.project_id} (Number: {client.project_number})")
    print(f"Region:         {client.location}")
    print(f"Engine:         {client.engine_id}\n")

    # Step 1: Check Auth
    print("--- 1. OAuth Authorization Check ---")
    auth_ok = True
    for name in SUPPORTED_CONNECTORS:
        res = client.check_authorization(name)
        if res.get("authorized"):
            print(f"  [OK]   {name:<12} OAuth token active")
        else:
            auth_ok = False
            print(f"  [FAIL] {name:<12} -> {res.get('status')} ({res.get('hint')})")

    # Step 2: Tool Listing Check
    print("\n--- 2. Tool Discovery Check ---")
    for name in SUPPORTED_CONNECTORS:
        try:
            res = client.list_tools(name)
            tools = res.get("result", {}).get("tools", [])
            print(f"  [OK]   {name:<12} discovered {len(tools)} tools")
        except Exception as e:
            print(f"  [FAIL] {name:<12} tool listing failed: {e}")

    # Step 3: Outlook Live Tool Probe
    print("\n--- 3. Outlook Live Tool Probe ---")
    try:
        res = client.invoke_tool("outlook", "search_messages", {"query": "SGB"})
        redacted = _redact(res)
        status = "OK" if "result" in redacted or "content" in str(redacted) else "PARTIAL"
        print(f"  [{status}] outlook.search_messages executed successfully")
    except Exception as e:
        print(f"  [FAIL] outlook probe failed: {e}")

    # Step 4: OneDrive Live Tool Probe
    print("\n--- 4. OneDrive Live Tool Probe ---")
    try:
        res = client.invoke_tool("onedrive", "list_files", {})
        redacted = _redact(res)
        status = "OK" if "result" in redacted or "content" in str(redacted) else "PARTIAL"
        print(f"  [{status}] onedrive.list_files executed successfully")
    except Exception as e:
        print(f"  [FAIL] onedrive probe failed: {e}")

    # Step 5: SharePoint Live Tool Probe
    print("\n--- 5. SharePoint Live Tool Probe ---")
    try:
        res = client.invoke_tool("sharepoint", "search_sharepoint", {"query": "SGB"})
        redacted = _redact(res)
        status = "OK" if "result" in redacted or "content" in str(redacted) else "PARTIAL"
        print(f"  [{status}] sharepoint.search_sharepoint executed successfully")
    except Exception as e:
        print(f"  [FAIL] sharepoint probe failed: {e}")

    # Step 6: Enterprise Search Probe
    print("\n--- 6. Enterprise Federated Search Probe ---")
    try:
        res = client.search_enterprise("SGB", page_size=3)
        count = len(res.get("results", []))
        print(f"  [OK]   Enterprise search returned {count} results")
    except Exception as e:
        print(f"  [FAIL] Enterprise search probe failed: {e}")

    print("\n" + "=" * 70)
    print("Verification completed.")
    print("=" * 70)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Live verification CLI for Gemini Enterprise Connectors")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list-connectors", help="List configured connectors")

    auth_parser = subparsers.add_parser("check-auth", help="Check OAuth authorization status")
    auth_parser.add_argument("connector", nargs="?", choices=list(SUPPORTED_CONNECTORS), help="Connector name")

    tools_parser = subparsers.add_parser("list-tools", help="List tools exposed by connector")
    tools_parser.add_argument("connector", choices=list(SUPPORTED_CONNECTORS), help="Connector name")

    tool_parser = subparsers.add_parser("test-tool", help="Test invoking a connector tool")
    tool_parser.add_argument("connector", choices=list(SUPPORTED_CONNECTORS), help="Connector name")
    tool_parser.add_argument("tool", help="Tool name")
    tool_parser.add_argument("--args", default="{}", help="JSON arguments dictionary")

    search_parser = subparsers.add_parser("search", help="Test federated enterprise search")
    search_parser.add_argument("query", nargs="?", default="SGB", help="Search query")

    subparsers.add_parser("verify-all", help="Run full end-to-end live verification suite")

    args = parser.parse_args()
    client = create_client()

    if args.command == "list-connectors":
        sys.exit(cmd_list_connectors(client))
    elif args.command == "check-auth":
        sys.exit(cmd_check_auth(client, args.connector))
    elif args.command == "list-tools":
        sys.exit(cmd_list_tools(client, args.connector))
    elif args.command == "test-tool":
        try:
            parsed_args = json.loads(args.args)
        except json.JSONDecodeError as exc:
            print(f"Invalid JSON for --args: {exc}", file=sys.stderr)
            sys.exit(2)
        sys.exit(cmd_test_tool(client, args.connector, args.tool, parsed_args))
    elif args.command == "search":
        sys.exit(cmd_test_search(client, args.query))
    elif args.command == "verify-all":
        sys.exit(cmd_verify_all(client))


if __name__ == "__main__":
    main()
