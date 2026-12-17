"""HTTP connection to the DOCX MCP server (sgb-dp-mcp repo, deployed on Cloud Run)."""

from __future__ import annotations

import logging
import os
import time
from urllib.parse import urlsplit

import httpx
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams
from google.oauth2 import id_token  # noqa: F401 - re-exported for unit test monkeypatching
from sgb_agent_auth import (
    CloudRunIdTokenAuth,
    cloud_run_audience,
    fetch_cloud_run_id_token,
    get_delegated_access_token,
    get_local_bearer_token,
)

_log = logging.getLogger("mcp_docx")

_MCP_TOOLS = (
    "fill_docx_json",
    "fill_internal_report_json",
    "fill_internal_report_section_b_json",
    "fill_internal_report_section_c_json",
    "fill_final_checklist_json",
)

# Google-signed ID tokens are valid for ~1 hour; refresh a few minutes early.
_ID_TOKEN_REFRESH_SECONDS = 3000.0

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def docx_mcp_url() -> str:
    """The MCP endpoint (…/mcp). There is no local fallback: the server lives in
    another repo, so run it (`server.py dev`) and point DOCX_MCP_URL at it."""
    url = (os.environ.get("DOCX_MCP_URL") or "").strip()
    if not url:
        raise RuntimeError(
            "DOCX_MCP_URL is not set. Set it to the sgb-docx-templater-mcp endpoint, "
            "e.g. https://sgb-docx-templater-mcp-<hash>-ew.a.run.app/mcp, or "
            "http://localhost:8080/mcp for a local `server.py dev` run."
        )
    return url


def _is_local(url: str) -> bool:
    return (urlsplit(url).hostname or "") in _LOCAL_HOSTS


def _cloud_run_audience(url: str) -> str:
    """Cloud Run IAM validates the ID token audience against the service's
    own scheme+host — never a full path. Strip any path/query/fragment."""
    return cloud_run_audience(url)


def _fetch_id_token_safe(audience: str) -> str | None:
    """Google OIDC ID token for `audience` using the ambient Agent Identity
    (metadata server on Agent Runtime), ADO WIF self-impersonation in CI,
    or local `gcloud`."""
    return fetch_cloud_run_id_token(audience)


class _GoogleIdTokenAuth(CloudRunIdTokenAuth):
    """Attaches a Google-signed ID token (audience = the Cloud Run service) to
    every request, refetching once it's older than `refresh_seconds`."""

    def _refresh(self) -> None:
        self._token = _fetch_id_token_safe(self._audience)
        self._fetched_at = time.monotonic()


def _authenticated_httpx_client_factory(audience: str | None):
    """Factory matching McpHttpClientFactory's (headers, timeout, auth) ->
    httpx.AsyncClient contract. ADK always passes auth=None, so we inject our
    own _GoogleIdTokenAuth (skipped when audience is None, i.e. localhost)."""

    def _factory(
        headers: dict[str, str] | None = None,
        timeout: httpx.Timeout | None = None,
        auth: httpx.Auth | None = None,
    ) -> httpx.AsyncClient:
        kwargs: dict = {"follow_redirects": True}
        if audience:
            kwargs["auth"] = _GoogleIdTokenAuth(audience)
        if timeout is not None:
            kwargs["timeout"] = timeout
        if headers is not None:
            clean_headers = {
                k: v for k, v in headers.items() if not (k.lower() == "authorization" and not (v and v.strip()))
            }
            if clean_headers:
                kwargs["headers"] = clean_headers
        return httpx.AsyncClient(**kwargs)

    return _factory


def docx_mcp_client_factory(url: str):
    return _authenticated_httpx_client_factory(None if _is_local(url) else _cloud_run_audience(url))


def docx_mcp_headers(url: str) -> dict[str, str] | None:
    """Pre-fetched bearer header. ADK's McpSessionManager strips ADC for
    non-googleapis hosts (*.a.run.app), so the token is also passed explicitly;
    _GoogleIdTokenAuth keeps it fresh per request."""
    if _is_local(url):
        return None
    token = _fetch_id_token_safe(_cloud_run_audience(url))
    return {"Authorization": f"Bearer {token}"} if token else None


# The MCP writes reports as the signed-in user, never as a service account
# (ADR-010 §10): every call carries the user's own OAuth access token.
DELEGATED_AUTH_HEADER = "X-Delegated-Authorization"


def session_id_of(ctx: object) -> str | None:
    """Session ID of an ADK tool or readonly context, for the per-session token cache."""
    session = getattr(getattr(ctx, "_invocation_context", None), "session", None)
    session_id = getattr(session, "id", None)
    return str(session_id) if session_id else None


def delegated_auth_headers(state: object, session_id: str | None = None) -> dict[str, str]:
    """`X-Delegated-Authorization` for the connected Gemini Enterprise user, or {} if not authorized.

    Strictly uses the delegated Gemini Enterprise user token (`get_delegated_access_token`).
    Zero fallback to local ADC or ambient service account credentials.
    """
    token = get_delegated_access_token(state, session_id=session_id)
    return {DELEGATED_AUTH_HEADER: f"Bearer {token}"} if token else {}


def local_dev_auth_headers() -> dict[str, str]:
    """`X-Delegated-Authorization` from local ADC / gcloud for `ADK_LOCAL_DEV=1` only."""
    token = get_local_bearer_token()
    return {DELEGATED_AUTH_HEADER: f"Bearer {token}"} if token else {}


def _delegated_header_provider(readonly_context: object) -> dict[str, str]:
    return delegated_auth_headers(getattr(readonly_context, "state", None), session_id_of(readonly_context))


def _local_dev_header_provider(_readonly_context: object) -> dict[str, str]:
    return local_dev_auth_headers()


def build_docx_mcp_toolset(*, timeout: float = 120.0) -> McpToolset:
    """Production MCP toolset: requires connected Gemini Enterprise user OAuth token (zero fallback)."""
    url = docx_mcp_url()
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=url,
            headers=docx_mcp_headers(url),
            timeout=timeout,
            sse_read_timeout=timeout,
            httpx_client_factory=docx_mcp_client_factory(url),
        ),
        tool_filter=list(_MCP_TOOLS),
        header_provider=_delegated_header_provider,
    )


def build_docx_mcp_toolset_local(*, timeout: float = 120.0) -> McpToolset:
    """Local-dev / CI eval MCP toolset (`ADK_LOCAL_DEV=1` only): uses local ADC / WIF bearer token."""
    url = docx_mcp_url()
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=url,
            headers=docx_mcp_headers(url),
            timeout=timeout,
            sse_read_timeout=timeout,
            httpx_client_factory=docx_mcp_client_factory(url),
        ),
        tool_filter=list(_MCP_TOOLS),
        header_provider=_local_dev_header_provider,
    )
