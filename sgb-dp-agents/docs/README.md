---
type: Index
title: "SGB Agent Platform Documentation Portal"
status: stable
---

# SGB Agent Platform Documentation Portal

Welcome to the centralized engineering, architecture, and operational documentation for the **SGB-SMIT Agent Platform** (`sgb-dp-agents`).

---

## 1. Architecture & Core Concepts (`01-agent-architecture/`)

In-depth technical architecture, security baselines, and execution runtimes for Google Cloud Vertex AI Reasoning Engine and FastMCP microservices:

- [Vertex AI Reasoning Engine and FastMCP Architecture](01-agent-architecture/overview.md): High-level system architecture and C4 container models.
- [Declarative 5-Stage Agent Lifecycle](01-agent-architecture/declarative-lifecycle.md): Specification of the 5 lifecycle stages in `agent.yaml` v2.
- [Agent Gateway Configuration and Direct VPC Egress](01-agent-architecture/detached-gateway-posture.md): Manifest configuration and direct VPC egress referencing detached gateway posture.
- [Authentication and Token Delegation Interface](01-agent-architecture/authentication-and-tokens.md): Dual-path developer authentication interface and end-user OAuth delegation referencing dual-path authentication standard.
- [Model Lifecycle Management and EU Region Upgrades](01-agent-architecture/model-lifecycle-and-upgrades.md): Automated EU model scanner, 7-day bake cooldown, and `supported-models.json`.

---

## 2. Agent Developer Guide (`02-agent-development-guide/`)

Step-by-step guidance for building, configuring, and testing enterprise agents:

- [Developer Getting Started Guide](02-agent-development-guide/getting-started.md): Local environment setup, uv package manager, and `tasks.py doctor`.
- [Creating a New Agent from Scaffolding to Manifest](02-agent-development-guide/creating-new-agent.md): Group Naming Convention (`GLB-GRP-...`), scaffolding from `templates/agent/`, and manifest rules.
- [Authoring Instructions, Prompts, and Multi-Stage Reasoning](02-agent-development-guide/authoring-instructions-and-prompts.md): Multi-stage reasoning pipelines, prompt guardrails, and BU checklists.
- [Tool Integration and FastMCP Microservice Protocols](02-agent-development-guide/tool-integration-fastmcp.md): Pydantic schemas, HTTP/SSE client implementation, and Cloud Run integration.
- [Agent Evaluation, Golden Datasets, and Quality Gates](02-agent-development-guide/evaluation-and-golden-datasets.md): LLM-as-a-judge scoring, test case design, and the `.eval-pass.json` gate.

---

## 3. Operational Runbooks (`03-runbooks/`)

Standard operational procedures for developers and release gatekeepers:

- [Scaffold New ADK Agent](03-runbooks/scaffold-new-adk-agent.md) (`.agents/skills/scaffold-agent/SKILL.md`)
- [Test Agent Locally in Playground](03-runbooks/test-agent-locally-in-playground.md) (`.agents/skills/run-locally/SKILL.md`)
- [Evaluate Agent Against Quality Gate](03-runbooks/evaluate-agent-against-quality-gate.md) (`.agents/skills/evaluate-agent/SKILL.md`)
- [Generate Eval Word Report](03-runbooks/generate-eval-word-report.md) (`.agents/skills/eval-report/SKILL.md`)
- [Verify Agent Contract and Manifest](03-runbooks/verify-agent-contract-and-manifest.md) (`.agents/skills/verify-agent/SKILL.md`)
- [Prepare PR and Delivery Gate](03-runbooks/prepare-pr-and-delivery-gate.md) (`.agents/skills/pr-ready/SKILL.md`)
- [Deploy and Publish Agent to Gemini Enterprise](03-runbooks/deploy-and-publish-agent-to-gemini-enterprise.md) (`.agents/skills/deploy-agent/SKILL.md`)
- [Troubleshoot Agent Runtime Failure](03-runbooks/troubleshoot-agent-runtime-failure.md) (`.agents/skills/troubleshooting/SKILL.md`)
- [Rotate LeanIX Service Account Key](03-runbooks/rotate-leanix-service-account-key.md) *(Draft — no wrapping skill yet)*

---

## 4. Incident Response Playbooks (`04-playbooks/`)

Emergency protocols and triage workflows for platform incidents:

- [FastMCP Microservice Outage and Circuit Breaking](04-playbooks/fastmcp-circuit-breaker-incident.md)
- [Evaluation Regression Triage and Resolution](04-playbooks/eval-regression-triage.md)
- [Agent Hallucination and Ungrounded Output Mitigation](04-playbooks/hallucination-mitigation.md)
- [Azure DevOps Pipeline Gate and Check Failures](04-playbooks/pipeline-gate-failures.md)
- [Model Armor and Security Guardrail Breach Response](04-playbooks/model-armor-guardrail-breach-response.md)

---

## 5. Repository Guide & Diagrams

- [Repository Structure Specification](STRUCTURE.md): High-level code layout and role definition.
- [Build Your First Agent Tutorial](BUILD_YOUR_FIRST_AGENT.md): Conversational onboarding walkthrough.
- [Rendered C4 Architecture Diagrams](diagrams/C4_ARCHITECTURE_RENDERED.md): C4 system and container diagrams.
