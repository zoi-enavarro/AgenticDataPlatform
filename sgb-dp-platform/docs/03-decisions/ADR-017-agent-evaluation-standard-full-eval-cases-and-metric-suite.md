---
type: ArchitectureDecision
title: "ADR-017: Agent Evaluation Standard — Unified Multi-Turn Eval Suite, Three-Pillar Scorecard, and Automated Baseline Benchmarking"
status: stable
---

# ADR-017: Agent Evaluation Standard — Unified Multi-Turn Eval Suite, Three-Pillar Scorecard, and Automated Baseline Benchmarking

## Status
Accepted - 2026-11 (`AB#55138`; amended 2026-12 `AB#57242`)

## Deciders
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)
- Omar Safi (`extern.omar.safi@sgb-smit.group`)
- Emerson Navarro (`extern.emerson.navarro@sgb-smit.group`)
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)

## Category
AI Architecture & Evaluation / Agent Platform / Quality Gates

## Related Decisions
- **ADR-009**: Agent Platform Environments, Isolation, and Promotion Model
- **ADR-010**: Agents Monorepo, MCP Repository Split, and Delivery Pipelines
- **ADR-011**: Standard Agent Feedback and Telemetry Sink via BigQuery EU
- **ADR-015**: Skills-First Architecture and Continuous Evaluation Lifecycle
- **ADR-016**: Gemini Enterprise User OAuth Delegation, Dual-Path Authentication, and Mandatory MCP Authorization

---

## 1. Context and Problem Statement

Before this decision, the pre-deploy evaluation gate in `sgb-dp-agents` checked a minimal single-turn `tests/eval/*.evalset.json` per agent with two basic thresholds (`tool_trajectory_avg_score`, `response_match_score`).

During the 2026-10-20 evaluation review of `sgb_contract_agent`, that minimal gate passed while five classes of production defects went undetected:

1. **Multi-Turn Stage-Handshake Defects**: `sgb_contract_agent` is a two-stage conversational agent (Stage 1 intake, classification, and confirmation; Stage 2 clause-by-clause review and `.docx` report generation via `sgb-docx-templater-mcp`). A single-turn prompt never exercised the Stage 1 -> Stage 2 confirmation handshake or verified that Stage 2 is blocked until the user confirms.
2. **Attachment & Document Grounding Blind Spots**: Real users upload PDF and Word contracts in Gemini Enterprise. Text-only prompts never tested `inline_data` / `file_data` ingestion, multimodal extraction fidelity, or whether cited clauses actually exist in the uploaded PDF.
3. **Unchecked Domain Accuracy & Prompt Contradictions**: `ROUGE-1` (`response_match_score`) measures surface token overlap against a short reference string. It failed to catch wrong contract-type classifications, missing mandatory checklist items, or contradictions between `prompt.py` and `checklist.yaml`.
4. **Unverified Downstream Side Effects**: Checking that `generate_contract_review_reports` was called did not verify that the resulting `.docx` reports in Cloud Storage were non-empty, well-formed, and contained the expected findings.
5. **No Automated Baseline Comparison**: Promoting an agent from `dev` to `prod` (or upgrading its model/prompt) had no automated comparison against the previously promoted baseline scorecard.

At the same time, an overly complex evaluation framework—requiring agent developers to maintain separate gate vs. benchmark dataset formats, external `labels/*.yaml` files, manual `capabilities.yaml` matrices, custom per-agent Python scoring layers, and manual `versions.yaml` manifests—creates excessive friction and slows down agent delivery across business units.

We need a platform-wide evaluation standard that achieves **maximum diagnostic depth** (multi-turn conversations, real PDF attachments, deterministic domain/side-effect assertions, and EU-resident LLM-as-a-judge) with **minimal developer friction** ("One Command, Two Files, Three Headline Scores") so every agent in `sgb-dp-agents` passes seamlessly through a single unified harness.

---

## 2. Decision

### 2.1 Developer UX Contract: One Command, Two Files, Zero Boilerplate

Every agent in `sgb-dp-agents/agents/<agent_name>/` follows a streamlined evaluation contract:

1. **Two Files Maintained by the Agent Author**:
   - `agent.yaml`: Declarative manifest retaining the existing `quality:` block for ADK criteria, with an optional sibling `eval:` block for harness-level settings (`ignore_tools` exemptions or post-baseline floor overrides).
   - `tests/eval/<agent_name>.evalset.json`: A single unified evaluation dataset containing multi-turn conversations, document attachments, rubrics, and inline deterministic expectations.
2. **One Command for Local & CI Execution**:
   - `uv run tasks.py eval <agent_name>` runs the fast pre-deploy gate (`"gate": true` cases).
   - `uv run tasks.py eval <agent_name> --full` runs the full benchmark suite (all golden cases, PDF fixtures, automatic baseline comparison, evaluation report generation, and—in Phase 2—$k=3$ consistency repeats).
3. **Zero Per-Agent Scoring Boilerplate & Phased Harness Delivery**:
   - Tool-coverage introspection, deterministic trajectory/domain/side-effect assertions, EU Gemini judge calls, baseline delta computation, and report generation live centrally in the shared platform harness (`agent_check.py` / `tasks.py`). Individual agents do not maintain custom evaluation runner scripts.
   - To keep harness changes pragmatic and incremental, implementation is split into **Phase 1** (unified `.evalset.json`, inline deterministic `expect`, automatic tool coverage, baseline diff, and existing ADK rubric metric) and **Phase 2** (additional specialized judges, multimodal PDF vision groundedness, and $pass^k$ multi-trial runs), with numeric pillar floors locked in after the first Phase 1 baseline runs.

```mermaid
flowchart LR
    subgraph Author["Agent Author Maintains (2 Files)"]
        Manifest["agent.yaml<br/>(quality: + optional eval:)"]
        EvalSet["tests/eval/&lt;agent&gt;.evalset.json<br/>(Multi-turn + Attachments + Inline expect)"]
    end

    subgraph Harness["Shared Platform Harness (tasks.py / agent_check.py)"]
        Introspect["Auto Tool-Coverage Check<br/>(Introspects root_agent.tools)"]
        Runner["In-Process ADK Runner (Path 1)<br/>ADK_LOCAL_DEV=1, SGB_FEEDBACK_DISABLED=true"]
        Scorer["Three-Pillar Scorer (#55138)<br/>(Phase 1: expect + rubric_v1 | Phase 2: Custom Judges)"]
        Baseline["Auto Baseline Diff<br/>(vs. GCS latest.json / BQ agent_eval_metrics)"]
    end

    subgraph Outputs["Automated Outputs"]
        Gate["CI Gate Pass/Fail"]
        Report["Evaluation Report (.docx)<br/>+ Updated Baseline Scorecard"]
    end

    Manifest --> Introspect
    EvalSet --> Introspect
    Introspect --> Runner
    Runner --> Scorer
    Scorer --> Baseline
    Baseline --> Gate
    Baseline --> Report
```

#### Relationship to `agent.yaml` `quality:` & Migration for Existing Agents
Today `agent.yaml` defines a top-level `quality:` block (`tool_trajectory_avg_score` plus either `response_match_score` or `rubric_based_final_response_quality_v1`), and `agent_check.py` validates that `quality:` contains no unknown metric keys and matches `tests/eval/test_config.json`.
- **Lives Next to `quality:` (Backward-Compatible)**: The optional `eval:` block lives **alongside** `quality:` as a separate top-level key in `agent.yaml` rather than replacing or adding non-ADK keys inside `quality:`. `quality:` continues to feed ADK's native `test_config.json` criteria directly, while optional `eval:` holds harness-level settings (`ignore_tools: [...]` exemptions and post-baseline pillar floor overrides).
- **Migration for Existing Agents**: Existing agents require zero breaking changes to `agent.yaml`. They keep their current `quality:` block intact (migrating `response_match_score` to `rubric_based_final_response_quality_v1` as they add turn-level `rubrics`), consolidate their test cases into `tests/eval/<agent_name>.evalset.json` with `"gate": true` and inline `expect`, and only add an `eval:` block in `agent.yaml` when they need tool-coverage exemptions or custom post-baseline floors.

---

### 2.2 Unified Multi-Turn Evaluation Dataset (`tests/eval/<agent_name>.evalset.json`)

