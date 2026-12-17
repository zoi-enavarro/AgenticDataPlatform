---
type: ArchitectureDecision
title: "ADR-004: Agent Engineering Harness Evaluation and Gemini Enterprise Workplace Integration"
status: stable
---

# ADR-004: Agent Engineering Harness Evaluation and Gemini Enterprise Workplace Integration

## Status
Accepted - 2026-09

## Context
A primary goal of the SGB-SMIT platform is establishing an "Agent Factory" where domain teams can build, operate, and maintain AI agents. To realize this vision, we must address two separate layers:

1. **Business Workplace Consumption Layer**: Corporate employees across Controlling, Supply Chain Management, and DRY operations need a seamless conversational interface to query data and invoke tools without installing developer tools or configuring environments.
2. **Agent Engineering & Operational Harness**: Platform engineers, data engineers, and SGB technical staff need a structured environment to define, test, version-control, and debug agent prompts, tool contracts, and operational guardrails.

Several critical enterprise constraints shape this decision:
- **Operating System Reality**: SGB-SMIT's enterprise desktop environment runs predominantly on Microsoft Windows. Any developer harness must function reliably on Windows client workstations or via browser-based cloud workspaces without friction.
- **Licensing and Identity**: SGB-SMIT maintains Google Workspace domain accounts (`*@sgb-smit.group`) alongside Microsoft enterprise desktop tools. Agent tooling should pair naturally with Google Gemini Enterprise licenses and Google Cloud IAM.
- **Handover to Greenfield Team**: Dr. René Külheim is currently recruiting the internal SGB data and AI team. The developer harness must be future-proof, easy to learn for incoming engineers, and maintainable without specialized external consulting.

No platform-wide mandate has been finalized regarding the internal developer harness. This ADR evaluates options to identify a sustainable solution for SGB-SMIT.

## Decision
We establish a two-tier architectural strategy that separates the business consumption interface from the engineering harness:

### 1. Workplace Consumption Interface: Google Gemini Enterprise
- **Single User-Facing Point of Entry**: Google Gemini Enterprise (hosted in `prod-ssg-prj-agent-apps`) is established as the sole, unified user-facing entry point for all conversational AI agents across SGB-SMIT business employees. No separate or secondary agent UI will be deployed to end users.
- **Frictionless Access**: Employees access conversational agents directly within their Google Workspace environment using existing `@sgb-smit.group` single sign-on credentials.
- **Agent Developers & Delivery Team**: Agent development, prompt engineering, tool contracts, and backend pipelines are executed by Zoi until new technical hires from SGB are onboarded and operational under Dr. René Külheim.
- **Agent Extensions**: Custom agents (such as the Market Segment Insight Agent, Deal Desk Strategist, and S&OP Insight Engine) are published as enterprise extensions backed by Google ADK microservices deployed on Cloud Run in `prod-ssg-prj-agents`.

### 2. Engineering Harness Evaluation
For the technical engineering and operations harness, we evaluate three viable options before formal platform-wide standardization:

- **Option A: Antigravity Code-First Harness (Current Prototype)**:
  - Manages agent skills, prompt templates, operational rules, and MCP configurations in version-controlled Git repositories.
  - Strengths: Highly structured declarative approach; allows AI coding assistants to enforce architectural guardrails directly in the repo.
  - Windows Evaluation: Requires validating native Windows desktop support and WSL2 prerequisites for SGB engineering laptops.

- **Option B: Google Cloud Workstations / Web IDE + Cloud Code**:
  - Browser-based development environment managed entirely within Google Cloud, eliminating local client OS dependencies.
  - Strengths: Completely OS-agnostic (runs on Windows laptops via Chrome); pre-configured container images; direct pairing with Google Cloud IAM and Gemini Code Assist licenses.
  - Trade-off: Incurs small continuous compute charges while workstations are active.

- **Option C: Visual Studio Code on Windows with Google ADK CLI & Cloud Code Extension**:
  - Standard enterprise IDE familiar to most software engineers, running natively on Windows with official Google Cloud extensions.
  - Strengths: Familiar developer workflow; broad IT approval across enterprise Windows environments; native integration with Azure DevOps Git repositories.
  - Trade-off: Requires maintaining local Python and gcloud SDK installations across engineer laptops.

