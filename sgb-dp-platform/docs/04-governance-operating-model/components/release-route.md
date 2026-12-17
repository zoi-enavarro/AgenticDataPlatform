---
type: Component
title: Standard release route dev to prod
description: Standardized two-environment promotion path (dev to prod) enforcing automated checks, four-eyes Pull Request approval, and a production approval gate across all platform repositories.
kind: capability
layer: cross-cutting
owner_role: Platform team
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T13:05:00Z
sources:
  - id: gcp-cicd-iac
    resource: https://cloud.google.com/docs/terraform/resource-management/managing-infrastructure-as-code
    title: "Managing infrastructure as code with Terraform, Cloud Build, and GitOps (Google Cloud Documentation)"
  - id: gcp-deploy-gates
    resource: https://cloud.google.com/architecture/framework/operational-excellence
    title: "Well-Architected Framework: Operational excellence pillar (Google Cloud Architecture Center)"
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - release-route
  - ci-cd
  - four-eyes
  - adr-009
---

# Standard release route dev to prod

## 1. What it is

The Standard release route (`dev` -> `prod`) is the single, deterministic promotion path that every infrastructure change, Dataform transformation, MCP connector, and AI agent follows from development to production. It enforces the four-eyes principle at both Pull Request merge and production release so no single individual can author and deploy a change to production alone.

## 2. Google best practice

- Manage all infrastructure, data transformations, and application configurations via GitOps pipelines that validate changes on Pull Requests before applying them to isolated `dev` and `prod` projects ([Managing infrastructure as code with Terraform, Cloud Build, and GitOps](https://cloud.google.com/docs/terraform/resource-management/managing-infrastructure-as-code)).
- Enforce automated quality gates in `dev` followed by an explicit, auditable approval check before promoting artifacts to `prod` ([Well-Architected Framework: Operational excellence pillar](https://cloud.google.com/architecture/framework/operational-excellence)).

## 3. SGB realization (simplest possible today)

SGB-SMIT realizes the release route across all repositories (`sgb-dp-platform`, `sgb-dp-data-modelling`, `sgb-dp-data-integrations`, `sgb-dp-agents`, `sgb-dp-mcp`) using the central Azure DevOps templates in `sgb-dp-pipeline-templates` ([ADR-008](../../03-decisions/ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md), [ADR-009](../../03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md), [Standardized CI/CD and IaC Pipeline Architecture](../../02-architecture/concepts/pipeline-ci-cd.md)):

1. **Feature branch & PR validation**: Engineers commit to a feature branch and open a Pull Request targeting `main`. The pipeline runs `Stage 0: Checks` (`terraform fmt`, `tflint`, `gitleaks`, `checkov`, or `tasks.py check --all` / unit tests) and `Stage 2: PR Validation` (speculative `terraform plan` or Dataform dry-run compilation).
2. **Four-eyes PR merge**: Branch protection on `main` enforces `requesterCannotBeApprover: true`. A second engineer or domain reviewer must approve the Pull Request before merge.
3. **Automatic `dev` deployment and evaluation**: Merging to `main` deploys to the development environment (`ssg-prj-data-dev` or `ssg-prj-agents-dev`) and executes automated post-deploy gates (`Dataform assertions` or `Stage 3: EvalGate` via `tasks.py eval --env dev`, [ADR-017](../../03-decisions/ADR-017-agent-evaluation-standard-full-eval-cases-and-metric-suite.md)).
4. **Four-eyes production approval gate and `prod` promotion**: Promotion to `ssg-prj-agent-apps-prod`, `ssg-prj-data-prod`, or `ssg-prj-agents-prod` pauses at the Azure DevOps production environment gate (`Apply_Prod` or `agentic-apps-prod`), verified by `agent_deploy.py check-approval` (`requesterCannotBeApprover: true`), before executing the production deployment and post-deploy verification (`tasks.py verify --env prod --slot live`).

## 4. Responsibilities

| Accountable | Responsible | Consulted |
| :--- | :--- | :--- |
| [Architecture board](architecture-board.md) | [Platform team](platform-team.md) | [Infosec](infosec.md), Solution owners (`solution-owner`), Data product owners (`data-product-owner`) |

## 5. Evidence

How to verify this is in place:
- Inspect [`docs/02-architecture/concepts/pipeline-ci-cd.md`](../../02-architecture/concepts/pipeline-ci-cd.md) and [`docs/02-architecture/concepts/agent-delivery-pipeline.md`](../../02-architecture/concepts/agent-delivery-pipeline.md).
- Inspect `azure-pipelines.yml` in `sgb-dp-platform` and `sgb-dp-data-modelling` extending `pipelines/terraform.yml@templates`.

## 6. Used in

- Playbooks: [Govern company data](../playbooks/govern-company-data.md), [Manage platform and data access](../playbooks/manage-platform-and-data-access.md)
- Runbooks: [Update Cloud Identity group membership](../runbooks/update-cloud-identity-group-membership.md), [Provision Cloud Identity access group](../runbooks/provision-cloud-identity-access-group.md), `Mask or attach policy tags in Dataform` (planned in `sgb-dp-data-modelling`), `Grant BigQuery dataset and serving view access` (planned in `sgb-dp-data-modelling`)
- Related components: [Governance enforcement](governance-enforcement.md), [Platform team](platform-team.md), [Identity checkpoint](checkpoint-identity.md), [Access control checkpoint](checkpoint-access-control.md)
