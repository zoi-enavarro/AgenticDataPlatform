---
name: capture-pattern
description: Promote a tool integration that just proved out in a real agent into the shared add-tool reference, with its real code, gotchas and required setup, instead of leaving the next agent to rediscover them. Use when a developer confirms a new tool integration (MCP, Data Agent, Vertex AI Search, OpenAPI, A2A) worked, after verify-agent or run-locally passed, or when asked to "save this as a template" or "make this reusable."
---

# Capture a working pattern as the shared template

## When to use

- A tool integration in `agents/<name>/` just passed `verify-agent` and/or
  `run-locally`, and either the real code differs from what
  `tool-types.md` currently shows, or the integration needed setup
  (IAM, env, egress) that isn't captured in `add-tool` or `deploy-agent` yet.
- The developer says "this worked, save it" / "make this reusable" /
  "template this."

## Steps

1. Identify the agent and the tool file(s) that just proved out. Ask if not
   obvious from the conversation (which agent, which tool kind: `own`,
   `mcp`, `google`, `apis`, `agents`).
2. Read the **real** code, not just the tool file: anything it depends on
   that a generic snippet wouldn't show — a separate auth/token-refresh
   helper, a client factory, an impersonation fallback for local dev. Read
   the whole chain, not just the file registered in `agent.py`.
3. Open `.agents/skills/add-tool/tool-types.md` and find the matching
   section for this tool kind.
   - If the existing snippet is accurate: nothing to change there, go to
     step 4.
   - If it's missing something the real code needed (this is the common
     case — the `mcp` section's gap against
     `agents/sgb_contract_agent/sgb_contract_agent/mcp_docx.py` is why this
     skill exists): **replace** the snippet with the verified one, with
     agent-specific names generalized to placeholders. Add a short
     "Gotchas" list (what actually bit this integration) and a line
     "Verified in: `agents/<name>`". Don't append a second snippet next to
     the old one — one working reference per tool kind.
4. If the integration needed IAM, an environment variable, or an egress
   host that isn't already in `add-tool`'s steps or `deploy-agent`'s
   platform-prerequisites list, add it there too.
5. Run:

       uv run tasks.py check-skills

6. Say in the pull request description what got promoted and from which
   agent.

## Check

- `uv run tasks.py check-skills` passes.
- `tool-types.md`'s section for this tool kind matches the real code, not a
  simplified sketch — someone following it next time shouldn't hit a gap
  this agent already found.
- The pull request description says what got promoted and from which agent.

## Done

The next developer who picks this tool kind in `add-tool` gets the pattern
that actually worked, with its gotchas, not a rewrite of the same mistakes.

## Never

- Don't capture a pattern that hasn't actually passed `verify-agent` or
  `run-locally` — "should work" isn't "worked."
- Don't copy an agent's business logic or secrets into `tool-types.md`,
  only the integration pattern (generalize names, drop real IDs/URLs).
- Don't leave two snippets for the same tool kind; replace, don't append.
