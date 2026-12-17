"""Generate customer + internal Word reports in one call, via the DOCX MCP server."""

from __future__ import annotations

from datetime import timedelta
from urllib.parse import urlsplit

from google.adk.tools.tool_context import ToolContext
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from ..mcp_docx import (
     DELEGATED_AUTH_HEADER,
    delegated_auth_headers,
    docx_mcp_client_factory,
    docx_mcp_headers,
    docx_mcp_url,
    local_dev_auth_headers,
    session_id_of,
)
from ..state_keys import LOADED_BU_STATE_KEY
from ..validation.export_gate import check_stage1_reports

_MCP_TOOL = "generate_contract_review_reports_json"
_TIMEOUT_SECONDS = 180.0

AUTH_REQUIRED_MESSAGE = (
    "Error: AUTH_REQUIRED — the Word reports are saved under the user's own Google account, and the user "
    "has not connected it to this agent yet. Tell the user to authorize the agent in Gemini Enterprise "
    "(the 'Authorize' / 'Autorisieren' prompt) and then ask again. Do not call another report tool."
)


async def _call_mcp(url: str, reports_json: str, user_headers: dict[str, str]) -> str:
    async with streamablehttp_client(
        url,
        headers={**(docx_mcp_headers(url) or {}), **user_headers},
        timeout=_TIMEOUT_SECONDS,
        sse_read_timeout=_TIMEOUT_SECONDS,
        httpx_client_factory=docx_mcp_client_factory(url),
    ) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(
                _MCP_TOOL,
                {"reports_json": reports_json},
                read_timeout_seconds=timedelta(seconds=_TIMEOUT_SECONDS),
            )
    text = "\n".join(c.text for c in result.content if getattr(c, "type", "") == "text")
    if result.isError:
        return f"Error: DOCX MCP tool {_MCP_TOOL} failed: {text}"
    return text


def _root_cause(exc: BaseException) -> BaseException:
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return exc


def _credential_access_token(credential: object) -> str | None:
    if credential is None:
        return None
    if isinstance(credential, dict):
        tok = credential.get("access_token")
        return tok.strip() if isinstance(tok, str) and tok.strip() else None
    oauth2 = getattr(credential, "oauth2", None)
    tok = getattr(oauth2, "access_token", None) if oauth2 is not None else None
    return tok.strip() if isinstance(tok, str) and tok.strip() else None


async def _dispatch_mcp_with_headers(
    reports_json: str,
    user_headers: dict[str, str],
    tool_context: ToolContext | None = None,
) -> str:
    bu_code = tool_context.state.get(LOADED_BU_STATE_KEY) if tool_context is not None else None
    blocked = check_stage1_reports(reports_json, bu_code)
    if blocked:
        return blocked
    if not user_headers:
        return AUTH_REQUIRED_MESSAGE
    url = docx_mcp_url()
    try:
        return await _call_mcp(url, reports_json, user_headers)
    except Exception as exc:
        # Name the real failure: vague errors here have repeatedly been narrated
        # by the model as a non-existent GCS permission problem.
        root = _root_cause(exc)
        return (
            f"Error: could not reach the DOCX report service at {urlsplit(url).netloc} "
            f"({type(root).__name__}: {root}). This is a connection problem to the "
            "report service, not a storage or permission problem with the documents."
        )


async def generate_contract_review_reports(
    reports_json: str, tool_context: ToolContext | None = None
) -> str:
    """Generate BOTH Stage-1 Word reports in one call (customer + internal).

    Prefer this over separate MCP fill_docx_json + fill_internal_report_json calls.
    Pass one JSON string with output_language, project_info, section_a, section_b.
    document_comments is built automatically from section_b when omitted.

    Args:
        reports_json: JSON string with keys:
            output_language, project_info, section_a, section_b
            (optional document_comments for customer report override)

    Returns:
        File paths plus compact Section A/B previews for the chat trace, or
        "Error: export blocked …" listing what to fix in section_a.
    """
    user_headers = (
        delegated_auth_headers(tool_context.state, session_id_of(tool_context))
        if tool_context is not None
        else {}
    )
    return await _dispatch_mcp_with_headers(reports_json, user_headers, tool_context=tool_context)


async def _generate_contract_review_reports_ge(
    reports_json: str,
    credential: object = None,
    tool_context: ToolContext | None = None,
) -> str:
    """Generate BOTH Stage-1 Word reports in one call (customer + internal).

    Prefer this over separate MCP fill_docx_json + fill_internal_report_json calls.
    Pass one JSON string with output_language, project_info, section_a, section_b.
    document_comments is built automatically from section_b when omitted.

    Args:
        reports_json: JSON string with keys:
            output_language, project_info, section_a, section_b
            (optional document_comments for customer report override)

    Returns:
        File paths plus compact Section A/B previews for the chat trace, or
        "Error: export blocked …" listing what to fix in section_a.
    """
    token = _credential_access_token(credential)
    user_headers = (
        {DELEGATED_AUTH_HEADER: f"Bearer {token}"}
        if token
        else (
            delegated_auth_headers(tool_context.state, session_id_of(tool_context))
            if tool_context is not None
            else {}
        )
    )
    return await _dispatch_mcp_with_headers(reports_json, user_headers, tool_context=tool_context)


async def generate_contract_review_reports_local(
    reports_json: str, tool_context: ToolContext | None = None
) -> str:
    """Generate BOTH Stage-1 Word reports in one call (customer + internal).

    Prefer this over separate MCP fill_docx_json + fill_internal_report_json calls.
    Pass one JSON string with output_language, project_info, section_a, section_b.
    document_comments is built automatically from section_b when omitted.

    Args:
        reports_json: JSON string with keys:
            output_language, project_info, section_a, section_b
            (optional document_comments for customer report override)

    Returns:
        File paths plus compact Section A/B previews for the chat trace, or
        "Error: export blocked …" listing what to fix in section_a.
    """
    user_headers = local_dev_auth_headers()
    return await _dispatch_mcp_with_headers(reports_json, user_headers, tool_context=tool_context)


generate_contract_review_reports_local.__name__ = "generate_contract_review_reports"
_generate_contract_review_reports_ge.__name__ = "generate_contract_review_reports"


async def generate_review_reports(
    reports_json: str, tool_context: ToolContext | None = None
) -> str:
    """Alias for generate_contract_review_reports."""
    return await generate_contract_review_reports(reports_json, tool_context=tool_context)
