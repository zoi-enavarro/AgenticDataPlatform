---
type: Reference
title: "SGB-SMIT Agentic Data and AI Platform - Architecture Dossier"
status: stable
---

# SGB-SMIT Agentic Data and AI Platform - Architecture Dossier

## Executive Summary

Welcome to the technical architecture dossier for the SGB-SMIT Agentic Data and AI Platform. If you are joining this project as a data engineer, platform engineer, or architect, this document is your guide to how the system is structured, why we chose these specific technologies, and how we operate and extend the platform safely.

Zoi is partnering with SGB-SMIT to build a modern, governed data foundation and AI agent capability on Google Cloud Platform. From an architectural standpoint, SGB-SMIT is starting from an absolute greenfield state: there was no prior cloud data warehouse, no pre-existing security guardrails, and no internal data team. An internal data organization is currently being hired under Dr. René Külheim. Because the incoming team will take over operations and data literacy across business departments is still developing, our number one design principle is: **keep it simple, maintainable, and self-service**.

To achieve this, we made very deliberate architectural choices:
1. **Google-Native Managed Services Only**: We avoid heavy, expensive infrastructure layers. We deliberately do not run Kubernetes clusters, we avoid Google Cloud Composer in Phase 1 (introducing it only when there is a justified need as more upstream integrations and complex DAGs are planned), and we do not introduce complex API management gateways like Apigee.
2. **Serverless Batch & CDC Ingestion**: We extract data from upstream enterprise systems (starting with SAP Datasphere) using containerized `dlt` (data load tool) Python pipelines running on Cloud Run v2 Jobs (`europe-west3`), triggered by Cloud Scheduler, alongside BigQuery federated `saphana` connections routed over a `europe-west4` PSC Network Attachment ([ADR-019](../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md)).
3. **Native SQL Transformation**: We manage data modeling inside BigQuery (`EU`) using Google Cloud Dataform (SQLX) in the unified `sgb-dp-data-modelling` (`sgb-data-model`) repository. This gives us version control, automated dependency graphs, and data quality assertions without maintaining extra runner infrastructure like dbt.
4. **Governed 5-Layer Cortex V7 Medallion Progression**: Data moves strictly through `prelanding` (watermarks and `dlt` staging), `landing` (raw Cortex V7 CDC extracts), `staging` (cleaned and typed), `mart` (materialized domain tables), and `serving` (governed SQL views enforcing access control and column masking).
5. **Centralized Metadata & Knowledge Catalog**: We solve the missing catalog gap using Google Knowledge Catalog (Dataplex Universal Catalog) to provide enterprise-wide metadata discovery, business glossaries, technical lineage, and policy tag governance.
6. **Pragmatic Workplace AI**: Business users access governed data and domain workflows (such as Legal Contract Analysis and Sales Order Confirmation) through conversational agents in Google Gemini Enterprise using their `@sgb-smit.group` accounts. Pro-code ADK agents execute on Vertex AI Agent Engine (`europe-west1`) with decoupled FastMCP tool servers on Cloud Run v2 (`europe-west1`), backed by delegated end-user OAuth ([ADR-016](../03-decisions/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)) and automated evaluation ([ADR-017](../03-decisions/ADR-017-agent-evaluation-standard-full-eval-cases-and-metric-suite.md)).
7. **Centralized FinOps**: All Google Cloud costs across our 7 GCP projects are exported automatically into BigQuery (`ssg-billing.billing_export`) and tracked live through a central Looker Studio dashboard ([ADR-005](../03-decisions/ADR-005-central-finops-dashboard-via-bigquery-billing-export.md)).

This dossier documents the complete system following the international **arc42** architectural structure.

---

## Architecture Navigation Map

The architecture dossier is organized into 12 standalone chapters:

