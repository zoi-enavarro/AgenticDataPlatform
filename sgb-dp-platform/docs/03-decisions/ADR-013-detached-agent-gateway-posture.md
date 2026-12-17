---
type: ArchitectureDecision
title: "ADR-013: Detached Configuration Posture for Reasoning Engine Agent Runtimes on Vertex AI Model Egress"
status: deprecated
---

# ADR-013: Detached Configuration Posture for Reasoning Engine Agent Runtimes on Vertex AI Model Egress

## Status
Superseded by [ADR-022](ADR-022-agent-gateway-posture.md) - 2026-11 (originally Accepted - 2026-09)

## Category
Architecture & Networking / Agent Platform

## Context

During enabling and operating AI agents on Google Cloud Vertex AI Reasoning Engine (e.g., Legal PoC Agent under `dev-ssg-prj-agents` / `prod-ssg-prj-agents`), attaching the GCP Agent Gateway proxy (`AGENT_TO_ANYWHERE`) introduced a critical outbound egress failure:

1. **Link-Local Raw IP Egress**: First-party Google Vertex AI model SDK calls (`streamGenerateContent`, querying Gemini 1.5/2.x/2.5-flash) egress internally to the Class-E link-local IP address `240.0.0.2:443`.
2. **Secure Web Gateway (SWG) FQDN Limitation**: Google Agent Gateway's Secure Web Gateway (SWG) component strictly evaluates egress policies via FQDN domain matching. It cannot process or match raw IP destinations, defaulting all unmapped raw IP egress traffic to `default_denied`.
3. **Tested Allowlist Mitigation (Failed)**: Explicitly configuring `240.0.0.2` in the Agent Registry egress allowlist via Terraform was tested, but the SWG proxy layer still rejected raw IP connections.
4. **Impact**: Agent inference turns fail immediately with HTTP/network egress errors when gateway bindings are attached.

To maintain continuous, unblocked production and development execution for active agents, an immediate architectural mitigation and long-term posture are required.

---

## Decision

We establish a **Detached Configuration Posture** for all Vertex AI Reasoning Engine agent deployments in development (`dev-ssg-prj-agents` / `ssg-prj-agents-dev`) and production (`prod-ssg-prj-agents` / `ssg-prj-agents-prod`):

1. **Gateway Detachment (`agentGatewayConfig: {}`)**:
   - Reasoning Engine agent resources are deployed with an empty gateway configuration (`agentGatewayConfig: {}`), keeping them detached from `AGENT_TO_ANYWHERE`.
   - In this posture, outbound Vertex AI model calls route directly via Private Google Access (PGA) over internal Google backbone networking, bypassing SWG proxy raw IP evaluation.

2. **Upstream Escalation Tracking**:
   - Google Cloud Support and Product teams are engaged via ServiceNow / support ticket (tracked under parent Product Backlog Item [#53535](https://dev.azure.com/SGBSMIT/_workitems/edit/53535)) to request an SWG FQDN/IP bypass for `240.0.0.0/4` link-local first-party endpoints.

3. **Re-attachment Regression Criteria**:
   - Agent Gateway re-attachment will only occur after Google Cloud delivers native SWG support or an explicit bypass for `240.0.0.0/4` link-local endpoints, validated via automated regression test in `dev-ssg-prj-agents`.

---

## Consequences

### Positive
- **Zero Egress Drops**: Agents execute model inference calls to Vertex AI (`gemini-2.5-flash`, `gemini-1.5-pro`) with 0 `default_denied` raw IP block errors.
- **Unblocked Business Users**: Legal, Controlling, and SCM business testers receive immediate, low-latency agent responses without waiting for GCP upstream gateway feature releases.
- **Architectural Clarity**: Explicitly documents the temporary trade-off and provides a clear path to full gateway re-attachment.

### Negative
- **Temporary Perimeter Relaxation**: Detached reasoning engines do not route outbound MCP or web tool traffic through the centralized SWG domain filter; security controls rely on VPC Firewall rules and IAM service account boundaries.

### Neutral
- Upstream GCP ticket status and gateway release progress are tracked in Azure DevOps PBI [#53535](https://dev.azure.com/SGBSMIT/_workitems/edit/53535).

---

## Addendum (October 2026): Root Cause Confirmation & Path to Gateway Re-Attachment

**Reference**: Google Cloud Support Case `#75737669` (ssg-prj-agents-dev)

Google Cloud Engineering confirmed the precise mechanics of the outbound proxy behavior:

1. **Outer CONNECT Tunnel vs Inner TLS SNI**:
   - `240.0.0.2:443` is the Private Service Connect (PSC) VIP backing Google's managed Secure Web Proxy (SWP). Under `AGENT_TO_ANYWHERE`, tenant VPC Cloud DNS routes all outbound traffic to this endpoint. The outer tunnel will therefore always appear as `CONNECT 240.0.0.2:443`.
   - The managed SWP terminates this outer tunnel via TLS inspection to inspect the inner TLS SNI / Host header and evaluate it against routes compiled from the attached Agent Registry.

2. **Strict Exact-Match (No Wildcards)**:
   - SWP route matching requires a **strict exact-match**. It does **NOT support wildcards** (`*.googleapis.com`).
   - Regional, multi-regional (`.rep`), global, and `.mtls` variants are all evaluated as distinct hostnames.
   - The observed `403 default_denied` errors were caused by missing hostname permutations in Agent Registry, rather than an architectural inability of SWG to handle Google API traffic.

3. **Definitive Fix & Roadmap to Retire Detached Posture**:
   - Register all 18 Google API endpoint permutations (including `.mtls`, `.rep`, and regional endpoints) in the Agent Registry under a consolidated `googleapis` service.
   - Allow 60–90 seconds for SWP route compilation.
   - Revert `GOOGLE_API_USE_CLIENT_CERTIFICATE="false"` to allow native mTLS/S2A execution.
   - Validate end-to-end model invocation on Canary Reasoning Engine `6302809668737564672`.
   - Following canary verification, this ADR's detached posture will be retired in favor of the standard Governed Attached Posture across all environments.
