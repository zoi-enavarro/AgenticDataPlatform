---
title: "Triage evaluation regression"
type: playbook
status: active
owner_role: "Quality engineer"
generated: false
stale_after: "2027-02-15"
---

# Triage evaluation regression

## 1. When this playbook is active

**Use this playbook when:**
- An agent's automated evaluation (`tasks.py eval <agent_name>`) fails locally or in the Azure DevOps CI pipeline.
- `tool_trajectory_avg_score` drops below $0.85$ or `response_match_score` drops below $0.50$ (or configured threshold in `agent.yaml`).
- An agent feature branch is blocked from merging due to an invalid or missing `.eval-pass.json` gate stamp.

**Outcome when complete:**
The root cause of the regression (prompt drift, logic defect in Python rules, tool contract mismatch, or foundation model behavioral change) is isolated, repaired, and verified with a passing evaluation score and a fresh cryptographic pass stamp.

## 2. Governance rules this playbook satisfies

| Governance rule | What the rule requires | How this playbook satisfies it | Standard / control |
| :--- | :--- | :--- | :--- |
| **Mandatory evaluation gate** | No agent code may be deployed to development or production without passing automated golden dataset evaluations. | Blocks PR merge and deployment until empirical eval scores satisfy threshold bars. | `ISO/IEC 42001 A.6.2`<br>`EU AI Act Art. 14` |
| **Deterministic evaluation reproducibility** | Evaluation metrics and judge evaluations must be auditable and reproducible across pipeline runs. | Enforces versioned golden test sets (`cases.jsonl`) and generates cryptographic checksum stamps. | `ISO/IEC 42001 A.8.4` |
| **Human-in-the-loop escalation** | Unresolvable domain rule ambiguities must be escalated to the designated business process owner. | Step 3 routes functional ambiguities to the accountable business owner before code is changed. | `EU AI Act Art. 14(4)` |

## 3. Who is involved

| Role | Business responsibility and decision rights |
| :--- | :--- |
| Quality engineer | Triage lead. Responsible for inspecting eval results, identifying failing test cases, and verifying resolution. |
| Agent engineer | Implements code or prompt fixes in `rules/`, `prompt.py`, or `agent.yaml`. |
| Business process owner | Decides correct domain behavior when golden test case expectations conflict with business policy. |
| Release gatekeeper | Confirms evaluation pass and approves PR merge. |

## 4. Process flow

```mermaid
flowchart TD
    classDef owner fill:#004899,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef gate fill:#EB6209,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef eng fill:#007695,stroke:#004558,color:#FFFFFF,stroke-width:1.5px;

    subgraph Lane1["Quality Engineer"]
        direction LR
        s1["Step 1: Inspect failing cases"]:::eng --> s2["Step 2: Isolate failure category"]:::eng
    end

    subgraph Lane2["Agent Engineer & Business Owner"]
        direction LR
        s3["Step 3: Consult owner on policy"]:::owner --> s4["Step 4: Implement fix & test locally"]:::eng
    end

    subgraph Lane3["Release Gate"]
        direction LR
        s5["Step 5: Run full eval & verify stamp"]:::gate
    end

    Lane1 --> Lane2 --> Lane3

    style Lane1 fill:#F6F6F6,stroke:#007695,stroke-width:1.5px,color:#00316C
    style Lane2 fill:#F6F6F6,stroke:#004899,stroke-width:1.5px,color:#00316C
    style Lane3 fill:#F6F6F6,stroke:#EB6209,stroke-width:1.5px,color:#00316C
```

| # | Step | Who | Business decision / approval | Runbook |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Isolate failing test cases from `eval_results.json` | Quality engineer | Identify whether trajectory or output quality failed | [Evaluate agent against quality gate](../03-runbooks/evaluate-agent-against-quality-gate.md) |
| 2 | Diagnose root cause (prompt drift vs rule defect) | Agent engineer | Determine if prompt, tool schema, or rule code needs change | [Test agent locally in playground](../03-runbooks/test-agent-locally-in-playground.md) |
| 3 | Confirm domain policy expectation | Business process owner | Decide correct business interpretation if golden case was ambiguous | None (business alignment) |
| 4 | Implement fix and verify in playground | Agent engineer | Validate fix on isolated test case | [Test agent locally in playground](../03-runbooks/test-agent-locally-in-playground.md) |
| 5 | Execute full suite and generate pass stamp | Quality engineer | Verify all thresholds pass and stamp is generated | [Evaluate agent against quality gate](../03-runbooks/evaluate-agent-against-quality-gate.md) |

## 5. Escalation

- **Domain Policy Ambiguity**: If test case expectation contradicts SGB policy, escalate to the accountable Data Product Owner / Business Process Owner within 1 business day.
- **Foundation Model Behavioral Shift**: If a Google model update caused regression across multiple agents, escalate to Platform Lead and activate model pinning / fallback.
- **Evaluation Framework Bug**: If judge scoring behaves erratically, escalate to QA Release Lead.


## Governance Rules Satisfied

| Operational Triage Step | Enterprise Guardrail | Rationale |
|---|---|---|
| Verify endpoint locality | EU Data Residency | Ensures all triage traces and traffic remain inside europe-west1. |
| Audit credentials | Keyless WIF Authentication | Triage must use short-lived WIF credentials; static keys are prohibited. |
| Inspect permissions | Identity Access Equivalence | Service account and human triage roles share identical least-privilege boundary. |
| Quarantine assessment | Fail-Closed Authorization | Immediate isolation of degraded instances without compromising security posture. |
