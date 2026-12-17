---
name: okf-update
description: (Retired for agents - use fact_sheet.yaml and docs/spec.md) Guidance on documentation and metadata maintenance following the retirement of per-agent .okf/ bundles.
---

# Agent Metadata & Documentation Updates (OKF Retired)

> **Notice (AB#55203):** Per-agent `.okf/` bundles are retired across all agents
> in favor of declarative `fact_sheet.yaml` metadata, catalog generation
> (`docs/agent-catalog.md`), and the centralized documentation hierarchy under
> `docs/` (`docs/01-agent-architecture/`, `docs/02-agent-development-guide/`,
> `docs/03-runbooks/`, and `docs/04-playbooks/`).

## Agent Scope

When changing an agent's code, tools, MCP contracts, prompts, or rules:

1. **Update `docs/spec.md`**: Keep the approved one-page spec aligned with any tool additions, decision rules, or stage changes.
2. **Update `fact_sheet.yaml`**: Update tool capabilities, executive metadata, owner information, or lifecycle status.
3. **Azure DevOps Backlog**: Record all decisions, requirements, and sprint progress in the associated Azure DevOps work item (`AB#<id>`). Do not maintain local per-agent changelogs or concept files.

## Repository Root Scope

Repo-level tooling, pipeline changes, or platform architecture updates should be documented in the centralized documentation under `docs/` or directly in the Azure DevOps PR description and linked work item.
