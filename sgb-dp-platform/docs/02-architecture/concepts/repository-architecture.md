---
type: ArchitecturePattern
title: Decoupled Multi-Repository Architecture
description: Structural separation of platform infrastructure, CI pipelines, pro-code agents, MCP servers, data integrations, and data modeling into dedicated repositories.
resource: https://docs.google.com/document/d/1ynvOO-qzmwRFCOW5wX8WKnM3i-93aO-uIZXM635ajoY
tags:
  - repository-structure
  - architecture
  - codeowners
  - multi-repo
  - guardrails
timestamp: 2026-09-23T14:05:00Z
---

# Decoupled Multi-Repository Architecture

The SGB Agentic Data and AI Platform organizes code, pipelines, and artifacts into dedicated repositories to enforce separation of concerns, restrict blast radius, and decouple development cycles. This pattern balances central governance with domain sandbox flexibility.

---

## 1. Repository Layout Specification

The platform topology divides into six discrete repository domains:

```text
SGB Platform Ecosystem
├── 1. Platform Core (sgb-dp-platform)
│   ├── docs/ (single Open Knowledge Format bundle: arc42 dossier, ADRs, concepts, governance & operating model)
│   └── infra/ (WIF pool, CI/CD runner SAs, central Cloud Identity groups & memberships)
│
├── 2. Pipeline Templates (sgb-dp-pipeline-templates)
│   ├── pipelines/ (terraform.yml, agent-delivery.yml, mcp-delivery.yml)
│   ├── terraform/ (init, plan, apply, checkov, tflint)
│   └── agents/, mcp/, gcp/ (check, deploy, scorecard, pr_review_agent, wif-auth.yml)
│
├── 3. Pro-Code Agents (sgb-dp-agents)
│   ├── infra/ (feedback sink, completions storage, apps-project TF)
│   ├── agents/<name>/ (agent.yaml, <pkg>/, tests/, deploy/, docs/, infra/)
│   └── libs/ & templates/ (sgb_agent_auth, sgb_agent_monitoring, sgb_ge_connectors)
│
├── 4. MCP Servers (sgb-dp-mcp)
│   ├── infra/ (Cloud Run v2 service & SA provisioning via module.mcp_runtime)
│   ├── mcp/<name>/ (mcp.yaml, src/, Dockerfile, tests/)
│   └── libs/sgb_mcp_core/ & templates/mcp/
│
├── 5. Data Integrations (sgb-dp-data-integrations)
│   ├── jobs/ (Cloud Run Jobs batch extractors from SAP, Salesforce, REST)
│   ├── docker/ (container images for serverless extractors)
│   └── schedulers/ (Cloud Scheduler configurations)
│
└── 6. Data Modelling (sgb-dp-data-modelling)
    ├── infra/ (BigQuery datasets, Dataform repo, project & dataset IAM bindings)
    ├── definitions/ (00_governance, cortex, 02_staging, 03_mart, 04_serving, 05_application)
    ├── includes/ (reusable JS/SQL helpers)
    └── workflow_settings.yaml
```

---

## 2. Structural Separation and Blast Radius Containment

### A. Platform Core (`sgb-dp-platform`)
- **Responsibility**: Foundational Google Cloud control plane (`ssg-prj-shared-services`, `ssg-prj-networking-hub`), Workload Identity Federation (WIF), CI/CD runner service accounts, **central Cloud Identity groups (`@sgb-smit.group`)**, arc42 architecture, ADRs, and the root OKF bundle.
- **Access Boundary**: Strictly gated by Azure Repos branch policies with path filters and required reviewers ([ADR-010](../../03-decisions/ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md); Azure Repos does not evaluate `CODEOWNERS`). All Cloud Identity groups (`grp-sgb-*@sgb-smit.group`) are provisioned once here (`infra/iam_groups.tf`).

### B. Pipeline Templates (`sgb-dp-pipeline-templates`)
- **Responsibility**: Standardized, reusable Azure DevOps YAML pipeline templates consumed across all downstream repositories.
- **Safety Gate**: Downstream projects reference templates using versioned tags or commit hashes, preventing uncoordinated breaking changes in CI/CD pipelines.

### C. Pro-Code Agents (`sgb-dp-agents`)
- **Responsibility**: High-capability autonomous agents built with Google Agent Development Kit (ADK) deployed onto Vertex AI Reasoning Engines (`ssg-prj-agents-dev`, `ssg-prj-agents-prod`).
- **Separation Pattern**: Externalizes prompts into Markdown (`agents/*.md`) so business users and domain experts can review and refine prompting logic without touching infrastructure code (`infra/*.tf`).

### D. MCP Servers (`sgb-dp-mcp`)
- **Responsibility**: Model Context Protocol servers exposing enterprise capabilities (branded DOCX templating, Knowledge Catalog lookups, operational business logic, and governed external APIs) to production agents and Gemini Enterprise. SAP data foundation and analytics are handled via the Google Cloud Cortex Framework in the data platform (`sgb-dp-data-modelling`), while direct analytical BigQuery queries are consumed via native Data Agents in `sgb-dp-agents`.
- **Modularity**: MCP tools run as independent services with dedicated service account credentials, isolating tool logic from agent prompt execution.

### E. Data Integrations (`sgb-dp-data-integrations`)
- **Responsibility**: Raw data extraction jobs executed as containerized Cloud Run Jobs.
- **Data Target**: Restricted strictly to writing into Google Cloud Storage raw buckets and BigQuery `landing_*` datasets. Forbidden from performing schema joins or business transformations.

### F. Data Modelling (`sgb-dp-data-modelling`)
- **Responsibility**: Provisioning of BigQuery datasets (`governance`, `prelanding_*`, `landing_*`, `staging`, `mart`, `serving`, `app_*`), Dataform repo, and dataset IAM (`infra/iam_groups.tf`), alongside Cortex V7 Medallion SQLX transformations ([ADR-026](../../03-decisions/ADR-026-dataform-governance-application-layers-and-cortex-v7.md)).
- **Data Target**: Publishes materialized marts and governed views consumed by analytical users and agent tools. Never creates organization-level Cloud Identity groups or user memberships.

---

## 3. Governance and Developer Sandbox Freedom

To ensure team velocity without risking security perimeters:
- **Central Guardrails**: Core platform pipelines validate FinOps tagging (`environment`, `managed_by`, `cost_center`, `team`), enforce 100% EU data residency (`europe-west1` / `EU`), and block keyfile creation.
- **Project Sandboxes**: Within dedicated dev project namespaces (`ssg-prj-data-dev`, `ssg-prj-agents-dev`), project teams have autonomous deployment privileges through CI/CD without blocking on central platform operations.
- **Branch Policy Enforcement**: Pull requests in shared repositories enforce path filters and four-eyes approvals (`requesterCannotBeApprover: true`).

---

## Related Concepts

- **Platform Infrastructure**: [Platform Infrastructure Specification](platform-infrastructure.md)
- **Agent Operating Model**: [Pro-Code Collaboration Model](pro-code-collaboration.md)
- **Open Knowledge Standards**: [Open Knowledge Format Standards](../../05-standards/open-knowledge-format.md)
- **Architecture Decision**: [ADR-007: Open Knowledge Format and Multi-Repository Architecture](../../03-decisions/ADR-007-open-knowledge-format-and-repository-architecture.md)
