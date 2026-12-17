---
description: Enforce SGB-DP ticket standards, naming conventions, and task structures.
trigger: always_on
---

# SGB-DP Work Item Standards

When generating, drafting, or interacting with Azure DevOps work items in this repository:

1. **Title Prefix**: Always prepend `[SGB-DP][<Area>]` to work item titles.
   - Example: `[SGB-DP][MCP] Implement FastMCP Tool for SAP RFC Lookup`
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
