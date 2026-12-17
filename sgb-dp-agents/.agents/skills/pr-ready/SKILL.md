---
name: pr-ready
description: Final gate before opening a pull request for an agent change - checks pass, fact sheet and spec are updated, the diff is clean, and a Conventional Commit message and PR description are drafted. Use when a change is finished and about to be committed or proposed for review.
---

# Get a change ready for a pull request

## When to use

- The work in `agents/<name>/` is finished.
- The work is a change to this repo's own tooling instead (`.agents/skills/`,
  `tasks.py`, `templates/agent/`) — same gate, `<root>` below means the repo
  root rather than an agent folder.
- Someone asks to "prepare the PR" or "get this ready for review".

## Steps

1. Run and confirm each exits with code 0 (skip `check <name>` if this
   change never touched an agent folder):

       uv run tasks.py check <name>
       uv run tasks.py check --all
       uv run tasks.py check-skills

2. Run `git status --short` and `git diff --stat`. Every changed file must
   belong to this change. List anything else to the user instead of including it.
3. Confirm no secrets or local state are staged: no `.env`, no
   `deployment_metadata.json`, no `.agent_resource_id`, no `.venv/`.
4. For an agent change: confirm `docs/spec.md` and `fact_sheet.yaml` still match
   the implementation — if a decision, lifecycle state, or tool changed, update
   them. For factory-tooling changes, confirm central documentation under `docs/`
   is updated if platform patterns changed.
6. Ask the developer for the Azure DevOps work item number, then draft the
   commit message in Conventional Commits form — scope is the agent name for
   an agent change, or the area touched (e.g. `agent-factory`) for a
   factory-tooling change:

       feat(<name-or-area>): <what changed, imperative, under 72 characters>

       <why, two or three lines>

       AB#<work item id>

7. Draft the PR description: summary, spec link, `check` and `eval` results,
   and anything the reviewer must decide.
8. Show both drafts and the list of files, and ask: **"Reply YES to commit,
   push and open the pull request."**
9. On YES, stage only this change's files, commit and push the current
   branch (`<department>/<name>` or `<department>/<name>/feature-<feature>`
   — whichever `agent-spec` created it as):

       git add <the files listed in step 8>
       git commit -F <file with the commit message>
       git push -u origin <branch>

10. Open the pull request into `main` with the drafted description. If an
    Azure DevOps tool is connected in this session, create it with that tool.
    Otherwise give the developer this link to click, and the description to
    paste:

        https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_git/sgb-dp-agents/pullrequestcreate?sourceRef=<branch>&targetRef=main

## Check

- All three commands in step 1 pass.
- The pushed commit contains only files for this change.

## Done

The branch is pushed and the pull request exists, or the developer has the
link and description to create it with one click.

Opening the pull request automatically runs the `sgb-dp-agents` pipeline (entry file `.azuredevops/azure-pipelines.yml`, real pipeline in `sgb-dp-pipeline-templates`, `pipelines/agent-delivery.yml`):
- **Every pull request into `main`** (Build Validation branch policy) and every push to `main` that changes `agents/` or `libs/`: repo checks and unit tests, then the one agent the change touched is evaluated (`tasks.py eval`, the gate), deployed to `ssg-prj-agents-dev`, registered in the **dev** Gemini Enterprise app and verified. A PR that touches no agent only runs the checks; a PR that touches several agents fails (one agent per branch).
- **Manual run** (Pipelines > sgb-dp-agents > Run pipeline): `agentName` (empty = the agent the branch changed), `environmentName` (`dev` or `prod`), `slot`. `prod` runs only by hand and waits at the `prod` environment's approval check.

The `sgb-dp-agents` repo's default PR-completion option deletes the source branch
on merge — the developer doesn't need to delete it by hand.

## Never

- Don't commit or push before the developer's YES in step 8.
- Don't use `git add -A` or `git add .`; stage only the listed files.
- Don't force-push, and don't push to `main`.
- Don't ask the developer to run git commands.
