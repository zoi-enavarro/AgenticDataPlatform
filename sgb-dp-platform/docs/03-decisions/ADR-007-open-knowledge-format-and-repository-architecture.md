---
type: ArchitectureDecision
title: "ADR-007: Open Knowledge Format (OKF) and Decoupled Multi-Repository Architecture"
status: stable
---

# ADR-007: Open Knowledge Format (OKF) and Decoupled Multi-Repository Architecture

## Status
Accepted - 2026-09

Amended by [ADR-025](ADR-025-unified-docs-directory-as-single-okf-bundle.md): the OKF bundle now lives in `docs/` instead of `okf/`.

## Context
As the SGB Agentic Data and AI Platform scales across multiple workstreams (core infrastructure, data integrations, Dataform modeling, pro-code ADK agents, and MCP microservices), two critical structural challenges have emerged:

1. **Context Window Saturation & Bloat**: Maintaining platform instructions, architecture guidelines, and domain context inside monolithic markdown files (such as `AGENTS.md` or large `README.md` documents) overwhelms agent context windows, increases token consumption, and introduces contradictions as multiple agents update the same files.
2. **Coupled Repositories & Blast Radius**: Keeping infrastructure definitions, CI/CD templates, data models, and agent runtimes in a single monorepo risks unintentional pipeline triggers, blurs ownership lines between platform engineers and domain teams, and complicates least-privilege deployment permissions.

During the architecture strategy alignment on 2026-09-23, a structured multi-repository blueprint was established alongside the adoption of Google Cloud's **Open Knowledge Format (OKF)** specification.

## Decision
We decide to adopt the following architectural standards:

1. **Open Knowledge Format (OKF) Standard**:
   - Establish a version-controlled knowledge graph under `okf/` at the root of `sgb-dp-platform` compliant with the Google Cloud OKF v0.1 specification.
   - Require `index.md` (root catalog declaring `okf_version: "0.1"`) and `log.md` (append-only chronological changelog).
   - Decompose platform context into discrete Markdown concept nodes with mandatory YAML frontmatter `type` and explicit markdown cross-links.
   - Instruct all AI agents (Antigravity, Gemini Enterprise, Google ADK) to traverse `okf/index.md` for progressive disclosure rather than relying on monolithic documentation files.

2. **Decoupled Multi-Repository Layout**:
   - **`sgb-dp-platform`**: Core platform networking, VPN, firewall rules, arc42 documentation, ADR registry, and root OKF knowledge bundle.
   - **`sgb-dp-pipeline-templates`**: Reusable Azure DevOps CI/CD pipeline YAML templates (`ci.yml`, `cd.yml`).
   - **`sgb-dp-agents`**: Pro-code ADK agent orchestration runtimes, infrastructure (`infra/*.tf`), and externalized business prompts (`agents/*.md`).
   - **`sgb-dp-mcp-servers`**: Modular FastMCP tool servers exposing BigQuery, Knowledge Catalog, and enterprise API capabilities.
   - **`sgb-dp-data-integrations`**: Serverless batch ingestion pipelines running as Cloud Run Jobs.
   - **`sgb-dp-data-modelling`**: Dataform SQLX Medallion transformation models (`landing`, `staging`, `mart`, `serving`).

3. **Governance and CODEOWNERS Enforcement**:
   - Enforce distinct ownership boundaries via `CODEOWNERS` across repositories.
   - Externalize agent prompts to enable business users to steer cognitive behavior while engineers manage deployment infrastructure.

## Alternatives Considered

### Alternative 1: Monolithic Repository (Single Monorepo for All Artifacts)
- **Advantages**: Single repository to clone, centralized search across all codebases.
- **Disadvantages**: Broad blast radius, difficult access control segregation, high risk of unintended CI/CD runs, and complex branch protection rules.
- **Rejection Rationale**: SGB requires clean separation between platform infrastructure and domain-level agent/data development.

### Alternative 2: Central Wiki / Confluence for Agent Knowledge
- **Advantages**: Web-based WYSIWYG editing for non-technical users.
- **Disadvantages**: Disconnected from Git version control, subject to severe context drift, difficult for local AI harnesses to traverse reliably, and lacks automated CI/CD schema validation.
- **Rejection Rationale**: Fails the core requirement for git-native traceability and frictionless consumption by AI coding agents.

## Consequences

### Positive
- **Progressive Context Disclosure**: Agents read only the specific concept nodes relevant to their current task, drastically reducing prompt token overhead.
- **Git-Native Traceability**: All knowledge and operational changes are tracked through standard Git pull requests and recorded in `okf/log.md`.
- **Clear Security Perimeters**: Core networking and infrastructure repositories are isolated from domain agent repositories, minimizing security blast radius.
- **Citizen and Pro-Code Synergy**: Business users can safely edit externalized prompt markdown files without risking infrastructure code.

### Negative
- **Cross-Repo Dependency Management**: Changes spanning both pipeline templates and repository consumers require coordinated releases or version pinning.
- **Metadata Discipline**: Contributors must maintain valid YAML frontmatter and cross-links when adding new concept files.

### Neutral
- OKF bundles remain pure UTF-8 Markdown and YAML frontmatter, ensuring zero lock-in to proprietary tools or vendors.

## Addendum (2026-12, `AB#57242`)
- **OKF Root**: `docs/` in `sgb-dp-platform` (`docs/index.md`, `docs/log.md`) and sanctioned OKF v0.2 `docs/` bundles in code repos ([ADR-025](ADR-025-unified-docs-directory-as-single-okf-bundle.md)).
- **Repo Names & Governance**: `sgb-dp-mcp` (replacing `sgb-dp-mcp-servers`), `sgb-dp-pipeline-templates` (`pipelines/`, `terraform/`, `agents/`, `mcp/`), `sgb-dp-data-modelling` (`00_governance`, `staging`, `mart`, `serving`, `05_application`), and Azure Repos branch policies with path filters instead of `CODEOWNERS` ([ADR-010](ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md)).
