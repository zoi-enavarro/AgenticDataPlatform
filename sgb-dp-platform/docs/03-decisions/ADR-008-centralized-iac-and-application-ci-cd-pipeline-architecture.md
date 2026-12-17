---
type: ArchitectureDecision
title: "ADR-008: Centralized Infrastructure-as-Code and CI/CD Pipeline Architecture"
status: stable
---

# ADR-008: Centralized Infrastructure-as-Code and CI/CD Pipeline Architecture

## Status
Accepted - 2026-09

## Context
As the SGB Agentic Data and AI Platform scales across multiple distinct repositories (`sgb-dp-platform`, `sgb-dp-pipeline-templates`, `sgb-dp-agents`, `sgb-dp-data-modelling`, `sgb-dp-data-integrations`), establishing a unified, secure, and auditable deployment strategy is paramount. Prior to this decision, several operational and security challenges existed:

1. **Static Credential Exposure Risk**: Storing static GCP service account JSON keyfiles inside Azure DevOps service connections or variable groups introduces severe credential leakage risks, compliance violations, and cumbersome key rotation requirements.
2. **Configuration Drift & Code Duplication**: Maintaining decentralized pipeline scripts in each repository results in divergent Terraform commands, inconsistent tool versions (Terraform, gcloud, Checkov, TFLint), missing compliance checks, and uncoordinated security postures.
3. **Auditability & Stage Gates**: SGB enterprise governance requires strict segregation of duties between development changes and production deployments. Production executions require deterministic plan verification, automated static analysis security testing (SAST), and mandatory manual stakeholder approvals before applying state changes.
4. **State Isolation & Decoupling**: Infrastructure code must remain completely agnostic of environment-specific storage configurations (e.g., GCS bucket names and state prefixes) to support clean promotion across dev and prod environments.

---

## Decision
We decide to adopt a **Centralized, Template-Driven CI/CD and IaC Architecture** centered on the following core principles:

### 1. Inverted Template Pattern (`extends: template`)
Consumer repositories do not define low-level pipeline execution steps, bash tasks, or runner pools. Instead, consumer repositories define a lightweight `.azuredevops/azure-pipelines.yml` that strictly calls `extends: template: pipelines/terraform.yml@templates` from the central `sgb-dp-pipeline-templates` repository.
- Consumers supply declarative input parameters:
  - Target environment enablement (`enableDev: true|false`)
  - GCS state bucket names (`devGcsBucket`, `prodGcsBucket`)
  - State file prefixes (`devGcsPrefix`, `prodGcsPrefix`)
  - Variable groups (`devVariableGroup`, `prodVariableGroup`)
  - Working directories (`workingDirectory: "infra"`)
- The central template governs orchestration, stage progression, security tooling, and execution logic.

### 2. Workload Identity Federation (WIF) OIDC Authentication
We eliminate all static service account JSON keyfiles. Authentication to Google Cloud is handled passwordlessly via Azure DevOps OpenID Connect (OIDC) federation:
- The Azure DevOps pipeline requests an ephemeral OIDC JWT token via `System.OidcRequestUri` using `System.AccessToken`.
- The token is exchanged against Google Cloud Workload Identity Pools (`ado-pool`) and providers (`ado-provider` / `azure-devops`).
- The pipeline assumes a dedicated domain-scoped IAM Service Account (`sa-ado-*`, e.g., `sa-ado-agent-apps-prod`, `sa-ado-data-dev`, `sa-ado-agents-dev`, `sa-ado-mcp-dev`) dynamically creating an ephemeral credential configuration for `gcloud` and the Terraform Google Provider.

### 3. Dynamic GCS Backend & Remote State Management
Terraform configurations maintain an empty backend declaration:
```hcl
terraform {
  backend "gcs" {}
}
```
During the CI/CD execution, the central template dynamically injects environment-specific backend configurations via command-line flags:
```bash
terraform init \
  -backend-config="bucket=${GCS_BUCKET}" \
  -backend-config="prefix=${GCS_PREFIX}" \
  -input=false
```
This guarantees state file isolation across environments and eliminates hardcoded environment dependencies in source code.

### 4. Six-Stage Automated Lifecycle
The shared pipeline orchestrates a deterministic six-stage lifecycle:
1. **Stage 0: Checks (`Checks`)**: Fast-fail stage executing `terraform fmt -check`, `tflint`, and static analysis security testing with `checkov --framework terraform`.
2. **Stage 1: Pre-Flight (`Pre_Flight`)**: Validates branch policies, checks variable group bindings, and verifies GCP API connectivity.
3. **Stage 2: PR Validation (`PR_Validation`)**: Triggered exclusively on Pull Requests to generate and publish speculative `terraform plan` summaries for peer review.
4. **Stage 3: Deploy Dev (`Deploy_Dev`)**: Automatically applies infrastructure changes to the development project upon merging into `main` (targeting ADO environment `platform-infra-dev` by default, or `agentic-apps-dev` when overridden via `devAdoEnvironment`).
5. **Stage 4: Plan Prod (`Plan_Prod`)**: Generates an authoritative production execution plan against the production project, re-runs Checkov security policies, and stages the encrypted binary plan artifact.
6. **Stage 5: Apply Prod (`Apply_Prod`)**: Enforces Azure DevOps Environment Approval gates on `platform-infra-prod` (or `agentic-apps-prod` via `prodAdoEnvironment`) with 4-eyes separation (`requesterCannotBeApprover: true`) and applies the exact staged plan file deterministically using `terraform apply tfplan-prod`.

