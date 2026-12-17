# SGB Agentic Data and AI Platform - Agent Guide

Welcome to the central repository for AI agent instructions, skills, rules, and backlog management workflows for the **SGB Agentic Data and AI Platform** (`SGBSMIT Agentic Data and AI Platform`).

---

## 1. Project Overview & Principles

- **Project**: SGB Agentic Data and AI Platform (`SGBSMIT`)
- **Process Template**: Azure DevOps Scrum (`Epic` → `Feature` → `Product Backlog Item` → `Task`)
- **Time Booking Code**: When booking in Zep, use the prefix `SGB-DP`.
- **Naming Conventions**: All tickets and work items must start with `[SGB-DP][<Area>]`.

---

## 2. Shared Skills & Capabilities

This repository includes project-level skills under `.agents/skills/`:

### `sgb-sprint-planner` (`.agents/skills/sgb-sprint-planner/`)
Standardized skill for planning and creating Azure DevOps tickets:
- Generates uniform Epics, Features, Product Backlog Items, and Tasks.
- Enforces mandatory task sections:
  1. **Business Need**
  2. **To Do**
  3. **Definition of Done (DoD)**
- Automates ticket publishing and parent-child linking using the Azure DevOps MCP server.
- Follows a **Review & Confirm** workflow before updating boards.

Templates are available in [`.agents/skills/sgb-sprint-planner/templates/`](./.agents/skills/sgb-sprint-planner/templates/):
- `epic-template.md`
- `feature-template.md`
- `pbi-template.md`
- `task-template.md`

---

## 3. Azure DevOps Integration & MCP Setup

This repository is pre-configured with `.agents/mcp_config.json` for Azure DevOps using Azure CLI token authentication (`azcli`):

```json
{
  "mcpServers": {
    "azure-devops": {
      "command": "npx",
      "args": [
        "-y",
        "@azure-devops/mcp",
        "SGBSMIT",
        "--authentication",
        "azcli"
      ]
    }
  }
}
```

### Pre-requisites for Colleagues
1. **Node.js** (v18+) installed.
2. **Azure CLI** (`az`) installed (e.g. `brew install azure-cli`).
3. Azure DevOps permissions on project `SGBSMIT Agentic Data and AI Platform`.
4. **Authentication with Azure CLI**:
   SGB corporate external accounts (`EXT-...@sgb-trafo.de`) authenticate against the `SGB SMIT Group` Entra ID tenant (`b3ea9958-55de-4c08-9b2c-17b86884f68e`) without Azure cloud subscriptions. You **must** pass `--allow-no-subscriptions`:
   ```bash
   az login --allow-no-subscriptions
   ```
   > [!IMPORTANT]
   > Omitting `--allow-no-subscriptions` will cause Azure CLI to fail with `No subscriptions found for EXT-...@sgb-trafo.de`, preventing the MCP server from obtaining an access token.
   > Tokens are cached by MSAL in `~/.azure/msal_token_cache.json` and automatically refreshed. You only need to run this once per session or when the Entra ID conditional access session expires.

---

## 4. Work Item Standards Summary

| Element | Format / Requirement |
|---|---|
| **Title** | `[SGB-DP][<Area>] <Title>` |
| **Hierarchy** | `Epic` → `Feature` → `Product Backlog Item` → `Task` |
| **Task Content** | Must contain **Business Need**, **To Do** (checklist), and **Definition of Done** (checklist) |
| **Project** | `SGBSMIT Agentic Data and AI Platform` |
| **Default Sprint** | Current active sprint (query via Azure DevOps `work` tool with `timeframe: "current"`, e.g. `SGBSMIT Agentic Data and AI Platform\Sprint <N>`; never hardcode `Sprint 1`) |
| **Activity Types** | `Development`, `Design`, `Requirements`, `Testing`, `Documentation` |

---

## 5. System Architecture and Platform Guidelines

All platform development and question answering must conform to the Open Knowledge Format (OKF) knowledge graph, the arc42 system architecture, and the Governance & Operating Model:

