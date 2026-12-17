---
type: ArchitectureDecision
title: "ADR-023: Per-Environment Automated PR Review Modes, Develop-to-Main Promotion Flow, and Human Override Governance"
status: stable
---

# ADR-023: Per-Environment Automated PR Review Modes, Develop-to-Main Promotion Flow, and Human Override Governance

## Status
Accepted - 2026-11; Amended 2026-12 for `sgb-dp-agents` trunk-based agent delivery (`AB#57098`) (Tracked in `AB#56503`, `AB#57098`; aligned with Constitution `v2.0.2`)

## Context
As the **SGB-SMIT Agentic Data and AI Platform** prepares codebases and domain guidelines across all four platform layers ahead of **Release 1.0**, engineering teams occasionally align on temporary, pragmatic compromises in a Pull Request (PR) — for example, shipping an interim single-currency scope while waiting for upstream SAP table replications.

Under the initial autonomous PR Review Agent rollout (`AB#55772`, `AB#56256`, centralized in `sgb-dp-pipeline-templates`), any guideline or work-item mismatch producing a `CLEAR_FAIL` verdict exited non-zero and failed the required PR validation build. Because branch policies require a green build to complete a PR, **human reviewers could not override the automated agent even after explicit team agreement**.

The engineering team requires a governance and branching model that:
- Gives engineers fast static/unit CI checks on working-branch pushes (`feat/*`, `fix/*`, `docs/*`, `chore/*`, etc.) with zero AI review cost and zero unintended deployments.
- Keeps automated PR reviews active and helpful during development without blocking agreed human decisions.
- Provides lightweight, auditable human overrides when temporary deviations are necessary.
- Strictly enforces all platform standards on promotion PRs before code reaches production.
- Remains compatible with autonomous `CLEAR_PASS` approvals for predefined low-risk changes.

## Decision

We decide to adopt a **per-environment automated PR review mode switch** (`off`, `advisory`, `mandatory`) paired with a **`working branch → develop → main`** promotion topology on dual-environment workload repositories:

### 1. Branch Promotion Topology & Repository Scope
- **Three Dual-Branch Workload Repositories** (`sgb-dp-mcp`, `sgb-dp-data-integrations`, `sgb-dp-data-modelling`):
  - **Working branches** (`feat/*`, `fix/*`, `docs/*`, `chore/*`, etc.): Pushes trigger static and unit-test CI validation only ($0 AI review cost, zero cloud deployments).
  - **`develop` branch** (protected, Squash merge): Pull Requests targeting `develop` invoke the automated PR reviewer under the repository's **`dev` mode** (default: **`advisory`**). Merging into `develop` automatically deploys to the **`dev`** environment. On `sgb-dp-mcp`, pre-merge `dev` preview deployments auto-deploy on `CLEAR_PASS` or `dev: off`, and pause at a one-click human confirmation prompt (`ManualValidation@1`) on `advisory` `CLEAR_FAIL` or scoped `AMBIGUOUS_ESCALATE_HUMAN` while keeping PR checks green.
  - **`main` branch** (protected, `NoFastForward` enabled for promotion PRs): Pull Requests promoting `develop → main` (or `hotfix/* → main`) invoke the automated PR reviewer under the repository's **`prod` mode** (default: **`mandatory`**). Merging into `main` triggers the gated **`prod`** deployment flow (guarded by existing 4-eyes `platform-infra-prod` / `agentic-apps-prod` manual approval gates) without re-deploying `dev`. Using `NoFastForward` merges on `develop → main` keeps `git merge-base` advancing cleanly so repeated promotions review only genuinely new changes.
- **Trunk-Based Dual-Environment Agent Repository (`sgb-dp-agents` — `AB#57098` Exception)**:
  - Because every agent branch is isolated to a single agent (`one-agent-per-branch`) and evaluated deterministically (`agent_check.py` + Three-Pillar Eval Scorecard `ADR-017`), `sgb-dp-agents` (`.azuredevops/azure-pipelines.yml`, `v1.10.0+`) operates **trunk-based directly against `main`** (`useDevelopBranch: false`, `autoDeployProdOnMain: true`, `prodReviewMode: 'advisory'`):
    1. **Working branches** (`feat/*`, `<dept>/<agent>/*` != `main`): Run Stage 1 (`CheckAndTest`) only ($0 AI review, zero cloud deployments).
    2. **Pull Requests targeting `main` (Draft or Active)**: Run Stage 1 (`CheckAndTest`) with Antigravity PR Review in **`advisory`** mode (`exit 0`, non-blocking; `$0` on Draft PRs) and **automatically deploy the changed agent to `dev`** (`ssg-prj-agents-dev` + `[DEV]` Gemini Enterprise app) with zero `ManualValidation@1` pauses. Pushing a new commit to the open PR redeploys to `dev` (superseded PR commits skip Stage 2).
    3. **Merge / Push to `main`**: Runs Stage 1 (`CheckAndTest`), runs `SyncDevInfra` (applying per-agent `agents/<name>/infra/` Terraform on `dev` that PR validation only planned and reconciling existing `dev` engine IAM without rebuilding the `dev` runtime), and promotes **directly to `prod`**, pausing at the `agentic-apps-prod` 4-eyes manual approval gate (`sgb-dp-agents/pipelines/infra.yml` may retain `useDevelopBranch: true` or `main`-based Terraform delivery independently).
