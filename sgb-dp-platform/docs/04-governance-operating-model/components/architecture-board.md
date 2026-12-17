---
type: Component
title: Architecture board
description: SGB-SMIT architectural decision authority accountable for the arc42 platform blueprint, Architecture Decision Records (ADRs), Google-native service guardrails, and LeanIX enterprise architecture alignment.
kind: role
layer: L4-platform-runtime
owner_role: Architecture board
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T13:00:00Z
sources:
  - id: gcp-arch-framework
    resource: https://cloud.google.com/architecture/framework
    title: "Google Cloud Architecture Framework (Google Cloud Architecture Center)"
  - id: gcp-data-mesh
    resource: https://cloud.google.com/architecture/data-mesh
    title: "Architecture and functions in a data mesh (Google Cloud Architecture Center)"
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - architecture-board
  - role
  - adr
  - leanix
---

# Architecture board

## 1. What it is

The Architecture board is the SGB-SMIT group-level decision body accountable for the technical direction, architectural guardrails, and enterprise landscape integration of the Agentic Data and AI Platform. It governs structural choices through version-controlled Architecture Decision Records (ADRs) and ensures platform assets are registered in SGB-SMIT's corporate LeanIX Enterprise Architecture Management (EAM) catalog.

## 2. Google best practice

- Maintain a documented, version-controlled architecture baseline aligned with cost optimization, operational excellence, security, and reliability principles ([Google Cloud Architecture Framework](https://cloud.google.com/architecture/framework)).
- Standardize cross-domain interoperability rules, medallion data layering, and platform service choices centrally so domain teams can build composable data and AI products without technology fragmentation ([Architecture and functions in a data mesh](https://cloud.google.com/architecture/data-mesh)).

## 3. SGB realization (simplest possible today)

At SGB-SMIT, the Architecture board operates through Pull Request reviews on the OKF knowledge bundle in `sgb-dp-platform` (`docs/02-architecture/` and `docs/03-decisions/`) and the production release gate:

1. **Architecture Decision Records ([`docs/03-decisions/`](../../03-decisions/README.md))**: Any change to the 5-project GCP topology, managed service stack, IAM boundary, Medallion progression (`landing_*` -> `staging` -> `mart` -> `serving_*`), or agent delivery lifecycle requires a proposed ADR reviewed and accepted via Pull Request before implementation.
2. **Core architectural guardrails**: Enforces 100% EU data residency (`europe-west1` and `EU` multi-region), Google-native serverless services (Cloud Storage, BigQuery, Dataform, Dataplex Knowledge Catalog, Cloud Run, Vertex AI / Gemini Enterprise), strict separation of business logic into Dataform/BigQuery views rather than agent prompts, and mandatory FinOps labels (`environment`, `managed_by`, `cost_center`, `team`).
3. **LeanIX & ServiceNow alignment**: Ensures every production agent, MCP connector, and core platform service is cataloged in SGB-SMIT's LeanIX EAM repository and promoted under four-eyes production release controls ([ADR-009](../../03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md)).

## 4. Responsibilities

| Accountable | Responsible | Consulted |
| :--- | :--- | :--- |
| [Architecture board](architecture-board.md) (Lead Architects & SGB IT Architecture) | [Platform team](platform-team.md) | [Infosec](infosec.md), Domain owners (`process-owner`, `data-product-owner`, `solution-owner`) |

## 5. Evidence

How to verify this is in place:
- Inspect the ADR register in [`docs/03-decisions/README.md`](../../03-decisions/README.md) and the arc42 dossier in [`docs/02-architecture/index.md`](../../02-architecture/index.md), where each decision records its status (`draft` or `stable`), deciders, and git commit history.
- Inspect the mandatory four-eyes production approval check (`agent_deploy.py check-approval` and Azure DevOps `Apply_Prod` / `agentic-apps-prod` environment gates) documented in [ADR-009](../../03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md).

## 6. Used in

- Playbooks: [Govern company data](../playbooks/govern-company-data.md)
- Runbooks: [Provision Cloud Identity access group](../runbooks/provision-cloud-identity-access-group.md)
- Related components: [Governance enforcement](governance-enforcement.md), [Platform team](platform-team.md), [Infosec](infosec.md), [Standard release route](release-route.md)
