---
type: TechnicalConcept
title: "Delivery Gates and Pipeline Stages"
status: stable
---

# Delivery Gates and Pipeline Stages

## 1. Overview

An agent cannot reach dev without a passing eval in the pipeline, and CI tests the factory itself. There is no override. Deployment code does not live in this repo: the entry file `.azuredevops/azure-pipelines.yml` extends the stages in `sgb-dp-pipeline-templates` (`pipelines/agent-delivery.yml`, `agents/deploy.yml`).

## 2. Gates

- **Eval gate**: `tasks.py eval <name>` (locally) and `agent_check.py eval` (pipeline) run the agent's ADK eval sets against the quality thresholds; see [Evaluation and Golden Datasets](../02-agent-development-guide/evaluation-and-golden-datasets.md). The `.eval-pass.json` stamp and file fingerprinting were retired (#55093); the gate relies on test execution and the exit code.
- **No deploy on a laptop**: `tasks.py deploy|publish|rollback|verify` only print where the code moved. `check`, `check-skills` (which validates `.agents/skills/` and the `.claude/skills` symlink), and `eval` stay in `tasks.py` for local use.
- **Stage order is the gate** (`v1.6.1`, AB#56256):
  - **Stage 1 (`CheckAndTest`)**: runs repository checks, unit tests, `detect_target` (`HasDeployableChange`), and (on pull requests) the Antigravity two-axis PR review (`steps/antigravity-pr-review.yml`, step `pr_review`, exporting `ReviewVerdict`, `AllowAmbiguousDevDeploy`, and plain-English `ReviewSummary`, including `$0` pre-WIF short-circuits for draft, superseded, docs/noise-only, protected-path, or missing/blank work-item PRs).
  - **Stage 2 (`DeployAgent`) on pull requests**: one deployment job (`deploy_dev`) resolves the agent, runs `agent_check.py check` and `agent_check.py eval` before anything is deployed, deploys, publishes to the DEV Gemini Enterprise app, verifies, and runs a smoke test. Deploy steps are skipped if the eval fails:
    - `CLEAR_PASS` (`HasDeployableChange == 'true'`): auto-deploys the changed agent to `dev`.
    - `AMBIGUOUS_ESCALATE_HUMAN` (`HasDeployableChange == 'true'` and `AllowAmbiguousDevDeploy == 'true'` — clean AI review with a linked work item, zero protected governance paths, zero blocking defects, and zero uninspected binary/`.whl` artifacts): pauses at an agentless `ManualValidation@1` job (`approve_ambiguous_dev_deploy`, `allowApproversToApproveTheirOwnRuns: true` for `dev` only, `continueOnError: true`, 24h timeout) displaying `$(reviewSummary)`. Clicking **Resume** runs pre-WIF `agent_deploy.py check-pr-freshness` before running `deploy_dev`; clicking **Reject** or timing out skips `deploy_dev` with zero runner compute while keeping PR Build Validation green. Escalations with `AllowAmbiguousDevDeploy == 'false'` skip Stage 2 directly for human review.
    - `CLEAR_FAIL` or failed quality/eval gates: fails Stage 1 (`exit 1`) and blocks Stage 2 automatically.
  - **Four-eyes separation**: allowing PR authors or reviewers to Resume/Reject `dev` deployment applies strictly to `dev`; merging to `main` still requires independent reviewer approval (`creatorVoteCounts: false`) and resolved review threads, and `prod` remains manual + four-eyes gated.
- **Lockstep parity**: `tests/pipeline_scripts/test_gates_in_step.py` verifies that the shared constants and gate functions of `tasks.py` and the pipeline's `agent_check.py` stay identical in AST and value.
- **One agent per run** (AB#55695): with an empty `agentName` the job runs `agent_deploy.py detect` (checkout `fetchDepth: 2`, compares `HEAD~1` with `HEAD`, which for a pull request is the PR). One changed agent sets `SKIP_DEPLOY=false` (`HasDeployableChange=true`) and is deployed; zero or several changed agents warn and set `SKIP_DEPLOY=true` (`HasDeployableChange=false`, `exit 0`) so repository-wide or documentation-only pull requests stay green without Stage 2 prompts or failures (use a manual run with explicit `agentName` to deploy one).
- **Factory tests in CI**: `tests/` and each lib's tests run next to `check-skills` and `check --all`. `tests/test_pipelines.py` pins the entry file's parameters and the extends target; the templates repo tests the deploy script.

## 3. Prod: Manual Run with Four-Eyes Approval

`environmentName: prod` runs only when started by hand and waits at the Azure DevOps environment (`prod`, or `mcp-prod` for MCP pipelines), which requires an `Approval` check with `requesterCannotBeApprover: true` (#55089). Requesters cannot approve their own deployment; a designated release gatekeeper approves. A pre-flight step, `agent_deploy.py check-approval --ado-env <env>`, verifies this check through the Azure DevOps Checks REST API before Workload Identity Federation auth. The `Project Collection Build Service (<org>)` identity needs `Read` on the environments so the step can query their checks with `System.AccessToken`.

## 4. Environment Isolation and Named Users

- Committed `deploy/dev.env` and `deploy/prod.env` (the prod file sets `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false`, ADR-011); `_check_env_isolation` enforces exact GCP project IDs per environment, while the shared `ssg-prj-agent-apps-prod` app project is allowed.
- Listings use per-environment `environments.<env>.<slot>.listing_users`, validated against `^[a-zA-Z0-9._%+-]+@sgb-smit\.group$` (ADR-014).
- An idempotent `retire` pipeline action (`agents/retire.yml`) removes an agent's cloud resources, matching Gemini Enterprise listings strictly by engine ID.

## 5. Not Verified

The pipeline YAML only runs in Azure DevOps; it is covered here by structure tests and YAML parsing, not by a run.

## 6. Cross-References

- [Pipeline Gate Failures Playbook](../04-playbooks/pipeline-gate-failures.md)
- [Deploy and Publish Runbook](../03-runbooks/deploy-and-publish-agent-to-gemini-enterprise.md)
- [Declarative Lifecycle](declarative-lifecycle.md)
