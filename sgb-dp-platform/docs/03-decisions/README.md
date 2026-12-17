---
type: Reference
title: "Architecture Decision Records (ADRs)"
---

# Architecture Decision Records (ADRs)

This directory maintains the Architecture Decision Records (ADRs) for the **SGB-SMIT Agentic Data and AI Platform**.

---

## What is an Architecture Decision Record?

An Architecture Decision Record (ADR) captures an architecturally significant design decision, along with its context, considered alternatives, rationale, and downstream consequences. ADRs provide a historical log that explains *why* the system is designed the way it is, preventing duplicate investigations and preserving technical context across team handovers.

### Standard Structure

Each ADR is an Open Knowledge Format (`type: ArchitectureDecision`) concept following the standard **Michael Nygard** format:
1. **OKF Frontmatter**: `type: ArchitectureDecision`, `title: "ADR-XXX: <Short Decision Title>"`, and `status` (`draft` for Proposed, `stable` for Accepted, `deprecated` for Superseded / Deprecated / Rejected; see [ADR-025](ADR-025-unified-docs-directory-as-single-okf-bundle.md)).
2. **Title**: Short, descriptive title with sequential numbering (`ADR-XXX`).
3. **Status, Deciders & Category**: Lifecycle status (`Proposed`, `Accepted`, `Rejected`, `Superseded`, or `Deprecated`) with date (`YYYY-MM`), named deciders, and decision category.
4. **1. Context**: The business and technical forces influencing the decision.
5. **2. Decision**: The chosen direction and architectural implementation.
6. **3. Alternatives Considered**: Other viable options and reasons for rejection.
7. **4. Consequences**: Positive, negative, and neutral effects of the decision.

### Authoring

Copy the standard template from [`.agents/templates/adr-template.md`](../../.agents/templates/adr-template.md), save the new decision as `docs/03-decisions/ADR-XXX-<kebab-case-slug>.md`, and register it both in the table below and in [arc42 Chapter 09 — Architecture Decisions](../02-architecture/09_architecture_decisions.md).

---

## ADR Registry

