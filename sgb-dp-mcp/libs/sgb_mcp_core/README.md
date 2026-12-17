# `sgb-mcp-core`

Core platform library for SGB Model Context Protocol (MCP) services.

## Overview

`sgb-mcp-core` provides shared foundational utilities across all MCP servers in `sgb-dp-mcp`:

1. **Fail-Closed Delegated Authentication (`sgb_mcp_core.auth`)**:
   - Enforces ADR-010 §10 token-hopping invariants.
   - Extracts transport token (`Authorization: Bearer <token>`) and delegated user token (`X-Delegated-Authorization: Bearer <token>`).
   - Fails closed immediately (`AUTH_REQUIRED`) if the delegated user token is missing; strictly prohibits fallback to ambient Application Default Credentials (ADC).
   - Enforces emergency kill-switch (`SGB_MCP_ENABLED=false`).

2. **Rate Limiting (`sgb_mcp_core.rate_limiter`)**:
   - Thread-safe token bucket rate limiter (`TokenBucketLimiter`).
   - Supports global and per-caller rate limiting with configurable RPM and burst capacity.

3. **ADR-011 Telemetry Sink (`sgb_mcp_core.telemetry`)**:
   - Emits structured `"mcp_tool_invocation"` events to Cloud Logging.
   - Computes per-entity log names (`sgb-agent-feedback-<agent_name>` or `sgb-agent-feedback-mcp-<mcp_service>`), aligning with `libs/sgb_agent_feedback`.

4. **Agent Registry Client (`sgb_mcp_core.registry`)**:
   - Implements Path B dynamic tool discovery via Agent Registry's native MCP server (`agentregistry.googleapis.com/mcp`).
   - Filters candidate tools locally against `mcp.yaml` entitlements (`allowed_users`, `allowed_audiences`, `allowed_invoker_service_accounts`).

## Installation

```bash
uv pip install -e libs/sgb_mcp_core
```
