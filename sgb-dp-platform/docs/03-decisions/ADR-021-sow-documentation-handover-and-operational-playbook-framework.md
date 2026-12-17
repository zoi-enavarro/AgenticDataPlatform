---
type: ArchitectureDecision
title: "ADR-021: SOW Documentation Handover Standards, Operational Runbooks, and Incident Playbook Framework"
status: stable
---

# ADR-021: SOW Documentation Handover Standards, Operational Runbooks, and Incident Playbook Framework

## Status
Accepted - 2026-11 (`AB#57242`)

## Context
In October 2026, project leadership and SGB stakeholders (Dr. René Külheim, Marina Surendra, and Nithin Kumara Narayanaswamy Teekaramanaa) established that Statement of Work (SOW) milestone completion across workstreams WS01–WS06 requires a formal, traceable handover. Previously, the platform's Definition of Done (DoD) lacked explicit documentation packaging and customer sign-off criteria, creating ambiguity over whether merged code on `main` was formally accepted.

Furthermore, technical documentation historically blurred the boundaries between deterministic, step-by-step developer execution instructions and managerial incident escalation protocols. As the platform transitions to operational maturity, SGB requires clear operational runbooks for engineers and separate incident decision playbooks for platform leads and business owners.

Additionally, external enterprise architecture tooling (SAP LeanIX integration with Google Agent Registry) requires explicit security alignment with the platform's keyless Workload Identity Federation baseline (ADR-008).

## Decision

We decide to codify the formal **SOW Documentation Handover Standards, Operational Runbooks, and Incident Playbook Framework** for the SGB-SMIT Agentic Data and AI Platform:

1. **Two-Pillar SOW Definition of Done (DoD)**:
   Every SOW deliverable across workstreams WS01–WS06 is formally complete only when two artifacts are delivered and accepted:
   - **Pillar 1 (Formal Documentation)**: A customer-facing concept, architecture blueprint, and operational runbook in the Zoi documentation format (`.docx`) and controlled vector PDF copy.
   - **Pillar 2 (Live Demonstration)**: A structured demonstration and verification checklist executed against the deployed environment (`dev` or `prod`).

2. **Modular Handover Packaging**:
   Sprint deliverables are organized into domain packages under workspace `docs/handover/sprint-<N>/`:
   - `00_Audit_and_Handover_Index`: Executive audit matrix, SOW traceability, and customer sign-off register.
   - `01_GCP_5_Project_Topology_and_Infrastructure`: 5-project layout, Terraform IaC, FinOps labeling, and network security.
   - `02_CI_CD_and_Pipeline_Architecture`: Centralized pipeline templates, WIF keyless auth, and 4-eyes PR governance.
   - `03_BigQuery_Governance_and_Access_Control`: Two-tier IAM split, Cloud Identity taxonomy, and Dataplex column policy tags.
   - `04_Agent_and_MCP_Delivery_Platform`: ADK agent runtimes, FastMCP microservices, 5-stage deployment, and LeanIX discovery.
   - `05_Data_Platform_Architecture_Medallion_and_Cortex_Foundation`: Flagship data platform package covering Cloud Run ingestion, 4-tier BigQuery Medallion Lakehouse, Dataform Cortex V7 toolchain, relational PK/FK constraints, and Google Knowledge Catalog grounding.

3. **Strict Separation of Runbooks vs. Playbooks**:
   - **Operational Runbooks (`RB-XX`)**: Deterministic, ordered, step-by-step technical instructions for platform and analytics engineers. Must contain exact CLI commands, expected console outputs, validation queries, and rollback steps. Zero business or policy decisions.
   - **Incident / Decision Playbooks (`PB-XX`)**: Managerial decision trees for platform leads and product owners. Must specify trigger conditions, incident RACI matrices, escalation paths, and communication protocols. Zero command-level scripts; strictly links back to Runbooks for execution. At most two playbooks per domain document.

4. **Multi-Source Evidence Grounding & Traceability**:
   All documentation must be grounded in the live codebase and commit history on `main` across all six SGB repositories (`sgb-dp-platform`, `sgb-dp-pipeline-templates`, `sgb-dp-agents`, `sgb-dp-mcp`, `sgb-dp-data-integrations`, `sgb-dp-data-modelling`). Every deliverable is mapped to Azure Boards work item IDs (`AB#...`) and governing ADRs (`ADR-001` through `ADR-018`). Code-to-doc drift is tracked via an automated audit manifest (`audit_manifest.json`).

5. **External References Registry**:
   Vendor documentation is referenced via a central registry (`references/external_links.yaml`) rather than duplicated. Each entry tracks vendor, product version, last-verified date, and SGB-specific architecture deltas.

6. **SAP LeanIX Service Account Key Exception**:
   SAP LeanIX AI Agent Discovery authenticates with Google Cloud via a dedicated Service Account key. As an explicit, approved exception to the keyless principle in ADR-008:
   - The Service Account is granted minimal read-only permissions (`roles/browser` and `roles/agentregistry.viewer`).
   - IAM bindings are restricted strictly to `ssg-prj-agents-dev` and `ssg-prj-agents-prod` (never organization or folder level).
   - The key has a designated corporate owner (`EXT-Rauser@sgb-trafo.de` / SGB IAM Lead) and a mandatory 90-day rotation procedure.

## Alternatives Considered

### Alternative 1: Code-Only Definition of Done (Git PR Merges)
- **Rejection Rationale**: Merging code into Git proves technical functionality but fails to provide operational knowledge transfer, governance compliance, or formal customer acceptance for Dr. René Külheim and SGB stakeholders.

### Alternative 2: Combined Monolithic Runbook/Playbook Documents
- **Rejection Rationale**: Mixing CLI shell scripts with executive escalation decisions creates confusing documents that serve neither developers executing deployments nor leads managing incident responses.

### Alternative 3: Ad-hoc Manual Wiki Documentation
- **Rejection Rationale**: Static wikis drift rapidly from deployed code, lack commit-level traceability, and do not provide version-controlled, professional deliverable artifacts suitable for customer sign-off.

## Consequences

### Positive
- **Clear SOW Sign-Off Criteria**: Dr. René Külheim and SGB stakeholders have unambiguous criteria for accepting sprint deliverables.
- **Operational Clarity**: Engineers have copy-pasteable runbooks with exact error paths; leads have concise incident decision trees with clear RACI ownership.
- **Zero Hallucination / Drift**: Grounding documentation in `audit_manifest.json` ensures all claims reflect real deployed code and commit hashes.
- **Controlled Security Exception**: The LeanIX Service Account key is explicitly governed, scoped, and auditable rather than existing as unmanaged shadow credentials.

### Negative
- **Documentation Maintenance**: Sprint closures require generating audit manifests, running compliance scans, and verifying external links.
- **Dual Deliverable Formats**: Requires maintaining both editable Word sources (`.docx`) and controlled vector PDFs.

### Neutral
- Authoritative architectural truth remains in `sgb-dp-platform/docs/`, while customer-facing milestone packages reside in `docs/handover/sprint-<N>/`.

## Addendum (2026-12, `AB#57242`)
- Handover package `01_*` reflects the 7-project GCP topology; `05_*` covers the 5-layer Cortex V7 Medallion (`00_governance`–`05_application`, [ADR-026](ADR-026-dataform-governance-application-layers-and-cortex-v7.md)); ADR traceability spans `ADR-001`–`ADR-026` alongside [ADR-025](ADR-025-unified-docs-directory-as-single-okf-bundle.md) `docs/` bundles.
