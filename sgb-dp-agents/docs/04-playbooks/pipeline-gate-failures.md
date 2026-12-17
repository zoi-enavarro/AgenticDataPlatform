---
title: "Resolve Azure DevOps pipeline gate failures"
type: playbook
status: active
owner_role: "Release engineer"
generated: false
stale_after: "2027-02-15"
---

# Resolve Azure DevOps pipeline gate failures

## 1. When this playbook is active

**Use this playbook when:**
- An Azure DevOps Pull Request validation pipeline fails on a PR targeting `main`.
- Automated checks fail at `check-skills`, `tasks.py check`, `pytest`, or multi-agent isolation gates.
- Workload Identity Federation (WIF) authentication between Azure DevOps and Google Cloud fails.

**Outcome when complete:**
The offending pipeline stage is diagnosed, corrected on the feature branch, pushed to Azure DevOps, and verified with all stages green.

## 2. Governance rules this playbook satisfies

| Governance rule | What the rule requires | How this playbook satisfies it | Standard / control |
| :--- | :--- | :--- | :--- |
| **Mandatory automated gate verification** | All Pull Requests must pass automated contract checks, linting, and tests prior to review. | Blocks manual bypass and requires green pipeline build before merge approval. | `ISO/IEC 27001 A.8.29`<br>`CI/CD Architecture Standard` |
| **One agent per branch isolation** | Feature branches must contain changes to exactly one agent to isolate blast radius and canary rollouts. | Detects and blocks multi-agent modifications in CI. | `Platform Architecture`<br>`One-Agent-Per-Branch Standard` |
| **Skill symlink** | `.claude/skills` must stay a relative symlink to `../.agents/skills`, so both tools read the same skills. | `check-skills` fails when it is a folder, a plain file or points elsewhere. | `Skill Parity Standard` |

## 3. Who is involved

| Role | Business responsibility and decision rights |
| :--- | :--- |
| Release engineer | Triage lead. Identifies failing pipeline stage, runs local reproduction, and verifies fix. |
| Agent engineer | Modifies agent code, manifest, or skills to satisfy automated gates. |
| Platform CI/CD lead | Consulted if Azure DevOps service connection, WIF, or pipeline template yaml has an infrastructure defect. |

## 4. Process flow

```mermaid
flowchart TD
    classDef owner fill:#004899,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef gate fill:#EB6209,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef eng fill:#007695,stroke:#004558,color:#FFFFFF,stroke-width:1.5px;

    subgraph Lane1["Release Engineer"]
        direction LR
        s1["Step 1: Identify failing pipeline stage"]:::eng --> s2["Step 2: Reproduce locally with tasks.py"]:::eng
    end

    subgraph Lane2["Agent Engineer"]
        direction LR
        s3["Step 3: Fix manifest, code, or skills"]:::eng --> s4["Step 4: Commit with AB# trailer"]:::eng
    end

    subgraph Lane3["Pipeline Gate"]
        direction LR
        s5["Step 5: Push branch & verify green CI"]:::gate
    end

    Lane1 --> Lane2 --> Lane3

    style Lane1 fill:#F6F6F6,stroke:#007695,stroke-width:1.5px,color:#00316C
    style Lane2 fill:#F6F6F6,stroke:#004899,stroke-width:1.5px,color:#00316C
    style Lane3 fill:#F6F6F6,stroke:#EB6209,stroke-width:1.5px,color:#00316C
```

| # | Step | Who | Business decision / approval | Runbook |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Inspect Azure DevOps pipeline failure log and identify stage | Release engineer | Isolate whether failure is static check, test, or eval | [Prepare PR and delivery gate](../03-runbooks/prepare-pr-and-delivery-gate.md) |
| 2 | Reproduce failure locally using `tasks.py check` | Release engineer | Confirm local reproducibility of error | [Verify agent contract and manifest](../03-runbooks/verify-agent-contract-and-manifest.md) |
| 3 | Apply code fix, restore the `.claude/skills` symlink, or split multi-agent PR | Agent engineer | Resolve schema error or isolate branch | [Prepare PR and delivery gate](../03-runbooks/prepare-pr-and-delivery-gate.md) |
| 4 | Commit changes using Conventional Commits with `AB#` | Agent engineer | Record clean commit under SGB identity | [Prepare PR and delivery gate](../03-runbooks/prepare-pr-and-delivery-gate.md) |
| 5 | Push to origin and confirm pipeline re-run succeeds | Release engineer | Verify all CI checks pass green | [Prepare PR and delivery gate](../03-runbooks/prepare-pr-and-delivery-gate.md) |

## 5. Escalation

- **Azure DevOps Pipeline Infrastructure Bug**: If pipeline failure is caused by an upstream change in `sgb-dp-pipeline-templates`, escalate to Omar Safi.
- **WIF / GCP Service Connection Permissions**: If token exchange fails with GCP, escalate to Emerson Navarro.


## Governance Rules Satisfied

| Operational Triage Step | Enterprise Guardrail | Rationale |
|---|---|---|
| Verify endpoint locality | EU Data Residency | Ensures all triage traces and traffic remain inside europe-west1. |
| Audit credentials | Keyless WIF Authentication | Triage must use short-lived WIF credentials; static keys are prohibited. |
| Inspect permissions | Identity Access Equivalence | Service account and human triage roles share identical least-privilege boundary. |
| Quarantine assessment | Fail-Closed Authorization | Immediate isolation of degraded instances without compromising security posture. |
