# Design Specification: Agent Gateway Baseline Egress Allowlist

**Date:** 2026-09-18
**Agent:** `sgb_contract_agent`
**Target Platform:** Gemini Enterprise (Vertex AI Agent Runtime / ADK)
**Supersedes (for the attachment step only):** Task 4/5/6 of
`docs/plans/2026-09-18-agent-gateway-identity-and-iap.md` (historical, removed),
which attempted and rolled back the gateway attachment described here.

---

## 1. Executive Summary

Gemini Enterprise still shows **"This agent is not integrated with agent
registry, and gateway policies will not be applied"** for `sgb_contract_agent`.
Two prior efforts made real progress but did not clear it:

- The 2026-09-17 migration plan scaffolded `agents-cli deploy` (Agent
  Runtime) and created the gateway, but its "parallel new engine" premise
  never happened — the existing engine was reused directly instead (see the
  2026-09-18 identity/IAP plan's own correction note).
- The 2026-09-18 identity/IAP plan gave the agent a dedicated Agent Identity
  and registered the MCP server in Agent Registry (both still live), then
  attempted the actual gateway attachment (PATCHing
  `agentGatewayConfig.agentToAnywhereConfig`). The PATCH succeeded, but the
  very next smoke test broke the agent's **own model calls**
  (`TransportError` contacting `aiplatform.mtls.googleapis.com:generateContent`),
  and the attach was reverted immediately. That plan's Task 4/5 (IAP-backed
  governance) were also rolled back or never attempted, for unrelated
  reasons (wrong IAM resource type, then never reached).

**Root cause, confirmed against official Google documentation**
(`agent-gateway-runtime-deploy`, `troubleshoot-agent-gateway`): an
`AGENT_TO_ANYWHERE` Agent Gateway is **default-deny for all outbound traffic
once attached** — not scoped to the protocols listed in the gateway's own
`protocols` field. This includes the agent's own first-party calls to Vertex
AI (model calls), Cloud Trace, Cloud Logging, Cloud Monitoring, and Agent
Registry itself. Google's docs call the fix the **baseline platform
allowlist**: register these platform endpoints as destinations in Agent
Registry and grant the Agent Identity `roles/iap.egressor` on each, scoped
per-destination, *before* attaching. The 2026-09-18 plan's Task 6 attempted
the attach without this layer at all — it only had the MCP server
registered, nothing else.

