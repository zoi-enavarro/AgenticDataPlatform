---
title: "Evaluate agent against quality gate"
type: runbook
status: active
owner_role: "Quality engineer"
skill: ".agents/skills/evaluate-agent/SKILL.md"
generated: false
stale_after: "2027-02-15"
---

# Evaluate agent against quality gate

## 1. Outcome

The agent is evaluated against its golden dataset (`tests/eval/cases.jsonl`), all empirical quality thresholds defined in `agent.yaml` are verified, and a cryptographic pass stamp (`agents/<agent_name>/.eval-pass.json`) is generated, satisfying the mandatory stage gate for CI/CD pipeline promotion.

## 2. Inputs and prerequisites

| Input | Example | Where it comes from |
| :--- | :--- | :--- |
| `agent_name` | `sgb_contract_agent` | Directory name under `agents/` |
| `cases.jsonl` | Golden test dataset | `agents/<agent_name>/tests/eval/cases.jsonl` |
| `test_config.json` | Evaluation metric definitions | `agents/<agent_name>/tests/eval/test_config.json` |
| `thresholds` | `tool_trajectory >= 0.85` | `agents/<agent_name>/agent.yaml` |

Required access: Application Default Credentials (ADC) with permissions to invoke Vertex AI models (`roles/aiplatform.user`) in `europe-west1` (`ssg-prj-agents-dev`).

## 3. Steps

1. Execute the automated ADK evaluation harness:

   ```bash
   uv run python tasks.py eval <agent_name>
   ```

   Expected result: All evaluation test cases execute against the candidate agent model, LLM-as-judge scores each trajectory, and the CLI prints the summary score table.

2. Verify that scores satisfy the gate thresholds:

   ```bash
   python3 -c "
   import json
   res = json.load(open('agents/<agent_name>/tests/eval/eval_results.json'))
   print('Tool Trajectory:', res.get('tool_trajectory_avg_score'))
   print('Response Quality:', res.get('response_match_score'))
   "
   ```

   Expected result: `tool_trajectory_avg_score` $\ge 0.85$ and `response_match_score` $\ge 0.50$ (or configured threshold).

3. Confirm generation of the cryptographic gate stamp:

   ```bash
   cat agents/<agent_name>/.eval-pass.json
   ```

   Expected result: JSON file containing status `"PASS"`, sha256 checksum, evaluated model, and generation timestamp.

## 4. Verification

- Inspect the pass stamp signature:

  ```bash
  python3 -c "
  import json
  stamp = json.load(open('agents/<agent_name>/.eval-pass.json'))
  assert stamp['status'] == 'PASS', 'Evaluation did not pass'
  print('Evaluation verified successfully: timestamp', stamp['timestamp'])
  "
  ```

## 5. Rollback

1. If evaluation scores regress below threshold:
   - Inspect failure breakdown with `jq '.results[] | select(.passed == false)' agents/<agent_name>/tests/eval/eval_results.json`.
   - Remove stale pass stamp: `rm -f agents/<agent_name>/.eval-pass.json`.
   - Refer to incident playbook [Evaluation regression triage and resolution](../04-playbooks/eval-regression-triage.md).

## 6. Used by

- Playbooks: [Evaluation regression triage and resolution](../04-playbooks/eval-regression-triage.md), [Pipeline gate failures](../04-playbooks/pipeline-gate-failures.md)
- Architecture: [Declarative agent lifecycle](../01-agent-architecture/declarative-lifecycle.md), [Model lifecycle and upgrades](../01-agent-architecture/model-lifecycle-and-upgrades.md)
