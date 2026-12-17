---
type: Component
title: <Component name as on the blueprint>
description: <One sentence on what this component is for at SGB.>
kind: <role | capability | checkpoint>
layer: <L1-consumers | L2-domain-teams | L3-data-api-products | L4-platform-runtime | checkpoints | cross-cutting>
owner_role: <Role name, e.g. Platform team>
status: draft
generated:
  by: <firstname.lastname>
  at: <YYYY-MM-DDTHH:MM:SSZ>
sources:
  - id: <short-key>
    resource: <URL of the Google documentation>
    title: <Title of the Google page>
stale_after: <YYYY-MM-DDT00:00:00Z, normally 6 months after sign-off>
tags:
  - governance
  - <component-slug>
---

# <Component name>

<!-- Save as docs/04-governance-operating-model/components/<component-slug>.md and add it to docs/04-governance-operating-model/index.md.
     After SGB sign-off: set status: stable and add
     verified:
       - by: <sgb-approver-id>
         at: <YYYY-MM-DDTHH:MM:SSZ> -->

## 1. What it is

<2-4 sentences in plain language for SGB business readers. For a role: what this role is accountable for. For a capability: what it provides. For a checkpoint: what it guarantees before something goes live.>

## 2. Google best practice

- <Best practice in one line.> ([<Title of the Google page>](<URL of the Google documentation>))
- <Best practice in one line.> ([<Title of the Google page>](<URL of the Google documentation>))

## 3. SGB realization (simplest possible today)

<What we actually do now. For a capability: service, configuration, repository path or Terraform module. For a role: the Cloud Identity group, its rights, and the decisions it takes. For a checkpoint: the control and where it is enforced. No future scope.>

## 4. Responsibilities

| Accountable | Responsible | Consulted |
| :--- | :--- | :--- |
| <Role> | <Role> | <Role> |

## 5. Evidence

How to verify this is in place:
- <Check 1, e.g. Terraform resource, audit log query, group membership, pipeline stage.>

## 6. Used in

- Playbooks: <links to docs/04-governance-operating-model/playbooks/...>
- Runbooks: <links to docs/04-governance-operating-model/runbooks/...>
- Related components: <links to docs/04-governance-operating-model/components/...>