- **Two `main`-Only Platform Repositories** (`sgb-dp-platform` with `enableDev: false`, and `sgb-dp-pipeline-templates` released via Git tags):
  - Remain `main`-only without a `develop` branch. PRs targeting `main` evaluate under **`prod` mode** (`mandatory` by default, configurable per repo if temporarily needed).

### 2. Supported Review Modes
Each target environment (`dev` for PRs targeting `develop`; `prod` for PRs targeting `main`) supports three explicit modes configured in `.azuredevops/azure-pipelines.yml`:
- **`off`**: Skips the automated PR Review Agent completely ($0 AI/WIF execution cost) and allows the PR check to pass.
- **`advisory`**: Runs the automated PR Review Agent and posts plain-English review findings and a non-blocking status notice, **without ever failing the PR pipeline build**. Human approvals can override agent findings directly.
- **`mandatory`**: Strictly enforces repository guidelines and linked work-item specifications, failing the PR pipeline build and blocking merge on blocking violations (`CLEAR_FAIL`).

### 3. Environment Defaults
- **Development (`dev`, PRs into `develop`)**: Switches to **`advisory`** mode immediately across repositories to enable fast iteration and frictionless human overrides without failed builds or manual re-queue steps. Repositories undergoing heavy cleanup may temporarily set `dev` to **`off`** to reduce noise.
- **Production (`prod`, PRs into `main`)**: Defaults to **`mandatory`** mode to guarantee that all platform standards, architecture rules, and governance controls are strictly satisfied before code reaches production — including catching any temporary compromises previously merged into `develop` under `advisory` or `off` mode.

### 4. Human Override Auditability
When overriding an agent finding in `advisory` mode, a human reviewer **must resolve the agent's PR comment thread with a short one-line reason** and approve the PR. This creates a durable audit trail in Azure DevOps pull request history without introducing extra approval workflows or manual pipeline re-queues.

### 5. Roles and Responsibilities
| Responsibility | Owner | Action |
| :--- | :--- | :--- |
| **Configure Environment Modes** | Layer Owners | Update repository pipeline files to pin `sgb-dp-pipeline-templates` (`v1.7.0+`; `v1.10.0+` for `sgb-dp-agents`), enable `useDevelopBranch: true` with `dev` (`advisory`) and `prod` (`mandatory`) on the 3 multi-branch workload repos, and configure trunk-based `useDevelopBranch: false`, `autoDeployProdOnMain: true`, `prodReviewMode: 'advisory'` on `sgb-dp-agents` (`AB#57098`). |
| **Configure Simple-Change Policies** | Layer Owners | Configure Azure DevOps branch policies (tracked separately) so a `CLEAR_PASS` (`vote: 10`) from the autonomous agent allows merging for predefined low-risk changes. |
| **Override Agent Findings** | Human Reviewers | Resolve the agent's comment thread with a short one-line reason and approve the PR when temporary compromises are agreed upon in `develop` (or on `sgb-dp-agents` trunk PRs targeting `main`). |

### 6. Resolved Governance Decisions (2026-11-24)
- **Preferred approach**: Adopt a per-environment mode switch (`advisory` for `dev`, `mandatory` for `prod`) backed by a `develop` → `main` branch promotion model on dual-branch workload repos (`sgb-dp-mcp`, `sgb-dp-data-integrations`, `sgb-dp-data-modelling`), trunk-based `PR -> main` auto-`dev` + `Push -> main` gated-`prod` delivery with `prodReviewMode: 'advisory'` on `sgb-dp-agents` (`AB#57098`), and `main`-only on `sgb-dp-platform` and `sgb-dp-pipeline-templates`.
- **Immediate default**: Switch all `dev` environments (`PR → develop`, plus `sgb-dp-agents` trunk `PR → main`) to `advisory`; keep `prod` (`PR → main` on multi-branch and platform repos) `mandatory`.
- **Pre-merge `dev` preview deployments**: On `sgb-dp-agents` (`AB#57098`), every green PR targeting `main` (`HasDeployableChange == 'true'`) auto-deploys to `dev` without `ManualValidation@1`; on `sgb-dp-mcp`, `PR → develop` pauses for one-click human confirmation (`ManualValidation@1`) on flagged (`advisory` `CLEAR_FAIL`) or ambiguous PRs while keeping PR checks green.
- **Override auditability**: Resolving the PR comment thread with a short one-line reason plus human approval is sufficient auditability in `advisory` mode.

