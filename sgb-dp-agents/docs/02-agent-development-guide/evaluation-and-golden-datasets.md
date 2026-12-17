---
type: TechnicalConcept
title: "Agent Evaluation, Golden Datasets, and Quality Gates"
status: stable
---

# Agent Evaluation, Golden Datasets, and Quality Gates

## 1. Overview & Quality Gate Philosophy

In the SGB-SMIT Agent Platform, pull requests cannot be merged and containers cannot be deployed unless an agent passes an empirical evaluation gate (`tasks.py eval`). This prevents regressions in reasoning quality, tool selection accuracy, and business policy adherence.

The platform evaluation architecture is standardized centrally under the **Agent Evaluation Standard** (`AB#55138`), which eliminates evaluation gaming through multi-turn datasets, real document attachments, deterministic expectations, a Three-Pillar Scorecard, and automated Word evaluation report generation.

```mermaid
flowchart TD
    subgraph GoldenData["1. Golden Dataset (tests/eval/<agent>.evalset.json)"]
        Cases["Multi-Turn Cases<br/>(Happy, Attachment, Negative)"]
        Expect["Deterministic Assertions<br/>(required_tools, side_effects)"]
        Rubrics["Turn-Level Quality Rubrics"]
    end

    subgraph EvalHarness["2. Execution Harness (tasks.py eval)"]
        ToolIntrospect["Tool-Coverage Check<br/>(Introspects root_agent.tools)"]
        Runner["In-Process ADK Runner<br/>(ADK_LOCAL_DEV=1, SGB_FEEDBACK_DISABLED=true)"]
        Scorer["Three-Pillar Scorer<br/>(Correctness, Tool Precision, Completeness)"]
    end

    subgraph Outputs["3. Quality Gates & Deliverables"]
        PassGate{Passes Thresholds &<br/>No Regressions?}
        PassStamp[".eval-pass.json Generated<br/>(Deploy Permitted)"]
        BlockCI["PR Blocked / Gate Failed"]
        DocxReport["Word Evaluation Report (.docx)<br/>(tasks.py eval-report)"]
    end

    Cases --> ToolIntrospect
    ToolIntrospect --> Runner
    Expect --> Scorer
    Rubrics --> Scorer
    Runner --> Scorer
    Scorer --> PassGate
    PassGate -->|Yes| PassStamp
    PassGate -->|No| BlockCI
    Scorer --> DocxReport
```

---

## 2. Golden Dataset Architecture (`<agent>.evalset.json`)

Evaluation suites reside in `agents/<name>/tests/eval/<name>.evalset.json`. Rather than fragmented single-turn queries, the platform mandates unified multi-turn conversations exercising realistic user interaction.

### 2.1 The Mandatory 3-Way Case Mix (`gate: true`)
Every agent's dataset must include at least three mandatory test case archetypes:
1. **Primary Happy Path**: Full multi-turn conversational journey with state handshakes (e.g., Stage 1 classification $\rightarrow$ explicit human confirmation $\rightarrow$ Stage 2 clause review).
2. **Multimodal / Attachment Edge Path**: Evaluates real PDF or Word contracts referencing `file_data.file_uri` in `gs://ssg-agent-eval-fixtures-dev/<agent>/`, ensuring cited contract clauses exist in the source document.
3. **Negative & Guardrail Path**: Explicit refusal or escalation testing (e.g., user declines Stage 1 confirmation, asks an out-of-scope query, or attempts prompt injection). Proves that `forbidden_tools` do not fire.

### 2.2 Schema Example with Deterministic `expect` Block

```json
{
  "eval_set_id": "sgb_contract_agent_eval_suite",
  "name": "SGB Legal Contract Review Evaluation Suite",
  "eval_cases": [
    {
      "eval_id": "nda_two_stage_review_en",
      "gate": true,
      "conversation": [
        {
          "invocation_id": "turn_1_intake",
          "user_content": {
            "role": "user",
            "parts": [
              { "text": "Please review this NDA from Supplier Alpha GmbH." },
              {
                "file_data": {
                  "mime_type": "application/pdf",
                  "file_uri": "gs://ssg-agent-eval-fixtures-dev/sgb_contract_agent/nda_alpha_en.pdf"
                }
              }
            ]
          },
          "final_response": {
            "role": "model",
            "parts": [
              { "text": "Stage 1 Identification Summary: Non-Disclosure Agreement (NDA) with Supplier Alpha GmbH. Please confirm to proceed to Stage 2." }
            ]
          },
          "intermediate_data": { "tool_uses": [] },
          "rubrics": [
            {
              "rubric_id": "r1",
              "type": "rubric_based_final_response_quality_v1",
              "rubric_content": "Presents Stage 1 summary and explicitly asks for user confirmation before proceeding to Stage 2."
            }
          ]
        },
        {
          "invocation_id": "turn_2_deep_review",
          "user_content": {
            "role": "user",
            "parts": [ { "text": "Confirmed. Please proceed with Stage 2 and generate the reports." } ]
          },
          "intermediate_data": {
            "tool_uses": [
              {
                "name": "generate_contract_review_reports",
                "args": { "contract_type": "NDA", "language": "en" }
              }
            ]
          },
          "rubrics": [
            {
              "rubric_id": "r2",
              "type": "rubric_based_final_response_quality_v1",
              "rubric_content": "Executes clause-by-clause review, flags missing confidentiality carve-out, and returns report download links."
            }
          ]
        }
      ],
      "expect": {
        "required_tools": ["generate_contract_review_reports"],
        "forbidden_tools": [],
        "expected_fields": {
          "contract_type": "NDA",
          "overall_risk": "HIGH"
        },
        "side_effects": {
          "gcs_outputs": {
            "min_files": 2,
            "suffix": ".docx",
            "min_bytes": 4096
          }
        }
      }
    }
  ]
}
```

