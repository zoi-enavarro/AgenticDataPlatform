---
type: ArchitectureDecision
title: "ADR-024: A2A Agents on Agent Runtime through the Agent Pipeline"
status: stable
---

# ADR-024: A2A Agents on Agent Runtime through the Agent Pipeline

## Status
Accepted - 2026-11 (`AB#56806`, `AB#57242`)

## Deciders
- Omar Safi (`extern.omar.safi@sgb-smit.group`)
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)

## Category
AI Architecture / Agent Platform / Security

## Context

Some agents need to show A2UI screens in Gemini Enterprise. Gemini Enterprise renders A2UI only for agents registered as A2A agents from their own agent card with the A2UI extension. An ADK listing (`stream_query` on the engine) cannot do this.

Deal Desk v2 was the first such agent. It ran as a hand-deployed Cloud Run A2A service, outside the agent pipeline ([ADR-010](ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md)). That service could not use a per-engine Agent Identity, so it had no clean way to read its own bucket under the platform rules:

- Data access through bindings for the users themselves was rejected in the automated PR review.
- A dedicated service account per agent is against the zero-data-role rule for runtime identities (ADR-010 section 10).

`sgb-dp-pipeline-templates` v1.8.0 (PR 18822) added A2A delivery to the existing agent pipeline, using agents-cli 1.9.0 (`is_a2a: true`).

## Decision

1. **A2A and A2UI agents run on Vertex AI Agent Runtime through the agent pipeline**, never on Cloud Run or by hand. They are deployed with `--agent-identity` like every other engine.
2. **Opt-in per slot**: an agent sets `a2a: true` on a slot in `agent.yaml` (`environments.<env>.<slot>.a2a`, default `false`). The slot must also set `user_authorization: true`. All other agents keep the ADK path unchanged.
3. **Registration from the agent's own card**: the pipeline reads the card through the engine's A2A route, refuses it if its `url` does not point at that engine, and registers the listing as an A2A agent from that card (A2UI extension included). Sharing (`listing_users`, [ADR-014](ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)), starter prompts and the Agent Registry sync work as for ADK listings.
4. **Separate A2A authorization**: each A2A listing gets its own authorization `sgb-ge-user-auth-<agent>-a2a[-<env>]` (same shared OAuth client, `cloud-platform` scope), bound as `agentAuthorization`. Gemini Enterprise uses it to call the Agent Runtime endpoint on the user's behalf. This extends the per-agent authorization rule of the [ADR-016](ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md) addendum.
5. **Never delete a Gemini Enterprise listing to reuse its authorization.** Gemini Enterprise keeps an authorization bound after its listing is deleted, so the ID stays blocked. When an agent switches to A2A, its old ADK listing is only reported by the pipeline; removing it is a separate, manual decision.
6. **Data access through the engine's Agent Identity**: the agent's own data (for example its bucket) is granted to the engine's `principal://` identity in the agent's own Terraform (`agents/<name>/infra/`), as in ADR-010 section 10 (T31, T34). The runtime service account keeps zero data roles. User-scoped corporate data still goes through the user's token.
7. **Model calls on the user's token**: Vertex AI model calls run with the signed-in user's delegated token and fail closed without it ([ADR-016](ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)).
8. **No Agent Gateway on the ingress path**: Gemini Enterprise calls the Agent Runtime A2A endpoint directly. This traffic does not go through Agent Gateway (see Consequences).

## Alternatives Considered

### Cloud Run A2A service with user bindings
- Data access by granting each listing user object roles on the agent's bucket.
- **Rejected**: blocked in the automated PR review, couples data access to user lists outside the agent's identity, and keeps the agent outside the pipeline.

### Cloud Run A2A service with its own service account
- A dedicated service account per agent with read access to its bucket.
- **Rejected**: a runtime identity with data roles breaks the zero-data-role rule (ADR-010 section 10). Cloud Run cannot use the per-engine Agent Identity.

### ADK listing without A2UI
- Keep the normal ADK path on Agent Runtime and drop the A2UI screens.
- **Rejected**: the agent's flow depends on A2UI screens, which ADK listings cannot render.

## Consequences

### Positive
- A2A agents are built, checked, deployed, smoked and published by the same pipeline as all other agents. No hand-deployed services.
- Agent data access stays on the per-engine Agent Identity; no service account or user bindings on data.
- Opt-in per slot; existing agents are not affected.

### Negative
- **No central ingress control**: Agent Gateway policies, logging and limits do not apply to calls from Gemini Enterprise to A2A agents. Control on that path rests on the listing's named-user sharing, IAM on the agents project and Vertex AI audit logs. A user whose token has Vertex AI rights on the agents project could call the A2A endpoint directly, outside Gemini Enterprise. If gateway ingress becomes a requirement, A2A agents must be revisited.
- One more Discovery Engine authorization per A2A agent and environment, and users consent again after a switch to A2A.
- Old ADK listings and blocked authorizations stay until someone removes the listing by hand; the old authorization ID cannot be reused.
- The agent must use the container server (`fast_api_app.py`) that serves its A2A routes.

### Neutral
- Egress posture is unchanged: engines stay detached per [ADR-022](ADR-022-agent-gateway-posture.md).
- **Addendum (2026-12, `AB#57242`)**: Per §6, `agent_deploy.py` now grants per-engine `principal://` bucket IAM dynamically (`AB#56075`) instead of committing `engine_id` values in `agents/<name>/infra/`.

## Related Decisions
- [ADR-010](ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md): pipeline, manifest contract, per-agent infra and Agent Identity data access (section 10).
- [ADR-014](ADR-014-named-user-sharing-for-gemini-enterprise-listings.md): named-user sharing applies to A2A listings.
- [ADR-016](ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md): user OAuth delegation and per-agent authorizations; this ADR adds the `-a2a` authorization.
- [ADR-018](ADR-018-agent-identity-gateway-mcp-iam.md): per-engine `principal://` IAM.
- [ADR-022](ADR-022-agent-gateway-posture.md): gateway posture for egress.