## Alternatives Considered

### Alternative 1: Opt-In per PR (Add Build Service as Required Reviewer)
- **Description**: Skip the PR Review Agent by default and run it only when a user manually adds `SGBSMIT Agentic Data and AI Platform Build Service (SGBSMIT)` as a required reviewer on the PR.
- **Rejection Rationale**: Adding a reviewer to an already-open PR in Azure DevOps does not automatically trigger a new pipeline run, forcing developers to manually click **Re-queue** or push a new commit. Furthermore, if the agent still fails the build on violations, humans remain unable to override it without removing the reviewer and re-running the build.

### Alternative 2: Global Advisory Mode
- **Description**: Run the automated agent on every active PR across all branches and environments without ever failing the pipeline build.
- **Rejection Rationale**: Incurs a small AI cost on every active PR with no opt-out during heavy repo cleanup, and risks teams ignoring warnings indefinitely because there is no mandatory enforcement gate before production.

### Alternative 3: Single `main`-Branch Flow with Non-PR Post-Merge Production Review Gate
- **Description**: Keep all repositories on a single `main` branch and execute the `prod: mandatory` review during non-PR production promotion pipelines rather than on a `develop → main` Pull Request.
- **Rejection Rationale**: Non-PR promotion runs lack native PR comment threads, inline file annotations, PR status checks, and clean target-branch diffs (`origin/main...HEAD`). Introducing `develop` on the 3 multi-branch workload repositories (`sgb-dp-mcp`, `sgb-dp-data-integrations`, `sgb-dp-data-modelling`) makes both `dev` (`advisory`) and `prod` (`mandatory`) gates first-class Pull Requests with clean environment-to-branch mapping (while `sgb-dp-agents` uses PR-to-`main` `dev` previews + `agentic-apps-prod` manual approval under `AB#57098`).

## Consequences

### Positive
- **Frictionless Development Velocity**: Engineers and reviewers are no longer blocked by red builds when making agreed, temporary compromises in `develop`, and working-branch pushes run static/unit CI checks without AI cost or unintended deployments.
- **Guaranteed Production Quality**: `develop → main` promotion PRs default to `mandatory` mode, ensuring every accumulated exception is remediated before production deployment.
- **Lightweight Auditability**: Every human override in `advisory` mode is recorded directly on the resolved PR comment thread alongside the approving reviewer.
- **Clean Branch-to-Environment Alignment**: `develop` deploys `dev`, `main` deploys gated `prod` (without re-deploying `dev`), and `NoFastForward` promotion merges keep recurring `develop → main` diffs clean.

### Negative
- **Template, Branch Policy & Consumer Rollout Required**: Central pipeline templates (`sgb-dp-pipeline-templates`, from `v1.7.0`), Azure Repos branch policies on `develop` (specifically including **"Comments must be resolved"** so advisory overrides are enforced, plus Build Validation, minimum 1 reviewer with `creatorVoteCounts: false`, and Squash merge) and `NoFastForward` on `main`, Constitution `v1.2.0`, and consumer pipeline files are all rolled out under **`AB#56503`**.
- **Discipline in Advisory Mode**: In `advisory` mode, reviewers must consistently document a short one-line justification when resolving overridden agent findings rather than silently dismissing threads.
- **Non-Blocking AI Review & Shared `dev` Slot (`sgb-dp-agents`, `AB#57098`)**: With `prodReviewMode: 'advisory'` on `sgb-dp-agents`, the automated PR review never blocks a PR into `main`, so human PR reviewers and the `agentic-apps-prod` 4-eyes approval gate are the only merge and production gates. Additionally, `dev` can retain an unmerged preview state after another PR merges or is abandoned, and concurrent PRs for the same agent share one `dev` slot.

### Neutral
- Extends the centralized CI/CD architecture (`ADR-008`), aligns with Constitution `v2.0.2` (amending the Delivery Workflow originally updated in `v1.2.0`), and builds on the autonomous two-axis PR review capability (`AB#55772`, `AB#56256`) alongside `ADR-022` (Accepted on `main`, `AB#56338`).
