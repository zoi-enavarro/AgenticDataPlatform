---
type: ArchitectureDecision
title: "ADR-022: Agent Gateway Posture for Reasoning Engine Runtimes (Detached in Dev and Prod, Time-Boxed)"
status: stable
---

# ADR-022: Agent Gateway Posture for Reasoning Engine Runtimes (Detached in Dev and Prod, Time-Boxed)

## Status
Accepted - 2026-11 (supersedes [ADR-013](ADR-013-detached-agent-gateway-posture.md); `AB#57242`)

## Deciders
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)
- Omar Safi (`extern.omar.safi@sgb-smit.group`)
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)

## Category
Architecture & Networking / Agent Platform

## Context

[ADR-013](ADR-013-detached-agent-gateway-posture.md) kept Vertex AI Reasoning Engine agents detached from the Agent Gateway (`agentGatewayConfig: {}`) because first-party model calls failed under `AGENT_TO_ANYWHERE`. Its October addendum traced the failure to missing hostname permutations in the Agent Registry and announced that the detached posture would be retired after a canary verification. [ADR-009](ADR-009-agent-platform-environments-isolation-and-promotion.md) and [ADR-010](ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md) were written on the assumption that this would happen before the first production rollout: both state that `gateway_attached: true` is mandatory in `prod`.

That assumption did not hold, and the three ADRs now contradict each other and the implementation:

1. **The blocker changed.** The hostname permutations are registered (the contract agent manifest carries the full `egress_hostnames` list) and model egress itself is no longer the failure. Two other limits now keep the contract agent, the heaviest workload, off the gateway in dev. Both are tracked under AB#54694:
   - The dev gateway `ssg-agent-gateway-dev` rejects model calls larger than about 64 KiB with HTTP 413. Contract review requests carry full contract text and can exceed that limit.
   - The gateway has no VPC egress to Cloud Run MCP services with internal-only ingress, so an attached engine cannot reach `sgb-docx-templater-mcp`.
2. **Production already runs detached.** Every `agent.yaml` on `main` sets `gateway_attached: false` in `prod.live`, and the order confirmation agent already runs a production engine (`871764286756618240`) in that posture. The deployment tooling detaches any engine whose manifest says `false` and verifies attachment only when it says `true`. No pipeline rule fails a detached engine in `prod`.
3. **The documented enforcement was never effective.** The Terraform check `prod_engines_must_be_gateway_attached` evaluates an empty list (`prod_engines = []`), so it cannot fail. The manifest validator contains no such rule. ADR-009 and ADR-010 therefore describe a control that does not exist.
4. **ADR-013 cites outdated facts.** It names the legacy project IDs `dev-ssg-prj-agents` and `prod-ssg-prj-agents`, Gemini 1.5 and 2.x models, and a re-attachment criterion (an upstream bypass for `240.0.0.0/4`) that is no longer the criterion that matters. Its validation engine `6302809668737564672` is now the contract agent's detached `dev.live` engine.

Production reality has to be reflected in an explicit, owned and time-boxed decision, instead of being carried as a silent exception to an ADR that says the opposite.

---

## Decision

### 1. Detached is the official posture, in dev and in prod, until the exit trigger is met

Reasoning Engines of the agents projects `ssg-prj-agents-dev` and `ssg-prj-agents-prod` (`europe-west1`) are deployed detached from the Agent Gateway (`gateway_attached: false` in the manifest, `agentGatewayConfig: {}` on the engine):

- Outbound model calls (Vertex AI, model `gemini-3.8-flash`, served from the `eu` multi-region endpoint) and Google API calls leave the engine directly over Private Google Access.
- MCP calls reach Cloud Run services with internal ingress directly through the agent runtime's VPC path, authenticated by the engine's own `principal://` identity ([ADR-018](ADR-018-agent-identity-gateway-mcp-iam.md)).
- The central gateways `ssg-agent-gateway-dev` and `ssg-agent-gateway-prod` stay provisioned in `ssg-prj-agent-apps-prod` (`europe-west1`). Attachment stays opt-in per engine through `gateway_attached: true` in the manifest slot. An attached engine remains supported where the workload fits within the limits above.

