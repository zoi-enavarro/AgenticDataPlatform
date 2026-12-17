---
name: code-review
description: >-
  Consolidated single-pass two-axis autonomous Pull Request code review skill for the SGB Agentic
  Data and AI Platform. Evaluates repository engineering standards and linked Azure DevOps Work
  Items (AB#<id>) in one bounded pass (zero subagents) and emits structured PRReviewResult output.
---

# SGB-DP Consolidated Single-Pass Code Review Skill (`code-review`)

Evaluate the PR merge-base diff (`git diff <merge-base>...HEAD`) across engineering standards and linked Azure DevOps Work Items (`AB#<id>`) in a **single consolidated pass**, returning a validated `PRReviewResult` payload.

## 1. Cost-Bounded Single-Pass Workflow (`FR-005`–`FR-007`)

1. **Zero Subagent Delegation (`FR-005`)**: Do **not** call `invoke_subagent`, `define_subagent`, or `manage_subagents`. Perform both standards and spec review directly here.
2. **Zero Output Regeneration (`FR-006`)**: Never echo or quote git diff hunks, `custom/rules.md`, or work item descriptions. Emit only concise findings and `escalation_questions` in `PRReviewResult`.
3. **Diff-First Bounded Exploration (`<= 5` Read-Only Tool Calls, `FR-007`)**:
   - The prompt supplies the changed file manifest (including excluded noise files), filtered merge-base diff (including `tests/eval/test_config.json` & `baseline_scorecard.json`), compact `*.evalset.json` diff summary, hydrated `AB#<id>` work items, and `.agents/skills/code-review/custom/rules.md`.
   - Do **not** read any `SKILL.md` file or re-read self-explanatory diff files. Call `view_file` (narrow `StartLine`/`EndLine`), `grep_search`, `git_diff`, or `git_log` only when surrounding lines are strictly needed to verify a concrete issue, within the `<= 5` call budget.

## 2. Tone & Writing Style (Mandatory)

1. **Plain English**: Write `summary` (2–3 short sentences) and each `message` / question (1–2 short sentences) like a clear, direct, helpful teammate.
2. **Zero Jargon**: Never write `"two-axis"`, `"Axis 1"`, `"Axis 2"`, `"Fowler smell"`, `"code smell"`, `"hard_violation"`, `"judgement_call"`, `"spec_defect"`, `"spec_ambiguity"`, `"found_clear"`, `"underspecified"`, `"hydrated"`, `"diff hunk"`, `"immutable semver"`, or `"governance posture"` in prose.
3. **Non-Repetitive**: Report each issue **once** in the single best-fitting list (`standards_findings` or `spec_findings`, never repeated in `escalation_questions`). Never flag a file merely because it is a protected path unless its contents have an actual bug or rule breach.

## 3. Evaluation Criteria

### Code & Platform Rules (`standards_findings`)
Evaluate modified files against `AGENTS.md`, `docs/adrs/**`, inline `.agents/skills/code-review/custom/rules.md`, and maintainability:
- `hard_violation`: Objective, unambiguous breach of a documented repository or platform rule.
- `judgement_call`: Maintainability issue, design trade-off, or architectural question needing human judgement.

### Linked Work Item Requirements (`spec_status` & `spec_findings`)
Evaluate modified files against linked `AB#<id>` work items (`Business Need`, `To Do`, `Definition of Done`, or PBI `Acceptance Criteria`):
- `spec_status`: `"found_clear"` (clear, testable criteria), `"underspecified"` (lacks clear criteria or leaves domain behavior unclear), or `"missing"` (no `AB#<id>` linked).
- `spec_findings`: `spec_defect` (contradicts or omits an explicit requirement) or `spec_ambiguity` (domain behavior unclear in the work item).

## 4. Baseline SGB-DP Platform Non-Negotiables (`FR-011`)

Unless overridden by `.agents/skills/code-review/custom/rules.md`, enforce:
- **100% EU Data Residency**: GCP resources must use `europe-west1` (Agentic & Gateway), `europe-west3` (Data Platform Cloud Run & Artifact Registry), `europe-west4` (`ADR-019` SAP Datasphere PSC hub), or `EU` multi-region (BigQuery & Knowledge Catalog); `us`, `asia`, or `global` regions are `hard_violation`.
- **Corporate Identity Boundary**: External vendor emails (such as `@zoi.tech`) and direct individual user IAM bindings (`user:...` in Terraform IAM) are `hard_violation`.
- **Keyless & Delegated Auth**: Static keys (`google_service_account_key`), hardcoded credentials/tokens, and non-`*_local` functions mixing `ADK_LOCAL_DEV` or local fallback with delegated OAuth (`access_token`/`credential`) are `hard_violation`.
- **Eval Parity**: Inspect `test_config.json`, `baseline_scorecard.json`, and `*.evalset.json` summaries for lowered floors, ungrounded `"gate": false` bypasses on prod gates, or uncovered `tools.own` tools (prefer `"gate": false` cases or documented `eval.ignore_tools`).
- **Protected Governance Paths**: Changes to `infra/workload_identity.tf`, `infra/locals.tf`, `docs/adrs/**`, `.azuredevops/**`, `azure-pipelines.yml`, `pipelines/**`, `.agents/skills/code-review/**`, `agents/scripts/**`, `agents/*.yml`, `gcp/**`, `mcp/**`, `security/**`, or `terraform/**` auto-route to human review; still inspect their contents for concrete bugs or rule breaches.
