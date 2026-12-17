---
name: evaluate-agent
description: Phase 4 of building an agent - run the agent's ADK eval sets with tasks.py eval against the quality thresholds in agent.yaml, and fix failures. Use before a pull request or deploy, after changing prompts or tools, or when asked to evaluate an agent.
---

# Phase 4 — Evaluate

Evaluation is the mandatory quality gate. Nothing is deployed or promoted until it passes.
In CI/CD, this runs as the evaluation gate of the `sgb-dp-agents` pipeline, before anything is deployed; a failing eval stops the run.

## When to use

- Fifth phase of `build-agent`, after PLAYGROUND_OK.
- A prompt, tool or rule changed in an agent that already has eval cases.

## Steps

1. Make sure `agents/<name>/tests/eval/<name>.evalset.json` has one eval case
   per example conversation in `docs/spec.md` section 8, with:
   - `"gate": true` on the fast PR/deploy gate cases (3 to 5 representative cases) and `"gate": false` on extended regression cases (ADR-017).
   - Expected tool calls in `intermediate_data.tool_uses` or deterministic inline assertions in `expect` (`required_tools`, `forbidden_tools`, `expected_fields`, `forbidden_substrings`, `side_effects.gcs_outputs`).
2. Tell the user that eval calls the model in `ssg-prj-agents-dev` (with `SGB_FEEDBACK_DISABLED=true` set automatically so eval runs never pollute BigQuery telemetry), then run:

       uv run tasks.py eval <name>          # runs gate: true cases
       uv run tasks.py eval <name> --full   # runs every case in *.evalset.json

3. If it fails, read the detailed results it prints. For each failing case:
   - wrong or missing tool call: fix the tool docstring or the prompt step;
   - failed `expect` assertion (`required_tools`, `forbidden_tools`, `expected_fields`, `forbidden_substrings`, `side_effects`): fix the prompt, tool, or schema validation;
   - wrong answer from a rule: fix the rule and its unit test;
   - wording differs but the answer is right: update `final_response` in the
     eval case, and tell the user you did.
4. Run step 2 again until it prints `eval <name>: passed`.
5. After every run, passed or failed, write the Word report and tell the user where it is:

       uv run --with python-docx python .agents/skills/eval-report/scripts/build_eval_report.py agents/<name>

   It saves `agents/<name>/docs/eval-reports/<YYYY-MM-DD_HHMM>.docx` (including the ADR-017 Three-Pillar Scorecard, deterministic `expect` checks, and optional comparison against `tests/eval/baseline_scorecard.json`). Commit the report with the agent's changes.
   Eval cases must use synthetic data only: the report contains the questions, tool inputs and replies.

## ADR-017 Evaluation Configuration (`eval:` in `agent.yaml`)

Alongside `quality:`, an agent can declare an optional `eval:` block in `agent.yaml`:

```yaml
eval:
  ignore_tools:
    - helper_function_not_called_directly
  floors:
    factual_correctness_and_groundedness: 0.90
    tool_calling_and_extraction_precision: 0.95
    semantic_completeness_and_policy_compliance: 0.90
    safety_floor: 1.00
    composite_score: 0.90
```

When `eval:` is present, `uv run tasks.py check <name>` enforces that at least 3 cases have `gate: true` and that every tool in `tools.own` (except `eval.ignore_tools`) is covered by at least one eval case's `tool_uses` or `expect.required_tools`.

## When the default scores do not fit

The template scores the answer text by word overlap (`response_match_score`) and requires the exact
tool calls. That suits short fixed answers. For an agent that calls extra tools, passes free-form
arguments, or answers at length from live data, switch `quality` in `agent.yaml` and
`tests/eval/test_config.json` together, with the developer's agreement:

- `tool_trajectory_avg_score` as a mapping with `match_type: IN_ORDER` (extra calls allowed; list only
  the predictable calls in `tool_uses`).
- `rubric_based_final_response_quality_v1` instead of `response_match_score`, with `rubrics: []` in the
  config and the rubrics on each conversation turn of the eval set, each with `type: FINAL_RESPONSE_QUALITY`.
  Without them ADK reports `NOT_EVALUATED` and counts the case as passed; `check` and `eval` both reject that.

Details and an example: `docs/02-agent-development-guide/evaluation-and-golden-datasets.md` (section 2.3).

## Check

`uv run tasks.py eval <name>` ends with `eval <name>: passed`, and a report for that run exists under
`agents/<name>/docs/eval-reports/`.

## What a pass does

A passing `tasks.py eval <name>` writes `agents/<name>/.eval-pass.json` (gitignored): a fingerprint of the
agent folder (code, prompts, knowledge, manifest, eval sets, lock file, the non-secret `.env` settings such as
the model) and the shared libs. `deploy --run` needs that record to still match, so change something and you
evaluate again. What does not count: `docs/` at the top of the agent, unit tests directly under
`tests/`, secrets, caches, and the engine ID in `agent.yaml`. Do not edit the agent while the eval runs: such a
pass is not recorded. A failing run deletes an older record.

## Done

Report which cases passed, then ask: **"Reply EVAL_PASS to continue to the
pull request, or describe what failed."** Continue only on EVAL_PASS.

## Never

- Don't lower `quality` thresholds in `agent.yaml` without the user's explicit
  agreement. If thresholds change, `tests/eval/test_config.json` must change too.
- Don't delete eval cases to make the run pass.
