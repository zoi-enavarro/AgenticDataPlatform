---
okf_version: "0.1"
type: Index
title: SGB-SMIT Platform Knowledge Graph
description: Central Open Knowledge Format (OKF) index for the SGB Agentic Data and AI Platform, providing structured, traversable context for humans and AI agents.
timestamp: 2026-09-23T14:05:00Z
tags:
  - sgb-platform
  - knowledge-graph
  - core-architecture
  - open-knowledge-format
---

# SGB-SMIT Platform Knowledge Graph

Welcome to the canonical Open Knowledge Format (OKF) knowledge bundle for the **SGB Agentic Data and AI Platform**. This bundle structures platform architecture, decisions, the governance and operating model, and authoring standards into a version-controlled graph of interconnected Markdown documents.

The folders are numbered in reading order, like a handbook. New readers start with the overview and look up unfamiliar terms in the glossary. AI agents (including Antigravity, Gemini Enterprise, and Google ADK runtimes) traverse this index for progressive disclosure rather than ingesting monolithic documentation files.

---

## Knowledge Graph Navigation

```
docs/
├── index.md                        root index (this page)
├── log.md                          chronological change log
├── 01-overview/                    what is this platform? terms used everywhere
├── 02-architecture/                how is it built? arc42 chapters 01–11
│   └── concepts/                   one technical concept per file
├── 03-decisions/                   why did we decide it? ADR-001 … ADR-025
├── 04-governance-operating-model/  how is it run? component cards, playbooks, runbooks
└── 05-standards/                   how do we write it? OKF rules, corporate identity
```

---

## 01 Overview

- **[Architecture Two-Pager](01-overview/two-pager.md)** (`type: Reference`): The platform on two pages: scope, building blocks, and the contract between data and agents.
- **[Glossary](01-overview/glossary.md)** (`type: Reference`): Authoritative definitions of every term used in this bundle, including component, checkpoint, playbook, runbook, and agent skill.

## 02 Architecture

- **[arc42 Architecture Dossier](02-architecture/index.md)** (index): Chapters 01–11 of the arc42 dossier.

Technical concepts in [`02-architecture/concepts/`](02-architecture/concepts/):

- **[Decoupled Multi-Repository Architecture](02-architecture/concepts/repository-architecture.md)** (`type: ArchitecturePattern`): Repository topology separating Core Platform, Pipeline Templates, Pro-Code Agents, MCP servers, Data Integrations, and Data Modelling; ownership boundaries and CODEOWNERS policies.
- **[Platform Infrastructure Specification](02-architecture/concepts/platform-infrastructure.md)** (`type: InfrastructureSpecification`): Five-project GCP topology, EU residency, VPC interconnects, Cloud VPN, and baseline firewall rules.
- **[Network-Hub & Shared VPC Topology](02-architecture/concepts/network-hub-topology.md)** (`type: ArchitectureConcept`): Centralized network hub and hub-and-spoke Shared VPC.
- **[Standardized CI/CD and IaC Pipeline Architecture](02-architecture/concepts/pipeline-ci-cd.md)** (`type: ArchitecturePattern`): Central Azure DevOps template engine, Workload Identity Federation, dynamic GCS state backends, and staged deployment progression.
- **[Agent and MCP Delivery Pipeline Architecture](02-architecture/concepts/agent-delivery-pipeline.md)** (`type: TechnicalConcept`): Delivery lifecycle for agents and MCP servers (dev and prod), Agent Registry, and Gemini Enterprise publishing.
- **[MCP Infrastructure Concept](02-architecture/concepts/mcp-infrastructure-concept.md)** (`type: TechnicalConcept`): MCP repository boundary, Cloud Run hosting, and Gemini Enterprise integration.
- **[Conversational CSV Data Ingestion](02-architecture/concepts/agent-csv-ingestion.md)** (`type: TechnicalConcept`): Agents accepting, validating, and merging user-uploaded CSV files into BigQuery landing tables.
- **[Platform Identity, Group Taxonomy, and Access Control](02-architecture/concepts/access-control.md)** (`type: GovernancePolicy`): Two-tier IAM split, `@sgb-smit.group` taxonomy, membership lifecycle, and BigQuery access matrices.
- **[Granting User Access to Gemini Enterprise & Agents](02-architecture/concepts/gemini-enterprise-user-access.md)** (`type: TechnicalConcept`): Three-layer access model and the onboarding and offboarding procedure.
- **[User Interaction Tracking and Adoption Metrics](02-architecture/concepts/user-interaction-tracking.md)** (`type: GovernancePolicy`): GDPR-compliant, pseudonymized telemetry for agent interactions and adoption metrics.
- **[Pro-Code and Citizen Collaboration Model](02-architecture/concepts/pro-code-collaboration.md)** (`type: OperatingModel`): Division of work between business users (externalized prompts) and platform engineers (runtimes and CI/CD).
- **[Agent Deployment Pipeline & Lifecycle Concept](02-architecture/concepts/agent-deployment-concept.md)** (`status: deprecated`): Superseded by the Agent and MCP Delivery Pipeline Architecture.

