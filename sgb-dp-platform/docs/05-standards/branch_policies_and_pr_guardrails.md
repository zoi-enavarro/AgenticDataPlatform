---
type: Standard
title: Platform Branch Policies, Pull Request Guardrails, and 4-Eyes Principle
---

# Platform Branch Policies, Pull Request Guardrails, and 4-Eyes Principle

Document Status: Authoritative Standard  
Target Scope: All SGB-DP Repositories (`refs/heads/main`)  
Related ADRs: ADR-008, ADR-009, ADR-010  
Tracking Work Item: PBI #54697 (Task #54698)  

---

## 1. Executive Summary & Purpose

To ensure enterprise-grade security, code quality, auditability, and operational stability across the SGB Agentic Data and AI Platform, direct pushes to the `main` branch are strictly prohibited across all repositories. Every modification must be submitted via a Pull Request (PR), undergo peer review (Four-Eyes Principle), pass automated path-filtered CI/CD quality gates, and be incorporated exclusively using a linear commit history (Squash Merge).

This document establishes the binding technical governance standard and the multi-pipeline build validation matrix across all six platform repositories:
1. `sgb-dp-platform`
2. `sgb-dp-data-integrations`
3. `sgb-dp-data-modelling`
4. `sgb-dp-agents`
5. `sgb-dp-mcp`
6. `sgb-dp-pipeline-templates`

---

## 2. Core Protection Invariants on `refs/heads/main`

All repositories must implement the following baseline policies on `refs/heads/main`:

```mermaid
flowchart TD
    A["Developer Feature Branch"] -->|"git push origin <branch>"| B["Azure DevOps Pull Request"]
    B --> C{"Quality & Governance Gates"}
    C --> C1["4-Eyes Review\n(min 1 peer, no self-approval)"]
    C --> C2["Comment Resolution\n(all threads resolved)"]
    C --> C3["Build Validation\n(path-filtered CI gates)"]
    C --> C4["Work Item Linking\n(optional warning)"]
    C1 & C2 & C3 --> D["Squash Merge into main"]
    style D stroke:#007acc,stroke-width:2px
```

### 2.1 Four-Eyes Principle (Minimum Number of Reviewers)
- **Minimum Approver Count**: `1`
- **Creator Vote Counts**: `false` (`creatorVoteCounts = false` / `requesterCannotBeApprover: true`). The PR author or creator cannot satisfy the review requirement by voting on their own pull request.
- **Reset on Source Push**: `true` (`resetOnSourcePush = true`). Any new commit pushed to the source branch automatically resets existing approvals, requiring re-inspection.
- **Allow Downvotes**: `false` (`allowDownvotes = false`). Rejections block completion until explicitly removed or resolved.
- **Enforcement**: Blocking (`isBlocking = true`, `isEnabled = true`).

### 2.2 Comment Resolution Policy
- **Requirement**: All comment threads created by reviewers, automated bots, or security scanners must be marked as `Resolved` or `Closed` prior to merge.
- **Enforcement**: Blocking (`isBlocking = true`, `isEnabled = true`).

### 2.3 Work Item Linking Policy
- **Requirement**: Pull requests should ideally reference an Azure DevOps Product Backlog Item, Bug, or Task (`[SGB-DP][<Area>]`).
- **Enforcement**: **Optional** (`isBlocking = false`, `isEnabled = true`). If a work item link is omitted, Azure DevOps displays an advisory warning without preventing merge completion. This avoids pipeline/automation deadlocks on release tags and chore bumps.

### 2.4 Merge Strategy Policy
- **Permitted Strategy**: **Squash Merge only** (`useSquashMerge = true`).
- **Prohibited Strategies**:
  - Basic Merge / No Fast-Forward (`allowNoFastForward = false`)
  - Rebase and Fast-Forward (`allowRebase = false`)
  - Rebase with Merge Commit (`allowRebaseMerge = false`)
- **Rationale**: Enforces a strictly linear Git history on `main`, where each commit corresponds to exactly one reviewed pull request containing all squashed changes and traceable commit metadata.
- **Enforcement**: Blocking (`isBlocking = true`, `isEnabled = true`).

### 2.5 Direct Push Prohibition
- **Permissions**: Standard contributors, developers, and pipeline service identities have `GenericContribute` (Push) and `ForcePush` denied on `refs/heads/main`.
- **Error Behavior**: Direct pushes are rejected by Azure Repos with error `TF402455: Pushes to this branch are not permitted; you must use a pull request to update this branch`.

---

## 3. Multi-Pipeline Build Validation Matrix

Repositories hosting multiple workloads (e.g. Terraform infrastructure alongside application services or Dataform models) must use explicit path filters (`filenamePatterns`) for their Build Validation policies. Azure Repos (`TfsGit`) ignores `pr:` blocks in pipeline YAML files and evaluates Pull Request validation exclusively through these Branch Protection Build Validation policies on `refs/heads/main`. This guarantees that:
1. Pull requests modifying only application code do not queue expensive infrastructure plan executions.
2. Pull requests modifying only Terraform files do not trigger application test suites or container builds.
3. Repositories containing both workloads trigger both pipelines concurrently when both directories are touched.
4. Documentation-only pull requests (`docs/`, `README.md`) skip unnecessary cloud CI runs while still enforcing 4-Eyes review, comment resolution, and squash merge.

### 3.1 Repository Mapping & Path Filters