This applies to every agent. Individual agents may be attached earlier through a reviewed manifest change once the exit trigger is verified for that agent.

### 2. The "mandatory attached in prod" rule is retracted

The following statements are withdrawn and replaced by this ADR:

- ADR-009, section 3: "In `prod` (Phase 1+), `gateway_attached: true` is mandatory for all engines as enforced by `prod_engines_must_be_gateway_attached` in `checks.tf`."
- ADR-009, Related Decisions (ADR-013 paragraph): the requirement that all production Reasoning Engines MUST have `gateway_attached: true` and that unattached engines in prod fail CI/CD plan checks.
- ADR-010, section 3: the validation rule "In `prod`, `gateway_attached != true`" and the manifest example comment "mandatory in prod".

The resolution of the gateway posture is no longer a trigger for any lifecycle phase in ADR-009. Production rollout does not wait for it.

### 3. Compensating controls

Running detached removes the central domain filter (Secure Web Proxy) from the egress path. The following controls are in force and replace it. They are enforced by code or by Terraform, not by convention:

| Control | Mechanism | Reference |
| :--- | :--- | :--- |
| Identity boundary per engine | Each engine has its own `principal://` identity. Project roles, `roles/run.invoker` on declared MCP services and bucket access are granted to that principal only, by the delivery pipeline. | [ADR-018](ADR-018-agent-identity-gateway-mcp-iam.md), ADR-010 section 10 |
| Zero data roles on runtime identities | Runtime service accounts hold no BigQuery or Cloud Storage data roles. Data access runs under the signed-in user's delegated token and fails closed. | ADR-010 section 10, [ADR-016](ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md) |
| Network perimeter | VPC firewall rules restrict egress (ADR-013). MCP services enforce Cloud Run IAM (`roles/run.invoker`, no `allUsers`) and delegated OAuth under interim `INGRESS_TRAFFIC_ALL`, reverting to `INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER` once `AB#54694`/`AB#54712` close (`AB#55370`). | ADR-013, `sgb-dp-mcp` infra |
| Named-user exposure | Listings are visible to named `@sgb-smit.group` users only, declared per environment and slot in the manifest. | [ADR-014](ADR-014-named-user-sharing-for-gemini-enterprise-listings.md) |
| Declared MCP surface | Agents reach MCP services only through `tools.mcp` entries that the manifest validator and the registry hostname allowlist cross-check. Direct custom API integrations in agent code are not allowed. | ADR-010 section 3 |
| Gate before prod | Manifest validation, ADK evaluation on the dev engine, business sign-off and four-eyes approval on the `agentic-apps-prod` environment. | ADR-009 section 9 |

### 4. Exit trigger, owner and review date

- **Exit trigger**: AB#54694 is resolved, that is, a gateway-attached engine runs the contract agent end to end in `ssg-prj-agents-dev` with (a) model calls above 64 KiB accepted and (b) the internal-ingress MCP service reachable, verified by the existing end-to-end smoke test and a live ADK evaluation of the contract agent.
- **On exit**: the affected manifests are changed to `gateway_attached: true` through reviewed pull requests, dev first and prod after a green dev run. A new ADR supersedes this one and fixes the posture as attached, optionally with `gateway_attached: true` enforced as a validator rule at that time.
- **Owner**: Daniel Rauser (Agent and Data Engineer, workstream 4). The owner tracks AB#54694, the Google Cloud support case and the exit trigger, and reports the status at every platform review.
- **Review date**: 2027-03-31 at the latest. If the exit trigger is not met by then, the owner brings the posture back to the deciders for a renewed, explicit decision. Silent continuation is not allowed.

### 5. Contract agent canary engine (documented exception)