## 03 Decisions

- **[Architecture Decision Records](03-decisions/README.md)** (`type: Reference`): Register of all ADRs with status and links.

## 04 Governance & Operating Model

- **[Governance & Operating Model Index](04-governance-operating-model/index.md)** (`type: Index`): Entry point for the SOW D1.1/D1.2 governance and operating model: reading guide, component map, 6 mandatory checkpoints, playbooks, runbooks, and ISO 27001 / 27017 / 27018 / 38505-1 / 42001 / GDPR / NIS2 / EU AI Act compliance matrix ([ADR-020](03-decisions/ADR-020-governance-and-operating-model-knowledge-structure-on-okf.md)).
- **[Frequently Asked Questions (Governance & Operating Model)](04-governance-operating-model/faq.md)** (`type: Reference`): Business-focused Q&A on supported business domains and accountable owners (`Controlling`, `SCM`, `S&OP`, `Platform`), Regensburg vs. Netherlands operating-company visibility, AD/Google Workspace-governed `staging` views, federated data engineering and non-IT contributions to `mart`, exception-based column sensitivity (`Internal` default, `Confidential`, `Restricted`), user access, AI agent boundaries, and regulatory compliance.

Component cards in [`04-governance-operating-model/components/`](04-governance-operating-model/components/):

- **[Data Product Owner](04-governance-operating-model/components/data-product-owner.md)** (`kind: role`): Named group-level domain owners (**Controlling**: Kevin Gichimu; **SCM**: Ferdinand Legat; **S&OP**: Daniel Voit & Girish Jois) and their 4 business decision rights (what gets published, exception sensitivity, company vs. group row visibility, and consumer group access).
- **[Data Products](04-governance-operating-model/components/data-products.md)** (`kind: capability`): Four-tier Medallion progression (`landing_*` -> `staging` -> `mart` -> `serving_*`), AD/Google Workspace-mapped `staging` views, federated operating-company data engineering, and exception-based column classification (`Internal` default, `Confidential`, `Restricted`).
- **[Platform Team](04-governance-operating-model/components/platform-team.md)** (`kind: role`): Technical ownership of the platform foundation (`landing_*`, `staging`, `mart`), Dataform pipelines, Terraform IAM (`grp-sgb-platform-engineers@sgb-smit.group` & `grp-sgb-data-engineers@sgb-smit.group`), and technical guardrails.
- **[Infosec](04-governance-operating-model/components/infosec.md)** (`kind: role`): Security policy definition, `Restricted` column visibility notification, quarterly access audit (`grp-sgb-security-auditors@sgb-smit.group`), and 2-hour incident revocation.
- **[Architecture Board](04-governance-operating-model/components/architecture-board.md)** (`kind: role`): Governance forum for architectural decisions (ADRs), new business domains, third-party tool onboarding, and LeanIX registration.
- **[Governance Enforcement](04-governance-operating-model/components/governance-enforcement.md)** (`kind: capability`): Automated policy-as-code enforcement via GCP Organization Policies (100% EU residency), Checkov/Gitleaks CI gates, Dataplex policy tags, and BigQuery authorized views.
- **[Workforce Identity & SCIM](04-governance-operating-model/components/workforce-identity-scim.md)** (`kind: capability`): Entra ID to Google Cloud Identity synchronization (`@sgb-smit.group`), two-tier IAM group boundary, and Workload Identity Federation (WIF).
- **[Identity Checkpoint](04-governance-operating-model/components/checkpoint-identity.md)** (`kind: checkpoint`): Pre-release control ensuring every human and workload acts under a managed `@sgb-smit.group` group or keyless WIF service account.
- **[Access Control Checkpoint](04-governance-operating-model/components/checkpoint-access-control.md)** (`kind: checkpoint`): Pre-release control ensuring least-privilege group IAM, consumer access restricted to `serving_*` views, and Dataplex masking on sensitive columns.
- **[Standard Release Route (`dev` -> `prod`)](04-governance-operating-model/components/release-route.md)** (`kind: capability`): Four-eyes Pull Request workflow (`requesterCannotBeApprover: true`), automated CI checks, and staged promotion across `dev` and `prod` ([ADR-009](03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md)).

