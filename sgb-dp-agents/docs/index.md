---
okf_version: "0.2"
type: Index
title: SGB-SMIT Agent Platform Knowledge Graph
description: Canonical Open Knowledge Format (OKF) index for sgb-dp-agents, detailing agent architecture, development guides, operational runbooks, and incident playbooks.
generated:
  by: daniel.rauser
  at: 2026-11-10T15:00:00Z
stale_after: 2027-05-10T00:00:00Z
tags:
  - sgb-platform
  - knowledge-graph
  - agents
  - open-knowledge-format
---

# SGB-SMIT Agent Platform Knowledge Graph

Welcome to the canonical Open Knowledge Format (OKF) knowledge bundle for **`sgb-dp-agents`** within the SGB Agentic Data and AI Platform. This bundle organizes all agent architecture, development standards, operational runbooks, and incident playbooks into a version-controlled graph aligned with platform decisions for knowledge structure and unified documentation.

The folders are numbered in reading order, like a handbook. Engineers and AI agents navigate this structure for progressive disclosure rather than ingesting fragmented documents.

---

## Knowledge Graph Navigation

```text
docs/
├── index.md                        root index (this page)
├── 01-agent-architecture/          how are agents structured and deployed?
├── 02-agent-development-guide/     how do we build, test, and evaluate agents?
├── 03-runbooks/                    verifiable procedures wrapped 1:1 by agent skills (or skill: none for draft/governance)
├── 04-playbooks/                   incident triage and governance operating processes
├── diagrams/                       rendered C4 context and container diagrams
└── reports/                        incident analysis and post-mortem reports
```

---

## 01 Agent Architecture

- **[Agent Architecture Overview](01-agent-architecture/overview.md)** (`type: ArchitectureOverview`): Core architecture of SGB ADK agents on Vertex AI Reasoning Engine and Gemini Enterprise.
- **[Declarative Agent Lifecycle](01-agent-architecture/declarative-lifecycle.md)** (`type: TechnicalConcept`): Four-phase lifecycle (Scaffold, Implement, Gate, Deploy) driven by `agent.yaml`.
- **[Agent Gateway Configuration and Direct VPC Egress](01-agent-architecture/detached-gateway-posture.md)** (`type: ArchitecturePattern`): Manifest configuration and direct VPC egress referencing detached gateway posture.
- **[Authentication and Token Delegation Interface](01-agent-architecture/authentication-and-tokens.md)** (`type: TechnicalConcept`): Dual-path developer authentication interface and end-user OAuth delegation referencing dual-path authentication standard.
- **[Model Lifecycle and Upgrades](01-agent-architecture/model-lifecycle-and-upgrades.md)** (`type: TechnicalConcept`): Foundation model qualification, canary evaluation, and automated rollback triggers.
- **[Delivery Gates and Pipeline Stages](01-agent-architecture/delivery-gates.md)** (`type: TechnicalConcept`): Eval gate, stage order, PR review verdict, one-agent-per-run rule, and the four-eyes prod approval.
- **[Agent Feedback and Telemetry](01-agent-architecture/feedback-and-telemetry.md)** (`type: TechnicalConcept`): `/feedback`, shared log and table, row access per agent, the reporting views and FinOps labels, provided by the shared library `libs/sgb_agent_monitoring` (ADR-011).

## 02 Agent Development Guide

- **[Getting Started](02-agent-development-guide/getting-started.md)** (`type: DeveloperGuide`): Local environment setup, dependencies (`uv`), and first agent run.
- **[Creating a New Agent](02-agent-development-guide/creating-new-agent.md)** (`type: DeveloperGuide`): Step-by-step agent creation from canonical template `templates/agent/`.
- **[Authoring Instructions and Prompts](02-agent-development-guide/authoring-instructions-and-prompts.md)** (`type: DeveloperGuide`): SGB persona standards, few-shot examples, and prompt safety.
- **[Tool Integration with FastMCP](02-agent-development-guide/tool-integration-fastmcp.md)** (`type: DeveloperGuide`): Declaring and connecting FastMCP tools, circuit breakers, and timeouts.
- **[Evaluation and Golden Datasets](02-agent-development-guide/evaluation-and-golden-datasets.md)** (`type: DeveloperGuide`): Golden dataset curation (`cases.jsonl`), LLM-as-judge scoring, and `.eval-pass.json` generation.

