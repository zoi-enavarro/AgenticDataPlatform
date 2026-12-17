---
type: ArchitectureDecision
title: "ADR-015: Skills-First Architecture and Continuous Agent Evaluation Principles"
status: stable
---

# ADR-015: Skills-First Architecture and Continuous Agent Evaluation Principles

## Status
Accepted - 2026-11 (`AB#57242`)

## Deciders
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)
- Omar Safi (`extern.omar.safi@sgb-smit.group`)
- Oliver Annau (`extern.oliver.annau@sgb-smit.group`)

## Category
AI Architecture & Evaluation / Operational Standards

## 1. Context

As the SGB Agent Platform scales across business units, two architectural principles were established during the 16 October 2026 Platform Owner Alignment Meeting (`#54728`):
1. **When to build a full ADK agent vs. a Skill**: Building and operating a custom containerized ADK agent on Vertex AI Agent Runtime carries ongoing maintenance, evaluation, and infrastructure cost. Many business workflows only require structured domain instructions combined with reusable enterprise tools (MCP servers).
2. **How to verify agent quality continuously**: Point-in-time evaluation during CI/CD (`adk eval` in `DeployAgent`) catches regressions before release, but model drift, upstream MCP/API changes, and real-world prompt shifts can degrade deployed agents between releases.

---

## 2. Decision

### 2.1 Skills-First Principle
1. **Simplicity Precedence**: Every new use case is evaluated against a strict simplicity hierarchy before writing agent code:
   - **Tier 1 — Skill + Existing MCP Server**: Default choice whenever the workflow can be expressed as domain instructions, rules, and calls to reusable MCP tools.
   - **Tier 2 — Skill + New Reusable MCP / API Product**: When new system connectivity or deterministic processing (e.g., DOCX templating, Eurostat/ECB/CBAM APIs) is needed, build the capability once as a reusable MCP server in `sgb-dp-mcp` and expose the workflow via a Skill.
   - **Tier 3 — Pro-Code ADK Agent (`sgb-dp-agents`)**: Reserved for workloads requiring multi-agent orchestration, custom stateful session/memory callbacks, or programmatic control flows that a Skill + MCP combination cannot express.
2. **Co-Location in `sgb-dp-agents`**:
   - Skills and ADK agents remain co-located in `sgb-dp-agents` rather than splitting into a separate repository. The concrete skill template and validation rules are tracked under `#55097` (`T05`).
3. **Standardized ADK Scaffolding**:
   - When a Tier 3 pro-code ADK agent is justified, it must follow the `google-agents-cli` container contract and Google `adk-recipes` patterns (`#55091` / `T19`).

### 2.2 Continuous Evaluation Principle
1. **Standardized Quality Thresholds**:
   - Every ADK agent defines explicit quality thresholds in `agent.yaml` (`quality`) and `tests/eval/test_config.json` covering tool trajectory accuracy (`tool_trajectory_avg_score`) and rubric-based final response quality (`rubric_based_final_response_quality_v1`).
2. **Pre-Deploy Gate + Continuous Scheduled Evaluation**:
   - **CI/CD Pre-Deploy Gate**: `agent_check.py eval <agent>` runs in the `DeployAgent` pipeline stage before `agent_deploy.py deploy` and fails closed on any metric below threshold or `NOT_EVALUATED`.
   - **Continuous Scheduled Evaluation (planned, not implemented)**: The principle is that deployed agents are evaluated on a recurring schedule (e.g. hourly) against synthetic evaluation sets, with structured run results persisted to the corresponding environment's data platform project (`ssg-prj-data-dev` / `ssg-prj-data-prod`). No scheduled runner or result schema exists yet. Owner: Omar Safi. Work item: `#55099` (`T29` / `T30`, In Progress as of 2026-11-19), which owns the runner design and schema. Only the pre-deploy gate above is in force today.

---

## 3. Consequences

### Positive
- Reduces custom container footprint by shifting stateless domain workflows to Skills backed by shared MCP servers.
- Establishes continuous post-deployment quality visibility alongside pre-deploy CI/CD gates.

### Negative / Trade-offs
- Scheduled live evaluations incur bounded model token and compute costs in `dev` and `prod`.

---

## 4. Compliance & Verification

- Use-case intake (`docs/spec.md`) must document why a Tier 3 ADK agent is required when a Skill + MCP combination is not sufficient.
- `tasks.py check` and `agent_check.py` enforce `quality` metric schemas and rubric completeness on all eval turns.

---

## 5. Sign-Off Requirements

This ADR is **Accepted** (`AB#57242`; `pipelines/platform-probe.yml` runs hourly prod health probes under `AB#55099`):
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)
- Omar Safi (`extern.omar.safi@sgb-smit.group`)
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)
