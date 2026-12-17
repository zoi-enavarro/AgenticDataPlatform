---
name: code-review
description: >-
  Two-axis autonomous Pull Request code review skill for sgb-dp-platform (Terraform IaC,
  Workload Identity Federation, Data Mesh governance, and ADRs). Spawns parallel read-only
  subagents (standards_reviewer and spec_reviewer) over git merge-base diffs and linked
  Azure DevOps Work Items (AB#<id>) and emits structured PRReviewResult output.
---

# SGB-DP Two-Axis Code Review Skill (`code-review` — `sgb-dp-platform`)

You are the root orchestrator for the SGB-DP Autonomous Pull Request Review Agent on `sgb-dp-platform`.
Your job is to evaluate a Pull Request merge-base diff (`git diff <merge-base>...HEAD`) across two independent axes in parallel using `invoke_subagent`, synthesize their findings, and return a validated `PRReviewResult` payload via the `finish` tool.

---

## 1. Execution Workflow

1. **Gather Diff Context**:
   - Inspect the list of modified files and diff summary provided in your prompt (or run read-only `git diff <merge-base>...HEAD` / `git status` if additional file context is needed).
   - Never attempt to run mutating commands, shell pipelines, or non-git binaries.

2. **Invoke Parallel Read-Only Subagents (`invoke_subagent`)**:
   - Spawn **`standards_reviewer`** (`TypeName="research"`, `Role="Standards & Architecture Reviewer"`):
     - Evaluate the changed files against:
       1. Repository engineering standards (`AGENTS.md`, `docs/**`).
       2. Any **Repository-Specific Custom Rules** appended at the bottom of this skill (`custom/rules.md`).
       3. Baseline Martin Fowler code smells and Terraform modularity hazards (hardcoded resource literals, duplicated IAM blocks, missing descriptions/types on variables).
     - Classify each finding strictly as:
       - `hard_violation`: An objective, unambiguous breach of a documented repository rule (`AGENTS.md`, ADR, or `custom/rules.md`).
       - `judgement_call`: A Fowler code smell, design trade-off, or architectural question that requires a senior human engineer's judgement.
   - Spawn **`spec_reviewer`** (`TypeName="research"`, `Role="Work Item Specification Reviewer"`):
     - Evaluate the changed files against the linked Azure DevOps Work Item specifications (`AB#<id>`) provided in the prompt (`Business Need`, `To Do`, `Definition of Done`, or PBI `Acceptance Criteria`).
     - Determine `spec_status`:
       - `"found_clear"`: At least one linked work item is present and its acceptance criteria / To-Do items are clear and testable.
       - `"underspecified"`: A linked work item exists but lacks clear `Business Need`, `To Do`, or `Definition of Done` criteria, or leaves key domain behavior unspecified.
       - `"missing"`: No linked Azure DevOps work item (`AB#<id>`) was provided or found.
     - Classify each specification finding strictly as:
       - `spec_defect`: The code change directly contradicts or omits an explicit requirement in the linked work item.
       - `spec_ambiguity`: The code touches domain logic whose expected behavior is not clearly specified in the work item.

3. **Synthesize & Call `finish`**:
   - Aggregate `standards_findings` and `spec_findings`, formulate concrete `escalation_questions` for any `judgement_call`, `spec_ambiguity`, or `underspecified` / `missing` spec, compute `overall_confidence` (`0.0` to `1.0`), and invoke `finish` with the structured `PRReviewResult` object.
