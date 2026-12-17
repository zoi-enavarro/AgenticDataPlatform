---
type: Component
title: Governance enforcement
description: Automated policy and checkpoint model that enforces SGB-SMIT group-level security, data, and architectural rules along the delivery pipeline without blocking day-to-day domain team iteration.
kind: capability
layer: L1-consumers
owner_role: Platform team
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T13:00:00Z
sources:
  - id: gcp-data-mesh
    resource: https://cloud.google.com/architecture/data-mesh
    title: "Architecture and functions in a data mesh (Google Cloud Architecture Center)"
  - id: gcp-landing-zone
    resource: https://cloud.google.com/architecture/landing-zones
    title: "Landing zone design in Google Cloud (Google Cloud Architecture Center)"
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - governance-enforcement
  - hub-and-spoke
  - checkpoints
---

# Governance enforcement

## 1. What it is

Governance enforcement is the capability that ensures SGB-SMIT group-wide security, compliance, and architectural rules hold across every data product, MCP connector, and AI agent without requiring manual committee reviews for routine work. In the SGB-SMIT Hub-and-Spoke model, domain teams and business units (Spokes) build and iterate autonomously in development, while the central platform (Hub) enforces six mandatory checkpoints before any workload or access change reaches production.

## 2. Google best practice

- Implement federated computational governance where central standards (identity, access control, interoperability, and auditability) are automated in the platform and CI/CD pipelines rather than enforced through manual review boards ([Architecture and functions in a data mesh](https://cloud.google.com/architecture/data-mesh)).
- Enforce security and organizational guardrails declaratively through Infrastructure as Code and policy-as-code checks along the deployment path ([Landing zone design in Google Cloud](https://cloud.google.com/architecture/landing-zones)).

## 3. SGB realization (simplest possible today)

SGB-SMIT realizes company and group-level governance through four mechanisms in `sgb-dp-platform`, `sgb-dp-data-modelling`, and the central Azure DevOps pipeline templates (`sgb-dp-pipeline-templates`):

1. **Company vs. group-level data governance split (Platform decides *how*; Domain decides *what* and *which*)**: Source-agnostic operating-company data (for example Regensburg and Netherlands) is ingested into `landing_<source>`, cleansed in `staging`, and consolidated into shared analytical [Data products](data-products.md) in the `mart` dataset and `serving_*` views in `sgb-dp-data-modelling`. Every column defaults to `Internal` (`Public` is not used); each [Data product owner](data-product-owner.md) flags only `Confidential` and `Restricted` exception columns, defines operating-company row visibility (`Regensburg`, `Netherlands`), and approves consumer groups in [Google Knowledge Catalog](../../01-overview/glossary.md).
2. **Six mandatory checkpoints on the `dev` to `prod` path**: Every agent, MCP server, and data product must pass [Identity](checkpoint-identity.md), [Access control](checkpoint-access-control.md), `checkpoint-logging`, `checkpoint-registration`, `checkpoint-evaluation`, and `checkpoint-content-controls` before promotion to production via the [Standard release route](release-route.md). Inside those checkpoints, domain teams iterate in `ssg-prj-agents-dev` and `ssg-prj-data-dev` without waiting for central permission.
3. **Automated CI/CD policy gates**: Central pipeline templates (`pipelines/terraform.yml`, `pipelines/agent.yml`, `pipelines/dataform.yml`) automatically run `terraform fmt -check`, `tflint`, `gitleaks`, `checkov` (enforcing EU residency in `europe-west1` and `EU`, mandatory FinOps labels `environment`, `managed_by`, `cost_center`, `team`, and no basic IAM roles), Dataform assertions, and pre-deploy agent evaluation (`EvalGate`) on every Pull Request.
4. **Four-eyes peer review and production gate**: Branch protection on `main` across all platform repositories (`sgb-dp-platform`, `sgb-dp-data-modelling`, `sgb-dp-data-integrations`, `sgb-dp-agents`, `sgb-dp-mcp`, `sgb-dp-pipeline-templates`) requires Pull Request approval (`requesterCannotBeApprover: true`) and an explicit manual approval on the Azure DevOps production environment (`Apply_Prod` / `agentic-apps-prod`) recorded in [ADR-006](../../03-decisions/ADR-006-pragmatic-greenfield-governance-and-access-control.md) and [ADR-009](../../03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md).
5. **Alignment with international and European governance standards**: Operationalizes **ISO/IEC 38505-1** (*Evaluate – Direct – Monitor*) and **DAMA-DMBOK2** for federated data governance, **ISO/IEC 27001:2022** & **ISO/IEC 27017/27018** for cloud and information security controls, **ISO/IEC 42001:2023** & the **EU AI Act** for AI lifecycle evaluation and human oversight, and **EU GDPR & NIS2** for 100% EU data sovereignty and supply-chain security (see the full control mapping in [Governance & Operating Model — Standards and regulatory compliance](../index.md#standards-and-regulatory-compliance)).

## 4. Responsibilities

| Accountable | Responsible | Consulted |
| :--- | :--- | :--- |
| [Architecture board](architecture-board.md), [Infosec](infosec.md) | [Platform team](platform-team.md) | [Data product owners](data-product-owner.md), Domain owners (`process-owner`, `solution-owner`) |

## 5. Evidence

How to verify this is in place:
- Inspect Azure DevOps branch policies on `main` across all SGB-DP repositories confirming direct pushes are blocked and `requesterCannotBeApprover: true` is active.
- Inspect stage logs in Azure Pipelines (`Stage 0: Checks`, `Stage 2: PR Validation`, `EvalGate`, and `Apply_Prod`) confirming automated static analysis and manual production gate approvals.
- Review the architectural baseline in [ADR-006](../../03-decisions/ADR-006-pragmatic-greenfield-governance-and-access-control.md) and [ADR-009](../../03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md).

## 6. Used in

- Playbooks: [Govern company data](../playbooks/govern-company-data.md), [Manage platform and data access](../playbooks/manage-platform-and-data-access.md)
- Runbooks: [Update Cloud Identity group membership](../runbooks/update-cloud-identity-group-membership.md), [Provision Cloud Identity access group](../runbooks/provision-cloud-identity-access-group.md)
- Related components: [Data product owner](data-product-owner.md), [Data products](data-products.md), [Platform team](platform-team.md), [Architecture board](architecture-board.md), [Infosec](infosec.md), [Standard release route](release-route.md), [Identity checkpoint](checkpoint-identity.md), [Access control checkpoint](checkpoint-access-control.md)
