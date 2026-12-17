"""Authentication and security context management for SGB MCP services.

Enforces ADR-010 §10:
- Fail-Closed Delegated OAuth Token Hopping:
  Every tool invocation must supply a delegated user OAuth token in
  X-Delegated-Authorization. If missing, fail closed immediately (AUTH_REQUIRED).
- Zero Ambient ADC Fallback:
  MCP runtime service accounts have zero data access roles. Execution must
  never fall back to ambient Application Default Credentials.
- Emergency Kill-Switch (Design Spec §3.5):
  Enforces SGB_MCP_ENABLED=false or service-level toggle check.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Mapping

from sgb_mcp_core.exceptions import (
    AuthenticationRequiredError,
    ToolDisabledEmergencyError,
)

__all__ = [
    "SecurityContext",
    "extract_security_context",
    "get_delegated_user_token",
    "is_emergency_killswitch_active",
    "check_emergency_killswitch",
    "AuthenticationRequiredError",
    "ToolDisabledEmergencyError",
]


@dataclass(frozen=True)
class SecurityContext:
    """Security and identity context extracted from an incoming MCP invocation."""

    transport_token: str | None = None
    delegated_user_token: str | None = None
    caller_identity: str | None = None
    headers: dict[str, str] = field(default_factory=dict)


def _strip_bearer(value: str | None) -> str | None:
    if not value:
        return None
    val = value.strip()
    if val.lower() == "bearer":
        return None
    if val.lower().startswith("bearer "):
        token = val[7:].strip()
        return token if token else None
    return val if val else None


def extract_security_context(headers: Mapping[str, str] | None) -> SecurityContext:
    """Extract security context and token headers from an incoming HTTP request.

    Case-insensitively inspects headers for:
    - Authorization: Bearer <transport_token> (OIDC token validating agent identity)
    - X-Delegated-Authorization: Bearer <delegated_token> (User OAuth access token)
    - X-Caller-Identity: Optional caller identity (named user or service account email)
    """
    if headers is None:
        return SecurityContext()

    # Normalize header keys to lowercase for case-insensitive lookup
    norm_headers = {k.lower(): v for k, v in headers.items()}

    transport_token = _strip_bearer(norm_headers.get("authorization"))
    delegated_user_token = _strip_bearer(norm_headers.get("x-delegated-authorization"))
    caller_identity = norm_headers.get("x-caller-identity")

    return SecurityContext(
        transport_token=transport_token,
        delegated_user_token=delegated_user_token,
        caller_identity=caller_identity,
        headers=norm_headers,
    )


def get_delegated_user_token(ctx: SecurityContext) -> str:
    """Extract and validate the delegated user OAuth access token from SecurityContext.

    Enforces ADR-010 §10 fail-closed invariant:
    If ctx.delegated_user_token is missing or empty, raises AuthenticationRequiredError.
    Strictly prohibits any fallback to ambient Application Default Credentials (ADC).
    """
    if not ctx.delegated_user_token or not ctx.delegated_user_token.strip():
        raise AuthenticationRequiredError(
            "AUTH_REQUIRED: Delegated user OAuth token is required; ambient credentials prohibited."
        )
    return ctx.delegated_user_token.strip()


def is_emergency_killswitch_active(service_name: str | None = None) -> bool:
    """Check if the emergency kill-switch is active globally or for a specific service."""
    # Global toggle
    global_toggle = os.environ.get("SGB_MCP_ENABLED", "true").strip().lower()
    if global_toggle in ("false", "0", "no", "disabled"):
        return True

    # Per-service toggle: e.g. SGB_MCP_ENABLED_LEGAL_DOCX=false
    if service_name:
        sanitized_name = service_name.upper().replace("-", "_").replace(".", "_")
        service_toggle = os.environ.get(f"SGB_MCP_ENABLED_{sanitized_name}", "true").strip().lower()
        if service_toggle in ("false", "0", "no", "disabled"):
            return True

    return False


def check_emergency_killswitch(service_name: str | None = None) -> None:
    """Verify that the emergency kill-switch is NOT active.

    Raises ToolDisabledEmergencyError (HTTP 503) if tripped.
    """
    if is_emergency_killswitch_active(service_name):
        target = f"'{service_name}' " if service_name else ""
        raise ToolDisabledEmergencyError(
            f"TOOL_DISABLED_EMERGENCY: MCP service {target}is disabled by emergency kill-switch."
        )