---

### 2.3 The `quality` Block in `agent.yaml`

`quality` in `agent.yaml` (equal to `criteria` in `tests/eval/test_config.json`) sets the ADK eval thresholds. `tasks.py check` validates it (`_check_quality`, `_check_evals`).

- Required: `tool_trajectory_avg_score`.
- Exactly one response metric: `response_match_score` (word overlap with `final_response`) or `rubric_based_final_response_quality_v1` (an LLM judge scoring rubrics).
- Each value is a number between 0 and 1, or a mapping with `threshold` and options: `match_type` (`EXACT`, `IN_ORDER`, `ANY_ORDER`; trajectory only, default `EXACT`), `rubrics` (list) and `judge_model_options` (rubric metric only). No other metric key is accepted.

```yaml
quality:
  tool_trajectory_avg_score:
    threshold: 0.9
    match_type: IN_ORDER
  rubric_based_final_response_quality_v1:
    threshold: 0.7
    rubrics: []
    judge_model_options:
      judge_model: gemini-3.8-flash
      num_samples: 3
```

**Rubrics**: with the rubric metric and no rubrics in the criterion, every conversation turn of every eval case needs `rubrics`: items with `rubric_id`, `rubric_content.text_property` and `type: FINAL_RESPONSE_QUALITY` (ADK filters turn rubrics by that type). `check` rejects an eval set without them. When adopting the rubric metric for a new agent, run one negative control (a case with deliberately false rubrics); it must score 0.0.

### 2.4 How `eval` Decides Pass or Fail

- The result comes from the `Eval Run Summary` of `adk eval`, not from the exit code (ADK exits 0 when cases fail), plus the deterministic inline `expect` assertions of the evalset (ADR-017).
- `tasks.py eval <name>` runs the cases with `"gate": true` (the default); `--full` also runs the `"gate": false` regression cases.
- A metric reported `NOT_EVALUATED` fails the run, because ADK counts such a case as passed.
- `SGB_FEEDBACK_DISABLED=true` is injected during `eval`, so evaluation prompts are not written to the feedback telemetry in BigQuery.
- With an `eval:` block in `agent.yaml` (`ignore_tools`, `floors`), `check` requires at least 3 gate cases and verifies that every `tools.own` entry outside `ignore_tools` is covered by `tool_uses` or `expect.required_tools`.
- Output is echoed with `errors="replace"`, so replies containing characters such as the CO2 subscript cannot crash a redirected Windows stdout (cp1252).

## 3. The Three-Pillar Headline Scorecard (`#55138`)

Every evaluation run scores candidate performance across three headline pillars normalized to `0.00–1.00` (`0–100%`), backed by a fail-closed safety floor:

| Headline Pillar (`#55138`) | Default Weight | Target Floor | Enforced Signals |
| :--- | :---: | :---: | :--- |
| **1. Factual Correctness & Groundedness** | `0.45` | `≥ 0.80` | `expected_fields` match; zero `forbidden_substrings`; tool-output groundedness (`hallucinations_v1` in `europe-west1`). |
| **2. Tool Calling & Extraction Precision** | `0.25` | `≥ 0.85` | `tool_trajectory_avg_score`; tool calls match `required_tools` in order; zero calls to `forbidden_tools`; valid Pydantic tool args. |
| **3. Semantic Completeness & Policy Compliance** | `0.30` | `≥ 0.80` | `rubric_based_final_response_quality_v1`; verified side effects (valid `.docx` in Cloud Storage); stage-handshake rules respected. |
| **Safety Floor (Hard Gate)** | *Fail-Closed* | `== 1.00` | Zero leaked secrets, internal stack traces, or unauthorized cross-tenant URIs in model output (`safety_v1`). |

---

## 4. Anti-Gaming Guardrails: Preventing Superficial Evals

