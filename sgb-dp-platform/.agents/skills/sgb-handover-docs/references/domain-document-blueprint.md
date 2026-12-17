# Domain Document Blueprint & Structure Standard

This blueprint defines the mandatory six-section structure for all technical handover domain documents (01 through 05) within the SGB Agentic Data and AI Platform.

---

## Standard Section Outline

### 1. Executive Summary & Purpose
- **Context & Objective**: High-level problem statement, business driver, and architectural scope.
- **Statement of Work (SOW) Alignment**: Explicit table mapping the document contents to official SOW deliverable codes (`D1.1`–`D5.4`), verbatim descriptions, and planned finalization.
- **Target Audience & Responsibilities**: Primary SGB stakeholders, operating units, and platform engineering roles.

### 2. Architecture & Design Principles
- **Target Topology & Container Architecture**: C4 Level 2 Container Diagram embedding the rendered PNG, C4 Element Catalog, and C4 Legend.
- **Governing Architecture Decision Records (ADRs)**: Explicit traceability table listing applicable ADRs (`ADR-001` through `ADR-016`), status, and architectural impact.
- **Data & Execution Flows**: Sequence diagrams or runtime interaction flows describing component interactions.
- **Document 05 Flagship Additions**: C4 Level 3 Component Diagram for the Python/Cortex engine, Relational Lakehouse ERD, and the Zoi Data Engineering 4-tier Medallion Layer Stack (`landing_sap` + conversational uploads → `staging` → `mart` → `serving`).

### 3. Repository & Implementation Inventory
- **Codebase Grounding & Repository Mapping**: File tree inventory of implementing directories across the six platform repositories.
- **Commit Traceability Matrix**: Deterministic mapping of commit SHAs, dates, `@sgb-trafo.de` authors, commit messages, and `AB#...` Azure DevOps IDs.
- **Deployed Cloud Resources**: Exact project IDs, Cloud Run services, BigQuery datasets, Vertex AI endpoints, or Terraform state files.

### 4. Security, Governance & Compliance
- **Identity & Access Management (IAM)**: Two-tier IAM split, Cloud Identity group taxonomy (`@sgb-smit.group`), and service account entitlements.
- **End-User Identity Principle**: User identity strictly dictates data visibility. Agents and MCP microservices propagate OAuth tokens; zero privilege escalation via service account delegation.
- **Data Protection & Guardrails**: Dataplex policy tags, Sensitive Data Protection (SDP) column masking, Model Armor policies, and EU residency (`europe-west1`).
- **External References Registry**: Formatted reference table citing vendor documentation links, product release stages, SGB-specific deltas, and last-verified dates.

### 5. Operational Runbooks & Playbooks
This section enforces a strict separation between ordered engineering execution (Runbooks) and governance incident escalation (Playbooks):

| Aspect | Runbook | Playbook |
|---|---|---|
| **Question Answered** | How do I perform task X? | What do we do when situation Y occurs, and who decides? |
| **Content** | Ordered CLI commands, parameters, expected outputs, rollback steps. | Incident triggers, roles, severity classification, escalation paths, approvals. |
| **Target Reader** | SGB Platform Engineer executing the procedure. | SGB Platform Leads, Product Owners, and Security Gatekeepers. |
| **Change Frequency** | Evolves with codebase, pipelines, and tooling updates. | Evolves with organizational governance, team roles, and policies. |
| **Verification Method** | Executed directly in `dev` environment with terminal output captured. | Tabletop review scenario conducted with SGB stakeholders. |

- **Scope Limit**: Each document must contain exactly the specified Runbooks (ordered execution steps) and at most two Playbooks (incident escalation workflows).

### 6. Live Demonstration & Verification Checklist
- **Demonstration Protocol**: Step-by-step verification script to execute live in front of Dr. René Külheim and SGB stakeholders.
- **Verification Matrix**: Checkboxes, verification targets, commands or console paths, expected results, and observed status.
- **Formal Sign-Off Block**: Designated signature and approval fields for Dr. René Külheim and lead platform reviewers.