| Chapter | Title | Summary |
| :--- | :--- | :--- |
| **[01](01_introduction_and_goals.md)** | **[Introduction and Goals](01_introduction_and_goals.md)** | Business context, flagship use cases (Controlling, SCM, Production/S&OP, Legal & Sales Order Confirmation agents), quality goals, and stakeholders. |
| **[02](02_architecture_constraints.md)** | **[Architecture Constraints](02_architecture_constraints.md)** | Technical constraints (4-location EU residency, Vertex AI Agent Engine, Cloud Run v2, Dataform), organizational context, conventions. |
| **[03](03_context_and_scope.md)** | **[Context and Scope](03_context_and_scope.md)** | Business domain boundaries, technical communication interfaces, and upstream source integration. |
| **[04](04_solution_strategy.md)** | **[Solution Strategy](04_solution_strategy.md)** | Core architectural decisions, trade-off evaluations, 5-layer Cortex V7 medallion, and quality goal solutions. |
| **[05](05_building_block_view.md)** | **[Building Block View](05_building_block_view.md)** | Level 1 and Level 2 static component decomposition and forbidden dependency rules. |
| **[06](06_runtime_view.md)** | **[Runtime View](06_runtime_view.md)** | Dynamic sequence flows for ingestion, Dataform modeling, agent queries, FinOps, and error recovery. |
| **[07](07_deployment_view.md)** | **[Deployment View](07_deployment_view.md)** | Seven-project GCP topology, networking perimeters, EU residency matrix, managed services specs, and Terraform structure. |
| **[08](08_crosscutting_concepts.md)** | **[Crosscutting Concepts](08_crosscutting_concepts.md)** | Medallion standards, greenfield baseline security roles, FinOps tagging, and enablement curriculum. |
| **[09](09_architecture_decisions.md)** | **[Architecture Decisions](09_architecture_decisions.md)** | Summary matrix of all ADRs with traceability links. |
| **[10](10_quality_requirements_and_open_points.md)** | **[Quality Requirements & Open Points](10_quality_requirements_and_open_points.md)** | Quality scenarios, centralized vs. data mesh discussion, and enterprise access control milestones. |
| **[11](11_risks_and_technical_debt.md)** | **[Risks and Technical Debt](11_risks_and_technical_debt.md)** | Greenfield exposures, SAP discovery challenges, parallel S/4HANA migration, and mitigations. |
| **[12](../01-overview/glossary.md)** | **[Glossary](../01-overview/glossary.md)** | Authoritative domain and technical terminology definitions. |

---

## Architectural Decision Records (ADRs)

Key architectural decisions are formally tracked in Architecture Decision Records located in [`docs/03-decisions/`](../03-decisions/README.md):

