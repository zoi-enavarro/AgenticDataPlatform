---
title: "Respond to FastMCP circuit breaker incident"
type: playbook
status: active
owner_role: "Platform support engineer"
generated: false
stale_after: "2027-02-15"
---

# Respond to FastMCP circuit breaker incident

## 1. When this playbook is active

**Use this playbook when:**
- Cloud Monitoring triggers `FastMCP_Error_Rate_High` or `FastMCP_Latency_High`.
- Vertex AI Reasoning Engine logs report `ConnectTimeout`, `HTTP 502/503/504 Bad Gateway`, or `ConnectionResetError` connecting to Cloud Run MCP services.
- Business users in Gemini Enterprise receive service degradation warnings during tool invocation.

**Outcome when complete:**
The failing MCP microservice is diagnosed, degraded gracefully via circuit breaker fallbacks, restored to operational health, and verified with zero dropped user requests.

## 2. Governance rules this playbook satisfies

| Governance rule | What the rule requires | How this playbook satisfies it | Standard / control |
| :--- | :--- | :--- | :--- |
| **Graceful degradation** | Critical platform failures must degrade gracefully with human-intelligible notices rather than crashing sessions. | Engages circuit breakers to inform users and fall back to asynchronous queues. | `ISO/IEC 25010 Reliability`<br>`ISO/IEC 27001 A.8.14` |
| **Detached gateway security** | Agent runtimes must maintain network isolation and not bypass security checkpoints during outages. | Enforces detached gateway posture and prevents unauthorized network path alterations. | `ISO/IEC 27001 A.8.20`<br>`Detached Gateway Standard` |
| **Strict auditability** | All outages and circuit breaker activations must be logged with root-cause post-mortems. | Requires incident tracking in Azure Boards and formal post-mortem recording. | `ISO/IEC 27001 A.5.24` |

## 3. Who is involved

| Role | Business responsibility and decision rights |
| :--- | :--- |
| Platform support engineer | First responder. Inspects Cloud Run revisions, assesses error rates, and engages circuit breakers. |
| MCP platform engineer | Fixes underlying FastMCP service bug, updates container image, or restores upstream backend connectivity. |
| Lead platform architect | Approves emergency configuration changes, VPC routing adjustments, or infrastructure rollbacks. |

## 4. Process flow

```mermaid
flowchart TD
    classDef owner fill:#004899,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef gate fill:#EB6209,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef eng fill:#007695,stroke:#004558,color:#FFFFFF,stroke-width:1.5px;

    subgraph Lane1["Platform Support Engineer"]
        direction LR
        s1["Step 1: Detect alert & inspect logs"]:::eng --> s2["Step 2: Engage circuit breaker"]:::gate
    end

    subgraph Lane2["MCP Platform Engineer"]
        direction LR
        s3["Step 3: Diagnose & remediate Cloud Run"]:::eng --> s4["Step 4: Rollback revision or hotfix"]:::eng
    end

    subgraph Lane3["Verification"]
        direction LR
        s5["Step 5: Test health & restore traffic"]:::owner
    end

    Lane1 --> Lane2 --> Lane3

    style Lane1 fill:#F6F6F6,stroke:#007695,stroke-width:1.5px,color:#00316C
    style Lane2 fill:#F6F6F6,stroke:#004899,stroke-width:1.5px,color:#00316C
    style Lane3 fill:#F6F6F6,stroke:#EB6209,stroke-width:1.5px,color:#00316C
```

| # | Step | Who | Business decision / approval | Runbook |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Isolate failing Cloud Run MCP service and error traces | Platform support engineer | Confirm whether error is cold-start, timeout, or crash | [Troubleshoot agent runtime failure](../03-runbooks/troubleshoot-agent-runtime-failure.md) |
| 2 | Engage circuit breaker in agent instructions | Platform support engineer | Authorize temporary fallback message to end users | None (declarative config) |
| 3 | Inspect revision logs and container exit codes | MCP platform engineer | Determine if bug is code error, secret expiration, or IAM | [Troubleshoot agent runtime failure](../03-runbooks/troubleshoot-agent-runtime-failure.md) |
| 4 | Deploy container fix or rollback Cloud Run revision | MCP platform engineer | Decide rollback vs forward fix | [Deploy and publish agent to Gemini Enterprise](../03-runbooks/deploy-and-publish-agent-to-gemini-enterprise.md) |
| 5 | Verify health probe and disengage circuit breaker | Lead platform architect | Approve full operational traffic restoration | [Test agent locally in playground](../03-runbooks/test-agent-locally-in-playground.md) |

## 5. Escalation

- **High Business Impact**: If document generation or SAP Datasphere connector is down for $>30$ minutes during business hours, escalate to Omar Safi and Emerson Navarro.
- **VPC / Network Outage**: If Cloud Interconnect or Serverless VPC Access connector fails, escalate to SGB Central IT Network Operations.


## Governance Rules Satisfied

| Operational Triage Step | Enterprise Guardrail | Rationale |
|---|---|---|
| Verify endpoint locality | EU Data Residency | Ensures all triage traces and traffic remain inside europe-west1. |
| Audit credentials | Keyless WIF Authentication | Triage must use short-lived WIF credentials; static keys are prohibited. |
| Inspect permissions | Identity Access Equivalence | Service account and human triage roles share identical least-privilege boundary. |
| Quarantine assessment | Fail-Closed Authorization | Immediate isolation of degraded instances without compromising security posture. |