**Decision:** build the baseline allowlist first (empirically verified, not
just copied from docs, since the docs' list may be incomplete for this
agent's exact SDK/runtime version), grant the scoped IAM bindings, verify
them, and only then retry the same attach PATCH — with the revert already
staged so a second failure costs seconds, not a rollback investigation.

---

## 2. Scope

**In scope:**
- Empirically capturing the real outbound hostnames `sgb_contract_agent`
  calls during a live Stage 1 turn (Cloud Trace / audit logs), and
  cross-checking that set against Google's documented baseline list.
- Registering each baseline destination (union of captured + documented) in
  Agent Registry alongside the already-registered MCP server.
- Granting `roles/iap.egressor` to the existing Agent Identity principal,
  scoped per-destination, via the correct IAM surface
  (`--resource-type=agent-registry`, not `cloud-run` — last attempt's
  Task 4 used the wrong resource type for an unrelated reason and never
  reached this point).
- Retrying the `agentGatewayConfig.agentToAnywhereConfig` PATCH with an
  immediate smoke test and a pre-staged revert.
- Verifying the Gemini Enterprise warning actually clears.

**Explicitly out of scope (deferred, matches both prior plans' scope
decisions):**
- Semantic Governance Policies / Model Armor / custom `authzExtension` +
  `authzPolicy` (the 2026-09-18 plan's Task 5) — this plan only gets the
  gateway attached and passively allowing known-good traffic; deciding what
  policies to actually enforce is a separate follow-up requiring org
  governance input.
- Any change to the gateway's own resource, its `protocols` field, or its
  mode (`AGENT_TO_ANYWHERE` stays as-is).
- Any change to `legal-agent-docx-templater-mcp` (unaffected, already
  registered).
- Migrating any other agent in the repo.

---

## 3. Current State (baseline)

- **Reasoning engine:** `projects/ssg-prj-agents-dev/locations/europe-west1/reasoningEngines/9007894146089746432`,
  redeployed 2026-09-18 with `--agent-identity` and the dedicated service
  account `sa-sgb-contract-agent@ssg-prj-agents-dev.iam.gserviceaccount.com`.
  Effective identity confirmed live (2026-09-18 plan, Task 3).
- **Gateway:** `projects/ssg-prj-agents-dev/locations/europe-west1/agentGateways/sgb-contract-agent-gateway`,
  mode `AGENT_TO_ANYWHERE`, `protocols: [MCP]`. Exists, not attached to the
  reasoning engine — `agentGatewayConfig` is confirmed empty (`{}`) as of
  the last rollback.
- **Agent Registry:** one entry exists —
  `projects/ssg-prj-agents-dev/locations/europe-west1/services/sgb-contract-agent-mcp`
  (the MCP server, `no-spec`). No baseline platform endpoints are
  registered. `gcloud agent-registry services list` shows only this one
  entry.
- **IAM:** the Agent Identity principal
  (`principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/203848094741/locations/europe-west1/reasoningEngines/9007894146089746432`)
  holds no `iap.egressor` grants anywhere — the one prior attempt targeted
  the wrong resource type and was rolled back before landing correctly.
- **Confirmed failure mode:** attaching the gateway with only the MCP
  destination registered causes the agent's own `generateContent` calls to
  fail with `TransportError` — reproduced live on 2026-09-18, reverted
  immediately.

---

## 4. Target Architecture

```
Gemini Enterprise (gemini-enterprise-app-dev_1789459096736)
        │  ADK :streamQuery
        ▼
Reasoning engine (reasoningEngines/9007894146089746432, ssg-prj-agents-dev,
    europe-west1) — Agent Identity + dedicated SA (unchanged from 2026-09-18)
        │
        │  ALL outbound traffic now routed through the gateway once attached
        ▼
Agent Gateway "sgb-contract-agent-gateway" (AGENT_TO_ANYWHERE, protocols:[MCP])
        │
        ├──▶ Baseline platform destinations (NEW — this plan):
        │      regional aiplatform (model calls), cloudtrace, logging,
        │      telemetry, monitoring — each registered in Agent Registry,
        │      each granted iap.egressor to the Agent Identity
        │
        └──▶ legal-agent-docx-templater-mcp (Cloud Run) — already
               registered (2026-09-18 plan, Task 2), unchanged
```

Key design decisions:

1. **Empirical capture before registration, not docs-only.** Google's
   documented baseline list (`aiplatform`, `cloudtrace`, `logging`,
   `telemetry`, `monitoring`, `agentregistry`, plain + `.mtls.` forms,
   region-qualified where applicable) is the starting point, but the plan
   takes the *union* of that list with what a real Stage 1 turn's Cloud
   Trace spans actually show — because the exact-hostname-match requirement
   is what caused last attempt's failure, and there is no evidence the
   documented list is exhaustive for this agent's specific ADK/SDK version.
2. **Per-destination `iap.egressor` grants, not a registry-wide grant.**
   Matches the existing MCP destination's grant pattern and the principle
   of least privilege already established in the 2026-09-18 plan's own
   Task 4 correction note (project-wide IAM was identified there as a past
   mistake by a different tool).
3. **Same gateway, same PATCH, no new resources beyond registry entries and
   IAM bindings.** The gateway itself, its mode, and its `protocols` field
   are untouched — the fix is entirely in what's allowlisted before
   attachment, not in the gateway's own configuration.
4. **Pre-staged revert, immediate smoke test.** Attachment and
   verification happen back-to-back with no other work in between, and the
   exact revert command is typed out and ready before the attach PATCH
   runs — same operational pattern as the successful (fast) rollback
   already demonstrated on 2026-09-18, just prepared in advance this time.

---

## 5. Risks

| Risk | Mitigation |
|------|------------|
| The empirically-captured hostname set is itself incomplete (e.g. an intermittent or conditional call path not exercised by a single Stage 1 turn). | Take the union of the documented baseline list and the captured set rather than relying on either alone; if the second attach attempt still fails, the failure will name the specific missing host (as it did last time), making a third attempt fast rather than another full investigation. |
| `gcloud agent-registry`/`iap web add-iam-policy-binding` flag surfaces are Preview and may have shifted since 2026-09-18's research. | Every task that touches these commands runs `--help` first and adapts, per both prior plans' established convention. |
| Registering platform endpoints (Google's own APIs) as Agent Registry destinations is a first-of-its-kind pattern in this org — no local precedent to copy beyond the MCP server's own registration. | Mirror the MCP server's already-working registration pattern (`no-spec`, `protocolBinding=jsonrpc`) exactly, adjusted only for URL/hostname. |
| A second failed attach attempt, even if reverted quickly, still means a brief live disruption to the production-serving agent. | Pre-stage the revert command and run attach → smoke test with nothing else in between (per Q&A above), so time-to-revert is seconds, matching the demonstrated recovery time from the first attempt. |
| The Gemini Enterprise warning may require a manual console step even after a correct attachment (per the 2026-09-18 plan's Task 8 finding — no reliable read-only API for the banner itself). | Keep that same manual-check step: ask the user to look at the real Agent Gallery UI as the final acceptance check, with the two exact resource names to reference if a manual import is still needed. |

---

## 6. Acceptance Criteria

- The empirically-captured egress hostname set is documented and cross-checked
  against Google's baseline list before any registration happens.
- All baseline platform destinations plus the existing MCP destination are
  registered in Agent Registry, each with a verified `iap.egressor` grant to
  the Agent Identity.
- The reasoning engine is successfully attached to `sgb-contract-agent-gateway`
  (`agentGatewayConfig.agentToAnywhereConfig` set) **and stays attached** —
  i.e., the immediate post-attach smoke test (a real Stage 1 turn) passes,
  unlike the prior attempt.
- Gemini Enterprise's Agent Gallery no longer shows "This agent is not
  integrated with agent registry, and gateway policies will not be applied"
  for this agent, confirmed by the user in the real UI.
- If the attach still fails, the revert is applied within the same
  session (no prolonged live disruption), and the specific missing
  destination is documented for a follow-up attempt.
- `docs/INFRASTRUCTURE_CHANGES.md` and `fact_sheet.yaml` are updated with the
  real outcome (success or another documented rollback) before the work is
  considered done.