- **[ADR-001: Google-Native Data Platform Stack](../03-decisions/ADR-001-google-native-data-platform-stack.md)**: Selection of Google Cloud Storage, BigQuery, Dataform, Google Knowledge Catalog (Dataplex), and Looker Studio.
- **[ADR-002: Data Ingestion Orchestration via Cloud Run Jobs](../03-decisions/ADR-002-data-ingestion-orchestration-via-cloud-run-jobs.md)**: Adoption of Cloud Run Jobs and Cloud Scheduler in place of Cloud Composer (with Cloud Composer reserved for future multi-system integrations).
- **[ADR-003: Dataform Medallion Architecture and Multi-Project Deployment](../03-decisions/ADR-003-dataform-medallion-and-multi-project-deployment.md)**: Medallion progression across development and production environments (evolved to 5-layer Cortex V7: Prelanding, Landing, Staging, Mart, Serving).
- **[ADR-004: Agent Engineering Harness Evaluation and Gemini Enterprise Workplace Integration](../03-decisions/ADR-004-agentic-harness-with-antigravity-and-gemini-enterprise.md)**: Code-first engineering harness evaluation alongside Gemini Enterprise workplace interface.
- **[ADR-005: Central FinOps Dashboard via BigQuery Billing Export](../03-decisions/ADR-005-central-finops-dashboard-via-bigquery-billing-export.md)**: Centralized multi-project cost monitoring using native BigQuery billing export and Looker Studio.
- **[ADR-006: Pragmatic Greenfield Governance and Access Control](../03-decisions/ADR-006-pragmatic-greenfield-governance-and-access-control.md)**: Baseline IAM roles, BigQuery serving views, and policy tags for day-one security.
- **[ADR-007: Open Knowledge Format (OKF) and Decoupled Multi-Repository Architecture](../03-decisions/ADR-007-open-knowledge-format-and-repository-architecture.md)**: Open Knowledge Format (OKF) specification, version-controlled architectural graph, and decoupled multi-repository platform layout.
- **[ADR-008: Centralized Infrastructure-as-Code and CI/CD Pipeline Architecture](../03-decisions/ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md)**: Centralized pipeline template architecture, Workload Identity Federation (WIF), dynamic GCS state backend, and deterministic multi-stage CI/CD lifecycle.
- **[ADR-009: Agent Platform Environments, Isolation and Promotion Lifecycle](../03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md)**: Environment topology, two-tier target state, and promotion criteria.
- **[ADR-010: Agents Monorepo, MCP Split and Delivery Pipelines](../03-decisions/ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md)**: Separation of sgb-dp-agents and sgb-dp-mcp, declarative manifests, and CI/CD.
- **[ADR-011: Standard Agent Feedback and Telemetry](../03-decisions/ADR-011-standard-agent-feedback-and-telemetry.md)**: Privacy-preserving feedback collection and 90-day partitioned analytics.
- **[ADR-012: Conversational Upload Deduplication, Quarantine, and Promotion Model](../03-decisions/ADR-012-conversational-upload-dedup-and-promotion-model.md)**: Catalog-declared business keys, Dataform uniqueKey merge, and schema-auto-detected quarantine dataset for conversational uploads.
- **[ADR-013: Detached Configuration Posture for Reasoning Engine Agent Runtimes on Vertex AI Model Egress](../03-decisions/ADR-013-detached-agent-gateway-posture.md)** *(Superseded by [ADR-022](../03-decisions/ADR-022-agent-gateway-posture.md))*: Historical detached gateway configuration (`agentGatewayConfig: {}`) for Reasoning Engine agent runtimes.
- **[ADR-014: Named-User Sharing Model for Gemini Enterprise Agent Listings](../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)**: Declarative named-user entitlement management for Gemini Enterprise agent listings using corporate SGB accounts.
- **[ADR-015: Skills-First Architecture and Continuous Agent Evaluation Principles](../03-decisions/ADR-015-skills-first-architecture-and-continuous-evaluation.md)**: Modular agent skills architecture and continuous evaluation lifecycle for pro-code ADK agents.
- **[ADR-016: Gemini Enterprise User OAuth Delegation, Dual-Path Authentication, and Mandatory MCP Authorization](../03-decisions/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)**: Shared Google OAuth 2.0 Web Client (`sgb-ge-user-auth`), `ADK_LOCAL_DEV` dual-path token resolution for CI evals vs. human-in-the-loop Gemini Enterprise consent, and mandatory `user_authorization: true` on all MCP-consuming agents.
- **[ADR-017: Agent Evaluation Standard — Unified Multi-Turn Eval Suite, Three-Pillar Scorecard, and Automated Baseline Benchmarking](../03-decisions/ADR-017-agent-evaluation-standard-full-eval-cases-and-metric-suite.md)**: Single unified `.evalset.json` per agent (multi-turn conversations, PDF/document attachments, inline `expect` assertions), automatic tool-coverage introspection, direct 3-pillar `#55138` scorecard with EU-only Gemini judging, and automatic baseline comparison.
- **[ADR-018: Agent Identity IAM Model for Central Agent Gateways and Cloud Run MCP Services (principalSet:// vs principal://)](../03-decisions/ADR-018-agent-identity-gateway-mcp-iam.md)**: Automated per-engine WIF `principal://` IAM bindings (`roles/iap.egressor` and `roles/run.invoker`) with CEL-restricted `projectIamAdmin` delegation.
- **[ADR-019: SAP Datasphere Federated BigQuery Connectivity via europe-west4 PSC Network Attachment and Static Cloud NAT](../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md)**: Shared `europe-west4` subnet, static Cloud NAT, and `ACCEPT_MANUAL` PSC Network Attachment (`na-hub-sap-ew4`) for `EU` multi-region BigQuery `saphana` connections.
- **[ADR-020: Governance & Operating Model Knowledge Structure on OKF v0.2 (Component Cards, Playbooks, Runbooks)](../03-decisions/ADR-020-governance-and-operating-model-knowledge-structure-on-okf.md)**: Component cards, playbooks and runbooks as OKF concepts in `docs/04-governance-operating-model/`, type-based paths, v0.2 `status`/`verified` for SGB sign-off, fixed templates and Word export.
- **[ADR-021: SOW Documentation Handover Standards, Operational Runbooks, and Incident Playbook Framework](../03-decisions/ADR-021-sow-documentation-handover-and-operational-playbook-framework.md)**: Three-format handover documentation standard (Markdown, branded DOCX, headless vector PDF) with structured operational runbooks and incident playbooks.
- **[ADR-022: Agent Gateway Posture for Reasoning Engine Runtimes (Detached in Dev and Prod, Time-Boxed)](../03-decisions/ADR-022-agent-gateway-posture.md)**: Supersedes ADR-013; establishes detached posture (`gateway_attached: false`) in dev and prod with compensating controls, exit trigger (`AB#54694`), review date (`2027-03-31`), and documented contract agent `dev.canary` exception (`AB#53495`).
- **[ADR-023: Per-Environment Automated PR Review Modes, Develop-to-Main Promotion Flow, and Human Override Governance](../03-decisions/ADR-023-per-environment-pr-review-modes-and-human-override.md)**: Adoption of `working branch → develop → main` promotion topology on dual-environment workload repositories, `main`-only for platform and templates, per-environment automated PR review modes (`off`, `advisory`, `mandatory`), pre-merge dev preview confirmation gate (`ManualValidation@1`), and comment-thread human override auditability (`AB#56503`).
- **[ADR-024: A2A Agents on Agent Runtime through the Agent Pipeline](../03-decisions/ADR-024-a2a-agents-on-agent-runtime.md)**: Hosting A2A and A2UI agents on Vertex AI Agent Runtime via `a2a: true` in `agent.yaml`, dedicated `-a2a` authorizations, and per-engine Agent Identity bucket access (`AB#56806`).
- **[ADR-025: Unified docs/ Directory as the Single OKF Knowledge Bundle](../03-decisions/ADR-025-unified-docs-directory-as-single-okf-bundle.md)**: `okf/` merged into `docs/`; every document is a typed OKF concept; templates in `.agents/templates/`.
- **[ADR-026: Dataform Governance, Application Layers, and Cortex V7 Model](../03-decisions/ADR-026-dataform-governance-application-layers-and-cortex-v7.md)**: Control-plane `00_governance` (`governance`), Cortex V7 modeling, thin `05_application` views (`app_*`), and Knowledge Catalog Data Product groups.
- **[ADR-027: Deterministic Gate Parity and Lean Harness Governance](../03-decisions/ADR-027-deterministic-gate-parity-and-lean-harness-governance.md)**: Code-over-prose `$0` static checks, capped AI harness byte budgets, zero local-vs-CI gate divergence, and cross-repo contract parity (`AB#57242`).
- **[ADR-028: Platform Alerting, EU Webhook Residency, and Read-Only Probe Identity Boundaries](../03-decisions/ADR-028-platform-alerting-webhook-residency-and-probe-identities.md)**: Out-of-band Cloud Monitoring alert policies, `europe-west1` Secret Manager webhook residency, 1-to-1 read-only WIF probe identities (`sa-ado-probe-{dev,prod}`, `sa-ado-finops-probe`), BigQuery dual-guard FinOps cost anomaly detection, and isolated PR review notifications (`AB#56076`, `AB#56679`).

---

## How to Navigate This Documentation

### If You Are a New Engineer or Analyst Joining SGB
Start with **[Chapter 01 (Introduction and Goals)](01_introduction_and_goals.md)** to understand the business challenges in Controlling, SCM, Production/S&OP, and Legal/Sales Order Confirmation agents. Next, review **[Chapter 05 (Building Block View)](05_building_block_view.md)** and **[Chapter 06 (Runtime View)](06_runtime_view.md)** to see how data flows from SAP Datasphere through BigQuery into Gemini Enterprise. Finally, read **[Chapter 08 (Crosscutting Concepts)](08_crosscutting_concepts.md)** for our daily development conventions and coding standards.

### If You Are a Cloud or Infrastructure Engineer
Read **[Chapter 04 (Solution Strategy)](04_solution_strategy.md)** and **[Chapter 07 (Deployment View)](07_deployment_view.md)** to understand our seven-project structure (`dev` vs. `prod`), 4-location EU residency matrix, cross-project IAM service accounts, and Terraform layout. Consult the specific records in **[docs/03-decisions/](../03-decisions/README.md)** for the engineering rationale behind each component.

### If You Are an Enterprise Architect or Security Officer
Focus on **[Chapter 02 (Architecture Constraints)](02_architecture_constraints.md)**, **[Chapter 08 (Crosscutting Concepts - Security & Governance)](08_crosscutting_concepts.md)**, **[Granting User Access to Gemini Enterprise & Agents](concepts/gemini-enterprise-user-access.md)**, and **[Chapter 10 (Quality Requirements and Open Points)](10_quality_requirements_and_open_points.md)** to review our baseline access boundaries, column-level policy tags, and topics flagged for collaborative refinement.
