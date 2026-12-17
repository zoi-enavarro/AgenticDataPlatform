---
name: verify-agent
description: Run tasks.py check on an agent and fix every failure until it passes. Use after changing anything in an agent folder, before a pull request, or when asked whether an agent meets the standard.
---

# Verify an agent against the standard

## When to use

- You changed files in `agents/<name>/`.
- CI reports `check` failures.
- Someone asks whether an agent follows the standard.

## Steps

1. Run:

       uv run tasks.py check <name>

2. For each `FAIL`, apply the fix from this table, then run step 1 again:

   | Failure | Fix |
   |---------|-----|
   | `layout: missing <path>` | Copy the file from `templates/agent/`, replacing `{{name}}`-style placeholders |
   | `layout: <file>.sh` or `Makefile` | Rewrite it as a `tasks.py` command or a Python script |
   | `agent.yaml: tools.own '<x>' is not defined` | Add `def <x>(` in `<name>/tools/`, or remove the entry |
   | `agent.yaml: tools.mcp ... pinned version` | Set `version:` to the release in the `sgb-dp-mcp` changelog |
   | `agent.yaml: ... gateway_attached must be true in prod` | Set it to `true`; prod never runs detached |
   | `agent.yaml: line N: ...` | Fix the YAML on that line; use block style, not `{a: b}` |
   | `placeholders: <file>:<line>` | Replace the placeholder with the real value |
   | `eval sets: criteria must equal quality` | Make `tests/eval/test_config.json` match `quality` in `agent.yaml` |
   | `unit tests` | Read the pytest output; fix the code, not the test, unless the spec changed |
   | `agent imports` | Run `uv run python -c "import <name>"` in the agent folder and fix the traceback |
   | `governance` | Verifies ADR-011 feedback telemetry and FinOps billing labels attached via `with_feedback` |

3. When `check` passes, run the full set CI runs:

       uv run tasks.py check --all
       uv run tasks.py check-skills

## Check

The last line printed is `check <name>: passed`.

## Done

`check <name>` and `check --all` exit with code 0.

## Never

- Don't weaken or delete a test to make `check` pass.
- Don't edit `tasks.py` to skip a check for one agent.
- Edit skills in `.agents/skills/`; `.claude/skills` is a symlink to it. Never replace the link with a folder.
