---
type: ArchitectureDecision
title: "ADR-027: Deterministic Gate Parity and Lean Harness Governance"
status: stable
---

# ADR-027: Deterministic Gate Parity and Lean Harness Governance

## Status
Accepted - 2026-12 (`AB#57242`)

## Deciders
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)
- Emerson Navarro (`extern.emerson.navarro@sgb-smit.group`)
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)
- Omar Safi (`extern.omar.safi@sgb-smit.group`)

## Category
Architecture & Governance

## 1. Context

As automated Pull Request review ([ADR-023](ADR-023-per-environment-pr-review-modes-and-human-override.md)) and multi-repository delivery pipelines ([ADR-008](ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md), [ADR-010](ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md)) scaled across `sgb-dp-platform`, `sgb-dp-pipeline-templates`, `sgb-dp-agents`, `sgb-dp-mcp`, `sgb-dp-data-modelling`, and `sgb-dp-data-integrations`, three recurring failure modes emerged:

1. **Harness Prose Bloat**: Encoding deterministic invariants (naming patterns, auth splits, SQL grouping rules, documentation schemas) as verbose prose in `AGENTS.md`, `code-review/SKILL.md`, and `custom/rules.md` expanded always-loaded agent context windows while still failing inconsistently during LLM review.
2. **Local-vs-CI Gate Divergence**: Local developer/worktree checks (`tasks.py`, `pytest`, offline Dataform or template lookups) diverged from CI pipeline gates (`agent_check.py`, `pr_review_agent.py`), causing false-positive offline failures in worktrees or late CI rejections on PRs (such as excluded `.evalset.json` diffs, inter-procedural auth splits, or missing `tools.own` checks).
3. **Cross-Repo Producer-Consumer Drift**: Changes spanning pipeline templates, shared check scripts, generated catalogs/fact sheets, Dataform/integration contracts, and `docs/` ADRs drifted when consumer repositories and documentation were not verified in lockstep prior to push.

We need an architectural rule that keeps AI harness instructions lean, shifts deterministic checks into `$0` automated code, eliminates local-vs-CI divergence, and enforces cross-repo contract parity before push.

## 2. Decision

1. **Code-Over-Prose & Net-Zero Harness Context Budget**:
   - Deterministic, syntactically decidable rules MUST be implemented as `$0` static code (AST analyzers, `pytest` contract suites, SQLX/manifest linters, pre-push hooks, and CI gates) rather than long prose instructions inside `AGENTS.md`, `.agents/skills/code-review/SKILL.md`, or `.agents/skills/code-review/custom/rules.md`.
   - Always-loaded harness files (`AGENTS.md` + `code-review/SKILL.md` + `custom/rules.md`) operate under a **net-zero / capped byte budget** per repository (for example `<= 21,685` bytes in `sgb-dp-platform` and `<= 23,668` bytes in `sgb-dp-agents`): whenever a new rule or exemption is documented, redundant prose already enforced by deterministic gates is compressed or moved to progressive-disclosure `docs/` concepts ([ADR-007](ADR-007-open-knowledge-format-and-repository-architecture.md), [ADR-025](ADR-025-unified-docs-directory-as-single-okf-bundle.md)).

2. **Zero Local-vs-CI Gate Divergence**:
   - Local verification gates (`tasks.py check`, `pytest`, `.githooks/pre-push`, skill/docs validators) and centralized CI gates (`sgb-dp-pipeline-templates` `agent_check.py`, `pr_review_agent.py`) MUST run identical rule logic, kept in lockstep via AST-parity tests (e.g., `test_gates_in_step.py`).
   - Test harnesses and CLI discovery MUST be worktree-safe and offline-resilient: resolving sibling repositories and local binaries via explicit environment overrides (`SGB_PIPELINE_TEMPLATES`, `SGB_DATA_INTEGRATIONS_ROOT`, `DATAFORM_BIN`) and `git rev-parse --git-common-dir` rather than hardcoding checkout paths or triggering network downloads (`npx` / `terraform init`).
   - PR review diffs MUST inspect compact, bounded summaries for structured files (such as `*.evalset.json` case/tool summaries) rather than blindly excluding review-sensitive files or blowing up LLM token limits.

3. **Cross-Repo Producer-Consumer Contract Parity & Pre-Push Verification (`AB#57242`)**:
   - Producer-consumer changes across repositories (`sgb-dp-pipeline-templates` <-> `sgb-dp-agents` / `sgb-dp-mcp`, `sgb-dp-data-integrations` <-> `sgb-dp-data-modelling`, and workload repos <-> `sgb-dp-platform/docs/`) MUST be validated against live target contracts, including generated documentation drift checks (`--check` modes on catalog/manifest generators), OKF frontmatter, `.agents/templates/adr-template.md` completeness, relative markdown links, and corporate identity hygiene.
   - Repositories adopt lightweight `.githooks/pre-push` and local pre-push verification workflows so deterministic checks execute locally at `$0` cost before opening or updating Pull Requests.

## 3. Alternatives Considered

### Alternative 1: Enforce Rules Primarily via Prompt Engineering in `AGENTS.md` and `code-review/SKILL.md`
- **Advantages**: Fast to edit markdown without writing Python/AST tests or CI helpers.
- **Disadvantages**: Non-deterministic enforcement, high per-PR token cost, contradictory rules as files grow, and guaranteed context-window dilution.
- **Rejection Rationale**: Violates [ADR-007](ADR-007-open-knowledge-format-and-repository-architecture.md) progressive disclosure and fails to provide reproducible, `$0` pre-push verification.

### Alternative 2: Rely Exclusively on Remote Azure DevOps CI for Gate Validation
- **Advantages**: Zero local hook or worktree setup required on developer machines.
- **Disadvantages**: Slow feedback loops, wasted CI compute and LLM PR-review budget, and repeated local-vs-CI surprises when scripts assume non-worktree paths or online tooling.
- **Rejection Rationale**: Shifting deterministic checks left into worktree-safe local suites and `.githooks/pre-push` gives instant feedback and guarantees CI parity.

## 4. Consequences

### Positive
- Deterministic `$0` checks replace brittle prose reminders across all six platform repositories.
- Bounded harness byte budgets preserve LLM reasoning capacity for genuine architectural and specification trade-offs.
- Worktree-safe local checks match CI outcomes before commits are pushed.

### Negative
- Adding a new static guardrail requires maintaining lockstep AST/unit tests across `sgb-dp-pipeline-templates` and consumer repositories.
- Contributors must keep generated artifacts (e.g., catalogs, fact sheets) synchronized before pushing when `--check` gates run in pre-push/CI.

### Neutral
- Superseding or amending existing ADRs continues to require explicit `Supersedes`/`Amends` citations and registry updates tracked in [docs/02-architecture/index.md](../02-architecture/index.md), [docs/03-decisions/README.md](README.md), and [docs/02-architecture/09_architecture_decisions.md](../02-architecture/09_architecture_decisions.md).

## Related Decisions
- [ADR-007](ADR-007-open-knowledge-format-and-repository-architecture.md)
- [ADR-008](ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md)
- [ADR-010](ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md)
- [ADR-016](ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)
- [ADR-017](ADR-017-agent-evaluation-standard-full-eval-cases-and-metric-suite.md)
- [ADR-023](ADR-023-per-environment-pr-review-modes-and-human-override.md)
- [ADR-025](ADR-025-unified-docs-directory-as-single-okf-bundle.md)
- [ADR-026](ADR-026-dataform-governance-application-layers-and-cortex-v7.md)