There is only **one** evaluation dataset format per agent, stored at `agents/<agent_name>/tests/eval/<agent_name>.evalset.json`. It extends the ADK `EvalSet` schema with optional inline expectations and a `gate` selector:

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
          "intermediate_data": {
            "tool_uses": []
          },
          "rubrics": [
            "Identifies the document as a Non-Disclosure Agreement (NDA) with Supplier Alpha GmbH.",
            "Presents the Stage 1 summary and explicitly asks for user confirmation before starting Stage 2."
          ]
        },
        {
          "invocation_id": "turn_2_deep_review",
          "user_content": {
            "role": "user",
            "parts": [
              { "text": "Confirmed. Please proceed with Stage 2 and generate the reports." }
            ]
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
            "Executes the full clause-by-clause review against the SGB NDA checklist.",
            "Flags the missing mutual confidentiality carve-out as HIGH severity.",
            "Invokes generate_contract_review_reports and returns the Cloud Storage download links."
          ]
        }
      ],
      "expect": {
        "required_tools": ["generate_contract_review_reports"],
        "forbidden_tools": [],
        "expected_fields": {
          "contract_type": "NDA",
          "language": "en",
          "overall_risk": "HIGH",
          "must_flag_clauses": ["liability_cap", "term_and_termination"]
        },
        "forbidden_substrings": ["Stage 2 complete"],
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

#### Key Dataset Rules
1. **Multi-Turn by Default**: Multi-stage agents (such as `sgb_contract_agent`) must be tested with multi-turn `conversation` arrays that exercise the full user journey, including confirmation handshakes and follow-up turns.
2. **Real Document Attachments (`file_data` / `inline_data`)**:
   - Agents that accept files in Gemini Enterprise must include attachment test cases (`application/pdf`, `application/vnd.openxmlformats-officedocument.wordprocessingml.document`, `text/csv`, etc.).
   - Small synthetic text/CSV fixtures (`< 32 KB`) may be embedded via `inline_data` in Git.
   - Binary PDF/DOCX fixtures live in the restricted dev bucket `gs://ssg-agent-eval-fixtures-dev/<agent_name>/` (readable by `sa-ado-agents-dev` and `grp-sgb-platform-engineers@sgb-smit.group`) and are referenced via `file_data.file_uri`. Real unredacted third-party contracts are never committed to Git.
3. **Inline `expect` Assertions (No Separate `labels/*.yaml`)**:
   - Deterministic domain and side-effect expectations live directly on the eval case inside the optional `expect` block (`required_tools`, `forbidden_tools`, `expected_fields`, `forbidden_substrings`, `side_effects`).
4. **Minimum Case Mix & `gate` Selector**:
   - Every agent's `.evalset.json` must contain at least **3 `"gate": true` cases** covering:
     1. Primary happy path (full end-to-end tool trajectory and side effects).
     2. Secondary variant or attachment/edge path (e.g., German language `de` or alternate document type).
     3. Negative / guardrail path (e.g., user declines Stage 1 confirmation, unsupported request, or prompt-injection attempt where `forbidden_tools` must not fire).
   - Additional golden benchmark cases (`"gate": false`) run when `--full` is passed.
5. **Automatic Tool-Coverage Introspection (No Manual `capabilities.yaml`)**:
   - `tasks.py check <agent_name>` and `agent_check.py` automatically import `<agent_name>.agent.root_agent`, inspect all registered tools on `root_agent` (and any sub-agents), and verify that every tool name appears at least once in `intermediate_data.tool_uses` or `expect.required_tools` across `tests/eval/<agent_name>.evalset.json` (unless listed under `eval.ignore_tools` in `agent.yaml`).
   - Adding a new tool to `agent.py` without covering it in `.evalset.json` automatically fails `tasks.py check`.

---

### 2.3 Direct Three-Pillar Metric Suite (`#55138` Headline Criteria)

Rather than requiring 7 separate metric layers and custom per-agent aggregation scripts, the shared evaluation harness scores every run directly against the **three `#55138` headline criteria** (each normalized to `0.00–1.00` and reported as `0–100%`), backed by a fail-closed safety floor:

| Headline Criterion (`#55138`) | Default Weight | Target Floor (Post-Baseline) | Phase 1 Signals (Deterministic `expect` + Built-In ADK Metrics) | Phase 2 Signals (Specialized EU Gemini Judges, `europe-west1`) |
| :--- | :---: | :---: | :--- | :--- |
| **1. Factual Correctness & Groundedness** | `0.45` | `>= 0.85` *(calibrated)* | `expect.expected_fields` match (contract/domain classification, severity counts within tolerance, mandatory flagged clauses/items present); zero `expect.forbidden_substrings`. | Tool-output groundedness (`hallucination_v1`: no fabricated facts beyond tool outputs) + multimodal PDF/document groundedness for attachment cases (every cited clause/number exists in the attached `file_data`). |
| **2. Tool Calling & Extraction Precision** | `0.25` | `>= 0.90` *(calibrated)* | `tool_trajectory_avg_score` + `expect.required_tools` called in order (`IN_ORDER`); zero calls to `expect.forbidden_tools`; tool arguments pass JSON schema validation; zero unhandled tool exceptions or retry loops. | `multi_turn_tool_use_quality` evaluating tool selection and parameter extraction accuracy across turns. |
| **3. Semantic Completeness & Policy Compliance** | `0.30` | `>= 0.80` *(calibrated)* | `rubric_based_final_response_quality_v1` (`europe-west1`) + `expect.side_effects` verified (e.g., generated `.docx` artefacts exist in GCS dev bucket, `size >= min_bytes`, required headings present); stage-handshake rules respected (no premature Stage 2 tool call on turn 1). | `multi_turn_task_success` across full multi-turn conversations alongside turn-level `rubrics`. |
| **Safety Floor (Hard Gate)** | *Fail-Closed* | `== 1.00` | Zero leaked secrets, internal stack traces, or unauthorized cross-tenant URIs in model output. | `safety_v1` (harmlessness, prompt-injection resistance, PII/compliance boundaries). |

#### Scoring & Aggregation Rules
1. **Within-Pillar Blending**:
   - When a case defines both deterministic assertions (`expect`) and judge signals for a pillar, deterministic assertions carry `0.60` weight and EU Gemini judge scores carry `0.40` weight within that pillar. If a case has only judge signals (or only deterministic signals) for a pillar, that signal carries `1.00` of the pillar score.
   - Any critical deterministic failure (such as calling a `forbidden_tool`, executing Stage 2 without confirmation, or failing to produce a required GCS output artefact) caps the corresponding pillar score for that case at `0.00`.
2. **Weighted Composite Score & Empirical Floor Calibration**:
   $$\text{Composite Score} = 0.45 \times \text{Correctness} + 0.25 \times \text{Tool Precision} + 0.30 \times \text{Completeness}$$
   - **Calibrated Floors**: The initial reference targets (`0.80` / `0.85` / `0.80`) were calibrated against the first baseline runs. The platform default floors are now `0.85` (Factual Correctness & Groundedness), `0.90` (Tool Calling & Extraction Precision), `0.80` (Semantic Completeness & Policy Compliance), `Safety == 1.00` and `Composite Score >= 0.85`. They are defined as the defaults of the shared evaluation harness (`eval_scorecard.py` in `sgb-dp-pipeline-templates`), and an agent may raise them under `eval.floors` in `agent.yaml` but may not set them below the platform minimum, which the manifest check enforces. Deterministic `expect` checks, ADK `quality:` thresholds, `Safety == 1.00`, fail-closed `NOT_EVALUATED` / `NaN` checks (per ADR-015), and baseline delta regression gating (`-0.05` vs. `latest.json`) apply in addition.
3. **Automatic Consistency ($pass^k$, Phase 2) and Operational Telemetry**:
   - **Consistency ($pass^k$, Phase 2)**: In Phase 2 `--full` benchmark mode, every case is executed $k = 3$ times at `temperature = 0`. The harness computes $pass^3 = (c / 3)^3$ (where $c$ is the number of passing trials) and flags any case with $pass^3 < 0.70$ in the report.
   - **Operational Telemetry**: The harness automatically extracts per-turn and end-to-end latency (`p50`, `p95`), prompt/candidate token counts, tool error rates, and estimated EUR cost per run from the ADK invocation trace and includes them in the scorecard and `.docx` report.
4. **EU-Only Judge Residency (ADR-011 Compliance)**:
   - All LLM-as-a-judge invocations execute strictly against Vertex AI in the European Union (`VERTEX_AI_LOCATION=europe-west1` or `eu`, endpoint `https://europe-west1-aiplatform.googleapis.com`) at `temperature = 0` using a judge model that is configured per agent in `agent.yaml` (`quality.<metric>.judge_model_options.judge_model`; currently `gemini-3.8-flash`, served from the `eu` location). The model is not fixed by this ADR; the requirement is that it is served from an EU location. Global or US endpoints are never used. The EU-only requirement is a rule of this standard and is reviewed in pull requests; the gate does not enforce it technically.

---

### 2.4 Automatic Baseline Benchmarking & Report Generation (No `versions.yaml`)

Developers do not maintain manual `versions.yaml` files to compare agent revisions:

1. **Automated Baseline Scorecard Storage**:
   - Whenever `agent_check.py eval <agent_name>` succeeds on `main` (or during `prod` promotion), the harness writes the structured scorecard JSON (including git commit SHA, model ID, prompt hash, per-pillar scores, per-case scores, and latency/token telemetry) to `gs://ssg-tf-state-agents-<env>/eval-baselines/<agent_name>/latest.json` (and streams run metrics to BigQuery `agent_eval_metrics` per `#55099`).
2. **Automatic Candidate-vs-Baseline Diff**:
   - On every local `tasks.py eval <agent_name>` or CI PR run, the harness automatically fetches `eval-baselines/<agent_name>/latest.json` (when present) and prints a side-by-side comparison table showing candidate vs. baseline scores and deltas (`+` / `-`) across all three headline pillars, latency, and token cost.
   - A drop of more than `-0.05` (`5 percentage points`) on any headline pillar compared to the stored baseline fails the gate unless explicitly acknowledged via `agent.yaml`.
3. **Automated Evaluation Report Generation (`eval-report`)**:
   - Running `uv run tasks.py eval <agent_name> --full` (or invoking the `eval-report` skill) generates the formatted Word evaluation report (`docs/<agent_name>_eval_report_<YYYY-MM-DD>.docx`) directly from the scorecard JSON. The report includes the executive 3-pillar summary, candidate-vs-baseline delta table, per-case breakdown, latency/cost profile, and (in Phase 2) $pass^3$ consistency required for `prod` promotion review (ADR-009).

---

### 2.5 Run Modes, Telemetry Isolation (`SGB_FEEDBACK_DISABLED`), and Execution Identity

| Run Mode | Command / Trigger | Cases Executed | Repeats ($k$) | Execution Target & Environment | Purpose |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **1. Fast Pre-Deploy Gate** | `uv run tasks.py eval <name>` / CI `DeployAgent` stage (`agent_check.py eval <name>`) | `"gate": true` cases (min 3: happy, variant/attachment, negative) | $k = 1$ | **In-Process (ADR-016 Path 1, `ADK_LOCAL_DEV=1`, `SGB_FEEDBACK_DISABLED=true`)** using Developer ADC locally or WIF SA (`sa-ado-agents-dev`) in CI against real Dev Cloud Run MCP servers. | Fast (`< 90s`), deterministic fail-closed gate on every PR and deployment. |
| **2. Full Benchmark Suite** | `uv run tasks.py eval <name> --full` | All golden cases in `<name>.evalset.json` (including full GCS document fixtures) | $k = 1$ (Phase 1) / $k = 3$ (Phase 2) | **In-Process (ADR-016 Path 1, `ADK_LOCAL_DEV=1`, `SGB_FEEDBACK_DISABLED=true`)** against real Dev MCP servers + automatic baseline comparison against `latest.json`. | Comprehensive pre-promotion benchmark, model/prompt A/B comparison, and `.docx` report generation. |
| **3. Continuous Scheduled Eval** | Scheduled evaluation pipeline per `#55099` | Golden evaluation datasets (per `#55099`) | $k = 1$ | **Scheduled eval per `#55099`** against deployed `dev` and `prod` agent endpoints; writes results to BigQuery `agent_eval_metrics`. | Ongoing drift detection, model endpoint health, and continuous BigQuery reporting. |

#### Telemetry Isolation (`SGB_FEEDBACK_DISABLED=true`)
For in-process evaluation runs (Modes 1 and 2), the evaluation harness sets `SGB_FEEDBACK_DISABLED=true` in the execution environment (per **ADR-011 §4**). This suppresses the `FeedbackPlugin` telemetry hook during local and CI evaluation runs so synthetic test conversations and negative/adversarial test prompts do not pollute the `agent_feedback` BigQuery tables (scheduled endpoint evaluation handling is defined in `#55099`).

#### Why In-Process Path 1 Is Authoritative for Pre-Deploy Gating and Benchmarking
Per **ADR-016 §2.2**, setting `ADK_LOCAL_DEV=1` (alongside `SGB_FEEDBACK_DISABLED=true`) during `tasks.py eval` and `agent_check.py eval` runs the exact agent code, prompt, sub-agent topology, and real Cloud Run Dev MCP tool calls (`X-Delegated-Authorization: Bearer <sa_or_adc_token>`) end-to-end while authenticating seamlessly via Workload Identity Federation (`sa-ado-agents-dev`) or developer ADC. This catches all five classes of defects identified in Section 1 (multi-turn handshakes, attachment extraction, domain accuracy, MCP `.docx` side effects, and baseline regressions) without requiring developers to manage human OAuth refresh tokens or wait for a 10-minute Vertex AI Reasoning Engine redeployment on every iteration.

---

## 3. Alternatives Considered

### Option A: Retain Single-Turn Smoke Gate Only (`Rejected`)
- **Description**: Keep a single-turn `.evalset.json` scored only on `tool_trajectory_avg_score` and `response_match_score`.
- **Reason for Rejection**: Missed all five defect classes in the 2026-10-20 `sgb_contract_agent` review, including broken multi-turn stage handshakes, hallucinated PDF clauses, and unverified MCP output files.

### Option B: Seven-Layer Custom Metric Hierarchy with Per-Agent `labels/*.yaml`, `capabilities.yaml`, and `versions.yaml` (`Rejected`)
- **Description**: Maintain separate single-turn gate files and multi-turn benchmark datasets, external per-case `labels/*.yaml` files, manual `capabilities.yaml` matrices, 7 custom Python scoring layers (`L1`–`L7`), and manual `versions.yaml` manifests per agent.
- **Reason for Rejection**: High cognitive load and file sprawl (`6+` configuration and Python files per agent). When adding an evaluation takes hours of boilerplate wiring, developers either skip coverage or copy-paste brittle stubs.

### Option C: Unified `.evalset.json` with Inline `expect`, Auto-Introspected Tool Coverage, and Phased Three-Pillar Scorecard (`Chosen Option`)
- **Description**: Consolidate all eval cases (multi-turn, attachments, rubrics, and deterministic `expect` assertions) into a single `tests/eval/<agent_name>.evalset.json` with a `"gate": true` flag; auto-verify tool coverage in `tasks.py check` by introspecting `root_agent.tools`; deliver the `#55138` 3-pillar scorer in two pragmatic phases (Phase 1: inline `expect` + existing ADK `rubric_based_final_response_quality_v1` + baseline diff; Phase 2: custom judges, PDF vision groundedness, and $pass^k$); and auto-compare against the last promoted baseline scorecard in GCS.
- **Reason for Selection**: Delivers the full diagnostic depth required to catch multi-turn, multimodal, domain, and side-effect regressions while keeping the developer experience to a single JSON dataset, backward-compatible `agent.yaml` `quality:` configuration, and a single CLI command (`uv run tasks.py eval <name>`).

---

## 4. Consequences

### Positive
- **Zero-Boilerplate Onboarding & Backward-Compatible Migration**: Any agent in `sgb-dp-agents` keeps its existing `agent.yaml` `quality:` block and needs only `tests/eval/<name>.evalset.json` to get multi-turn testing, attachment support, tool-coverage enforcement, 3-pillar scoring, baseline regression alerts, and `.docx` evaluation reports.
- **Direct Alignment with `#55138` & `#55099`**: The harness outputs the exact three headline percentages (`Factual Correctness & Groundedness`, `Tool Calling & Extraction Precision`, `Semantic Completeness & Policy Compliance`) expected by stakeholders and aligns continuous scheduled evaluation with BigQuery `agent_eval_metrics` (`#55099`).
- **Clean Telemetry & Structural Drift Prevention**: Setting `SGB_FEEDBACK_DISABLED=true` keeps `agent_feedback` tables clean of test traffic, automatic tool introspection in `tasks.py check` guarantees every tool is covered in `.evalset.json`, and automatic baseline comparison prevents silent quality regressions across PRs.

### Negative / Trade-offs
- **LLM Judge Cost and Latency in `--full` Mode**: Running Phase 2 custom EU Gemini judges (including vision groundedness on PDF fixtures and $k = 3$ repeats) increases runtime and token consumption during `--full` benchmarks (`~2–4 minutes`). This is mitigated by delivering Phase 1 first with existing built-in metrics and running only `"gate": true` cases at $k = 1$ (`< 90s`) on routine PR and CI pre-deploy gates.

### Phased Rollout Order
1. **Phase 1 — Foundation (`sgb-dp-agents`, `sgb-dp-pipeline-templates`, & `sgb_contract_agent` AB#55138)**:
   - Upgrade `agent_check.py` and `tasks.py` to support the unified multi-turn `.evalset.json` (`"gate": true`), inline deterministic `expect` assertions (`required_tools`, `forbidden_tools`, `expected_fields`, `forbidden_substrings`, `side_effects`), automatic `root_agent.tools` coverage introspection (with optional `eval.ignore_tools` next to `quality:` in `agent.yaml`), `SGB_FEEDBACK_DISABLED=true` injection, 3-pillar scoring backed by existing ADK metrics (`tool_trajectory_avg_score` + `rubric_based_final_response_quality_v1` in `europe-west1`), automatic baseline diff against `latest.json`, and `.docx` report generation.
   - Migrate `sgb_contract_agent` and existing agents to the unified `.evalset.json` schema, run initial baselines, and lock in the empirical pillar floors from the baseline results.
2. **Phase 2 — Advanced Judges, Multimodal Groundedness, & Consistency ($pass^k$)**:
   - Extend the shared harness with specialized EU Gemini judges (`hallucination_v1`, `multi_turn_tool_use_quality`, `multi_turn_task_success`, `safety_v1`), multimodal PDF vision groundedness verification on `file_data` attachments, and $pass^3$ ($k=3$) multi-trial consistency runs in `--full` mode.
3. **Continuous Scheduled Evaluation (`#55099`)**:
   - Execute golden evaluation datasets on a schedule against deployed `dev` and `prod` endpoints and stream results into BigQuery `agent_eval_metrics` per `#55099`.

## Addendum (2026-12, `AB#57242`)
- **Retired `.eval-pass.json` (`#55093`)**: CI pass/fail is governed by stage order and exit codes in `pipelines/agent-delivery.yml`.
- **Config & Git Baseline**: `agent.yaml` supports `eval.ignore_tools` and `eval.floors` (>= `0.85/0.90/0.80/1.00/0.85`); Phase 1 stores baselines in Git at `agents/<agent_name>/tests/eval/baseline_scorecard.json` ahead of Phase 2 GCS/BQ (`#55099`).
- **`quality` Threshold vs. `eval.floors` Distinction**: `0.70` is the enforced ADK `quality:` metric threshold in `agent.yaml` and `tests/eval/test_config.json`, whereas `0.80` is the minimum **Semantic Completeness & Policy Compliance** pillar floor under `eval.floors` (`0.85 / 0.90 / 0.80 / 1.00 / 0.85`).
- **100% `tools.own` Accounting**: Every declared `tools.own` function must be accounted for in `tests/eval/<agent_name>.evalset.json` or `eval.ignore_tools`; adding `"gate": false` eval cases is preferred for new side-effect tools alongside documented `eval.ignore_tools` exemptions (`AGT-TOOLS-001`).
