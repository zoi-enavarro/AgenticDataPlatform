---
name: agent-spec
description: Phase 1 of building an agent - a short design interview with the developer that ends in an approved one-page spec (docs/spec.md) and a filled agent.yaml. Use when a new agent is about to be built, when an agent's purpose, decisions or tools change, or when asked to write a spec.
---

# Phase 1 — Design interview and spec

Goal: one open question, one full proposal, one round of answers. Not twenty
questions in a row.

## When to use

- Second phase of `build-agent`.
- An existing agent gets a new decision, tool, user group or output.

## Steps

1. **Ask one open question** unless the user already answered it:

   > What should the agent do? Who uses it, what do they start with (a
   > question, a file, an ID), and what should they get back?

2. **Pick the name and the branch.** Propose a snake_case name starting with
   `sgb_`, at most 27 characters, for example `sgb_scm_escalation_agent`.
   Confirm it, then branch depending on whether `agents/<name>/` already
   exists:
   - **New agent**: ask which department it belongs to (a short slug, e.g.
     `finance`, `scm` — skip asking if already given earlier in this
     conversation). Then:

         git checkout -b <department>/<name>

         uv run tasks.py new-agent <name>

     Write `department: "<department>"` into the new `agent.yaml`.
   - **Existing agent, new feature** (this skill's second "When to use"
     case): read `department` from `agents/<name>/agent.yaml`. If it's empty
     (a legacy agent), ask for it once. Ask for a short feature name
     (kebab-case, e.g. `caching`). Then:

         git checkout -b <department>/<name>/feature-<feature>

     Don't run `new-agent` again — the agent folder already exists.

3. **Propose the whole design in one message.** Fill the spec sections and
   the `agent.yaml` fields yourself, using these defaults, and mark every
   guess with `# proposed`:

   | Item | Default |
   |------|---------|
   | Decisions in code (spec section 4) | Every threshold, approver, routing choice, mandatory check or output language in the use case. One row each, values in `<name>/knowledge/<topic>.yaml` |
   | Tools (spec section 6) | `own` for each decision above; `google: bigquery_data_agent` for governed data in `serving_*` views — only if a Data Agent already covers that dataset (checked below), otherwise flag it as a blocker, not a tool row; `mcp` only for an existing `sgb-dp-mcp` server registered in the Agent Registry; `apis` for a company REST API; `agents` only for another deployed agent, found the same way as `mcp` |
   | Output language | German and English, default English (template rule) |
   | `listing_users` (per slot) | the named users who may see the agent; ask for them, never invent addresses |
   | `owner` | the named person who maintains the agent; ask, never invent |
   | `environments` | template defaults (dev `europe-west1`, prod empty) |
   | `quality` | template defaults (0.9 tool trajectory, 0.7 response match) |
   | Example conversations (spec section 8) | Three: one happy path, one with missing input, one edge of each rule |

   Show it as a short summary plus the proposed `agent.yaml` in a code block.

   **Before proposing an `mcp`, `agents` or `google: bigquery_data_agent`
   row,** check what already exists — don't guess or default straight to
   "build new." See
   [`add-tool/tool-types.md`](../add-tool/tool-types.md#discovery-check-before-you-build):
   query the Agent Registry (`search_mcp_servers` / `search_agents`) for a
   server or agent covering the capability, and check accessible Data Agents
   for the dataset the agent needs. There is no raw-SQL fallback for
   BigQuery any more — if no Data Agent covers the dataset, don't propose a
   tool row for it; call it out as a blocker for the developer to resolve
   (provision a Data Agent first) before section 6 can be finished. This is
   a proposal, not the final build — `add-tool` repeats the check in Phase 2
   before writing code, in case something changed.

4. **Ask the remaining questions together, in one message:**
   - Who is the business owner, and who owns the values of each rule?
   - The actual values for each rule (or where to get them).
   - Anything to change in the proposal.

5. Write the answers into `agents/<name>/docs/spec.md` (all sections) and
   `agents/<name>/agent.yaml` (`description`, `owner`, `listing_users`,
   `business_units`). Remove every `# proposed` marker the user accepted.
6. Run:

       uv run tasks.py check <name>

## Check

- Every spec section has content; no template guidance text is left.
- Every decision in section 4 has a values file and a values owner.
- Nothing in section 5 (model judgement) has one right answer.
- `check` passes.

## Done

Show the final spec and ask: **"Reply CONFIRMED to approve this design, or
tell me what to change."** On CONFIRMED, set Status to `Approved` and
"Approved by / date" to the name the user gives and today's date.

## Never

- Don't write rules, tools or prompts in this phase.
- Don't set Status to `Approved` without the user's CONFIRMED.
- Don't invent rule values. Ask, or leave the question open in the spec.
