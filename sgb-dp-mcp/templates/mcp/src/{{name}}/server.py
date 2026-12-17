"""FastMCP Server Template with SGB Enterprise Governance.

Implements:
- FastMCP Server with Streamable HTTP and stdio transports
- /healthz probe with emergency kill-switch integration
- ADR-010 §10 Fail-Closed Delegated User OAuth Token Hopping
- Zero Ambient Application Default Credentials (ADC) fallback
- Token Bucket Rate Limiting (per-caller & per-service)
- ADR-011 Aligned Telemetry Sink (fire-and-forget to Cloud Logging)
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Any

# Ensure package root is in sys.path when executed directly
package_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if package_root not in sys.path:
    sys.path.insert(0, package_root)

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse

from sgb_mcp_core.auth import (
    AuthenticationRequiredError,
    ToolDisabledEmergencyError,
    check_emergency_killswitch,
    extract_security_context,
    get_delegated_user_token,
    is_emergency_killswitch_active,
)
from sgb_mcp_core.exceptions import RateLimitExceededError
from sgb_mcp_core.rate_limiter import TokenBucketLimiter
from sgb_mcp_core.telemetry import emit_mcp_tool_invocation

# ---------------------------------------------------------------------------
# Configuration & Metadata
# ---------------------------------------------------------------------------

SERVICE_NAME = os.environ.get("SGB_SERVICE_NAME", "{{service_name}}")
SERVER_NAME = os.environ.get("SGB_SERVER_NAME", "{{name}}")
LEANIX_APP_ID = os.environ.get("SGB_LEANIX_APP_ID", "LX-SGB-{{name_upper}}-001")
RATE_LIMIT_RPM = int(os.environ.get("SGB_RATE_LIMIT_RPM", "60"))
RATE_LIMIT_BURST = int(os.environ.get("SGB_RATE_LIMIT_BURST", "10"))
SOURCE_SYSTEM = "rest_api"
RISK_TIER = "tier1_read"
TOOL_VERSION = "1.0.0"

# Rate limiter instance
limiter = TokenBucketLimiter(rpm=RATE_LIMIT_RPM, burst=RATE_LIMIT_BURST)

# FastMCP Server Initialization
# DNS-rebinding protection disabled for Cloud Run hostname ingress
# stateless_http=True for horizonal scaling across stateless Cloud Run instances
mcp = FastMCP(
    SERVER_NAME,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    stateless_http=True,
)


# ---------------------------------------------------------------------------
# Health Check / Liveness Probe
# ---------------------------------------------------------------------------


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(request: Request) -> JSONResponse:
    """Liveness probe for Cloud Run and monitoring checks.

    Returns HTTP 503 if the emergency kill-switch is active.
    Returns HTTP 200 with service metadata when healthy.
    """
    if is_emergency_killswitch_active(SERVICE_NAME):
        return JSONResponse(
            {
                "status": "disabled",
                "service": SERVICE_NAME,
                "error": "TOOL_DISABLED_EMERGENCY",
            },
            status_code=503,
        )

    return JSONResponse(
        {
            "status": "healthy",
            "service": SERVICE_NAME,
            "version": TOOL_VERSION,
            "leanix_app_id": LEANIX_APP_ID,
        },
        status_code=200,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_headers(
    ctx: Context | None = None,
    delegated_token: str | None = None,
    caller_identity: str | None = None,
) -> dict[str, str]:
    """Extract headers from Context or explicit arguments."""
    headers: dict[str, str] = {}
    if ctx is not None:
        try:
            req_ctx = getattr(ctx, "request_context", None)
            if req_ctx is not None:
                request = getattr(req_ctx, "request", None)
                if request is not None and hasattr(request, "headers"):
                    headers.update(dict(request.headers))
        except Exception:
            pass

    if delegated_token:
        norm_keys = {k.lower(): k for k in headers}
        if "x-delegated-authorization" not in norm_keys:
            headers["X-Delegated-Authorization"] = f"Bearer {delegated_token}"

    if caller_identity:
        norm_keys = {k.lower(): k for k in headers}
        if "x-caller-identity" not in norm_keys:
            headers["X-Caller-Identity"] = caller_identity

    return headers


# ---------------------------------------------------------------------------
# Governed Tools
# ---------------------------------------------------------------------------


@mcp.tool()
def sample_tool(
    query: str,
    delegated_token: str | None = None,
    caller_identity: str | None = None,
    ctx: Context = None,
) -> str:
    """Sample tool demonstrating governed MCP execution with clear intent and return payload.

    Args:
        query: Input query or text payload to process.
        delegated_token: Optional delegated user OAuth token (if not provided in HTTP headers).
        caller_identity: Optional caller identity / service account (if not provided in HTTP headers).
        ctx: Injected MCP request context.

    Returns:
        Result string confirming governed execution.
    """
    start_time = time.monotonic()
    success = False
    error_code = None
    agent_name = caller_identity or "unknown_caller"

    try:
        # 1. Emergency kill-switch check
        check_emergency_killswitch(SERVICE_NAME)

        # 2. Extract headers & security context
        headers = _extract_headers(
            ctx=ctx,
            delegated_token=delegated_token,
            caller_identity=caller_identity,
        )
        sec_ctx = extract_security_context(headers)
        if sec_ctx.caller_identity:
            agent_name = sec_ctx.caller_identity

        # Enforce ADR-010 §10 fail-closed delegated OAuth token verification
        user_token = get_delegated_user_token(sec_ctx)

        # 3. Rate limiting check
        caller_key = sec_ctx.caller_identity or "anonymous_caller"
        try:
            limiter.check(caller_key)
        except RateLimitExceededError:
            error_code = "RATE_LIMIT_EXCEEDED"
            raise

        # 4. Tool execution logic (using validated user_token)
        result = f"Governed tool execution successful for query: '{query}'. Identity: {agent_name}"
        success = True
        return result

    except AuthenticationRequiredError:
        error_code = "AUTH_REQUIRED"
        raise
    except ToolDisabledEmergencyError:
        error_code = "TOOL_DISABLED_EMERGENCY"
        raise
    except RateLimitExceededError:
        error_code = "RATE_LIMIT_EXCEEDED"
        raise
    except Exception as exc:
        error_code = exc.__class__.__name__
        raise
    finally:
        latency_ms = int((time.monotonic() - start_time) * 1000)
        emit_mcp_tool_invocation(
            mcp_service=SERVICE_NAME,
            tool_name="sample_tool",
            tool_version=TOOL_VERSION,
            latency_ms=latency_ms,
            success=success,
            risk_tier=RISK_TIER,
            leanix_app_id=LEANIX_APP_ID,
            error_code=error_code,
            source_system=SOURCE_SYSTEM,
            agent_name=agent_name,
        )


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------


def _run_from_argv(argv: list[str]) -> None:
    """Dispatch on argv: 'dev --host H --port P' serves Streamable HTTP
    (Cloud Run container entrypoint); no args keeps the default stdio transport
    used by local ADK agent stdio subprocesses."""
    if not argv or argv[0] != "dev":
        mcp.run()
        return

    parser = argparse.ArgumentParser(prog="server.py dev")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args(argv[1:])

    mcp.settings.host = args.host
    mcp.settings.port = args.port
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    _run_from_argv(sys.argv[1:])
