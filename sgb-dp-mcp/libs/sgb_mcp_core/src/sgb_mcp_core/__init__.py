"""SGB MCP Core: Platform shared library for SGB MCP services.

Provides fail-closed delegated auth, token hopping, rate limiting,
ADR-011 telemetry sink, and Agent Registry client.
"""

from sgb_mcp_core.auth import (
    AuthenticationRequiredError,
    SecurityContext,
    ToolDisabledEmergencyError,
    check_emergency_killswitch,
    extract_security_context,
    get_delegated_user_token,
    is_emergency_killswitch_active,
)
from sgb_mcp_core.exceptions import (
    EntitlementAccessDeniedError,
    RateLimitExceededError,
    RegistryError,
    SgbMcpError,
)
from sgb_mcp_core.rate_limiter import (
    TokenBucketLimiter,
)
from sgb_mcp_core.registry import (
    RegistryClient,
    is_caller_entitled,
)
from sgb_mcp_core.telemetry import (
    _log_name,
    build_mcp_tool_invocation_payload,
    emit_mcp_tool_invocation,
)

__version__ = "0.1.0"

__all__ = [
    # Auth & Security
    "SecurityContext",
    "extract_security_context",
    "get_delegated_user_token",
    "is_emergency_killswitch_active",
    "check_emergency_killswitch",
    # Rate Limiting
    "TokenBucketLimiter",
    # Telemetry
    "_log_name",
    "build_mcp_tool_invocation_payload",
    "emit_mcp_tool_invocation",
    # Registry
    "RegistryClient",
    "is_caller_entitled",
    # Exceptions
    "SgbMcpError",
    "AuthenticationRequiredError",
    "ToolDisabledEmergencyError",
    "RateLimitExceededError",
    "EntitlementAccessDeniedError",
    "RegistryError",
]