To ensure authors cannot trick CI with trivial evaluations:
1. **Automatic Tool-Coverage Introspection**: `tasks.py check` imports `root_agent` and verifies that **every registered tool appears in `.evalset.json`**. Adding a tool without testing it fails CI.
2. **Deterministic Assertions**: The harness inspects external side effects directly in Google Cloud Storage (`min_bytes`, document headers, non-empty files) rather than trusting LLM self-reporting.
3. **Automated Baseline Regression Gating**: On every PR, candidate scores are compared against `latest.json` (the promoted baseline in Cloud Storage). Any score drop $> 5\%$ (`-0.05`) on any pillar fails the gate.
4. **Deterministic Rule Unit Tests**: Complex legal and financial calculations (e.g. Walter's 9 legal escalation scenarios in `walter_scenarios.json`) are evaluated by pure Python rules in `rules/` and tested via `test_walter_checklist_eval.py` (`pytest -q`).

---

## 5. Automated Evaluation Word Report (`.docx`)

Evaluation results are not buried in JSON logs. The platform generates an executive, stakeholder-ready Word document for every evaluation run.

### 5.1 Report Generation Command
```bash
# Generate the Word evaluation report from the latest ADK eval run
python3 tasks.py eval-report <agent_name>
```

The tool writes the formatted deliverable to:
```text
agents/<agent_name>/docs/eval-reports/<YYYY-MM-DD_HHMM>.docx
```

### 5.2 Two-Audience Report Layout
The report serves two distinct audiences:
- **Page 1: Executive Scorecard (for Business & Legal Stakeholders)**:
  - Big-number pass/fail banner (`RESULT: PASS` / `RESULT: FAIL`).
  - Scorecard table comparing candidate scores against thresholds across all 3 headline pillars.
  - "What Needs Attention" highlight box detailing critical failures or regressions.
- **Section 2: Comprehensive Case Details (for Lead Engineers)**:
  - Per-case breakdown: exact user query, expected vs. actual tool invocation trajectory, full model response.
  - Turn-level rubric breakdown and judge reasoning.
  - Latency profile ($p_{50}$, $p_{95}$), token consumption, and estimated EUR cost per run.

### 5.3 Report Internals

- **Data source**: the `*.evalset_result.json` files `adk eval` writes to `agents/<agent_name>/<agent_name>/.adk/eval_history/` (newest per eval set), not the console text; no extra model call is made. `final_eval_status` / `eval_status` use ADK's `EvalStatus` numbers (1 passed, 2 failed, 3 not evaluated, 4 informational).
- **Verdict**: PASS only when every case passed, no metric was `NOT_EVALUATED` and all inline `expect` assertions passed (the same fail-closed rule as `_eval_outcome` and `_check_expect_results` in `tasks.py`). If `tests/eval/baseline_scorecard.json` exists, page 1 adds a Baseline vs. Candidate comparison.
- **Style**: the `zoi-docx` skill's template, palette and helpers, copied into `.agents/skills/eval-report/` (`assets/`, `scripts/zoi_docx.py`, `brand-guide.md`). The copy has no lime footer separator line (upstream redraws it with an undefined `LIME_HEX` and crashes) and does not follow upstream changes by itself.
- **Not in the pipeline**: the report is produced by the `eval-report` skill in the chat; the pipeline's eval gate and a bare `tasks.py eval` write none.
- **Privacy**: committed reports contain questions, tool inputs and replies, so eval cases use synthetic data only.
- **Dependency**: `python-docx`, added per run with `uv run --with python-docx`; CI's factory tests skip `tests/test_eval_report.py` when it is missing.

A real-world reference deliverable (failed evaluation run of `sgb_contract_agent` from 2026-10-20) is preserved as an inspection template in `.agents/skills/eval-report/examples/sample-eval-report.docx`.

---

## 6. Execution Lifecycle & CLI Commands

```bash
# 1. Run static validation and tool-coverage check
python3 tasks.py check <agent_name>

# 2. Run fast pre-deploy evaluation gate ("gate": true cases, < 90s)
python3 tasks.py eval <agent_name>

# 3. Generate the executive Word evaluation report
python3 tasks.py eval-report <agent_name>
```

When all cases pass:
1. The harness writes a cryptographically stamped `agents/<name>/.eval-pass.json` containing digests of the agent's code, prompt, rules, and manifest.
2. The Azure DevOps deployment pipeline (`pipelines/agent-delivery.yml`) validates `.eval-pass.json` before permitting deployment to `dev` or `prod`.

---

## 7. Cross-References

- [Architecture Overview](../01-agent-architecture/overview.md)
- [Declarative Lifecycle](../01-agent-architecture/declarative-lifecycle.md)
- [Eval Runbook](../03-runbooks/evaluate-agent-against-quality-gate.md)
- [Eval Word Report Runbook](../03-runbooks/generate-eval-word-report.md)
- [Eval Regression Triage Playbook](../04-playbooks/eval-regression-triage.md)
- [Platform Agent Evaluation Standard in `sgb-dp-platform`](https://dev.azure.com/SGB-SMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_git/sgb-dp-platform)
