---
okf_version: "0.1"
type: TechnicalConcept
title: MCP Infrastructure Concept
description: Pointer and boundary specification for MCP repository architecture, Cloud Run hosting, and Gemini Enterprise integration.
timestamp: 2026-10-08T10:30:00Z
tags:
  - mcp
  - cloud-run
  - gemini-enterprise
  - architecture
---

# MCP Infrastructure Concept

Status: see the full design spec — this file is a pointer, not a duplicate.

## Authoritative Source

The complete MCP platform architecture — repository layout, Cloud Run/PSC hosting
topology, delegated-OAuth identity federation, Agent Registry-based discovery,
per-entity ADR-011 telemetry, and the 5-gate security model — is specified in:

- MCP Repository Architecture: `sgb-dp-mcp/README.md` and `sgb-dp-mcp/AGENTS.md`
- Deployment Runbook: `sgb-dp-mcp/docs/03-runbooks/deploy-mcp-service.md` (Cloud Run v2 + `mcp-delivery.yml`)

Platform standards and security invariants are codified in `sgb-dp-mcp/` and enforced by its standard CLI harness `tasks.py`.

## What's Resolved, Not Left Open

Unlike an earlier draft of this concept, the following are no longer open items:
per-tool read/write permission scopes (`mcp.yaml` `entitlements`/`risk_tier`), and the IAM ownership split ([ADR-018](../../03-decisions/ADR-018-agent-identity-gateway-mcp-iam.md) — `agent_deploy.py` grants `roles/run.invoker` on the MCP service to the engine's `principal://` identity; `sgb-dp-mcp` never grants `roles/run.invoker` and enforces Cloud Run IAM + delegated OAuth under interim `INGRESS_TRAFFIC_ALL` per [ADR-022](../../03-decisions/ADR-022-agent-gateway-posture.md)).

## Still Genuinely Open

- Production VPC connector capacity planning — needs real traffic data from the
  Legal Agent's MCP server before sizing.