- **Platform Knowledge Graph (OKF Root Index — Start Here)**: [docs/index.md](docs/index.md)
  - **Mandatory OKF Traversal Rule**: Always read [docs/index.md](docs/index.md) first to locate the exact concept card, playbook, runbook, or ADR. For questions on **domain ownership (`Controlling`, `SCM`, `S&OP`), data access, operating-company visibility (Regensburg vs. Netherlands), sensitivity tiers, or compliance**, go directly to [docs/04-governance-operating-model/faq.md](docs/04-governance-operating-model/faq.md) and [docs/04-governance-operating-model/components/data-product-owner.md](docs/04-governance-operating-model/components/data-product-owner.md). Do not guess file paths or scan `.agents/harness/config.json` or `infra/` before checking [docs/index.md](docs/index.md).
- **Governance & Operating Model Index**: [docs/04-governance-operating-model/index.md](docs/04-governance-operating-model/index.md) (and [Governance FAQ](docs/04-governance-operating-model/faq.md))
- **Architecture Index (arc42)**: [docs/02-architecture/index.md](docs/02-architecture/index.md)
- **Architecture Decisions (ADRs)**: [docs/03-decisions/README.md](docs/03-decisions/README.md)
- **Glossary & Platform Overview**: [docs/01-overview/glossary.md](docs/01-overview/glossary.md) and [docs/01-overview/two-pager.md](docs/01-overview/two-pager.md)

