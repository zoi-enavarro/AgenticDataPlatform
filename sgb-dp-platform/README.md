# SGBSMIT Agentic Data and AI Platform

Central repository for architecture documentation, AI agent instructions, shared skills, prompt templates, and backlog workflows for the **SGB Agentic Data and AI Platform**.

---

## 1. Getting Started with Platform Architecture

The platform architecture is designed and implemented by Zoi for SGB-SMIT on Google Cloud Platform, structured according to the international **arc42** architectural framework.

- **OKF Knowledge Graph Index**: [docs/index.md](docs/index.md) (canonical entry point for humans and AI agents)
- **Platform Overview (Two-Pager)**: [docs/01-overview/two-pager.md](docs/01-overview/two-pager.md) (scope, building blocks, and the contract between data and agents)
- **Master Architecture Index**: [docs/02-architecture/index.md](docs/02-architecture/index.md)
- **Architecture Decision Records (ADRs)**: [docs/03-decisions/README.md](docs/03-decisions/README.md)
- **Governance & Operating Model**: [docs/04-governance-operating-model/index.md](docs/04-governance-operating-model/index.md) (component cards, playbooks, runbooks, and compliance matrix)
- **Branch Policies & PR Guardrails Standard**: [docs/05-standards/branch_policies_and_pr_guardrails.md](docs/05-standards/branch_policies_and_pr_guardrails.md) (Four-Eyes principle, squash merge, and multi-pipeline build validation matrix)

### arc42 Architecture Documentation

| Chapter | Title | Primary Focus |
| :--- | :--- | :--- |
| **[Chapter 01](docs/02-architecture/01_introduction_and_goals.md)** | **[Introduction and Goals](docs/02-architecture/01_introduction_and_goals.md)** | Business context, flagship use cases (Controlling, SCM, DRY), quality goals, and stakeholders. |
| **[Chapter 02](docs/02-architecture/02_architecture_constraints.md)** | **[Architecture Constraints](docs/02-architecture/02_architecture_constraints.md)** | Technical constraints (GCP native, Cloud Run Jobs, Dataform), organizational context, conventions. |
| **[Chapter 03](docs/02-architecture/03_context_and_scope.md)** | **[Context and Scope](docs/02-architecture/03_context_and_scope.md)** | Business domain boundaries, technical communication interfaces, and upstream source integration. |
| **[Chapter 04](docs/02-architecture/04_solution_strategy.md)** | **[Solution Strategy](docs/02-architecture/04_solution_strategy.md)** | Core architectural decisions, trade-off evaluations, and quality goal solutions. |
| **[Chapter 05](docs/02-architecture/05_building_block_view.md)** | **[Building Block View](docs/02-architecture/05_building_block_view.md)** | Level 1 and Level 2 static component decomposition and forbidden dependency rules. |
| **[Chapter 06](docs/02-architecture/06_runtime_view.md)** | **[Runtime View](docs/02-architecture/06_runtime_view.md)** | Dynamic sequence flows for ingestion, Dataform modeling, agent queries, FinOps, and error recovery. |
| **[Chapter 07](docs/02-architecture/07_deployment_view.md)** | **[Deployment View](docs/02-architecture/07_deployment_view.md)** | Five-project GCP topology, networking perimeters, managed services specs, and Terraform structure. |
| **[Chapter 08](docs/02-architecture/08_crosscutting_concepts.md)** | **[Crosscutting Concepts](docs/02-architecture/08_crosscutting_concepts.md)** | Medallion standards, greenfield baseline security roles, FinOps tagging, and enablement curriculum. |
| **[Chapter 09](docs/02-architecture/09_architecture_decisions.md)** | **[Architecture Decisions](docs/02-architecture/09_architecture_decisions.md)** | Summary matrix of all ADRs with traceability links. |
| **[Chapter 10](docs/02-architecture/10_quality_requirements_and_open_points.md)** | **[Quality Requirements & Open Points](docs/02-architecture/10_quality_requirements_and_open_points.md)** | Quality scenarios, centralized vs. data mesh discussion, and enterprise access control milestones. |
| **[Chapter 11](docs/02-architecture/11_risks_and_technical_debt.md)** | **[Risks and Technical Debt](docs/02-architecture/11_risks_and_technical_debt.md)** | Greenfield exposures, SAP discovery challenges, parallel S/4HANA migration, and mitigations. |
| **[Chapter 12](docs/01-overview/glossary.md)** | **[Glossary](docs/01-overview/glossary.md)** | Authoritative domain and technical terminology definitions. |

