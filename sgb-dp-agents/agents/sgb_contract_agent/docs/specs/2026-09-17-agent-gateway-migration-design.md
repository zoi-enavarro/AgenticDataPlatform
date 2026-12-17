# Design Specification: Agent Registry & Agent Gateway Migration

**Date:** 2026-09-17
**Agent:** `sgb_contract_agent`
**Target Platform:** Gemini Enterprise (Vertex AI Agent Runtime / ADK)

---

## 1. Executive Summary

Gemini Enterprise shows this agent the warning **"This agent is not integrated
with agent registry, and gateway policies will not be applied."** This is not
cosmetic — it reflects a real gap: `sgb_contract_agent` is deployed with a raw
`adk deploy agent_engine` call from a hand-rolled `Makefile`, and registered
with Gemini Enterprise directly against that reasoning-engine resource
(`agents-cli publish gemini-enterprise --registration-type adk`). Agents only
get auto-registered into **Agent Registry** when deployed to a managed
runtime via `agents-cli deploy` — this agent's path never goes through that,
so there is no Agent Registry entry for an **Agent Gateway** to attach
governance policies to.

This is also organizationally scoped beyond this one agent: every agent in
`ssg-prj-agents` is expected to go through Agent Registry / Agent Gateway
eventually. `sgb_contract_agent` is the first (and, at the time of writing,
only) agent in the repo, so this migration also establishes the pattern
future agents in this repo will follow.

**Decision:** migrate the agent's deploy path onto `agents-cli deploy`
(Agent Runtime), which auto-registers into Agent Registry, then create a new
Agent Gateway and attach the agent to it. The current deploy stays live and
serving Gemini Enterprise traffic throughout; the new path is stood up in
parallel, verified end-to-end, and only then does Gemini Enterprise traffic
cut over — at which point the old reasoning engine and its direct
registration are retired.

An alternative was seriously considered and rejected here, but is documented
because it remains valid for other, lower-priority cases: Google publishes a
supported flow for attaching an **already-deployed** reasoning engine to a
Gateway without re-platforming it at all (register it into Agent Registry
manually with `gcloud agent-registry services create
--endpoint-spec-type=no-spec`, then `PATCH` the reasoning engine's
`spec.deploymentSpec.agentGatewayConfig`). That flow would clear today's
warning with far less work. It was set aside here because it leaves the
underlying deploy pipeline's fragility in place — `.okf/log.md`'s 2026-09-14
and 2026-09-15 entries record four separate deploy-configuration bugs
(missing bundled MCP package, silently-wrong `requirements.txt`, missing
`vertexai` SDK, wrong model region) that all trace back to `adk deploy
agent_engine`'s manual, hand-synchronized packaging — and it does not give
future agents in this repo a pattern to copy.

---

## 2. Scope

**In scope:**
- Migrating `sgb_contract_agent`'s deploy path to `agents-cli deploy`
  targeting Agent Runtime, in the existing `ssg-prj-agents-dev` project only
  (no staging/prod, no CI/CD pipeline — manual deploys for now).
