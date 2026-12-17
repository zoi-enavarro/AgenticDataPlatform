---
type: Runbook
title: <Verb-first runbook name matching filename slug, e.g. Update Cloud Identity group membership>
description: <One sentence on the single outcome of this runbook.>
owner_role: <Role that executes it>
skill: <Path or URL of the wrapping agent skill in sgb-dp-agents, matching <runbook-slug>>
status: draft
generated:
  by: <firstname.lastname>
  at: <YYYY-MM-DDTHH:MM:SSZ>
stale_after: <YYYY-MM-DDT00:00:00Z>
tags:
  - governance
  - runbook
  - <runbook-slug>
---

# <Verb-first runbook name matching filename slug>

<!-- Save as docs/04-governance-operating-model/runbooks/<runbook-slug>.md (or docs/runbooks/<runbook-slug>.md in the repository whose system the runbook operates, ADR-020) and add it to docs/04-governance-operating-model/index.md.
     Naming convention: The frontmatter title, H1 heading, link text, diagram label ("Runbook: <Title>"), filename (<runbook-slug>.md), and skill slug must match 1-to-1.
     Audience: Technical roles under the Platform team (Platform Engineers, Data Engineers) and agent skills.
     Rules: exactly one outcome, no business decisions, every step verifiable.
     Written so a person or its wrapping agent skill can follow it without extra context.
     Every runbook is wrapped by exactly one agent skill (ADR-020 section 2.5); set status: stable only after the skill is tested. -->

## 1. Outcome

<What is true after this runbook completed successfully.>

## 2. Inputs and prerequisites

| Input | Example | Where it comes from |
| :--- | :--- | :--- |
| <Parameter> | <Example value> | <Ticket, playbook step, requester> |

Required access: <Group or role needed to run this.>

## 3. Steps

1. <Exact action: command, file change or console path.>

   ```bash
   <command>
   ```

   Expected result: <What you should see.>

## 4. Verification

- <Check that proves the outcome, e.g. query, command output, console state.>

## 5. Rollback

1. <How to undo the change if verification fails.>

## 6. Used by

- Playbooks: <links to docs/04-governance-operating-model/playbooks/...>
- Components: <links to docs/04-governance-operating-model/components/...>