### 5. Retry-Safe Plan Artifact Staging
To prevent race conditions, artifact collision, and stale plan execution upon retries, all binary plan artifacts are tagged with stage attempt metadata:
```text
tfplan-{environment}-attempt-$(System.StageAttempt)
```

### 6. Hybrid Runner Architecture (`ubuntu-26.04` Ephemeral + Self-Hosted VPC Runner)
Standard Terraform linting, Checkov security scans, speculative PR plans, and public GCP API deployments execute on Microsoft-hosted ephemeral `ubuntu-26.04` agents, guaranteeing a pristine execution environment and automatic token destruction at job termination. Workloads requiring internal network line-of-sight (such as SAP ingestion smoke tests or private VPC endpoint verification) execute on the dedicated self-hosted Compute Engine runner VM (`STRY0011802`, pool `sgb-dp-devops-runners`) in `europe-west1`, which authenticates keyless via WIF/ADC without static JSON keyfiles.

---

## Alternatives Considered

### Alternative 1: Decentralized Per-Repository Pipeline Scripts
- **Description**: Each repository maintains its own copy of Azure DevOps YAML files, managing its own Terraform tasks, scripts, and stage definitions.
- **Disadvantages**: Massive code duplication, high probability of configuration drift, security vulnerabilities from missing SAST scans, and substantial maintenance burden when updating Terraform or security policies across repositories.
- **Rejection Rationale**: Violates SGB platform governance principles and creates unmanageable maintenance overhead.

### Alternative 2: Self-Hosted Runner VMs with Static Service Account JSON Keys
- **Description**: Provision dedicated Compute Engine VMs running Azure DevOps agent software, with long-lived service account keyfiles pre-installed on disk.
- **Disadvantages**: Introduces persistent VM maintenance, OS patching, and network overhead. Static JSON keys stored on disk present high blast radius risks if an agent is compromised.
- **Rejection Rationale**: Keyless Workload Identity Federation on ephemeral agents provides superior security, zero maintenance, and strict adherence to Google Cloud security best practices.

### Alternative 3: Monolithic Deploy-All Pipeline
- **Description**: Single pipeline triggered on any repository change that plans and applies all platform resources simultaneously.
- **Disadvantages**: Excessive blast radius, coupled deployment cycles, prolonged execution times, and inability to isolate failures between platform infrastructure, agents, and data modeling.
- **Rejection Rationale**: Fails the requirement for decoupled, domain-driven development established in ADR-007.

---

## Consequences

### Positive
- **Zero Static Credentials**: 100% passwordless OIDC token exchange eliminates credential leaks and eliminates key rotation overhead.
- **Centralized Security Enforcement**: Automated Checkov SAST, formatting, and linting run uniformly on every PR across all platform repositories.
- **Deterministic Deployments**: Production applies strictly reuse pre-calculated, approved binary plan files, eliminating execution drift between review and deployment.
- **Audited Change Management**: Production environments require verified approval in Azure DevOps with complete commit-to-deployment traceability.
- **Rapid Consumer Onboarding**: New repositories require less than 20 lines of declarative YAML in `.azuredevops/azure-pipelines.yml` to gain enterprise-grade CI/CD.

### Negative
- **Interface Version Coupling**: Changes to central template parameters require coordination or semantic version tagging (`@v1.1.0`) in consumer repositories.
- **Network Dependency**: Microsoft-hosted runners require public internet access to communicate with Azure DevOps OIDC endpoints and GCP APIs.

### Neutral
- Templates are tagged and versioned via standard Git release tags in `sgb-dp-pipeline-templates`, allowing consumers to pin stable releases or test release candidates.

## Addendum (2026-12, `AB#57242`)
- **Templates & Scope**: Includes `sgb-dp-mcp`. Consumers extend `pipelines/terraform.yml@templates` (infra; `sgb-dp-data-modelling` also runs post-apply Knowledge Catalog sync `sgb-kc-products`/`sgb-kc-sync`), `pipelines/agent-delivery.yml@templates` (`sgb-dp-agents`), and `pipelines/mcp-delivery.yml@templates` (`sgb-dp-mcp`).
- **Branch Promotion**: Amended by [ADR-023](ADR-023-per-environment-pr-review-modes-and-human-override.md) — `Deploy_Dev` runs on `develop` and `Plan_Prod`/`Apply_Prod` on `main` across the 4 dual-environment workload repos.
