---
name: add-tool
description: Add one tool to an agent - an own Python function, an MCP server from sgb-dp-mcp, a Google tool (Vertex AI Search, or BigQuery through a Data Agent - no raw SQL), a company API (OpenAPI, Application Integration) or another agent over A2A - and declare it in agent.yaml. Checks the Agent Registry and accessible Data Agents before building anything new. Use when an agent needs a new capability or a row in spec section 6 has no tool yet.
---

# Add a tool to an agent

Code for each tool type is in [`tool-types.md`](tool-types.md).

## When to use

- A row in `agents/<name>/docs/spec.md` section 6 has no tool yet.
- Someone asks to connect an agent to a system, a data set, an MCP server or
  another agent.

## Steps

1. Pick the type from spec section 6: `own`, `mcp`, `google`, `apis` or `agents`.
   If the tool computes a single right answer, it is `own` and wraps a
   function in `rules/`.
2. **If the type is `mcp` or `agents`, check the Agent Registry before
   building anything new.** See "Discovery: check before you build" in
   [`tool-types.md`](tool-types.md#discovery-check-before-you-build). Search
   by the capability the agent needs (e.g. "docx report generation",
   "pricing lookup"), not by a guessed server name.
   - A match covering the need: wire that MCP server or agent instead of a
     new one. Reuse its pinned version/card URL; don't modify it.
   - No match: proceed to build `own`/`mcp`/`apis` as planned, and say so
     ("no existing MCP server covers this — building a new one") so the
     developer can decide whether it belongs in `sgb-dp-mcp` as a reusable
     server instead of agent-local code.
3. **If the type is `google: bigquery_data_agent`, find the Data Agent that
   covers the dataset first.** Same section of `tool-types.md`: use
   `list_accessible_data_agents` / `get_data_agent_info` against the target
   project. There is no raw-SQL fallback — if no Data Agent covers the
   dataset, stop and tell the developer it needs one provisioned first;
   don't build direct BigQuery table access instead.
4. Create `agents/<name>/<name>/tools/<tool>.py` using the matching section of
   `tool-types.md`.
5. Register it in `agents/<name>/<name>/agent.py`: add the function to
   `tools=[...]`, or add the toolset builder to `_toolsets`.
6. Declare it in `agents/<name>/agent.yaml` under `tools.<type>`:
   - `own`: the function name.
   - `mcp`: `name`, pinned `version`, `env_var`; add the Cloud Run host to
     `egress_hostnames`; add `mcp>=1.0.0,<2` to `pyproject.toml`.
   - `google`: `vertex_ai_search` or `bigquery_data_agent`.
   - `apis`: `name` and `spec` (path to the OpenAPI file inside the agent folder).
   - `agents`: `name` and `card_url`.
7. Add any new environment variable to `.env.example`, empty.
8. Add a test in `tests/`: for `own`, call the function; for other types,
   assert the builder returns `None` when its environment variable is unset.
9. Add the tool to the instruction in `<name>/instructions/agent.md`: when to
   call it and what to do with the result.
10. Update `agents/<name>/docs/spec.md` (section 6) and `agents/<name>/fact_sheet.yaml`
    to declare the new tool capabilities and note what the discovery check found,
    even if nothing matched.
11. Run:

        uv run tasks.py check <name>

## Check

- `check` passes. It verifies every `tools.own` entry exists in `tools/` and
  every MCP entry has a pinned version.
- The agent still imports with the new environment variable unset.
- For `mcp`, `agents` and `google: bigquery_data_agent`, the registry/Data
  Agent discovery check ran and its result (reused server/agent, or the
  Data Agent resource name found) is in `docs/spec.md` and `fact_sheet.yaml`.

## Done

The tool is in code, in `agent.yaml`, in the prompt, in `docs/spec.md`, in `fact_sheet.yaml` and in a test.

## FinOps Billing Attribution on Sub-Agents & Direct SDK Calls

When a tool or secondary workflow component invokes an `LlmAgent` or makes direct calls to Vertex AI via `google.genai.Client` outside the `root_agent`:
- Import `get_finops_labels` from `sgb_agent_monitoring`.
- Pass FinOps attribution labels in `GenerateContentConfig(labels=get_finops_labels("<agent_name>"))`.
- Example for sub-agent: `LlmAgent(..., generate_content_config=GenerateContentConfig(labels=get_finops_labels("agent_name")))`.
- Example for direct SDK: `client.models.generate_content(..., config=types.GenerateContentConfig(labels=get_finops_labels("agent_name")))`.

## Never

- Don't give a tool write access unless the spec says so. `DataAgentToolset`
  stays query-only: `tool_filter=["ask_data_agent"]`, nothing that writes.
- Don't put credentials, keys or tokens in code or `.env.example`. Use ADC and
  ID tokens.
- Don't point at an unpinned MCP server or at another agent's internal code.