### Architecture Decision Records (ADRs)

- **[ADR-001: Google-Native Data Platform Stack](docs/03-decisions/ADR-001-google-native-data-platform-stack.md)**: GCS, BigQuery, Dataform, Google Knowledge Catalog, and Data Studio.
- **[ADR-002: Data Ingestion Orchestration via Cloud Run Jobs](docs/03-decisions/ADR-002-data-ingestion-orchestration-via-cloud-run-jobs.md)**: Serverless batch extraction in place of Cloud Composer (with planned evolution when more integrations are required).
- **[ADR-003: Dataform Medallion Architecture and Multi-Project Deployment](docs/03-decisions/ADR-003-dataform-medallion-and-multi-project-deployment.md)**: Four-tier progression across development and production environments.
- **[ADR-004: Agent Engineering Harness Evaluation and Gemini Enterprise Workplace Integration](docs/03-decisions/ADR-004-agentic-harness-with-antigravity-and-gemini-enterprise.md)**: Engineering harness evaluation alongside Gemini Enterprise workplace interface.
- **[ADR-005: Central FinOps Dashboard via BigQuery Billing Export](docs/03-decisions/ADR-005-central-finops-dashboard-via-bigquery-billing-export.md)**: Multi-project cost attribution and Data Studio reporting.
- **[ADR-006: Pragmatic Greenfield Governance and Access Control](docs/03-decisions/ADR-006-pragmatic-greenfield-governance-and-access-control.md)**: Baseline IAM roles, serving views, Knowledge Catalog, and policy tags.
- **[ADR-007: Open Knowledge Format and Decoupled Multi-Repository Architecture](docs/03-decisions/ADR-007-open-knowledge-format-and-repository-architecture.md)**: Standardized OKF knowledge graph and separation of Platform, Pipelines, Agents, MCPs, and Data.

---

## 2. Platform Overview and GCP Topology

The platform operates across five dedicated Google Cloud Platform projects located in the European Union (`EU` multi-region / `europe-west1` Belgium, selected for lower GCP regional compute and storage pricing within the EU):

```text
Google Cloud Platform Organization (SGB-SMIT)
├── Data Platform Projects
│   ├── dev-ssg-prj-data         # Development data storage, Cloud Run Jobs, and Dataform workspaces
│   └── prod-ssg-prj-data        # Production Data Platform, Dataform runs, Knowledge Catalog, BigQuery Billing Export, and Data Studio
├── Agent Platform Projects
│   ├── dev-ssg-prj-agents       # Development agent runtimes and harness testing
│   └── prod-ssg-prj-agents      # Production agent execution runtimes (Google ADK on Cloud Run)
└── Enterprise Applications Project
    └── prod-ssg-prj-agent-apps  # Production Gemini Enterprise workplace interface (@sgb-smit.group)
```

### Core Technology Stack
- **Ingestion**: Serverless Python container jobs executed on Google Cloud Run Jobs, triggered by Cloud Scheduler (Cloud Composer to be introduced when there is a justified need for it when more integrations are planned).
- **Storage & Data Platform**: Google Cloud Storage (raw staging) and Google BigQuery (analytical warehouse).
- **Data Modeling**: Google Cloud Dataform (SQLX) enforcing a four-tier Medallion architecture (`landing`, `staging`, `mart`, `serving`).
- **Metadata & Catalog**: Google Knowledge Catalog (Dataplex Universal Catalog) for automated asset discovery, business glossaries, lineage tracking, and policy tag governance.
- **AI Agent Framework**: Evaluated developer harness in Git; Google Agent Development Kit (ADK) runtimes; Google Gemini Enterprise for business users.
- **Reporting & FinOps**: Google Data Studio connected natively to BigQuery billing exports and serving views.
- **Identity & SSO**: Native Google Workspace authentication (`*@sgb-smit.group`) with cross-project Google Cloud IAM service account boundaries.

