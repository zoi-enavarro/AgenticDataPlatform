---
type: Playbook
title: <Verb-first playbook name matching filename slug, e.g. Govern company data>
description: <One sentence on which business outcome this process delivers and for whom.>
owner_role: <Role accountable for the process>
status: draft
generated:
  by: <firstname.lastname>
  at: <YYYY-MM-DDTHH:MM:SSZ>
stale_after: <YYYY-MM-DDT00:00:00Z>
tags:
  - governance
  - playbook
  - <playbook-slug>
---

# <Verb-first playbook name matching filename slug>

<!-- Save as docs/04-governance-operating-model/playbooks/<playbook-slug>.md and add it to docs/04-governance-operating-model/index.md.
     Naming convention: The frontmatter title, H1 heading, link text, and filename (<playbook-slug>.md) must match 1-to-1 (e.g. "Govern company data" <-> govern-company-data.md).
     Audience: Business managers, Data product owners, Process owners, and Solution owners.
     Rules:
     - Write in clear business language; avoid repository file paths, CLI commands, Terraform variables, or service account IDs (those belong in the linked Runbooks for Platform Engineers and Data Engineers under the Platform team).
     - Clearly state when the playbook is active and how the steps of this playbook satisfy each governance rule.
     - Each step names the roles involved (links to component cards), states the business decision/approval, and links to at most one Runbook using its exact title. -->

## 1. When this playbook is active

**Use this playbook when:**
- <Business trigger 1, e.g. a new company data domain is onboarded or an existing data product changes.>
- <Business trigger 2>

**Outcome when complete:**
<What is true for the business once this process finishes.>

## 2. Governance rules this playbook satisfies

| Governance rule | What the rule requires | How this playbook satisfies it | Standard / control |
| :--- | :--- | :--- | :--- |
| **<Rule name>** | <Plain-language explanation of the rule for SGB-SMIT.> | <Which step and business decision in this playbook ensures the rule is met.> | `<ISO / GDPR / AI Act control>` |

## 3. Who is involved

| Role | Business responsibility and decision rights |
| :--- | :--- |
| [<Role>](../components/<role-slug>.md) | <What this role owns, reviews, or approves in this process.> |

## 4. Process flow

<!-- Keep subgraph titles short (<= 20 characters, e.g. "Data Product Owner" or "Platform Team") so Azure DevOps Mermaid renders them on a single line without overlapping child nodes. -->

```mermaid
flowchart TD
    classDef owner fill:#004899,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef gate fill:#EB6209,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef eng fill:#007695,stroke:#004558,color:#FFFFFF,stroke-width:1.5px;

    subgraph Lane1["<Short Role 1>"]
        direction LR
        s1["Step 1: <Step name>"]:::owner --> s2["Step 2: <Step name>"]:::owner
    end

    subgraph Lane2["<Short Role 2>"]
        direction LR
        s3["Step 3: <Step name>"]:::eng --> s4["Step 4: <Release / gate>"]:::gate
    end

    Lane1 --> Lane2

    style Lane1 fill:#F6F6F6,stroke:#004899,stroke-width:1.5px,color:#00316C
    style Lane2 fill:#F6F6F6,stroke:#007695,stroke-width:1.5px,color:#00316C
```

| # | Step | Who | Business decision / approval | Runbook |
| :--- | :--- | :--- | :--- | :--- |
| 1 | <What happens in business terms.> | [<Role>](../components/<role-slug>.md) | <What must be decided or approved.> | [<Exact Runbook title>](../runbooks/<runbook-slug>.md) |

## 5. Escalation

- **<Scenario 1>**: <Who resolves the issue and within what timeframe.>
