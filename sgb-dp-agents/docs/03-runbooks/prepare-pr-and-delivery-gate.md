---
title: "Prepare PR and delivery gate"
type: runbook
status: active
owner_role: "Release engineer"
skill: ".agents/skills/pr-ready/SKILL.md"
generated: false
stale_after: "2027-02-15"
---

# Prepare PR and delivery gate

## 1. Outcome

A clean, deslopped feature branch passing all local unit tests, contract checks, and quality evaluations is pushed to Azure DevOps and submitted as a compliant Pull Request linked to an approved Azure Boards work item (`AB#<id>`) under mandatory four-eyes review governance.

## 2. Inputs and prerequisites

| Input | Example | Where it comes from |
| :--- | :--- | :--- |
| `branch_name` | `legal/contract-analyzer` | Git feature branch |
| `work_item_id` | `55639` | Azure Boards work item |
| `agent_name` | `sgb_contract_agent` | Directory name under `agents/` |
| `eval_pass_stamp` | `agents/<agent_name>/.eval-pass.json` | Fresh evaluation pass stamp |

Required access: Git push access to `sgb-dp-agents` remote; Contributor permissions on Azure DevOps project `SGBSMIT Agentic Data and AI Platform`.

## 3. Steps

1. Inspect git diff and deslop code changes (strip AI comments, unnecessary type suppressions, out-of-scope formatting churn):

   ```bash
   git diff
   ```

   Expected result: Diffs are concise, high-signal, and contain zero prohibited client or reference tokens.

2. Run static contract checks and empirical evaluation:

   ```bash
   uv run python tasks.py check <agent_name>
   uv run python tasks.py eval <agent_name>
   ```

   Expected result: Contract check reports 10/10 passed; evaluation generates a fresh `.eval-pass.json`.

3. Commit changes using Conventional Commits with Azure Boards ticket reference on a standard branch:
   - Branch naming format (mandatory, per AGENTS.md rule 7): `<department>/<agent-name>` (e.g., `legal/contract-analyzer`). For adding a feature to an agent that already shipped: `<department>/<agent-name>/feature-<feature-name>` (or `fleet/<short-description>` / `chore/<short-description>` for cross-cutting platform changes).
   - Commit message: `<type>(<agent_name>): <description> (AB#<work_item_id>)` (or `(<scope>)` for fleet tools).
   - Strict ban on vague commit messages or branch names (e.g., `feat: update agent`, `docs: update documentation`).

   ```bash
   git add .
   git commit -m "feat(<agent_name>): <description> (AB#<work_item_id>)"
   ```

   Expected result: Commit is recorded with author `EXT-Rauser@sgb-trafo.de` and no co-author AI trailers.

4. Push feature branch to origin:

   ```bash
   git push -u origin <branch_name>
   ```

   Expected result: Branch is pushed to Azure DevOps remote.

5. Open Azure DevOps Pull Request:
   - Target branch: `main`.
   - Title format (mandatory): `[SGB-DP][Agents][<agent_name>] <type>(<agent_name>): <description> (AB#<id>)` (or `[SGB-DP][Agents][Fleet] <type>(fleet): <description> (AB#<id>)` when modifying shared templates, runbooks, or cross-cutting tools).
   - Strict ban on vague titles like `docs: update documentation` or `feat: update agent`. The description must clearly communicate the concrete functional slice.
   - Linked work item: `AB#<work_item_id>`.
   - Reviewers: Omar Safi, Emerson Navarro, Nithin Kumara Narayanaswamy Teekaramanaa.

   Expected result: PR is created in Azure DevOps; automated CI Build Validation pipeline triggers.

> [!IMPORTANT]
> **Production Promotion Boundary**:
> Merging an approved Pull Request into `main` automatically validates and deploys the agent to the **Development** environment (`ssg-prj-agents-dev`).
> Merging into `main` does **NOT** deploy to Production. Promoting an agent to Production (`ssg-prj-agents-prod`) is strictly an intentional, manual trigger in Azure DevOps via "Run pipeline" on `main` followed by four-eyes approval at the `agentic-apps-prod` environment check. See [Deploy and publish agent to Gemini Enterprise](deploy-and-publish-agent-to-gemini-enterprise.md).

## 4. Verification

- Verify that Azure DevOps CI pipeline triggers and completes all stages:

  ```bash
  # Check git remote status
  git status
  ```

- Confirm PR status in Azure DevOps:
  Ensure `requesterCannotBeApprover: true` policy is planned to be active and PR is awaiting peer review.

## 5. Rollback

1. If CI checks fail or PR review requires major restructuring:
   - Make corrective changes on the feature branch.
   - Amend or add commits and force-push to feature branch: `git push --force-with-lease origin <branch_name>`.
   - If abandoning the change, close the PR in Azure DevOps and delete the remote branch: `git push origin --delete <branch_name>`.

## 6. Used by

- Playbooks: [Pipeline gate failures](../04-playbooks/pipeline-gate-failures.md)
- Architecture: [Declarative agent lifecycle](../01-agent-architecture/declarative-lifecycle.md)