- Resolving the one Python import that reaches directly into the sibling
  `legal-agent-docx-templater-mcp` project's source
  (`docx_report_tool.py`'s `from docx_templater_mcp.engine import
  _INTERNAL_LABELS`), which breaks once the agent is packaged into a
  Docker container whose build context is the agent's own project
  directory — by vendoring a built wheel of that dependency into the
  agent's own project.
- Creating a new Agent Gateway (Client-to-Agent / ingress mode only) in
  `ssg-prj-agents-dev` and attaching the newly-deployed agent to it.
- Running the new deployment in parallel with the existing one, verifying it
  end-to-end (including through a real Gemini Enterprise test), then cutting
  Gemini Enterprise traffic over and retiring the old reasoning engine and
  its direct registration.

**Explicitly out of scope (deferred, not forgotten):**
- Any change to `legal-agent-docx-templater-mcp` itself — it keeps deploying
  independently to Cloud Run, called over the network exactly as today. The
  MCP server does not move, and does not go through the Gateway.
- Routing the agent's own call to its MCP server (agent↔tool traffic)
  through the Gateway — the Gateway covers only the Gemini-Enterprise-to-
  agent leg (user↔agent) in this pass.
- Semantic Governance Policies — this migration makes the agent
  Gateway-eligible with no policies attached. Which policies to apply is a
  separate follow-up requiring input from whoever owns the org's governance
  requirements.
- Full CI/CD (`agents-cli infra cicd`, staging→prod pipeline, WIF). Deploys
  stay manual, from a developer machine, in the dev project only.
- Migrating any other agent in the repo — there is currently only one.

---

## 3. Current State (baseline)

- **Deploy:** `agents/sgb_contract_agent/Makefile`'s `deploy` target runs
  `deploy-mcp` (Cloud Run, unaffected by this work) → `deploy-agent` (raw
  `.venv/bin/adk deploy agent_engine`, staging `docx_templater_mcp`'s source
  via `--extra_packages`, duplicating its own dependency list by hand into
  `sgb_contract_agent/requirements.txt`) → `register-gemini-enterprise`
  (`agents-cli publish gemini-enterprise --registration-type adk` against
  the resulting reasoning-engine resource).
- **Live reasoning engine:** `projects/ssg-prj-agents-dev/locations/
  europe-west1/reasoningEngines/9007894146089746432` (id recorded in
  `.agent_resource_id` and `.okf/log.md`).
- **Gemini Enterprise registration:** registered under app
  `gemini-enterprise-app-dev_1789459096736` (separate project
  `ssg-prj-agent-apps-prod`, project number `111908506219`, location `eu`,
  `default_collection`), as
  `.../assistants/default_assistant/agents/14250271111270396465`. Access is
  gated by group membership in `ge_agent_user_members.json`.
- **No `agents-cli` scaffolding exists yet:** no `Dockerfile`, no
  `deployment/terraform/`, no `agents-cli-manifest.yaml`. Verified directly
  — a trial `agents-cli scaffold enhance` run against a working copy of this
  project (with the sibling MCP project present at its real relative path)
  completed successfully and is the basis for the file-level plan below.
- **The MCP dependency is real, not hypothetical.** `docx_report_tool.py`
  does `from docx_templater_mcp.engine import _INTERNAL_LABELS` at import
  time — confirmed by grep, and confirmed to actually break scaffold's own
  `uv sync` step when the sibling project isn't reachable at that relative
  path (reproduced in a trial run). The generated `Dockerfile` only `COPY`s
  files from inside the agent's own project directory, so this import would
  fail at container build time (`RUN uv sync --frozen`) unless resolved.

---

## 4. Target Architecture

```
Gemini Enterprise (gemini-enterprise-app-dev_1789459096736)
        │  ADK :streamQuery, THROUGH the new Agent Gateway (ingress)
        ▼
Agent Gateway "sgb-contract-agent-gateway" (ssg-prj-agents-dev, europe-west1,
    Client-to-Agent / ingress mode, no policies attached yet)
        │
        ▼
New Agent Runtime instance (reasoningEngines/<NEW_ID>, ssg-prj-agents-dev,
    europe-west1) — deployed via `agents-cli deploy`, auto-registered in
    Agent Registry, built from a Dockerfile via `uv sync --frozen`
        │  direct HTTP call, IAM-authenticated, UNCHANGED — not through
        │  the Gateway (out of scope, see §2)
        ▼
legal-agent-docx-templater-mcp (Cloud Run, unchanged, own deploy pipeline)
```

Key design decisions baked into this architecture:

1. **Vendored wheel, not a wider build context or a package registry.** Of
   the three ways considered to satisfy the agent's direct import of
   `docx_templater_mcp.engine`, vendoring a locally-built wheel into the
   agent's own project was chosen over (a) pointing `agents-cli`'s build at
   the repo root so the Docker context can see the sibling folder, or (b)
   publishing the MCP package to a private Artifact Registry Python index.
   Vendoring needs no new GCP resource and no change to how either project
   is deployed — it only changes how the agent's `pyproject.toml` resolves
   one dependency (from a sibling path to a local file). The trade-off is a
   re-vendor step whenever the MCP project's `docx_templater_mcp.engine`
   module changes.
2. **Ingress-only Gateway.** Per Google's own setup guide, Client-to-Agent
   (ingress) mode requires the Gateway and the agent to be in the *same*
   GCP project — which they are (`ssg-prj-agents-dev`), so no cross-project
   IAM role is needed. Agent-to-Anywhere (egress) mode, which would govern
   the agent's call to its MCP server, is not configured at all — that
   traffic is explicitly out of scope (§2) and keeps flowing exactly as it
   does today.
3. **Parallel run, not a hard cutover.** The existing reasoning engine
   (`9007894146089746432`) and its Gemini Enterprise registration are left
   completely alone until the new deployment has been verified end-to-end,
   including a real turn through Gemini Enterprise's own UI. Only then does
   Gemini Enterprise's registration move to the new agent and the old
   reasoning engine get decommissioned.

---

## 5. Risks

| Risk | Mitigation |
|------|------------|
| Agent Gateway / Agent Registry are Preview features; documented CLI surface (`gcloud network-services agent-gateways ...`) may have changed since this spec was written. | Plan tasks that touch these commands start with `--help` (or `gcloud ... describe`) to confirm the current flag surface before applying anything, rather than assuming the researched syntax is still exact. |
| It's not confirmed whether `agents-cli deploy` to Agent Runtime auto-registers into Agent Registry in *this* project/region, only that Google's docs say managed-runtime deployments generally do. | Plan includes an explicit verification step (`gcloud alpha agent-registry agents list --filter=...`) right after the first real deploy, with a documented manual-registration fallback if the agent doesn't appear. |
| Vendoring a wheel introduces a step that can silently go stale (agent keeps working against an old copy of `docx_templater_mcp.engine` after that module changes upstream). | The vendor-build step is scripted (not a manual copy-paste) and run as part of every deploy, never committed to git as a checked-in artifact — so it can't go stale between deploys, only within a single deploy if the Makefile step is skipped, which the plan's verification step catches. |
| Creating real GCP resources (service account, IAM bindings, Agent Runtime instance, Agent Gateway) in `ssg-prj-agents-dev` is a shared, hard-to-fully-reverse action. | Every task that applies real infrastructure or deploys real code is called out explicitly for human confirmation before running, per this repo's own existing convention (the scaffold/deploy skills already require explicit approval before `agents-cli deploy`). |
| Cutting Gemini Enterprise over to the new agent could interrupt real users mid-negotiation if done carelessly. | Cutover only happens after the new deployment has passed a real Stage 1 review end-to-end through Gemini Enterprise's own Agent Gallery (not just the Agent Runtime Playground), per the existing two-step acceptance test pattern already documented in `docs/DEPLOYMENT.md`. |

---

## 6. Acceptance Criteria

- Gemini Enterprise no longer shows "This agent is not integrated with agent
  registry, and gateway policies will not be applied" for the agent end
  users actually reach.
- The new Agent Runtime instance is visible in `gcloud alpha agent-registry
  agents list` for `ssg-prj-agents-dev`.
- A real Stage 1 contract review (upload a test contract PDF, provide BU +
  Law) completes successfully through Gemini Enterprise's Agent Gallery,
  routed through the new Agent Gateway, and the resulting Word reports
  download correctly (the MCP call to `legal-agent-docx-templater-mcp`
  still succeeds, unchanged).
- The old reasoning engine (`9007894146089746432`) and its direct Gemini
  Enterprise registration are deregistered/decommissioned only after the
  above is confirmed.
- `.okf/log.md` and the relevant `.okf/concepts/*.md` files, plus
  `README.md` and `docs/DEPLOYMENT.md`, reflect the new deploy mechanism —
  per this project's own `AGENTS.md` mandate that the knowledge bundle
  never silently drifts from the code.
