---
title: "Mitigate agent hallucination and ungrounded output"
type: playbook
status: active
owner_role: "Quality engineer"
generated: false
stale_after: "2027-02-15"
---

# Mitigate agent hallucination and ungrounded output

## 1. When this playbook is active

**Use this playbook when:**
- End users log negative feedback (`user_rating < 3` or negative commentary) in BigQuery `agent_feedback` telemetry.
- An agent makes unsupported factual assertions regarding contracts, pricing, warranty terms, or corporate guidelines.
- Evaluation metrics detect regression in `rubric_based_final_response_quality_v1` or hallucination detection checks.

**Outcome when complete:**
The root cause is isolated, deterministic calculations are moved to Python rules, prompt grounding constraints are reinforced, a new golden test case is added to `cases.jsonl`, and verified via evaluation.

## 2. Governance rules this playbook satisfies

| Governance rule | What the rule requires | How this playbook satisfies it | Standard / control |
| :--- | :--- | :--- | :--- |
| **Strict factuality and grounding** | AI agents must ground all factual claims in verified source documents or enterprise databases. | Prohibits ungrounded responses and requires citation of source document sections. | `EU AI Act Art. 13`<br>`ISO/IEC 42001 A.6.2` |
| **The model judges, code decides** | Quantitative calculations, dates, and currency arithmetic must never be computed in free-form LLM text. | Forces quantitative and boolean decisions into deterministic Python rules in `rules/`. | `Platform Rule 1`<br>`Deterministic Decision Standard` |
| **Golden regression tracking** | Every verified real-world hallucination incident must result in a permanent golden test case. | Mandates adding failing prompt and expected verdict to `tests/eval/cases.jsonl`. | `ISO/IEC 42001 A.8.4` |

## 3. Who is involved

| Role | Business responsibility and decision rights |
| :--- | :--- |
| Quality engineer | Telemetry investigator. Extracts session traces from BigQuery, isolates hallucinations, and drafts golden cases. |
| Agent engineer | Refactors prompt constraints, extracts math into Python rules, and verifies in playground. |
| Business process owner | Confirms factual ground truth for the disputed business or legal statement. |

## 4. Process flow

```mermaid
flowchart TD
    classDef owner fill:#004899,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef gate fill:#EB6209,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef eng fill:#007695,stroke:#004558,color:#FFFFFF,stroke-width:1.5px;

    subgraph Lane1["Quality Engineer"]
        direction LR
        s1["Step 1: Query telemetry & logs"]:::eng --> s2["Step 2: Isolate hallucination mechanism"]:::eng
    end

    subgraph Lane2["Agent Engineer"]
        direction LR
        s3["Step 3: Move logic to Python rules"]:::eng --> s4["Step 4: Add golden case & test locally"]:::eng
    end

    subgraph Lane3["Verification"]
        direction LR
        s5["Step 5: Run eval suite & gate check"]:::gate
    end

    Lane1 --> Lane2 --> Lane3

    style Lane1 fill:#F6F6F6,stroke:#007695,stroke-width:1.5px,color:#00316C
    style Lane2 fill:#F6F6F6,stroke:#004899,stroke-width:1.5px,color:#00316C
    style Lane3 fill:#F6F6F6,stroke:#EB6209,stroke-width:1.5px,color:#00316C
```

| # | Step | Who | Business decision / approval | Runbook |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Extract feedback and conversation turns from BigQuery | Quality engineer | Identify offending prompt, response, and tool payloads | [Troubleshoot agent runtime failure](../03-runbooks/troubleshoot-agent-runtime-failure.md) |
| 2 | Distinguish prompt ambiguity vs masked network error | Quality engineer | Confirm whether error was hallucinated due to dropped tool socket | [Troubleshoot agent runtime failure](../03-runbooks/troubleshoot-agent-runtime-failure.md) |
| 3 | Refactor instructions and enforce deterministic rules | Agent engineer | Enforce "the model judges, code decides" in `rules/` | [Test agent locally in playground](../03-runbooks/test-agent-locally-in-playground.md) |
| 4 | Add regression test case to golden dataset | Agent engineer | Lock in permanent regression test in `cases.jsonl` | [Test agent locally in playground](../03-runbooks/test-agent-locally-in-playground.md) |
| 5 | Run evaluation suite and verify gate stamp | Quality engineer | Prove regression resolved without breaking other cases | [Evaluate agent against quality gate](../03-runbooks/evaluate-agent-against-quality-gate.md) |

## 5. Escalation

- **High-Risk Contractual Hallucination**: If an agent provided misleading advice on an active commercial tender, notify SGB Group Legal (Bernhard Kühn) within 2 hours.
- **Systemic Model Drift**: If hallucination rate spikes across multiple agents following a Gemini model upgrade, initiate emergency model rollback to previous pinned version.


## Governance Rules Satisfied

| Operational Triage Step | Enterprise Guardrail | Rationale |
|---|---|---|
| Verify endpoint locality | EU Data Residency | Ensures all triage traces and traffic remain inside europe-west1. |
| Audit credentials | Keyless WIF Authentication | Triage must use short-lived WIF credentials; static keys are prohibited. |
| Inspect permissions | Identity Access Equivalence | Service account and human triage roles share identical least-privilege boundary. |
| Quarantine assessment | Fail-Closed Authorization | Immediate isolation of degraded instances without compromising security posture. |
