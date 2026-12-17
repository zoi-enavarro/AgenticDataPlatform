---
description: Enforce SGB-DP ticket standards, naming conventions, and task structures.
trigger: always_on
---

# SGB-DP Work Item Standards

When generating, drafting, or interacting with Azure DevOps work items in this repository:

1. **Title Prefix**: Always prepend `[SGB-DP][<Area>]` to work item titles.
   - Example: `[SGB-DP][BigQuery] Implement Ingestion Partitioning Strategy`
2. **Hierarchy**:
   - `Epic` → `Feature` → `Product Backlog Item` → `Task`
3. **Mandatory Task Sections**:
   Every `Task` work item description must contain exactly three standard sections:
   - **Business Need**: The rationale, context, and problem solved.
   - **To Do**: Checklist of concrete technical implementation steps.
   - **Definition of Done**: Objective checklist required before moving the task to Done.
4. **Project Defaults**:
   - Project: `SGBSMIT Agentic Data and AI Platform`
   - Default Iteration: `Sprint 1` (`SGBSMIT Agentic Data and AI Platform\Sprint 1`)
   - Default Team: `SGBSMIT Agentic Data and AI Platform Team`
5. **Time Booking Prefix**:
   - When booking in Zep, use the prefix: `SGB-DP`
6. **Senior Defect & Blocker Standards (Bugs, CI/CD, Permissions)**:
   When logging defects, pipeline failures, or access blockers:
   - **Keep it Lean & High Signal**: Strictly limit content to what is broken and where to inspect it.
   - **Do NOT Propose Solutions**: Diagnosing and deciding the resolution is strictly the responsibility of the assigned engineer and their pair agent.
   - **Mandatory 3-Part Structure**:
     1. **Problem**: Crisp statement (1-3 lines) of what broke, the repository, target environment, and executing identity.
     2. **Links & Logs**: Direct clickable links to the build run and specific failing step log.
     3. **Error Trace**: Raw, unmodified error snippet, status codes, and cloud troubleshooter URLs.
