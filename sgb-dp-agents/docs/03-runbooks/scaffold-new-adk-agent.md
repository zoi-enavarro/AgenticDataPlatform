---
title: "Scaffold new ADK agent"
type: runbook
status: active
owner_role: "Agent engineer"
skill: ".agents/skills/scaffold-agent/SKILL.md"
generated: false
stale_after: "2027-02-15"
---

# Scaffold new ADK agent

## 1. Outcome

A fully configured agent directory (`agents/<agent_name>/`) is created from `templates/agent/` containing `agent.yaml`, `fact_sheet.yaml`, `prompt.py`, `rules/`, `tests/`, and `docs/spec.md`, passing all static contract checks.

## 2. Inputs and prerequisites

| Input | Example | Where it comes from |
| :--- | :--- | :--- |
| `agent_name` | `sgb_controlling_agent` | Desired agent directory name |
| `agent_id` | `DEU-REG-CTRL-BudgetOptimizer` | Group Naming Convention taxonomy |
| `department` | `controlling` | Functional business domain |
| `owner` | `Kevin Gichimu` | Accountable Data Product Owner |

Required access: Local checkout of `sgb-dp-agents` on a feature branch; `uv` installed.

## 3. Steps

1. Execute the scaffolding task:

   ```bash
   uv run python tasks.py new-agent <agent_name>
   ```

   Expected result: Directory `agents/<agent_name>/` is populated from `templates/agent/`.

2. Populate `agents/<agent_name>/agent.yaml` and `agents/<agent_name>/fact_sheet.yaml`:
   - Replace placeholder tokens with specific business metadata, `agent_id`, `department`, and `listing_users`.
   - Configure evaluation thresholds and FastMCP tool dependencies.

   Expected result: Manifest and fact sheet YAML files are valid and contain no unresolved template variables.

3. Execute contract checks on the newly created agent:

   ```bash
   uv run python tasks.py check <agent_name>
   ```

   Expected result: Check runner passes 10/10 checks.

## 4. Verification

- Run static check verification:

  ```bash
  python3 tasks.py check <agent_name>
  ```

- Confirm unit test execution:

  ```bash
  pytest agents/<agent_name>/tests/
  ```

## 5. Rollback

1. If scaffolding was run with incorrect naming or aborted:
   - Remove the generated directory: `rm -rf agents/<agent_name>`.
   - Re-run with corrected name.

## 6. Used by

- Playbooks: [Pipeline gate failures](../04-playbooks/pipeline-gate-failures.md)
- Architecture: [Declarative agent lifecycle](../01-agent-architecture/declarative-lifecycle.md), [Getting started](../02-agent-development-guide/getting-started.md)
