---
type: OperatingModel
title: Pro-Code and Citizen Collaboration Model
description: Operational framework for business user enablement and developer collaboration, dividing externalized prompt steering from pro-code software engineering.
resource: https://docs.google.com/document/d/1ynvOO-qzmwRFCOW5wX8WKnM3i-93aO-uIZXM635ajoY
tags:
  - agents
  - collaboration
  - operating-model
  - gemini-enterprise
  - google-adk
  - citizen-enablement
timestamp: 2026-09-23T14:05:00Z
---

# Pro-Code and Citizen Collaboration Model

The SGB Agentic Data and AI Platform employs a dual-track delivery model that pairs business domain experts with technical platform engineers. This model acknowledges that business users understand organizational concepts and domain rules, while software engineers ensure security, scalability, and CI/CD reliability.

---

## 1. Separation of Responsibilities

```text
+-----------------------------------+-----------------------------------+
| Business Users & Domain Experts   | Platform & Agent Engineers        |
| (Citizen / Low-Code Track)        | (Pro-Code Engineering Track)      |
+-----------------------------------+-----------------------------------+
| - Define business concepts & KPIs | - Develop Google ADK runtime code |
| - Author & refine agent prompts   | - Build & maintain MCP tool logic |
| - Review validation results       | - Provision Cloud Run & BigQuery  |
| - Build Gemini Enterprise agents  | - Maintain CI/CD pipelines        |
| - Steer pro-code agent behavior   | - Enforce security guardrails     |
+-----------------------------------+-----------------------------------+
```

---

## 2. Externalized Prompt Architecture

To eliminate the bottleneck of code deployments for cognitive adjustments, pro-code agents decouple orchestration code from system prompts:

- **Prompt Externalization**: Agent instructions, tone guidelines, and domain heuristics are authored in standalone Markdown documents (e.g., `agents/controlling_agent.md`).
- **Domain Review**: Business users review and update prompt files via Git pull requests or connected Workspace tools without needing Python or Terraform knowledge.
- **Runtime Injection**: ADK agent containers load prompt definitions at startup or dynamically from versioned Cloud Storage buckets, ensuring updates propagate quickly without recompiling container images.

---

## 3. Transitioning Low-Code Agents to Business Users

- **Citizen Enablement (Spoke)**: Business units build conversational agents directly within **Gemini Enterprise** (`prod-ssg-prj-agent-apps`) grounded in governed BigQuery serving views and business data exports.
- **Graduation to Pro-Code (Hub)**: When a citizen agent requires complex multi-step reasoning, external transactional API writes, or dedicated caching, it graduates to the pro-code engineering track for ADK implementation on Cloud Run.
- **Internal Demand Generation**: Tracking user onboarding progress through dedicated enablement channels accelerates internal platform adoption and justifies Gemini Enterprise licensing investments.

---

## Related Concepts

- **Repository Architecture**: [Decoupled Multi-Repository Architecture](repository-architecture.md)
- **User Telemetry**: [User Interaction Tracking and Adoption](user-interaction-tracking.md)
- **Data Ingestion**: [Conversational CSV Data Ingestion](agent-csv-ingestion.md)
- **Architecture Strategy**: [ADR-004: Agent Engineering Harness Evaluation](../../03-decisions/ADR-004-agentic-harness-with-antigravity-and-gemini-enterprise.md)
