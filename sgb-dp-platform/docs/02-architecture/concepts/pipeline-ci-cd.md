---
type: ArchitecturePattern
title: Standardized CI/CD and IaC Pipeline Architecture
description: Centralized template-driven Azure DevOps pipeline architecture utilizing Workload Identity Federation (WIF), dynamic GCS state injection, and deterministic multi-stage execution gates.
tags:
  - ci-cd
  - pipelines
  - workload-identity-federation
  - terraform
  - azure-devops
  - checkov
  - automation
timestamp: 2026-09-30T14:40:00Z
---

# Standardized CI/CD and IaC Pipeline Architecture

The SGB Agentic Data and AI Platform employs a centralized, template-driven Continuous Integration and Continuous Deployment (CI/CD) architecture to govern infrastructure and application deployments uniformly across all platform repositories.

---

## 1. Architectural Model

```text
Central Pipeline Templates (sgb-dp-pipeline-templates)
├── pipelines/{terraform,agent-delivery,mcp-delivery}.yml
├── terraform/ (init, plan, apply, checkov, tflint)
├── agents/, mcp/ (check, deploy, scorecard, pr_review_agent)
└── gcp/wif-auth.yml (OIDC token exchange)
         │
         ▼ extends: template
Consumer Repositories (sgb-dp-platform, sgb-dp-agents, sgb-dp-mcp, sgb-dp-data-*)
└── .azuredevops/azure-pipelines.yml (declarative parameter configuration)
```

### Key Pillars
1. **Inverted Template Pattern**: Downstream consumer repositories extend the authoritative template from `sgb-dp-pipeline-templates` using `extends: template: pipelines/terraform.yml@templates`. Downstream repositories declare environment parameters (state bucket names, variable groups, prefixes) without authoring procedural deployment code.
2. **Workload Identity Federation (WIF)**: Zero static JSON service account keys are stored or managed in Azure DevOps. Ephemeral OIDC tokens from Azure DevOps are exchanged against GCP Workload Identity Pools (`ado-pool`), issuing short-lived Google OAuth credentials.
3. **Dynamic State Backend**: Terraform files declare empty `backend "gcs" {}` blocks. The shared pipeline dynamically supplies `-backend-config` arguments during `terraform init`, decoupling code from storage parameters and isolating `dev` and `prod` state.
4. **Deterministic Six-Stage Progression**:
   - `Stage 0: Checks`: Fast-fail formatting (`fmt`), linting (`tflint`), and SAST security scanning (`checkov`).
   - `Stage 1: Pre_Flight`: Policy checks and variable validation.
   - `Stage 2: PR_Validation`: Speculative `terraform plan` attached to Pull Requests.
   - `Stage 3: Deploy_Dev`: Automated deployment to `dev` upon merge to `develop` (or `main` for `main`-only repos; [ADR-023](../../03-decisions/ADR-023-per-environment-pr-review-modes-and-human-override.md)).
   - `Stage 4: Plan_Prod`: Production execution plan and Checkov scan producing binary artifact `tfplan-prod-attempt-N`.
   - `Stage 5: Apply_Prod`: Manual stakeholder approval gate and deterministic apply of staged artifact.

---

## 2. Security & Compliance Controls

- **Zero Keyfootprint**: Authentication is strictly keyless via GCP Workload Identity Federation.
- **Checkov SAST Scanning**: Blocks unauthorized internet exposure and verifies EU residency (`europe-west1` / `EU`; `CKV_GCP_81` CMEK check is skipped on BigQuery datasets using Google-managed encryption).
- **Retry-Safe Plan Staging**: Plans are cryptographically isolated per stage attempt to prevent stale plan execution.
- **Four-Eyes Gatekeeper Approval Gate (`AB#55089`, `AB#55278`)**:
  - In production deployment pipelines (`platform-infra-prod` and `agentic-apps-prod`), an automated pre-flight check executes **before** Workload Identity Federation (`wif-auth.yml`).
  - The check calls the Azure DevOps Checks REST API (`/_apis/pipelines/checks/configurations`) using `$(System.AccessToken)` to verify that an `Approval` check is configured on the environment and enforces `requesterCannotBeApprover: true`.
  - Requesters cannot approve their own deployments; approval must be granted by an authorized peer gatekeeper.
  - If the check is unconfigured, missing, or permits self-approval, the pipeline immediately halts before minting cloud credentials.
- **Build Service Account Permissions**:
  - The Azure DevOps `Project Collection Build Service (<org>)` identity requires `Read` access on target deployment environments (`platform-infra-prod`, `agentic-apps-prod`) to inspect checks configurations via `System.AccessToken`.

---

## Related Concepts

- **Repository Architecture**: [Decoupled Multi-Repository Architecture](repository-architecture.md)
- **Platform Infrastructure**: [Platform Infrastructure Specification](platform-infrastructure.md)
- **Architecture Decision Record**: [ADR-008: Centralized IaC and CI/CD Pipeline Architecture](../../03-decisions/ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md)
- **Architecture Dossier (arc42)**: [Section 6.4 CI/CD Execution Flow](../06_runtime_view.md#64-deterministic-cicd-deployment--wif-token-exchange-flow-adr-008) and [Section 8.3 CI/CD & Delivery Standards](../08_crosscutting_concepts.md#83-cicd--delivery-standards-adr-008-adr-023)