| Repository | Policy ID | Pipeline Definition | Pipeline Name | Path Filter (`filenamePatterns`) | Rationale |
|---|---|---|---|---|---|
| **`sgb-dp-platform`** | `#871` | `#141` | `sgb-dp-platform` | `/infra/*;/.azuredevops/*;/.agents/*` | Triggers Terraform linting (`tflint`), Checkov, Trivy, Antigravity PR review, and `terraform plan` for central foundation and skill changes. |
| **`sgb-dp-data-integrations`** | `#905` | `#146` | `sgb-dp-data-integrations` | `/infra/*;/integrations/*;/.azuredevops/*;/.agents/*` | Triggers Terraform checks/plans, Python extractor lint/pytest/Docker smoke tests (`integrations/`), and Antigravity PR review. |
| **`sgb-dp-data-modelling`** | `#872` | `#145` | `sgb-dp-data-modelling` | `/infra/*;/definitions/*;/includes/*;/src/*;/config/*;/scripts/*;/tests/*;/.azuredevops/*;/.agents/*;/workflow_settings.yaml;/tasks.py;/pyproject.toml;/uv.lock` | Gates Dataform model compilations, assertions (including shared macros under `/includes/`), Python harness/test suites, and BigQuery dataset Terraform definitions. |
| **`sgb-dp-agents`** | `#868` | `#140` | `sgb-dp-agents` | `/agents/*;/libs/*;/templates/*;/.azuredevops/*;/.agents/*;/.claude/*;/config/*;/tasks.py;/tests/*;/scripts/*` | Gates agent code changes, templates, skill parity, local unit tests, CLI harness, and ADK quality evals. |
| **`sgb-dp-agents`** | `#914` | `#150` | `sgb-dp-agents-infra` | `/infra/*;/pipelines/infra.yml;/.agents/*` | Gates agent infrastructure Terraform (`infra/`), state definitions, and IAM bindings. |
| **`sgb-dp-mcp`** | `#880` | `#147` | `sgb-dp-mcp` | `/mcp/*;/libs/*;/templates/*;/tests/*;/scripts/*;/.azuredevops/azure-pipelines.yml;/.agents/*;/tasks.py` | Gates FastMCP server code, templates, unit tests, Trivy container scans, and contract compatibility. |
| **`sgb-dp-mcp`** | `#916` | `#151` | `sgb-dp-mcp-infra` | `/infra/*;/pipelines/infra.yml;/.agents/*` | Gates Cloud Run v2 and Serverless VPC Access Terraform definitions (`infra/`). |
| **`sgb-dp-pipeline-templates`** | _None_ | _None_ | _Exempt_ | _None_ | Central YAML template repository. Exempt from build validation to prevent circular dependency deadlocks. Protected by 4-Eyes, Comment Resolution, and Squash Merge. |

### 3.2 Build Validation Configuration Attributes
All Build Validation policies must be configured with:
- `isBlocking = true` (Build must succeed before PR can be completed)
- `isEnabled = true`
- `manualQueueOnly = false` (Build is automatically triggered on PR creation)
- `queueOnSourceUpdateOnly = true` (Build only re-runs if subsequent commits touch the path filter)
- `validDuration = 720` (Build results expire after 12 hours / 720 minutes)

---

## 4. Azure DevOps CLI Configuration Reference

The following commands document the exact parameters applied to configure these policies via the Azure DevOps CLI extension (`az repos policy`):

### 4.1 Approver Count (4-Eyes Principle)
```bash
az repos policy approver-count create \
  --org "https://dev.azure.com/SGBSMIT" \
  -p "SGBSMIT Agentic Data and AI Platform" \
  --repository-id "<REPO_ID>" \
  --branch "main" \
  --branch-match-type "exact" \
  --minimum-approver-count 1 \
  --creator-vote-counts false \
  --reset-on-source-push true \
  --allow-downvotes false \
  --blocking true \
  --enabled true
```

### 4.2 Comment Resolution Requirement
```bash
az repos policy comment-required create \
  --org "https://dev.azure.com/SGBSMIT" \
  -p "SGBSMIT Agentic Data and AI Platform" \
  --repository-id "<REPO_ID>" \
  --branch "main" \
  --branch-match-type "exact" \
  --blocking true \
  --enabled true
```

### 4.3 Optional Work Item Linking
```bash
az repos policy work-item-linking create \
  --org "https://dev.azure.com/SGBSMIT" \
  -p "SGBSMIT Agentic Data and AI Platform" \
  --repository-id "<REPO_ID>" \
  --branch "main" \
  --branch-match-type "exact" \
  --blocking false \
  --enabled true
```

### 4.4 Squash Merge Enforcement
```bash
az repos policy merge-strategy create \
  --org "https://dev.azure.com/SGBSMIT" \
  -p "SGBSMIT Agentic Data and AI Platform" \
  --repository-id "<REPO_ID>" \
  --branch "main" \
  --branch-match-type "exact" \
  --allow-squash true \
  --allow-no-fast-forward false \
  --allow-rebase false \
  --allow-rebase-merge false \
  --blocking true \
  --enabled true
```

### 4.5 Path-Filtered Build Validation
```bash
az repos policy build create \
  --org "https://dev.azure.com/SGBSMIT" \
  -p "SGBSMIT Agentic Data and AI Platform" \
  --repository-id "<REPO_ID>" \
  --branch "main" \
  --branch-match-type "exact" \
  --build-definition-id <DEF_ID> \
  --display-name "<PIPELINE_NAME> Build Validation" \
  --path-filter "<PATH_FILTER>" \
  --manual-queue-only false \
  --queue-on-source-update-only true \
  --valid-duration 720 \
  --blocking true \
  --enabled true
```

---

## 5. Verification & Audit Procedures

Compliance with these branch policies is verified continuously:
1. **Automated Audit**: Periodic policy inspection using `az repos policy list` to detect configuration drift.
2. **Quality Gates Verification**: Verification that test PRs cannot complete without required peer approvals or with failing CI gates.
3. **Change Management**: Any modification to branch protection settings on `main` requires formal approval and must be recorded under PBI #54697.