---

## 3. Repository Structure

```text
├── AGENTS.md                                      # Primary agent guide and workspace instructions
├── README.md                                      # Repository overview and getting started guide
├── docs/                                          # OKF knowledge bundle, numbered in reading order (ADR-025)
│   ├── index.md                                   # OKF root index
│   ├── log.md                                     # Append-only chronological changelog
│   ├── 01-overview/                               # Two-pager and glossary
│   ├── 02-architecture/                           # arc42 chapters 01 to 11
│   │   └── concepts/                              # One technical concept per file
│   ├── 03-decisions/                              # Architecture Decision Records
│   ├── 04-governance-operating-model/             # Component cards, playbooks, runbooks (ADR-020)
│   └── 05-standards/                              # OKF authoring rules, corporate identity, branch policies
└── .agents/
    ├── agents/                                    # Specialist AI agent personas
    │   ├── analytics-engineer.md
    │   ├── architect-governance.md
    │   ├── infra-engineer.md
    │   ├── qa-release.md
    │   └── requirements-planner.md
    ├── harness/                                   # Platform SDLC runner and config
    │   ├── config.json
    │   └── run_loop.py
    ├── mcp_config.json                            # Model Context Protocol server configuration
    ├── rules/
    │   └── ticket-standards.md                    # Work item and task naming standards
    └── skills/
        └── sgb-sprint-planner/                    # Central sprint planning skill
            ├── SKILL.md
            └── templates/                         # Work item markdown templates
```

---

## 4. Backlog and Ticket Standards

All work items created in Azure DevOps and ServiceNow follow the Scrum hierarchy:

```text
Epic (Strategic Vision)
 └── Feature (Platform Capability)
      └── Product Backlog Item (User Story & Acceptance Criteria)
           └── Task (Technical Execution: Business Need, To Do, Definition of Done)
```

### Title Convention
Every ticket must use the standardized prefix:
```text
[SGB-DP][<Area>] <Title>
```
*Examples:*
- `[SGB-DP][Platform] SGB Agentic Data Platform Foundation`
- `[SGB-DP][BigQuery] BigQuery Landing Zone & Datasets`
- `[SGB-DP][Dataform] Configure Staging Models and Assertions`

### Task Description Requirements
Every Task description must include three mandatory sections:
1. **Business Need**: Context, rationale, and the specific problem solved.
2. **To Do**: Actionable checklist of implementation steps (`- [ ]`).
3. **Definition of Done (DoD)**: Objective checklist required before closing the task.

### Time Booking
When booking project hours in Zep, use the project prefix: `SGB-DP`.

---

## 5. Development Workflow for Engineers and New Hires

1. **Clone the Repository**:
   ```bash
   git clone git@ssh.dev.azure.com:v3/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform
   ```

2. **Familiarize with the Architecture**:
   - Read [docs/02-architecture/index.md](docs/02-architecture/index.md) and [docs/02-architecture/01_introduction_and_goals.md](docs/02-architecture/01_introduction_and_goals.md).
   - Review the architectural decisions in [docs/03-decisions/README.md](docs/03-decisions/README.md).

3. **Using AI Coding Assistants and Engineering Workflows**:
   - Open this workspace in your AI coding assistant or preferred IDE.
   - The assistant automatically detects `.agents/skills/sgb-sprint-planner`, `.agents/rules/`, and `AGENTS.md`.
   - Use the assistant to draft sprint tasks, generate Dataform definitions, and validate architectural compliance.