| ADR Identifier | Decision Title | Status | Date | Category |
| :--- | :--- | :--- | :--- | :--- |
| **[ADR-001](ADR-001-google-native-data-platform-stack.md)** | **Google-Native Data Platform Stack** | Accepted | 2026-09 | Technology Selection |
| **[ADR-002](ADR-002-data-ingestion-orchestration-via-cloud-run-jobs.md)** | **Data Ingestion Orchestration via Cloud Run Jobs** | Accepted | 2026-09 | Architecture Pattern |
| **[ADR-003](ADR-003-dataform-medallion-and-multi-project-deployment.md)** | **Dataform Medallion Architecture and Multi-Project Deployment** | Accepted | 2026-09 | Data Architecture |
| **[ADR-004](ADR-004-agentic-harness-with-antigravity-and-gemini-enterprise.md)** | **Agent Engineering Harness Evaluation and Gemini Enterprise Workplace Integration** | Accepted | 2026-09 | AI Architecture |
| **[ADR-005](ADR-005-central-finops-dashboard-via-bigquery-billing-export.md)** | **Central FinOps Dashboard via BigQuery Billing Export** | Accepted | 2026-09 | FinOps & Governance |
| **[ADR-006](ADR-006-pragmatic-greenfield-governance-and-access-control.md)** | **Pragmatic Greenfield Governance and Access Control** | Accepted | 2026-09 | Security & Governance |
| **[ADR-007](ADR-007-open-knowledge-format-and-repository-architecture.md)** | **Open Knowledge Format (OKF) and Decoupled Multi-Repository Architecture** | Accepted | 2026-09 | Architecture & Governance |
| **[ADR-008](ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md)** | **Centralized Infrastructure-as-Code and CI/CD Pipeline Architecture** | Accepted | 2026-09 | CI/CD & Security |
| **[ADR-009](ADR-009-agent-platform-environments-isolation-and-promotion.md)** | **Agent Platform Environments, Isolation, and Promotion Model** | Proposed | 2026-10 | Architecture & Governance |
| **[ADR-010](ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md)** | **Agents Monorepo, MCP Repository Split, and Delivery Pipelines** | Proposed | 2026-10 | Architecture & DevOps |
| **[ADR-011](ADR-011-standard-agent-feedback-and-telemetry.md)** | **Standard Agent Feedback and Telemetry Sink via BigQuery EU** | Accepted | 2026-10 | Governance & Telemetry |
| **[ADR-012](ADR-012-conversational-upload-dedup-and-promotion-model.md)** | **Conversational Upload Deduplication, Quarantine, and Promotion Model** | Accepted | 2026-10 | Data Architecture |
| **[ADR-013](ADR-013-detached-agent-gateway-posture.md)** | **Detached Configuration Posture for Reasoning Engine Agent Runtimes on Vertex AI Model Egress** | Superseded by [ADR-022](ADR-022-agent-gateway-posture.md) | 2026-09 | Architecture & Networking |
| **[ADR-014](ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)** | **Named-User Sharing Model for Gemini Enterprise Agent Listings** | Proposed | 2026-10 | Architecture & Governance |
| **[ADR-015](ADR-015-skills-first-architecture-and-continuous-evaluation.md)** | **Skills-First Architecture and Continuous Evaluation Lifecycle** | Proposed | 2026-10 | AI Architecture & Evaluation |
| **[ADR-016](ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)** | **Gemini Enterprise User OAuth Delegation, Dual-Path Auth (`ADK_LOCAL_DEV`) & Mandatory MCP Authorization** | Accepted | 2026-10 | Security & AI Architecture |
| **[ADR-017](ADR-017-agent-evaluation-standard-full-eval-cases-and-metric-suite.md)** | **Agent Evaluation Standard — Unified Multi-Turn Eval Suite, Three-Pillar Scorecard, and Automated Baseline Benchmarking** | Proposed | 2026-10 | AI Architecture & Evaluation |
| **[ADR-018](ADR-018-agent-identity-gateway-mcp-iam.md)** | **Agent Identity IAM Model for Central Agent Gateways and Cloud Run MCP Services (`principalSet://` vs `principal://`)** | Accepted | 2026-11 | Security & Governance |
| **[ADR-019](ADR-019-sap-datasphere-ew4-network-attachment.md)** | **SAP Datasphere Federated BigQuery Connectivity via `europe-west4` PSC Network Attachment and Static Cloud NAT** | Accepted | 2026-11 | Architecture & Networking |
| **[ADR-020](ADR-020-governance-and-operating-model-knowledge-structure-on-okf.md)** | **Governance & Operating Model Knowledge Structure on OKF v0.2 (Component Cards, Playbooks, Runbooks)** | Proposed | 2026-11 | Architecture & Governance |
| **[ADR-021](ADR-021-sow-documentation-handover-and-operational-playbook-framework.md)** | **SOW Documentation Handover Standards, Operational Runbooks, and Incident Playbook Framework** | Proposed | 2026-10 | Governance & Operations |
| **[ADR-022](ADR-022-agent-gateway-posture.md)** | **Agent Gateway Posture for Reasoning Engine Runtimes (Detached in Dev and Prod, Time-Boxed)** | Proposed | 2026-11 | Architecture & Networking |
| **[ADR-023](ADR-023-per-environment-pr-review-modes-and-human-override.md)** | **Per-Environment Automated PR Review Modes and Human Override Governance** | Accepted | 2026-11 | CI/CD & Governance |
| **[ADR-024](ADR-024-a2a-agents-on-agent-runtime.md)** | **A2A Agents on Agent Runtime through the Agent Pipeline** | Proposed | 2026-11 | AI Architecture & Security |
| **[ADR-025](ADR-025-unified-docs-directory-as-single-okf-bundle.md)** | **Unified docs/ Directory as the Single OKF Knowledge Bundle** | Proposed | 2026-11 | Architecture & Governance |
| **[ADR-026](ADR-026-dataform-governance-application-layers-and-cortex-v7.md)** | **Dataform Governance, Application Layers, and Cortex V7 Model** | Accepted | 2026-12 | Data Architecture |
| **[ADR-027](ADR-027-deterministic-gate-parity-and-lean-harness-governance.md)** | **Deterministic Gate Parity and Lean Harness Governance** | Accepted | 2026-12 | Architecture & Governance |
| **[ADR-028](ADR-028-platform-alerting-webhook-residency-and-probe-identities.md)** | **Platform Alerting, EU Webhook Residency, and Read-Only Probe Identity Boundaries** | Accepted | 2026-12 | Architecture & Governance |
