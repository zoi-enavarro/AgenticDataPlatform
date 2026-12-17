---
type: Standard
title: Open Knowledge Format (OKF) Specification Standards
description: Conformance rules, YAML frontmatter schemas, directory conventions, and linking standards for maintaining OKF knowledge bundles across SGB repositories.
resource: https://docs.google.com/document/d/1ynvOO-qzmwRFCOW5wX8WKnM3i-93aO-uIZXM635ajoY
tags:
  - okf
  - open-knowledge-format
  - governance
  - standards
  - agent-context
  - knowledge-graph
timestamp: 2026-09-23T14:05:00Z
---

# Open Knowledge Format (OKF) Specification Standards

The SGB Agentic Data and AI Platform adopts the Google Cloud **Open Knowledge Format (OKF)** specification to manage organizational knowledge, operational patterns, and architectural decisions. OKF replaces bloated monolithic markdown files (such as overgrown `AGENTS.md` or `README.md` documents) with a lightweight, version-controlled knowledge graph of interconnected markdown concepts.

---

## 1. Conformance Rules (OKF v0.1 Specification)

A directory is considered an OKF-compliant knowledge bundle when it satisfies the following rules:

1. **Dedicated Directory**: In `sgb-dp-platform` the bundle resides in the `docs/` directory at the root of the repository, and all documentation in `docs/` is part of the bundle. Code repositories such as `sgb-dp-agents` keep agent-maintained notes in `.okf/` (repository root and `agents/<name>/.okf/`) and human documentation in `docs/`. Each repository names its bundle root in its `AGENTS.md` (ADR-025).
2. **Standard Root Index (`index.md`)**:
   - Must contain YAML frontmatter declaring `okf_version: "0.1"`, `type: Index`, and descriptive metadata.
   - Provides a categorized catalog of concept files to facilitate progressive disclosure for AI agents.
3. **Append-Only Changelog (`log.md`)**:
   - Must contain frontmatter declaring `type: Log`.
   - Records structural additions, modifications, and deprecations in reverse chronological order (newest first).
4. **Strict YAML Frontmatter**:
   - Every `.md` file (excluding reserved files) must begin with a parseable YAML frontmatter block enclosed between `---` delimiters.
   - **Mandatory Field**: `type` (String) is strictly required across all concept files.
   - **Standard Optional Fields**: `title` (String), `description` (String), `resource` (URI / URL), `tags` (Array of Strings), and `timestamp` (ISO-8601 UTC string).
5. **Decoupled Producers & Consumers**: Files must remain purely text-based and vendor-neutral, ensuring any LLM, parser, or human engineer can read and update them without custom SDKs.
6. **Scope Boundary (Permanent vs. Transient Knowledge)**:
   - **OKF Scope**: Strictly reserved for permanent, constitutional, and manifest platform knowledge (architectural topology, standards, governance policies, operating models).
   - **DevOps Scope**: Active work items, transient incident investigations, temporary workarounds, and support ticket escalations MUST be logged in Azure DevOps tickets (`SGBSMIT`). Transient context must NOT be committed to OKF to prevent stale-issue hallucinations once tickets are resolved.

---

## 2. Standard Concept Types

To ensure uniform categorization across the platform ecosystem, the following concept types are standardized:

| Type | Intended Scope | Example Usage |
| :--- | :--- | :--- |
| `Index` | Root directory catalog and entrypoint | `docs/index.md` |
| `Log` | Append-only chronological changelog | `docs/log.md` |
| `ArchitecturePattern` | Cross-repository layout and boundaries | `docs/02-architecture/concepts/repository-architecture.md` |
| `InfrastructureSpecification`| Cloud topology, networking, security specs | `docs/02-architecture/concepts/platform-infrastructure.md` |
| `OperatingModel` | Human-agent interaction & collaboration | `docs/02-architecture/concepts/pro-code-collaboration.md` |
| `GovernancePolicy` | Compliance, telemetry, access control rules | `docs/02-architecture/concepts/user-interaction-tracking.md` |
| `TechnicalConcept` | Specific technical mechanisms or designs | `docs/02-architecture/concepts/agent-csv-ingestion.md` |
| `Standard` | Structural specifications and protocols | `docs/05-standards/open-knowledge-format.md` |
| `ArchitectureDecision` | Architecture Decision Records (ADR-025) | `docs/03-decisions/ADR-025-unified-docs-directory-as-single-okf-bundle.md` |
| `ArchitectureChapter` | arc42 architecture dossier chapters (ADR-025) | `docs/02-architecture/05_building_block_view.md` |
| `Reference` | Registers and overviews (ADR-025) | `docs/03-decisions/README.md` |
| `Component` | One role, capability, or checkpoint of the Governance & Operating Model blueprint (ADR-020) | `docs/04-governance-operating-model/components/process-owner.md` |
| `Playbook` | People process across components: roles, order, decisions; links to runbooks (ADR-020) | `docs/04-governance-operating-model/playbooks/<slug>.md` |
| `Runbook` | One technical procedure with exactly one verifiable outcome (ADR-020) | `docs/04-governance-operating-model/runbooks/<slug>.md` |

The Governance & Operating Model sub-bundle (`docs/04-governance-operating-model/`) additionally uses the OKF v0.2 fields `status`, `generated`, `verified`, `sources` and `stale_after`, plus the extension keys `kind`, `layer`, `owner_role` and `skill`. See [ADR-020](../03-decisions/ADR-020-governance-and-operating-model-knowledge-structure-on-okf.md) and the [governance index](../04-governance-operating-model/index.md).

---

## 3. Knowledge Graph Linking and Progressive Disclosure

- **Relative Markdown Links**: Concepts must cross-reference related nodes using standard relative file links (e.g., `[Repository Architecture](../02-architecture/concepts/repository-architecture.md)`).
- **Unique Concept ID**: The relative file path within the `docs/` tree functions as the permanent concept ID (e.g., `02-architecture/concepts/repository-architecture`).
- **Progressive Disclosure**: When an AI agent needs context, it first queries `docs/index.md` (and `docs/01-overview/glossary.md` for unfamiliar terms) to identify the relevant concept IDs, then reads only the specific concept files required for the task. This minimizes token usage and avoids context window dilution.

---

## Related Concepts

- **Repository Topology**: [Decoupled Multi-Repository Architecture](../02-architecture/concepts/repository-architecture.md)
- **Root Catalog**: [SGB-SMIT Platform Knowledge Graph](../index.md)
- **Change History**: [Knowledge Bundle Change Log](../log.md)
- **Architecture Decision**: [ADR-007: Open Knowledge Format and Multi-Repository Architecture](../03-decisions/ADR-007-open-knowledge-format-and-repository-architecture.md)
