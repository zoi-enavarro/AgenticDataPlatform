---
name: run-locally
description: Phase 3 of building an agent - run the unit tests and the spec's example conversations against the agent on the laptop, show the replies in the chat, and fix what is wrong. Use after scaffolding, when asked to "run", "try" or "test" an agent, or after changing an agent's prompt or tools.
---

# Phase 3 — Try the agent

The developer only types in the chat. You run the agent and show them what it
answered.

## When to use

- Fourth phase of `build-agent`, after `check` passes.
- Someone wants to try an agent before evaluating or deploying it.

## Steps

1. If `agents/<name>/<name>/.env` does not exist, copy
   `agents/<name>/.env.example` to it. Ask in the chat for any value you do
   not know and write it in. Never commit it.
2. From `agents/<name>/`, run:

       uv run pytest -q

   Fix failures before going on.
3. Tell the developer this calls the model in `ssg-prj-agents-dev`. For each
   example conversation in `docs/spec.md` section 8, from `agents/<name>/`,
   run its first user message:

       uv run adk run <name> "<user message>"

4. Show the developer each message and the agent's reply in the chat, as a
   short list: message, reply, and whether it matches what the spec expects.
5. For each problem the developer or you see, fix the prompt in
   `<name>/instructions/agent.md`, a tool, or a rule, run `uv run pytest -q`,
   and run that conversation again.
6. If the developer wants to click around themselves, start
   `uv run adk web .` from `agents/<name>/` as a background process, give them
   http://localhost:8000, and stop it when they are done.

## Check

- `uv run pytest -q` passes.
- Every example conversation from spec section 8 was run and shown.

## Done

Ask: **"Reply PLAYGROUND_OK if these answers are right, or tell me what is
wrong."** Continue only on PLAYGROUND_OK.

## Never

- Don't ask the developer to run a command.
- Don't fix a wrong answer by writing the expected value into the prompt.
  If a value has one right answer, it belongs in `rules/` and `knowledge/`.