The contract agent has no production engine yet (AB#53495, legal production release). Its protected engine `6784369373424386048`, declared as `dev.canary` in the manifest, is gateway-attached and serves the production Gemini Enterprise listing from `ssg-prj-agents-dev` until the production engine exists. This is a documented exception to the rule that production listings are served from `ssg-prj-agents-prod`. Its end is defined in [ADR-009](ADR-009-agent-platform-environments-isolation-and-promotion.md) section 8.

### 6. Enforcement

- The manifest validator does not require `gateway_attached: true` anywhere. The deployment tooling continues to detach engines whose manifest says `false` and to verify the attachment of engines whose manifest says `true`.
- The inert Terraform check `prod_engines_must_be_gateway_attached` and its `prod_engines` variable are removed from `sgb-dp-agents` (tracked as a separate work item).
- Operational guidance for agent engineers lives in `sgb-dp-agents/docs/01-agent-architecture/detached-gateway-posture.md` and references this ADR.

---

## Alternatives Considered

### Alternative 1: Keep "mandatory attached in prod" and block production promotion
- **Advantages**: Preserves the central egress filter for every production engine.
- **Disadvantages**: Blocks the legal and order confirmation rollouts on an upstream limit with no committed date. The contract agent cannot run attached at all (413 on model calls, no MCP reach).
- **Rejection Rationale**: The business impact is disproportionate while the compensating controls above hold.

### Alternative 2: Amend ADR-013 with a second addendum
- **Advantages**: Smaller change.
- **Disadvantages**: ADR-013 is Accepted and would have to carry a retraction of two other ADRs, new project IDs and a new owner inside an addendum of a document that still states the old blocker.
- **Rejection Rationale**: Accepted ADRs are superseded, not rewritten.

### Alternative 3: Leave the posture implicit
- **Advantages**: No documentation effort.
- **Disadvantages**: Production keeps violating an ADR, the compensating controls and the exit trigger stay unowned, and reviewers cannot tell which statement is binding.
- **Rejection Rationale**: Contradicts the platform's own ADR discipline.

---

## Consequences

### Positive
- **One binding statement**: ADR-009, ADR-010 and the implementation agree on the gateway posture.
- **Unblocked production rollout**: Agents with large payloads or internal MCP dependencies run in prod without waiting for Google.
- **Owned exit**: The exit trigger, owner and review date make the posture temporary on paper and in practice.

### Negative
- **Reduced egress governance in prod**: Detached engines bypass the central Secure Web Proxy domain filter. Outbound control relies on VPC firewall rules (inherited from ADR-013, not verified in code) and the identity boundary. This is a formally accepted risk for the duration of the posture.
- **Two postures in one fleet**: Attached and detached engines coexist (the protected contract canary is attached), which the runbooks must keep explaining.

### Neutral
- The gateways, the registry allowlists and the `roles/iap.egressor` bindings ([ADR-018](ADR-018-agent-identity-gateway-mcp-iam.md)) stay in place, so re-attachment is a manifest change and not an infrastructure project.

---

## Related Decisions

- **[ADR-013](ADR-013-detached-agent-gateway-posture.md)**: Superseded by this ADR.
- **[ADR-009](ADR-009-agent-platform-environments-isolation-and-promotion.md)**: The "mandatory in prod" rule is retracted here; sections 3, 8 and 9 are aligned in the same change.
- **[ADR-010](ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md)**: The manifest validation row for `gateway_attached` in prod is dropped.
- **[ADR-018](ADR-018-agent-identity-gateway-mcp-iam.md)**: Identity and IAM model that carries the compensating controls.
- **[ADR-014](ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)**, **[ADR-016](ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)**: Named-user exposure and delegated user tokens.

---

## Sign-Off Requirements

This ADR is **Accepted** under four-eyes review (`AB#57242`). Note on §1: while `AB#54694`/`AB#54712` are open, MCP Cloud Run services use interim `INGRESS_TRAFFIC_ALL` protected by IAM + OAuth (`AB#55370`).
