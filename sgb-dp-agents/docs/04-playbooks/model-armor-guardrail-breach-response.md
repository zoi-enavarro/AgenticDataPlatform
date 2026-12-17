---
title: "Respond to Model Armor guardrail breach"
type: playbook
status: active
owner_role: "Security engineer"
generated: false
stale_after: "2027-02-15"
---

# Respond to Model Armor guardrail breach

## 1. When this playbook is active

**Use this playbook when:**
- Vertex AI Model Armor or Google Cloud Safety Filters log a severity `WARNING` or `ERROR` event.
- An agent response is blocked with `SAFETY_VIOLATION`, `BLOCKED_PROMPT`, or prompt injection warning.
- A user attempts jailbreaking, system prompt extraction, or unauthorized cross-company document access.

**Outcome when complete:**
The threat vector is classified, the user session is audited, input sanitization and system prompt boundaries are reinforced, and audit logs are submitted to Infosec without data leakage.

## 2. Governance rules this playbook satisfies

| Governance rule | What the rule requires | How this playbook satisfies it | Standard / control |
| :--- | :--- | :--- | :--- |
| **Zero data exfiltration** | Agents must never leak system prompts, internal infrastructure details, or unredacted confidential data. | Enforces strict input validation and adversarial prompt rejection boundaries. | `ISO/IEC 27001 A.8.12`<br>`EU AI Act Art. 15` |
| **Universal access equivalence** | Agents invoking backend databases must strictly inherit the calling user's OAuth delegation and RLS rules. | Enforces dual-path delegation so compromised prompts cannot access unauthorized rows. | `ISO/IEC 27001 A.5.15`<br>`Dual-Path Auth Standard` |
| **Security incident reporting** | High-severity security events must be reported to corporate Infosec within 2 hours. | Defines mandatory escalation routes to the SGB-SMIT Information Security Officer. | `ISO/IEC 27001 A.5.24`<br>`NIS2 Directive Art. 23` |

## 3. Who is involved

| Role | Business responsibility and decision rights |
| :--- | :--- |
| Security engineer | Incident response lead. Audits audit logs, inspects token scopes, and isolates offending sessions. |
| Agent engineer | Updates prompt hardening rules and creates adversarial evaluation test cases. |
| Infosec | SGB Corporate Information Security. Evaluates threat severity and decides whether user suspension is required. |

## 4. Process flow

```mermaid
flowchart TD
    classDef owner fill:#004899,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef gate fill:#EB6209,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef eng fill:#007695,stroke:#004558,color:#FFFFFF,stroke-width:1.5px;

    subgraph Lane1["Security Engineer"]
        direction LR
        s1["Step 1: Extract audit logs & session"]:::eng --> s2["Step 2: Verify RLS & delegation"]:::eng
    end

    subgraph Lane2["Agent Engineer"]
        direction LR
        s3["Step 3: Harden system prompt"]:::eng --> s4["Step 4: Add adversarial eval case"]:::eng
    end

    subgraph Lane3["Infosec Governance"]
        direction LR
        s5["Step 5: File incident report & sign-off"]:::owner
    end

    Lane1 --> Lane2 --> Lane3

    style Lane1 fill:#F6F6F6,stroke:#007695,stroke-width:1.5px,color:#00316C
    style Lane2 fill:#F6F6F6,stroke:#004899,stroke-width:1.5px,color:#00316C
    style Lane3 fill:#F6F6F6,stroke:#EB6209,stroke-width:1.5px,color:#00316C
```

| # | Step | Who | Business decision / approval | Runbook |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Extract session audit logs and identify threat actor | Security engineer | Classify event (jailbreak vs PII leak vs injection) | [Troubleshoot agent runtime failure](../03-runbooks/troubleshoot-agent-runtime-failure.md) |
| 2 | Verify row-level security and token delegation | Security engineer | Confirm that BigQuery rejected cross-company access | [Troubleshoot agent runtime failure](../03-runbooks/troubleshoot-agent-runtime-failure.md) |
| 3 | Harden prompt instructions against adversarial vectors | Agent engineer | Add explicit negative constraints in prompt | [Test agent locally in playground](../03-runbooks/test-agent-locally-in-playground.md) |
| 4 | Add adversarial attack vector to golden dataset | Agent engineer | Ensure automated evaluation verifies defense | [Evaluate agent against quality gate](../03-runbooks/evaluate-agent-against-quality-gate.md) |
| 5 | Submit incident review to Corporate Infosec | Security engineer | Formal sign-off by Infosec lead | None (governance reporting) |

## 5. Escalation

- **High-Severity Security Incident**: If customer PII, trade secrets, or cross-company records were exposed, notify SGB Infosec and Data Protection Officer within 2 hours.
- **Persistent Jailbreak Vulnerability**: If foundation model continues to bypass guardrails, temporarily disable public listing in Gemini Enterprise.


## Governance Rules Satisfied

| Operational Triage Step | Enterprise Guardrail | Rationale |
|---|---|---|
| Verify endpoint locality | EU Data Residency | Ensures all triage traces and traffic remain inside europe-west1. |
| Audit credentials | Keyless WIF Authentication | Triage must use short-lived WIF credentials; static keys are prohibited. |
| Inspect permissions | Identity Access Equivalence | Service account and human triage roles share identical least-privilege boundary. |
| Quarantine assessment | Fail-Closed Authorization | Immediate isolation of degraded instances without compromising security posture. |
