---
name: scaffold-agent
description: Turn an approved agent spec into a working agent skeleton from templates/agent - manifest, prompt, rules, knowledge files, unit tests and eval cases. Use after docs/spec.md is approved, or when asked to create or scaffold a new agent.
---

# Scaffold an agent from its spec

## When to use

- `agents/<name>/docs/spec.md` has status `Approved`.
- Someone asks to "create a new agent" and the spec is approved.

## Steps

1. If `agents/<name>/` does not exist, create it:

       uv run tasks.py new-agent <name>

2. Read `agents/<name>/docs/spec.md`. Stop if its status is not `Approved`.
3. Confirm `agents/<name>/agent.yaml` has `description`, `owner`,
   `listing_users` (dev slot) and `business_units` matching the spec; fill any that are
   missing. Leave `tools` for `add-tool`.
4. For each row in spec section 4:
   - Put the values in `<name>/knowledge/<topic>.yaml`.
   - Write one function in `<name>/rules/<topic>.py` that reads that file and
     returns the decision. Plain Python, no ADK imports.
   - Add `tests/test_<topic>.py` covering every band edge and invalid input.
   - Add the rule to the decision table in `docs/spec.md` (spec section 4).
5. Keep `rules/output_language.py` unless the spec says the agent answers in
   one fixed language; then remove it, its tool, its test and its manifest entry.
6. Rewrite `<name>/instructions/agent.md` from spec sections 2, 3 and 5: who
   the users are, the steps, and which tool decides what. Do not write any
   value from `<name>/knowledge/` into the prompt.
7. For each example in spec section 8, add an eval case to
   `tests/eval/<name>.evalset.json` with the expected tool calls in
   `intermediate_data.tool_uses`.
8. Run:

       uv run tasks.py check <name>

## Check

- `check` passes.
- `grep` the prompt for numbers from `<name>/knowledge/`: there are none.
- Every rule module has a test file.

## FinOps & Telemetry Wiring

Every agent's `agent.py` wraps `root_agent` with `with_feedback(root_agent, agent_name=..., agent_version=...)` from `sgb_agent_monitoring`. This automatically:
- Attaches the ADR-011 feedback plugin and turn telemetry callbacks.
- Attaches standardized FinOps billing attribution labels (`adk_agent_name`, `environment`, `workload`, `team`, `cost_center`) onto `root_agent.generate_content_config.labels` and every model request via `before_model_callback`.

## Done

The agent starts, its rules are tested, and `check` passes. Tools beyond the
rules are added next with `add-tool`.

## Never

- Don't put thresholds, approvers or other single-answer values in the prompt.
- Don't copy code from another agent's folder. Shared code belongs in `libs/`.
- Don't add deployment scripts (`.sh`, `Makefile`). `check` rejects them.