### Key Architectural Guardrails
1. **Google-Native Managed Services**: The platform uses Cloud Storage, BigQuery, Dataform, Google Knowledge Catalog (Dataplex), Cloud Run Jobs, and Data Studio. Cloud Composer will be introduced when there is a justified need for it when more integrations are planned. Do not propose or introduce third-party platforms or heavy clusters (e.g. Apigee, Kubernetes) without an explicit architectural change review.
2. **Medallion Data Progression**: BigQuery datasets follow the 5-layer Cortex V7 progression: `prelanding_*` (e.g. `prelanding_sap`, `dlt` watermarks and ingestion staging) -> `landing_*` (e.g. `landing_sap`, raw Cortex V7 CDC tables) -> `staging` (cleansed, typed, and asserted via `staging_assertions`) -> `mart` (`mart_shared`, `mart_controlling`, `mart_scm`, `mart_sop` dimensional facts and conformed dimensions) -> `serving_*` (governed Authorized Views with Dataplex dynamic masking; thin company/domain consumption datasets `app_<company>_<site>_<domain>` expose Authorized Views strictly downstream of `serving`), plus the `governance` control-plane dataset. There is no `foundation_*` layer. See `sgb-dp-data-modelling/AGENTS.md`.
3. **Agent Separation**: Business logic must reside in Dataform models and BigQuery serving views. Agents act strictly as thin orchestrators and must never contain hard-coded business rules or calculations.
4. **FinOps Tagging**: All resources managed via Terraform must declare mandatory labels: `environment`, `managed_by`, `cost_center`, and `team`.
5. **Documentation Tone**: Maintain a clear, professional engineering tone across all documentation and comments. Refrain from using emojis, icons, smilies, and unnecessary jargon.
6. **Hub-and-Spoke Citizen Enablement**: Core engineering (Hub) builds governed data products; business units (Spokes) build no-code conversational agents in Gemini Enterprise.
7. **Enterprise Traceability (LeanIX & ServiceNow)**: Platform assets register in SGB's LeanIX EAM catalog; production deployments adhere to ServiceNow IT change control.
8. **Tangible Sprint Deliverables**: Business users must receive something they can actually use from early sprints (for example, prototype agents grounded in business data exports) while the backend pipelines are still being engineered.
9. **Work in Progress Limit**: No more than three workstreams are active in any sprint, and no individual is the accountable owner of two active workstreams at once. Starting new work requires explicitly stopping something and saying so in the Azure DevOps (`SGBSMIT`) sprint board.
10. **External Dependencies Are Delivery Items**: Every approval, credential, and licence needed from SGB is tracked as a delivery item in Azure DevOps (`SGBSMIT`) with a named owner on both sides and request-by, escalate-by, and needed-by dates. Scope blocked past its needed-by date is removed from the sprint visibly, not carried as a hidden commitment.
11. **Open Knowledge Format (OKF)**: Permanent architectural concepts, operational patterns, and governance policies are managed as a version-controlled graph of markdown files under `docs/`, which is the single OKF bundle of this repository (bundle root: [docs/index.md](docs/index.md); code repositories such as `sgb-dp-agents` use `.okf/` instead, see [ADR-025](docs/03-decisions/ADR-025-unified-docs-directory-as-single-okf-bundle.md)); every document in `docs/` carries OKF frontmatter with at least `type` and `title` (see [ADR-007](docs/03-decisions/ADR-007-open-knowledge-format-and-repository-architecture.md) and [ADR-025](docs/03-decisions/ADR-025-unified-docs-directory-as-single-okf-bundle.md)). `docs/` is numbered in reading order: `01-overview` (two-pager, glossary), `02-architecture` (arc42 and technical concepts), `03-decisions` (ADRs), `04-governance-operating-model` (component cards, playbooks, runbooks, FAQ), `05-standards` (authoring rules). When seeking platform context, always start at [docs/index.md](docs/index.md) and look up unfamiliar terms in [docs/01-overview/glossary.md](docs/01-overview/glossary.md) rather than guessing file paths or appending large unstructured blocks to `AGENTS.md`.
12. **DevOps Tickets vs. OKF Boundary**: Azure DevOps (`SGBSMIT`) is the primary system of record for all active work items, transient troubleshooting notes, incident reports, temporary workarounds, and escalation context. OKF is strictly reserved for permanent, constitutional, and foundational platform knowledge. Do NOT record transient bugs, temporary gateway bypasses, or active support ticket notes in OKF; keeping transient context in Azure DevOps ensures it archives naturally when tickets are closed, preventing LLMs and engineers from hallucinating resolved issues as active blockers.
13. **Official SGB Corporate Identity Only**: Never use `@zoi.tech` addresses anywhere within the SGB project, including Terraform IAM bindings, service account delegations, documentation, backlog tickets, commit authorship, or configuration files. Always use official SGB corporate accounts (`@sgb-trafo.de` or `@sgb-smit.group`) and platform Service Accounts.
14. **Agent & MCP Delivery Pipelines**: Autonomous agents live exclusively under `sgb-dp-agents/agents/<name>/` and MCP servers live under `sgb-dp-mcp/mcp/<name>/`. Agents operate with a deterministic two-tier single-engine topology: dev engine (`environments.dev.live`) in `ssg-prj-agents-dev` and prod engine (`environments.prod.live`) in `ssg-prj-agents-prod`. `pipelines/agent-delivery.yml` (from `sgb-dp-pipeline-templates`) runs two main stages:
    - Stage `CheckAndTest`: skill, layout, manifest, environment isolation, evaluation set and governance checks (`agent_check.py check --all`, ADR-014, ADR-016, ADR-017), unit tests, and the Antigravity PR review gate.
    - Stage `DeployAgent` (parameterized by `environmentName`): Vertex AI Agent Engine deployment, WIF principal IAM binding, Agent Registry registration, Gemini Enterprise listing bound to `environments.<env>.<slot>.listing_users` (ADR-014), live verification and smoke test. Pull requests targeting `develop` run a `dev` preview deploy (or pause at `ManualValidation@1` on `NeedsHumanDevDeployConfirm`); merges to `develop` deploy to `dev`; `develop` -> `main` promotion PRs run mandatory review and merges to `main` deploy to `prod` at the `agentic-apps-prod` approval gate (four-eyes principle, [ADR-023](docs/03-decisions/ADR-023-per-environment-pr-review-modes-and-human-override.md)). Manual runs also offer `RollbackAgent` and `RetireAgent` stages.
    The live ADR-017 evaluation (`agent_check.py eval <name>`) runs on demand, the pipeline checks the eval sets. Shared agent libraries (`libs/sgb_agent_auth`, `libs/sgb_agent_monitoring`, `libs/sgb_ge_connectors`) provide delegated OAuth, feedback/telemetry/FinOps labels, and M365 connectors. `sgb_contract_agent` keeps a documented `dev.canary` exception ([ADR-009](docs/03-decisions/ADR-009-agent-platform-environments-isolation-and-promotion.md) section 3, [ADR-022](docs/03-decisions/ADR-022-agent-gateway-posture.md) section 5). `pipelines/mcp-delivery.yml` follows the same checks-then-deploy pattern for MCP servers. Manifest configurations live in committed `agents/<name>/agent.yaml` (`schema_version: 2`) and `mcp/<name>/mcp.yaml`. Secrets are injected via Azure DevOps variable groups and Google Secret Manager. Zero laptop deployments; all deployments execute exclusively through Azure DevOps WIF runners. See [`docs/02-architecture/concepts/agent-delivery-pipeline.md`](docs/02-architecture/concepts/agent-delivery-pipeline.md) for the architectural specification.
