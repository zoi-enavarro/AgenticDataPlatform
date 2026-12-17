---
name: sgb-sprint-planner
description: >-
  Standardized sprint planning, backlog refinement, and ticket organization for the
  SGB Agentic Data and AI Platform. Guides agents in drafting consistent Epics, Features,
  Product Backlog Items (PBIs), and Tasks with Business Need, To-Dos, and Definition of Done,
  and publishing them to Azure DevOps.
---

# SGB-DP Sprint Planner Skill

This skill provides a standardized framework for planning, refining, and creating sprint tickets for the **SGB Agentic Data and AI Platform** (`SGBSMIT Agentic Data and AI Platform`) in Azure DevOps.

---

## 1. Hierarchy & Work Item Mapping

We follow the standard Azure DevOps **Scrum** process template:

| Level | Work Item Type | Description | Primary Content |
|---|---|---|---|
| **1. Strategic** | `Epic` | Strategic platform capability or business initiative | Vision, Business Value, Scope, Success Criteria |
| **2. Capability** | `Feature` | Platform milestone or component delivery | Feature Goal, Architecture, Deliverable PBIs |
| **3. User Story** | `Product Backlog Item` | Deliverable vertical slice of business value | User Story (As a... I want... So that...), Acceptance Criteria |
| **4. Execution** | `Task` | Technical implementation unit under a PBI | **Business Need**, **To Do Checklist**, **Definition of Done** |

---

## 2. Naming Conventions

All work items must follow the standard project prefix format:
```text
[SGB-DP][<Area>] <Short Descriptive Title>
```

### Approved Areas
- `[Platform]` — Core data platform architecture, shared services, and setup
- `[Infra]` — GCP Infrastructure, IAM, Secret Manager, networking, Terraform
- `[BigQuery]` — BigQuery datasets, table partitions, analytics engines
- `[Dataform]` — Transformation models, SQLX assertions, Dataform release configs
- `[Ingestion]` — Ingestion pipelines from SAP, MES, SharePoint, Salesforce, etc.
- `[Agent]` — ADK / Gemini Agent implementation, prompt engineering, agent runtime
- `[Governance]` — Cataloging, security, data quality, lineage, access controls
- `[UseCases]` — Specific business use cases (`[S&OP]`, `[RFQ]`, `[DealDesk]`, etc.)

---

## 3. Work Item Standards & Templates

Detailed templates are located in [`./templates/`](./templates/):
- **Epic Template**: [`./templates/epic-template.md`](./templates/epic-template.md)
- **Feature Template**: [`./templates/feature-template.md`](./templates/feature-template.md)
- **PBI Template**: [`./templates/pbi-template.md`](./templates/pbi-template.md)
- **Task Template**: [`./templates/task-template.md`](./templates/task-template.md)
- **Defect / Blocker Task Template**: [`./templates/defect-task-template.md`](./templates/defect-task-template.md)

### Strict Requirement for Feature / Story Tasks
Standard implementation tasks under PBIs **must** contain:
1. **Business Need**: Why this technical task is needed and what value/risk it addresses.
2. **To Do**: Concrete checklist of actionable steps (`- [ ]`).
3. **Definition of Done (DoD)**: Objective criteria required before moving to `Done`.

### Senior Defect & Blocker Tasks (Bugs, CI/CD, Permissions)
For tasks reporting failures, pipeline errors, or access blockers:
- **Keep it Lean**: Only include **Problem**, **Links & Logs**, and **Error Trace**.
- **Do NOT Propose Solutions**: Diagnosing and deciding the fix is strictly the responsibility of the assigned engineer and their pair agent.

---

## 4. Ticket Planning Workflow

When a user requests creating or planning tickets, follow the **Review & Confirm** workflow:

### Step 1: Draft Breakdown (In Chat / Artifact)
Draft the planned hierarchy in Markdown, clearly specifying:
- Title with `[SGB-DP][Area]` prefix
- Type (`Epic`, `Feature`, `Product Backlog Item`, or `Task`)
- Target Sprint Iteration (e.g. `SGBSMIT Agentic Data and AI Platform\Sprint 1`)
- Activity (`Development`, `Design`, `Requirements`, `Testing`, `Documentation`)
- Story Points / Effort (if applicable)
- Full body text following the templates

### Step 2: Obtain User Review
Present the draft to the user for confirmation or adjustments before making changes in Azure DevOps.

### Step 3: Publish to Azure DevOps via MCP
Upon user confirmation, use the `azure-devops` MCP tool `wit_work_item_write`:
1. **Create Parent Item (Epic/Feature/PBI)**:
   ```json
   {
     "action": "create",
     "project": "SGBSMIT Agentic Data and AI Platform",
     "workItemType": "Product Backlog Item",
     "fields": [
       {"name": "System.Title", "value": "[SGB-DP][BigQuery] BigQuery Landing Zone & Datasets"},
       {"name": "System.Description", "value": "<p>User story & details...</p>", "format": "Html"},
       {"name": "System.IterationPath", "value": "SGBSMIT Agentic Data and AI Platform\\Sprint 1"},
       {"name": "System.AreaPath", "value": "SGBSMIT Agentic Data and AI Platform"}
     ]
   }
   ```
2. **Create Child Tasks under Parent**:
   Use `action: "add_child"` to automatically establish the parent-child relationship:
   ```json
   {
     "action": "add_child",
     "project": "SGBSMIT Agentic Data and AI Platform",
     "parentId": <PARENT_PBI_ID>,
     "workItemType": "Task",
     "items": [
       {
         "title": "[SGB-DP][BigQuery] Configure Ingestion Datasets & Access Policies",
         "description": "## Business Need\n...\n\n## To Do\n- [ ] ...\n\n## Definition of Done\n- [ ] ...",
         "format": "Markdown",
         "iterationPath": "SGBSMIT Agentic Data and AI Platform\\Sprint 1"
       }
     ]
   }
   ```

---

## 5. Azure DevOps Project Metadata Quick Reference
- **Organization**: `SGBSMIT`
- **Project Name**: `SGBSMIT Agentic Data and AI Platform`
- **Project ID**: `e08ac2b8-cb26-4bbf-81af-c94a553775ea`
- **Default Team**: `SGBSMIT Agentic Data and AI Platform Team`
- **Available Sprints**:
  - `SGBSMIT Agentic Data and AI Platform\Sprint 1`
  - `SGBSMIT Agentic Data and AI Platform\Sprint 2`
  - `SGBSMIT Agentic Data and AI Platform\Sprint 3`
  - `SGBSMIT Agentic Data and AI Platform\Sprint 4`
  - `SGBSMIT Agentic Data and AI Platform\Sprint 5`
  - `SGBSMIT Agentic Data and AI Platform\Sprint 6`
