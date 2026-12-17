---
name: sgb-handover-docs
description: Audits, structures, and compiles the comprehensive SOW documentation handover bundle (Master Index, Domain Technical Packages, Operational Runbooks, and Incident Playbooks in Markdown, Zoi-branded Word DOCX, and headless vector PDF) for the SGB Agentic Data and AI Platform. Reconciles Azure DevOps work items, live repository reality on main, commit history (AB#...), and the official SOW tracking sheet.
---

# SGB Platform Handover Documentation Skill (`sgb-handover-docs`)

This skill orchestrates the creation, refinement, diagram rendering, and multi-format compilation of formal Statement of Work (SOW) handover deliverables for **Dr. René Külheim** (Head of Data & AI, Sign-off Authority), **Marina Surendra**, and **Nithin Kumara Narayanaswamy Teekaramanaa**. Every deliverable is grounded in live repository commits, Azure DevOps work items, governing ADRs, and the official SOW tracking sheet (`Personal Notes/deliverables_22.10.csv`).

---

## 1. Compliance Guardrails & Non-Negotiable Standards

1. **Strict Zero Reference and External Client Leakage (`AGENTS.md` Rule 5):**
   - Never mention external clients, external client agents, or read-only reference repositories anywhere in code, comments, Markdown, diagrams, DOCX, PDF, or Azure DevOps items.
2. **Corporate Identity (`sgb-dp-platform` Rule 13, `GEMINI.md`):**
   - Zero external consultancy email domains. Only `@sgb-trafo.de`, `@sgb-smit.group`, or `*.gserviceaccount.com`. Git author identity is `EXT-Rauser@sgb-trafo.de`. Zero Claude or AI attribution anywhere in commits, PR descriptions, or documents.
3. **Professional Engineering Tone (`sgb-dp-platform` Rule 5):**
   - Zero emojis, smilies, or decorative Unicode icons in any text, diagram, or table.
4. **Grounded Codebase Reality:**
   - Every architecture component, pipeline stage, and runbook step must be verified against actual code on `main` across the six repositories (`sgb-dp-platform`, `sgb-dp-pipeline-templates`, `sgb-dp-agents`, `sgb-dp-mcp`, `sgb-dp-data-integrations`, `sgb-dp-data-modelling`) and traced to `AB#...` commit SHAs.
5. **Operational Runbooks vs. Incident Playbooks (ADR-021):**
   - **Runbooks (RB):** Ordered, command-level procedures executed by engineers for routine deployment, credential rotation, and maintenance.
   - **Playbooks (PB):** High-severity incident triage workflows, decision trees, blast radius containment, and escalation matrices for leads and on-call responders (at most two playbooks per domain package).

---

## 2. Handover Package Architecture & Domain Ownership

The bundle produces six core packages located in `docs/handover/sprint-1-2/`:

| Package | Document Title | Primary Owner | Peer Reviewer(s) | SOW Deliverables | Key Diagrams | Runbooks & Playbooks |
|---|---|---|---|---|---|---|
| **00** | **Sprint 1–2 SOW Audit & Handover Index** | Philip Beyer / Marina Surendra / Daniel Rauser | Nithin Kumara Narayanaswamy Teekaramanaa | `D1.1`–`D1.5`, `D5.1`–`D5.4` | C4 Level 1 Platform System Context | Executive Sign-Off Protocol & Backlog Roadmap |
| **01** | **GCP 5-Project Topology & Infrastructure** | Emerson Navarro (`EXT-Navarr@sgb-trafo.de`) | Oliver Annau (`EXT-Annau@sgb-trafo.de`) | `D1.2`–`D1.4`, `D3.1`, `D3.3` | C4 Level 2 GCP 5-Project Container | `RB-01.1`, `RB-01.2`, `PB-01.1`, `PB-01.2` |
| **02** | **CI/CD & Pipeline Template Architecture** | Oliver Annau (`EXT-Annau@sgb-trafo.de`) | Emerson Navarro (`EXT-Navarr@sgb-trafo.de`) | `D1.5`, `D1.6`, `D2.7`, `D4.6` | C4 Level 2 CI/CD Pipeline Container | `RB-02.1`, `RB-02.2`, `PB-02.1`, `PB-02.2` |
| **03** | **BigQuery Governance & Access Control** | Nithin Kumara Narayanaswamy Teekaramanaa (`EXT-Naraya@sgb-trafo.de`) | Emerson Navarro (`EXT-Navarr@sgb-trafo.de`) | `D3.1`, `D3.2`, `D3.3` | C4 Level 2 BQ Governance Container | `RB-03.1`, `RB-03.2`, `PB-03.1`, `PB-03.2` |
| **04** | **Agent & MCP Delivery Platform** | Omar Safi (`EXT-Safi@sgb-trafo.de`) / Daniel Rauser | Nithin Kumara Narayanaswamy Teekaramanaa (`EXT-Naraya@sgb-trafo.de`) | `D4.1`, `D4.3`–`D4.7` | C4 Container & C4 Component (Runtime) | `RB-04.1`, `RB-04.2`, `PB-04.1`, `PB-04.2` |
| **05** | **Data Platform Architecture, Medallion Lakehouse & Cortex Foundation** | Nithin Kumara Narayanaswamy Teekaramanaa (`EXT-Naraya@sgb-trafo.de`) / Emerson Navarro | Simon Kretschmaier (`EXT-Kretsc@sgb-trafo.de`) / Oliver Annau | `D2.1`–`D2.9`, `D3.2` | C4 Container, C4 Component, ERD & Layer Stack | `RB-05.1`, `RB-05.2`, `PB-05.1`, `PB-05.2` |

---

## 3. Four-Phase Execution Workflow

### Phase 1: Multi-Source Evidence Harvesting
Run `harvest_repo_evidence.py` to index the entire codebase reality:
```bash
python3 .agents/skills/sgb-handover-docs/scripts/harvest_repo_evidence.py
```
- Ingests SOW tracking sheet (`Personal Notes/deliverables_22.10.csv`).
- Queries and maps live commit history (`AB#...`) across all 6 repositories.
- Parses ADR catalog (`ADR-001` through `ADR-018`) and OKF knowledge graph nodes.
- Produces: `docs/handover/sprint-1-2/audit_manifest.json`.

### Phase 2: Domain Markdown & C4 Diagram Authoring
Each domain owner refines their package in `docs/handover/sprint-1-2/md/` following `references/domain-document-blueprint.md`:
1. Verify live architecture and pipeline code in target repositories.
2. Draft or update corresponding Mermaid diagrams in `docs/handover/sprint-1-2/diagrams/` adhering to the Zoi Brand Palette (`#0A324E`, `#00A4B3`, `#004772`, `#F0F4F8`, `#C7D42E`).
3. Author the two operational Runbooks (step-by-step procedures with exact shell commands) and two incident Playbooks (severity matrix, triage flow, decision tree, blast radius containment).

### Phase 3: High-DPI Diagram Rendering
Render Mermaid diagrams to high-DPI PNGs (`scale=2`, white background) using headless Puppeteer:
```bash
# Render all diagrams:
python3 .agents/skills/sgb-handover-docs/scripts/render_all_diagrams.py

# Render only a specific package (e.g. Package 01):
python3 .agents/skills/sgb-handover-docs/scripts/render_all_diagrams.py 01
```
The script automatically discovers `mmdc`, applies `assets/mermaid-zoi-theme.json`, and injects `assets/puppeteer-config.json` (`pipe: true`) for sandbox-safe rendering.

### Phase 4: Compilation to Word DOCX & Vector PDF
Compile formal customer-facing deliverables using the corporate Word template:
```bash
# Compile all 6 packages:
python3 .agents/skills/sgb-handover-docs/scripts/build_sprint_1_2_handover.py

# Compile only a specific package (e.g. Package 03):
python3 .agents/skills/sgb-handover-docs/scripts/build_sprint_1_2_handover.py 03
```
- Output DOCX: `docs/handover/sprint-1-2/docx/*.docx`
- Output PDF: `docs/handover/sprint-1-2/pdf/*.pdf` (with headers, footers, pagination, and classification metadata).

### Phase 5: Automated Governance & Quality Gate
Run the automated compliance validator to verify zero drift:
```bash
python3 .agents/skills/sgb-handover-docs/scripts/verify_handover_compliance.py
```
Validates:
1. Complete manifest inventory across MD, DOCX, PDF, and PNG diagrams.
2. Zero forbidden reference repository or external client tokens (`AGENTS.md` Rule 5).
3. Zero unauthorized consultancy email domains (`Platform Rule 13`).
4. Zero emojis or informal formatting.
5. Sign-off authority presence (`Dr. René Külheim`).
6. Authorship and reviewer alignment against the SOW Governance Matrix.
