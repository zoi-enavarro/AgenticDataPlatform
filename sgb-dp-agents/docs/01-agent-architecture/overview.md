---
type: ArchitectureChapter
title: "Vertex AI Reasoning Engine and FastMCP Agent Architecture"
status: stable
---

# Vertex AI Reasoning Engine and FastMCP Agent Architecture

## 1. Executive Summary

The SGB-SMIT Agent Platform delivers enterprise-grade, domain-specific AI agents built upon Google Cloud Vertex AI Reasoning Engine and Model Context Protocol (FastMCP). Designed under strict European data residency (`europe-west1`), the architecture cleanly decouples generative orchestration, deterministic business logic, and enterprise tool execution.

```mermaid
graph TD
    User["SGB-SMIT Business User<br/>(Gemini Enterprise Chat)"] -->|"OAuth 2.0 / User Token"| GE["Gemini Enterprise App<br/>(eu, Discovery Engine)"]
    GE -->|"Session Dispatch"| RE["Vertex AI Reasoning Engine<br/>(Agent Runtime / Python ADK)"]
    
    subgraph SGB_Agent_Core["Agent Container Runtime (europe-west1)"]
        RE -->|"Prompt & Context"| Model["Vertex AI Gemini 2.5/3.8<br/>(EU Regional Endpoint)"]
        RE -->|"Deterministic Rules"| Rules["Python Business Rules<br/>(Pure Logic & Tables)"]
        RE -->|"Tool Invocations"| ADKTools["ADK Toolset<br/>(HTTP / SSE Transport)"]
    end
    
    subgraph MCP_Layer["Enterprise Tooling Layer (sgb-dp-mcp)"]
        ADKTools -->|"Direct VPC Egress"| FastMCP["Cloud Run FastMCP Microservices<br/>(sgb-docx-templater-mcp)"]
        ADKTools -->|"Delegated OAuth"| BQ["BigQuery Enterprise Data Lake<br/>(Medallion Gold / Serving Views)"]
    end
    
    FastMCP -->|"Signed URL"| GCS["Cloud Storage<br/>(agents-*-output)"]
```

## 2. Core Architectural Pillars

### 2.1 Vertex AI Reasoning Engine & ADK Runtime
Every agent is implemented using Google's Agent Development Kit (ADK) and containerized as an Agent Engine Reasoning Engine service. The container serves an internal FastAPI application exposing ADK-compliant session management, multi-turn state preservation, and Gemini Enterprise interaction contracts.
- **Runtime Environment**: Python 3.12, pinned dependencies managed via `uv`.
- **Packaging**: Containerized via Cloud Native Buildpacks / Dockerfile on Vertex AI Agent Runtime.
- **State & Memory**: Automated session tracking and conversation memory provided natively by Vertex AI Agent Platform.

### 2.2 Model Context Protocol (FastMCP)
Tools are decoupled from the agent runtime and implemented as stateless FastMCP microservices hosted on Google Cloud Run within `sgb-dp-mcp`:
- **Protocol**: HTTP/SSE (Server-Sent Events) with OpenAPI/JSON-RPC schemas.
- **Contract Strictness**: All inputs and outputs are validated at runtime using Pydantic schemas.
- **Observability**: Structured JSON logging with trace context propagation (`traceparent` header).

### 2.3 The Principle: "The Model Judges, Code Decides"
Generative models are treated as reasoning, intent extraction, and language synthesis engines. All quantitative calculations, legal thresholds, organizational routing, and approver policies are executed by deterministic, unit-tested Python functions in `rules/` reading immutable configuration from `knowledge/`. Changing a business rule never requires prompt surgery.

## 3. High-Level C4 Container Layout

| Container | Technology | Hosting | Responsibility |
| :--- | :--- | :--- | :--- |
| **Gemini Enterprise App** | Google Discovery Engine | Multi-region `eu` | Web chat interface, enterprise directory integration, identity delegation. |
| **Agent Reasoning Engine** | Python ADK, FastAPI | Vertex AI Agent Runtime (`europe-west1`) | Multi-turn reasoning, prompt management, tool orchestration. |
| **FastMCP Tool Microservice** | FastMCP, Starlette/FastAPI | Cloud Run (`europe-west1`) | Execution of resource-intensive tool actions (e.g. DOCX rendering, PDF parsing). |
| **Analytical Store** | BigQuery | `europe-west1` | Medallion Gold datasets, Dataplex-governed serving views. |
| **Artifact Store** | Google Cloud Storage | `europe-west1` | Ephemeral and persistent agent output documents. |

## 4. Cross-References
- [Declarative Lifecycle](declarative-lifecycle.md)
- [Detached Gateway Posture](detached-gateway-posture.md)
- [Authentication and Tokens](authentication-and-tokens.md)
