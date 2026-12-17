---
name: setup-check
description: Phase 0 of building an agent - check that the developer's laptop has Git, uv, the Google Cloud CLI and working credentials with tasks.py doctor, and fix what is missing. Use at the start of build-agent, when someone has just cloned the repo, or when commands fail with missing tools or credentials.
---

# Phase 0 — Setup check

The developer only types in the chat. You run every command.

## When to use

- First phase of `build-agent`.
- Someone just cloned the repo or asks "what do I need to install?".

## Steps

1. Run:

       uv run tasks.py doctor

2. If `uv` is missing, the command fails before it starts. Ask the developer
   "uv is missing. Reply YES and I will install it." On YES, run:

       winget install --id astral-sh.uv -e

   Then run step 1 again with the full path the installer printed, or ask
   the developer to restart the coding tool so `uv` is on PATH.
3. For each other `FAIL` line, fix it yourself after asking:
   - Git missing: `winget install --id Git.Git -e`
   - gcloud missing: `winget install --id Google.CloudSDK -e`
   - not signed in: say "A browser window will open; sign in with your
     `@sgb-smit.group` account." Then run:

         gcloud auth login

   - credentials missing: say the same, then run:

         gcloud auth application-default login

   - skills invalid or `.claude/skills` not the symlink to `.agents/skills`: `uv run tasks.py check-skills` lists what is wrong
4. Run step 1 again until it prints `doctor: all checks passed`.
5. Run `git status --short`. If there are uncommitted changes, ask whether to
   commit or stash them before the new `<department>/<name>` (or feature)
   branch is created in `agent-spec`, and do it.

## Check

`uv run tasks.py doctor` exits with code 0.

## Done

Ask: **"Your laptop is ready. Reply YES to start the design interview."**
Continue only on YES.

## Never

- Don't ask the developer to run a command or open a terminal.
- Don't ask for or type passwords or tokens; sign-in happens in the browser.
- Don't install anything without asking first.