Playbooks in [`04-governance-operating-model/playbooks/`](04-governance-operating-model/playbooks/):

- **[Govern Company Data](04-governance-operating-model/playbooks/govern-company-data.md)** (`type: Playbook`): Source-agnostic 4-step workflow to consolidate operating-company data into `staging` and `mart`, review Cloud DLP findings, apply exception-based sensitivity (`Confidential`, `Restricted`) and company row filters, and publish to `serving_*` and Google Knowledge Catalog.
- **[Manage Platform and Data Access](04-governance-operating-model/playbooks/manage-platform-and-data-access.md)** (`type: Playbook`): End-to-end lifecycle for onboarding users to `grp-sgb-*@sgb-smit.group` groups, binding groups to Data Products, provisioning new groups, conducting quarterly Infosec audits, and executing 2-hour urgent offboarding.

Runbooks in [`04-governance-operating-model/runbooks/`](04-governance-operating-model/runbooks/) and `sgb-dp-data-modelling/docs/runbooks/`:

- **[Update Cloud Identity Group Membership](04-governance-operating-model/runbooks/update-cloud-identity-group-membership.md)** (`type: Runbook`, `sgb-dp-platform`): Adds or removes `@sgb-smit.group` members in `infra/environments/prod.tfvars`.
- **[Provision Cloud Identity Access Group](04-governance-operating-model/runbooks/provision-cloud-identity-access-group.md)** (`type: Runbook`, `sgb-dp-platform`): Declares a new `grp-sgb-*@sgb-smit.group` group in `infra/iam_groups.tf`.
- **[Diagnose and recover cloud networking and hybrid connectivity](04-governance-operating-model/runbooks/networking-hybrid-connectivity.md)** (`type: Runbook`, `sgb-dp-platform`): Step-by-step operational triage and Cloud Monitoring filters for live GCP hub networking, `europe-west4` SAP Datasphere static egress, and target-state hybrid VPN/DNS/VPC connector paths (`AB#56071`).
- **[Configure and triage platform alerts](04-governance-operating-model/runbooks/platform-alerts.md)** (`type: Runbook`, `sgb-dp-platform`): One-time Google Workspace Chat Space and EU Secret Manager setup, `[DEV]` vs. `[PROD]` alert routing, operational triage across SAP ingestion, Dataform, Agents, MCP, and FinOps cost spikes, and Phase 2 ServiceNow ITOM boundary (`AB#56679`).
- **`Mask or Attach Policy Tags in Dataform`** (`type: Runbook`, `sgb-dp-data-modelling`, planned): Attaches `bigqueryPolicyTags`, view masking, or company row filters in Dataform `.sqlx`.
- **`Grant BigQuery Dataset and Serving View Access`** (`type: Runbook`, `sgb-dp-data-modelling`, planned): Binds an existing `grp-sgb-*@sgb-smit.group` group to a BigQuery dataset or `serving_*` view.

## 05 Standards

- **[Open Knowledge Format Standards](05-standards/open-knowledge-format.md)** (`type: Standard`): Concept types, frontmatter schema, and linking conventions for this bundle and for repository-level `.okf/` bundles.
- **[SGB-SMIT Corporate Identity Colors](05-standards/sgb-corporate-identity.md)** (`type: Standard`): Mandatory color palette and authoring rules for diagrams and visual assets.
- **[Repository Branch Policies & PR Guardrails](05-standards/branch_policies_and_pr_guardrails.md)** (`type: Standard`): Enforces the Four-Eyes principle, minimum 1 approver with self-approval disabled, comment resolution, squash merge only, and path-filtered build validation across all 6 SGB repositories.

---

- **Historical Change Log**: [log.md](log.md)
