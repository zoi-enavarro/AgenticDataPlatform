---
title: "Verify agent contract and manifest"
type: runbook
status: active
owner_role: "Release engineer"
skill: ".agents/skills/verify-agent/SKILL.md"
generated: false
stale_after: "2027-02-15"
---

# Verify agent contract and manifest

## 1. Outcome

The agent manifest (`agent.yaml`), business fact sheet (`fact_sheet.yaml`), tool declarations, and Python runtime dependencies pass all static checks, ensuring contract compliance before evaluation or deployment.

## 2. Inputs and prerequisites

| Input | Example | Where it comes from |
| :--- | :--- | :--- |
| `agent_name` | `sgb_contract_agent` | Directory name under `agents/` |
| `agent.yaml` | Agent manifest | `agents/<agent_name>/agent.yaml` |
| `fact_sheet.yaml` | Business specification | `agents/<agent_name>/fact_sheet.yaml` |

Required access: Local checkout of repository; Python 3.11+ virtual environment.

## 3. Steps

1. Execute the static contract check for the target agent:

   ```bash
   uv run python tasks.py check <agent_name>
   ```

   Expected result: Check runner executes 10 validation points (manifest syntax, agent ID taxonomy, file paths, tool signatures, fact sheet schema) and reports `10/10 checks passed`.

2. Execute full repository check across all registered agents:

   ```bash
   uv run python tasks.py check --all
   ```

   Expected result: All registered agents report green status.

## 4. Verification

- Inspect exit status of check runner:

  ```bash
  python3 tasks.py check <agent_name>
  echo "Exit code: $?"
  ```

  Expected result: Exit code is 0.

## 5. Rollback

1. If checks fail:
   - Review terminal output identifying missing files, invalid YAML syntax, or unresolved placeholders.
   - Correct the indicated fields in `agent.yaml` or `fact_sheet.yaml`.
   - Re-run check.

## 6. Used by

- Playbooks: [Pipeline gate failures](../04-playbooks/pipeline-gate-failures.md)
- Architecture: [Declarative agent lifecycle](../01-agent-architecture/declarative-lifecycle.md)
