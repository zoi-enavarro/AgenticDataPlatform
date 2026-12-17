---
type: ArchitectureDecision
title: "ADR-014: Named-User Sharing Model for Gemini Enterprise Agent Listings"
status: stable
---

# ADR-014: Named-User Sharing Model for Gemini Enterprise Agent Listings

## Status
Accepted - 2026-11 (`AB#57242`)

## Deciders
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)
- Omar Safi (`extern.omar.safi@sgb-smit.group`)
- Oliver Annau (`extern.oliver.annau@sgb-smit.group`)

## Category
Architecture & Governance / Agent Platform / Access Control

## 1. Context

Previously, `ADR-010` specified that Gemini Enterprise agent listings were shared with a Google Cloud Identity group (`user_group: grp-sgb-agent-<name>-users` in `agent.yaml`), with an optional top-level `listing_users` fallback for early testing.

In practice:
1. Provisioning and maintaining per-agent Google Groups across `dev` and `prod` added external administration bottlenecks for every new agent and environment.
2. Business owners need explicit, auditable visibility in Git (`agent.yaml`) over the exact named individuals who can see and invoke each agent in the `dev` app (`gemini-enterprise-app-dev_1789459096736`) versus the `prod` app (`gemini-enterprise-app-prod`).
3. Sharing `dev` and `prod` listings from a single top-level list or group prevented strict separation between development testers and approved production business users.

In the 16 October 2026 Platform Owner Alignment Meeting (`#54728` / `#55096`), the platform owners decided to replace group-based listing access with per-environment named user lists.

---

## 2. Decision

1. **Named Users Only (`listing_users` per Environment)**:
   - Gemini Enterprise agent listings are shared exclusively with named individual users (`user:<email>`) declared per environment and slot in `agent.yaml` under `environments.<env>.<slot>.listing_users`.
   - Google Group sharing (`user_group`) and top-level `listing_users` on Gemini Enterprise agent listings are retired and removed from the `agent.yaml` schema and from `agent_deploy.py publish`.
2. **Google Workspace Domain Enforcement (`@sgb-smit.group`)**:
   - Every entry in `listing_users` must be a valid SGB Google Workspace email address (`^[a-zA-Z0-9._%+-]+@sgb-smit\.group$`), matching the principals onboarded in `grp-sgb-gemini-enterprise-users@sgb-smit.group` (`C01hjkk6r`).
   - Azure DevOps login domains (`@sgb-trafo.de`) and external partner/contractor domains are rejected by `check` because they do not resolve as Google Cloud Identity user principals on Discovery Engine listings.
3. **Production Non-Empty Requirement**:
   - Whenever an agent defines a slot in `environments.prod` (e.g. `environments.prod.live`), `environments.prod.<slot>.listing_users` must be a non-empty list of named `@sgb-smit.group` users collected from the business owner.
   - `tasks.py check` and `agent_check.py` fail closed if `user_group` or top-level `listing_users` is present, or if any configured `dev` or `prod` slot has an empty or invalid `listing_users` list.
4. **IAM Binding Mechanics**:
   - During `agent_deploy.py publish <agent> --env <dev|prod> --slot <slot> --run`, the pipeline reads `environments.<env>.<slot>.listing_users` and binds `roles/discoveryengine.agentUser` on the target Gemini Enterprise agent listing exclusively for those `user:<email>` principals.

5. **Scope Clause (Named Users vs. Group IAM)**:
   - **Named users** (`user:<email>`, `@sgb-smit.group`, listed in Git and changed by pull request) apply to the following application-level entitlements, and to nothing else:
     - Gemini Enterprise agent listings (`environments.<env>.<slot>.listing_users`, this decision).
     - Feedback row access: the row access policy on the shared feedback table is granted to the named `feedback_readers` of each agent ([ADR-011](ADR-011-standard-agent-feedback-and-telemetry.md)).
     - MCP service visibility: `entitlements.visibility.allowed_users` in `mcp.yaml`. Groups are rejected by the MCP manifest validator (`mcp_check.py`).
     - Agent-owned data that the agent reads or writes with the user's own token ([ADR-016](ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)): object roles (`roles/storage.objectViewer`, `roles/storage.objectUser`, optionally limited to a prefix by an IAM condition) on the agent's own Cloud Storage bucket, granted to the named listing users of the same environment slot. Conditions:
       - The bucket belongs to one agent and one environment, has uniform bucket-level access and public access prevention, and keeps no project-viewer bindings.
       - The users are a subset of that slot's `listing_users`; nobody outside the listing gets data access.
       - Only bucket-level object roles; never project-level or dataset-level roles.
       - Reason: the agent's runtime service account holds no data roles ([ADR-010](ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md)), so the user's own identity is the only way the agent reaches the data. A shared group would give the data to people who cannot see the agent, and per-agent groups were dropped by this decision.
   - **Group-based IAM stays the rule** for project-level and dataset-level IAM and for every other Google Cloud resource: human access is granted to `grp-sgb-*` groups only, with no `user:` members ([ADR-006](ADR-006-pragmatic-greenfield-governance-and-access-control.md), [ADR-009](ADR-009-agent-platform-environments-isolation-and-promotion.md), [ADR-010](ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md)). Agent identities are service accounts or per-engine `principal://` identities ([ADR-018](ADR-018-agent-identity-gateway-mcp-iam.md)).
   - Where another ADR says "IAM only to groups", it means project and dataset IAM. This clause is the reference for the distinction.

---

## 3. Consequences

### Positive
- Complete self-service auditability in Git: PR reviewers and gatekeepers see every user granted access to `dev` and `prod` listings directly in `agent.yaml`.
- Eliminates dependency on per-agent Google Group provisioning for listing visibility.
- Prevents accidental exposure of production agents to broad groups or unverified test users.

### Negative / Trade-offs
- Adding or removing an end user requires a pull request updating `agent.yaml` and a pipeline run to update the Gemini Enterprise listing IAM policy.
- For agents with an own data bucket, the same change must also update the bucket's object bindings, so listing and data access stay in step.

---

## 4. Compliance & Verification

- `sgb-dp-agents/tasks.py` and `sgb-dp-pipeline-templates/agents/scripts/agent_check.py` enforce that `user_group` is absent and `environments.<env>.<slot>.listing_users` is a non-empty list of `@sgb-smit.group` emails.
- `sgb-dp-pipeline-templates/agents/scripts/agent_deploy.py` binds `roles/discoveryengine.agentUser` only to `user:<email>` entries from `environments.<env>.<slot>.listing_users`.

---

## 5. Sign-Off Requirements

This ADR is **Accepted** (`AB#57242`):
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)
- Omar Safi (`extern.omar.safi@sgb-smit.group`)
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)