### 3. Agent Runtime Execution & Tool Engineering Standards
To ensure enterprise robustness, cost efficiency, and zero hallucination in multi-tool agent environments, pro-code agents built on Google ADK and deployed to Vertex AI Reasoning Engines must adhere to three runtime standards:

1. **Vertex AI Context Caching (`ContextCacheConfig`)**:
   - Flagship domain agents with >5 tools or >2,000 prompt tokens must wrap the root agent in `App` configured with `ContextCacheConfig`:
     - `ttl_seconds = 3600` (1 hour cache TTL)
     - `cache_intervals = 10`
     - `min_tokens = 1000`
   - Caching the system instruction, tool schemas, and shared prompt prefix reduces Time-To-First-Token (TTFT) latency and slashes input token costs by up to 75% across multi-turn sessions.

2. **Mandatory Tool Disambiguation & Negative Guardrails**:
   - Every tool docstring must specify the exact returned fields and mandatory parameters.
   - For agents exposing >5 tools across overlapping operational domains (e.g. Orders vs Shipments vs Historical Contracts), tool docstrings must contain explicit `CRITICAL: Never use this if...` negative guardrails pointing the model to the exact correct alternative tool to eliminate routing hallucinations.

3. **Delegated Token Extraction & Secret Redaction Workaround (`ge_authorized_tool`)**:
   - Downstream tools querying BigQuery or ERP endpoints under delegated user credentials must use the `ge_authorized_tool` harness.
   - The harness handles ADK `collections.abc.MutableMapping` state collections, strips scope prefixes (`temp:`, `session:`), bypasses Vertex AI secret redaction (`[REDACTED_SECRET:oauth_access_token]`) via `ContextVar` active-turn invocation context, and strictly validates OAuth access token structure (`ya29...`), rejecting malformed JWT ID tokens.

### Evaluation Criteria for Final Decision
The final choice of developer harness will be determined through a structured spike during the onboarding of Dr. René Külheim's initial technical hires, evaluating:
1. Ease of setup on standard SGB-SMIT Windows corporate laptops.
2. Direct alignment with Google Workspace / Gemini Enterprise licensing.
3. Long-term maintainability for junior engineers.

## Consequences

### Positive
- **Decoupled Evolution**: Decoupling the business user interface (Gemini Enterprise) from the developer harness prevents desktop tooling discussions from delaying business agent adoption.
- **Windows Compatibility**: Explicitly evaluating Windows compatibility prevents introducing developer tools that conflict with corporate IT workstation policies.
- **Licensing Harmony**: Keeps tool selection aligned with SGB's existing Google Workspace and Cloud licensing commitments.
- **Version-Controlled Assets**: Regardless of the IDE harness chosen, agent prompt definitions, schemas, and tool contracts remain version-controlled in Git.
- **Context Caching & Tool Precision**: Multi-turn flagship conversations experience sub-second TTFT and up to 75% lower prompt token expenses. Hallucinatory tool calling across overlapping domains is eliminated.
- **Reliable Token Propagation**: Standardized delegated token unwrapping prevents runtime 401 Unauthorized errors caused by secret redaction or scoped state keys.

### Negative
- **Temporary Tooling Ambiguity**: Engineers during early sprints may use a mix of local IDEs (VS Code) and the prototype Antigravity harness until the spike concludes.

### Neutral
- Agent runtime code (Google ADK Python microservices on Vertex AI Agent Engine in `ssg-prj-agents-{dev,prod}`, `europe-west1`) remains independent of the developer harness ([ADR-009](ADR-009-agent-platform-environments-isolation-and-promotion.md), [ADR-024](ADR-024-a2a-agents-on-agent-runtime.md)); the spike concluded on Antigravity + `tasks.py`/`agent_check.py` ([ADR-007](ADR-007-open-knowledge-format-and-repository-architecture.md), [ADR-015](ADR-015-skills-first-architecture-and-continuous-evaluation.md)).

