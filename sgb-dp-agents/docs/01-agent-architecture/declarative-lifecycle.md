---
type: TechnicalConcept
title: "Declarative 5-Stage Agent Lifecycle"
status: stable
---

# Declarative 5-Stage Agent Lifecycle

## 1. Overview & Declarative Contract

Every AI agent in `sgb-dp-agents` is governed by a declarative manifest file: `agent.yaml` (Schema Version 2). This manifest defines identity, business boundaries, tools, egress policies, target environments, and quality gates.

The lifecycle consists of 5 deterministic stages:

```mermaid
flowchart LR
    S0["0. Scaffold<br/>(templates/agent/)"] --> S1["1. Build<br/>(Code & Manifest)"]
    S1 --> S2["2. Eval<br/>(Golden Gate)"]
    S2 --> S3["3. Deploy<br/>(Reasoning Engine)"]
    S3 --> S4["4. Publish<br/>(Gemini Enterprise)"]
    
    style S0 fill:#F1F5F9,stroke:#004772,stroke-width:2px
    style S1 fill:#F1F5F9,stroke:#004772,stroke-width:2px
    style S2 fill:#00A4B3,stroke:#004772,color:#FFFFFF,stroke-width:2px
    style S3 fill:#004772,stroke:#00A4B3,color:#FFFFFF,stroke-width:2px
    style S4 fill:#004772,stroke:#00A4B3,color:#FFFFFF,stroke-width:2px
```

## 2. The 5 Lifecycle Stages

### Stage 0: Scaffold
- **Mechanism**: Invoked via `.agents/skills/scaffold-agent/` copying `templates/agent/`.
- **Identity Enforcement**: Agents must declare an `agent_id` adhering to the SGB-SMIT Group Naming Convention: `[Country]-[Company]-[Department]-[Function]` (e.g. `GLB-GRP-LEGAL-ContractReview`).
- **Template Isolation**: Pinned to template schema v2.

### Stage 1: Build & Static Validation
- **Local Developer Gate**: `tasks.py check <name>` (or `tasks.py check --all`).
- **Validation Rules**:
  1. Manifest structure and required fields.
  2. No remaining template placeholders (`{{`).
  3. Valid tool declarations (`own`, `mcp`, `google`, `apis`, `agents`).
  4. Unit test execution without external model calls (`pytest -q`).
  5. Package import verification (`uv run python -c "import <name>"`).

### Stage 2: Quality Evaluation Gate
- **Execution**: `tasks.py eval <name>`.
- **Golden Test Sets**: Ground-truth datasets located in `agents/<name>/tests/eval/`.
- **Scoring Dimensions**:
  - `tool_trajectory_avg_score` (default threshold: $\ge 0.85$): Tool call order and parameter correctness.
  - `response_match_score` or `rubric_based_final_response_quality_v1` (threshold: $\ge 0.50$): Factual accuracy and business policy compliance evaluated by LLM-as-a-judge.
- **Pass Stamp**: On successful evaluation, a cryptographically stamped `.eval-pass.json` is generated. Deployment is strictly blocked if this pass stamp is absent or stale.

### Stage 3: Deployment & GitOps Promotion (Azure DevOps CI/CD)
- **Engine Creation**: Executed exclusively by `pipelines/agent-delivery.yml` in `sgb-dp-pipeline-templates` using `agents/scripts/agent_deploy.py`.
- **Target Topology**: Deploys containerized Reasoning Engine to `ssg-prj-agents-dev` (development) or `ssg-prj-agents-prod` (production) in `europe-west1`.
- **Development Deployment (Automated on PR & Merge)**:
  - Every Pull Request targeting `main` and every push to `main` touching an agent triggers CI build validation, contract checks, and quality evaluation (`tasks.py eval`).
  - Upon passing checks, the agent automatically deploys to `ssg-prj-agents-dev` (`live` slot) and registers in the Dev Gemini Enterprise application (`gemini-enterprise-app-dev_1789459096736`).
- **Production Promotion (Strictly Manual Trigger)**:
  - **No Auto-Deploy to Production**: Merging an approved PR into `main` **NEVER** automatically deploys to production.
  - **Manual Trigger in Azure DevOps**: Promotion to production is strictly an intentional, manual operation triggered by a release engineer via the Azure DevOps UI (**Pipelines** > **sgb-dp-agents** > **Run pipeline**) against branch `main`.
  - **Execution Parameters**:
    - `agentName` (*Agent folder under agents/*): Name of the agent to promote (e.g. `sgb_contract_agent`).
    - `environmentName` (*Environment*): Set to `prod` (defaults to `dev`).
    - `slot` (*Engine slot*): Kept as `live`.
    - `action` (*Action*): Set to `deploy` (or `rollback` / `retire`).
    - `rollbackEngine` / `retireEngine`: Kept as `none` (default).
- **Mandatory Four-Eyes Approval Gate**:
  - Production deployments target the Azure DevOps environment `agentic-apps-prod`.
  - The pipeline automatically pauses at an Environment Approval Check requiring sign-off from an authorized approver (e.g. Lead Architect or Release Gatekeeper).
  - The platform enforces `requesterCannotBeApprover: true` (planned for prod environment pending final confirmation with Nithin); the engineer who triggered the pipeline run cannot approve their own release.
- **Engine Safety**: Protected engines (`protected: true` in `agent.yaml`) cannot be overwritten by dev pipelines.

### Stage 4: Publication & Enterprise Sharing
- **Registration**: Registers deployed engine with Google Cloud Discovery Engine / Gemini Enterprise in project `ssg-prj-agent-apps-prod` (location `eu`), targeting the Dev app (`gemini-enterprise-app-dev_1789459096736`) for dev or the Production app (`gemini-enterprise-app-prod`) for prod.
- **Listing Access Control**: Configured via the `listing_users` array in `agent.yaml`. Direct individual IAM assignment (`roles/discoveryengine.agentUser`) grants access exclusively to authorized personnel.

## 3. Manifest Schema v2 Reference

```yaml
schema_version: 2
template_version: 1.4.0
name: sgb_contract_agent
agent_id: GLB-GRP-LEGAL-ContractReview
display_name: sgb-contract-agent
description: "Multi-BU contract review agent for SGB-SMIT (Stage 1 & Stage 2)."
owner: "Bernhard Kühn"
business_units: [dt, pt, lpt]
department: legal
service_account: sa-sgb-contract-agent

tools:
  own: [load_business_unit_checklist, extract_contract_text_from_pdf]
  mcp:
    - name: sgb-docx-templater-mcp
      version: 0.1.0
      env_var: DOCX_MCP_URL

environments:
  dev:
    live:
      engine: "6302809668737564672"
      region: europe-west1
      protected: false
      gateway_attached: false
      listing_users:
        - bernhard.kuehn@sgb-smit.group

quality:
  tool_trajectory_avg_score: 0.90
  response_match_score: 0.50
```

## 4. Cross-References
- [Overview](overview.md)
- [Evaluation and Golden Datasets](../02-agent-development-guide/evaluation-and-golden-datasets.md)
- [Deploy Runbook](../03-runbooks/deploy-and-publish-agent-to-gemini-enterprise.md)