15. **Mandatory Four-Eyes Principle & Pull-Request-Only Governance (ADR-009)**: Never commit or push directly to `main` in any platform repository (`sgb-dp-platform`, `sgb-dp-agents`, `sgb-dp-mcp`, `sgb-dp-pipeline-templates`, `sgb-dp-data-modelling`, `sgb-dp-data-integrations`). All changes (code, infrastructure, pipeline templates, and ADRs) must be developed on feature branches and submitted via Azure DevOps Pull Requests. Every Pull Request and production deployment enforces the four-eyes principle (`requesterCannotBeApprover: true`): the author or requester cannot approve their own PR or production release, and all CI/CD validation gates must pass before merge.
16. **SGB-SMIT Corporate Identity Colors**: All diagrams, images, and visual deliverables use only the SGB-SMIT corporate identity palette defined in [docs/05-standards/sgb-corporate-identity.md](docs/05-standards/sgb-corporate-identity.md) (primary blue `#004899`, dark blue `#00316C`, teal `#007695`, dark teal `#004558`, orange `#EB6209` as accent only, greys `#555555` / `#888888` / `#E9E9E9` / `#F6F6F6`). Prefer inline Mermaid diagrams styled with the SGB-SMIT palette so they render directly in Markdown.


---

## 6. Specialist Agent Personas

Specialist agent personas are defined under [`.agents/agents/`](./.agents/agents/) to automate engineering, governance, and backlog refinement workflows across the SGB platform:

| Agent Persona | Definition File | Primary Focus | Workstream Mapping |
|---|---|---|---|
| **Requirements Planner** | [`requirements-planner.md`](./.agents/agents/requirements-planner.md) | Azure DevOps Scrum backlog refinement, PBI/Task authoring using `sgb-sprint-planner`, WIP limits, and dependency tracking | WS4 (Flagship Agents), WS5 (Enablement) |
| **Architect & Governance** | [`architect-governance.md`](./.agents/agents/architect-governance.md) | arc42 standards, 100% EU residency, Dataplex Policy Tags, domain boundaries, zero-key authentication, and LeanIX/ServiceNow alignment | WS6 (Governance & Access), WS2 (Field Mapping) |
| **Analytics Engineer** | [`analytics-engineer.md`](./.agents/agents/analytics-engineer.md) | Google Cloud Dataform (SQLX), Medallion progression (`prelanding` → `landing` → `staging` → `mart` → `serving`, plus thin `app_*` views over `serving`), assertions, unit testing, and agent separation | WS2 (Field Mapping), WS1 (Ingestion) |
| **Infrastructure Engineer** | [`infra-engineer.md`](./.agents/agents/infra-engineer.md) | Modular Terraform for the 7-project GCP topology (`ssg-prj-agent-apps-prod`, `ssg-prj-agents-dev`, `ssg-prj-agents-prod`, `ssg-prj-data-dev`, `ssg-prj-data-prod`, `ssg-prj-networking-hub`, `ssg-prj-shared-services`), FinOps labeling, and Azure DevOps CI/CD pipelines | WS3 (Infra & CI/CD), WS1 (Connectivity) |
| **QA & Release Gatekeeper** | [`qa-release.md`](./.agents/agents/qa-release.md) | Automated validation gates (`terraform validate`, `dataform compile`, FinOps checks), Conventional Commits, and advancing tickets to `In Review` | All Workstreams / Cross-cutting |

### SDLC Harness
The environment runner and project configuration are located in [`.agents/harness/`](./.agents/harness/):
- `config.json`: Project IDs, approved area prefixes, sprint iterations, FinOps label declarations, and workstream owners.
- `run_loop.py`: Helper CLI for environment readiness checks, workstream status, and ticket validation.


