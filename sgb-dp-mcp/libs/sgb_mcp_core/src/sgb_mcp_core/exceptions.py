"""Exceptions for SGB MCP Core."""

from typing import Any


class SgbMcpError(Exception):
    """Base exception for all SGB MCP errors."""

    def __init__(self, message: str, code: str = "INTERNAL_ERROR", status_code: int = 500, details: Any = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details


class AuthenticationRequiredError(SgbMcpError):
    """Raised when delegated user authentication is missing or invalid.

    Enforces ADR-010 §10 fail-closed invariant: if caller has not provided a valid
    delegated user OAuth token, fail immediately; never fall back to ambient ADC.
    """

    def __init__(
        self,
        message: str = "AUTH_REQUIRED: Delegated user OAuth token is required; ambient credentials prohibited.",
        details: Any = None,
    ):
        super().__init__(message=message, code="AUTH_REQUIRED", status_code=401, details=details)


class ToolDisabledEmergencyError(SgbMcpError):
    """Raised when emergency kill-switch is active (SGB_MCP_ENABLED=false).

    Enforces design spec §3.5 emergency kill-switch:
    HTTP 503 Service Unavailable: "TOOL_DISABLED_EMERGENCY".
    """

    def __init__(
        self,
        message: str = "TOOL_DISABLED_EMERGENCY: MCP service is disabled by emergency kill-switch.",
        details: Any = None,
    ):
        super().__init__(message=message, code="TOOL_DISABLED_EMERGENCY", status_code=503, details=details)


class RateLimitExceededError(SgbMcpError):
    """Raised when a request exceeds the configured RPM or burst capacity limit."""

    def __init__(
        self,
        message: str = "RATE_LIMIT_EXCEEDED: Rate limit exceeded.",
        details: Any = None,
    ):
        super().__init__(message=message, code="RATE_LIMIT_EXCEEDED", status_code=429, details=details)


class EntitlementAccessDeniedError(SgbMcpError):
    """Raised when caller identity or group is not entitled to invoke an MCP service or tool."""

    def __init__(
        self,
        message: str = "ACCESS_DENIED: Caller is not entitled to access this MCP resource.",
        details: Any = None,
    ):
        super().__init__(message=message, code="ACCESS_DENIED", status_code=403, details=details)


class RegistryError(SgbMcpError):
    """Raised when an error occurs during Agent Registry discovery or manifest resolution."""

    def __init__(
        self,
        message: str = "REGISTRY_ERROR: Agent Registry operation failed.",
        details: Any = None,
    ):
        super().__init__(message=message, code="REGISTRY_ERROR", status_code=500, details=details)
