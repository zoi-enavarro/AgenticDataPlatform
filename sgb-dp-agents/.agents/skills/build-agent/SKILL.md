---
name: build-agent
description: Guide a developer from a fresh clone to a tested, evaluated and optionally deployed agent, phase by phase with a gate after each one. Use when someone says they want to build, create or start a new agent, or asks how to build their first agent.
---

# Build a new agent

You lead. The developer only types in the chat: they answer questions and
approve gates. You run every command and show the results in the chat. Never
ask them to open a terminal. Follow each phase skill completely before the
next one. The phase
skills do not call other skills. On any error, follow
`.agents/skills/troubleshooting/SKILL.md`, then repeat the failed step.

## When to use

- Someone wants a new agent, in any wording.
- Someone asks how to build their first agent in this repo.

## Steps

Tell the user the phases first, in one short list, then start Phase 0.

| Phase | Follow | Gate the user types |
|-------|--------|---------------------|
| 0 Setup | `.agents/skills/setup-check/SKILL.md` | `YES` |
| 1 Design | `.agents/skills/agent-spec/SKILL.md` | `CONFIRMED` |
| 2 Build | `.agents/skills/scaffold-agent/SKILL.md`, then `.agents/skills/add-tool/SKILL.md` per tool, then `.agents/skills/okf-update/SKILL.md`, then `.agents/skills/verify-agent/SKILL.md` | `YES` after you show the diff |
| 3 Try | `.agents/skills/run-locally/SKILL.md` | `PLAYGROUND_OK` |
| 4 Evaluate | `.agents/skills/evaluate-agent/SKILL.md` | `EVAL_PASS` |
| 5 Deploy to dev (optional interactive) | `.agents/skills/deploy-agent/SKILL.md` | `YES` after the dry runs |
| 6 Pull request & Prod Promotion | `.agents/skills/pr-ready/SKILL.md` | `YES` to commit, push and open the PR |

> **Pipeline**: opening the pull request into `main` automatically runs the `sgb-dp-agents` pipeline (entry file `.azuredevops/azure-pipelines.yml`, real pipeline in `sgb-dp-pipeline-templates`, `pipelines/agent-delivery.yml`):
> - **Every pull request into `main`** (Build Validation branch policy) and every push to `main` that changes `agents/` or `libs/`: repo checks and unit tests, then the one agent the change touched is evaluated (`tasks.py eval`, the gate), deployed to `ssg-prj-agents-dev`, registered in the **dev** Gemini Enterprise app and verified. A PR that touches no agent only runs the checks; a PR that touches several agents fails (one agent per branch).
> - **Manual run** (Pipelines > sgb-dp-agents > Run pipeline): `agentName` (empty = the agent the branch changed), `environmentName` (`dev` or `prod`), `slot`. `prod` runs only by hand and waits at the `prod` environment's approval check.

1. Run each phase in order. Never skip one, even if the user supplies a full
   spec or asks to go faster; you may move quickly through a phase whose
   work is already done.
2. At each gate, stop and wait for the exact word in the table. Anything else
   means: ask what to change and stay in the phase.
3. At the end of Phase 2, show `git diff --stat` and the new files' purpose
   in a few lines before asking for YES.
4. If the user leaves and comes back, find the current phase from the agent
   folder: no `agents/<name>/` = Phase 1; spec not `Approved` = Phase 1;
   `check` failing = Phase 2; otherwise ask which of Phases 3 to 6 is next.

## Check

    uv run tasks.py check <name>

passes, and `uv run tasks.py eval <name>` passed in Phase 4.

## Done

The pull request is open (or one click away). The pull request itself triggers the `sgb-dp-agents` pipeline, which evaluates and deploys the changed agent to dev; prod is a manual run with approval.

## Never

- Don't skip a gate or accept a gate word the user did not type.
- Don't touch other agents' folders. One agent per branch, named
  `<department>/<agent-name>` (or `<department>/<agent-name>/feature-<x>`
  for a feature on an existing agent).
- Don't commit, push or deploy without the user's go-ahead.