## 03 Runbooks

Every runbook is a deterministic, step-by-step operational procedure with exactly one outcome, wrapped 1:1 by an agent skill (draft and manual governance procedures are explicitly marked `skill: none` until corresponding automated skills are verified):

- **[Deploy and Publish Agent to Gemini Enterprise](03-runbooks/deploy-and-publish-agent-to-gemini-enterprise.md)** (`type: Runbook`): Deploys agent to Vertex AI Reasoning Engine and registers in Gemini Enterprise.
- **[Evaluate Agent Against Quality Gate](03-runbooks/evaluate-agent-against-quality-gate.md)** (`type: Runbook`): Executes ADK evaluation suite, validates thresholds, and generates cryptographic gate pass stamp.
- **[Generate Eval Word Report](03-runbooks/generate-eval-word-report.md)** (`type: Runbook`): Generates executive Word report (`.docx`) summarizing empirical eval results.
- **[Prepare PR and Delivery Gate](03-runbooks/prepare-pr-and-delivery-gate.md)** (`type: Runbook`): Prepares clean, deslopped pull request passing all static and eval quality gates.
- **[Rotate LeanIX Service Account Key](03-runbooks/rotate-leanix-service-account-key.md)** (`type: Runbook`): Rotates LeanIX API token and Google Secret Manager secret version.
- **[Scaffold New ADK Agent](03-runbooks/scaffold-new-adk-agent.md)** (`type: Runbook`): Scaffolds new ADK agent directory adhering to SGB naming conventions.
- **[Test Agent Locally in Playground](03-runbooks/test-agent-locally-in-playground.md)** (`type: Runbook`): Runs interactive local agent session using developer ADC credentials.
- **[Troubleshoot Agent Runtime Failure](03-runbooks/troubleshoot-agent-runtime-failure.md)** (`type: Runbook`): Diagnoses and isolates Reasoning Engine runtime crashes and container failures.
- **[Verify Agent Contract and Manifest](03-runbooks/verify-agent-contract-and-manifest.md)** (`type: Runbook`): Executes static contract verifier (`tasks.py check`) against schema specifications.

## 04 Playbooks

Playbooks define multi-role decision flows, root-cause triage trees, and escalation pathways for incidents and operational processes:

- **[Evaluation Regression Triage and Resolution](04-playbooks/eval-regression-triage.md)** (`type: Playbook`): Diagnostic workflow when eval scores fall below threshold.
- **[FastMCP Circuit Breaker Incident](04-playbooks/fastmcp-circuit-breaker-incident.md)** (`type: Playbook`): Incident response when an MCP microservice trips or becomes unavailable.
- **[Hallucination Mitigation and Grounding](04-playbooks/hallucination-mitigation.md)** (`type: Playbook`): Triage and resolution when an agent produces ungrounded statements.
- **[Model Armor Guardrail Breach Response](04-playbooks/model-armor-guardrail-breach-response.md)** (`type: Playbook`): Security response when prompt injection or PII leak is detected.
- **[Pipeline Gate Failures](04-playbooks/pipeline-gate-failures.md)** (`type: Playbook`): Resolution workflow for Azure DevOps build, eval, or deploy stage failures.

## 05 Executive Deliverables & Artifacts

- **Agent Fact Sheet Specification**: Declarative YAML schema for generating executive, business-ready 2-page Word profiles (`.docx`) per agent via `python3 tasks.py fact-sheet <agent_name>`.
- **Contract Agent Fact Sheet**: Reference compiled 2-page executive profile for SGB Contract Agent (`agents/sgb_contract_agent/docs/Agent_Fact_Sheet_sgb_contract_agent.docx`); it is added together with the fact-sheet tooling in PR 18489 and is not linked here until then.
- **[C4 Architecture Diagrams](diagrams/C4_ARCHITECTURE_RENDERED.md)**: System context and container topology diagrams.
