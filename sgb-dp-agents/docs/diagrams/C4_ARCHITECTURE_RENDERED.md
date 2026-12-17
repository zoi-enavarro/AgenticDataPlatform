---
type: Reference
title: "C4 Architecture Rendered Models"
status: stable
---

# Grounded C4 Architecture Diagrams (SGB Design System)

> **Repository Context**: SGB Contract Agent (`agents/sgb_contract_agent`)  
> **Brand Guideline**: Official Zoi Design System (`zoi-docx`)  
> **Last Updated**: 2026-09-17  

---

## 1. Simplified C4 System Context Diagram

High-level architecture view showing the SGB Contract Agent, the SGB Legal Team persona, and the grounded Google Cloud Storage output bucket.

![Simplified C4 System Context Diagram (Zoi Style)](001_c4_context_simple.png)

* **Source File**: [`001_c4_context_simple.puml`](001_c4_context_simple.puml)
* **Vector Graphic**: [`001_c4_context_simple.svg`](001_c4_context_simple.svg)

### Interactive Mermaid Diagram (Zoi Theme)

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'primaryColor': '#0A324E',
    'primaryTextColor': '#FFFFFF',
    'primaryBorderColor': '#26B2BE',
    'lineColor': '#00A4B3',
    'secondaryColor': '#004772',
    'tertiaryColor': '#F0F4F8'
  }
}}%%
graph TD
    User["<b>Agent User</b><br/>[Person]<br/>Legal reviewer / Contract manager"]
    Agent["<b>SGB Contract Agent</b><br/>[Software System]<br/>ADK contract review agent running Stage 1-3 workflows"]
    GCS["<b>Cloud Storage Bucket</b><br/>[External Storage]<br/>GCS Bucket: agents-legal_agent-output"]

    User -->|Submits contract PDFs| Agent
    Agent -.->|Stores generated .docx & returns signed URL| GCS

    style User fill:#004772,color:#FFFFFF,stroke:#00A4B3,stroke-width:2px
    style Agent fill:#0A324E,color:#FFFFFF,stroke:#26B2BE,stroke-width:3px
    style GCS fill:#F0F4F8,color:#0A324E,stroke:#004772,stroke-width:2px
```

---

## 2. C4 System Context Diagram with Dependencies

Detailed view showing interactions between the SGB Contract Agent, Vertex AI Gemini 3.8 Flash in `europe-west3`, Docx Templater MCP server, and the Google Cloud Storage bucket.

![C4 System Context Diagram with Dependencies (Zoi Style)](002_c4_context_dependencies.png)

* **Source File**: [`002_c4_context_dependencies.puml`](002_c4_context_dependencies.puml)
* **Vector Graphic**: [`002_c4_context_dependencies.svg`](002_c4_context_dependencies.svg)

### Interactive Mermaid Diagram (Zoi Theme)

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'primaryColor': '#0A324E',
    'primaryTextColor': '#FFFFFF',
    'primaryBorderColor': '#26B2BE',
    'lineColor': '#00A4B3',
    'secondaryColor': '#00A4B3',
    'tertiaryColor': '#F0F4F8'
  }
}}%%
graph TD
    User["<b>Agent User</b><br/>[Person]<br/>Legal reviewer / Contract manager"]
    
    subgraph Boundary["SGB-SMIT Platform Boundary"]
        Agent["<b>SGB Contract Agent</b><br/>[Software System]<br/>ADK Agent on Vertex AI Agent Engine"]
        MCP["<b>Docx Templater MCP</b><br/>[Microservice / MCP Server]<br/>mcp/legal-agent-docx-templater-mcp"]
    end

    Vertex["<b>Vertex AI / Gemini</b><br/>[External AI Engine]<br/>Gemini 3.8 Flash (europe-west3)"]
    GCS["<b>Cloud Storage Bucket</b><br/>[External Storage]<br/>GCS Bucket: agents-legal_agent-output"]

    User -->|1. Submits contract PDFs| Agent
    Agent -->|2. Analysis prompts| Vertex
    Vertex -->|Returns JSON evaluation| Agent
    Agent -->|3. Report data| MCP
    MCP -.->|4. Uploads .docx & returns signed URL| GCS
    Agent -->|5. Returns download link| User

    style User fill:#004772,color:#FFFFFF,stroke:#00A4B3,stroke-width:2px
    style Agent fill:#0A324E,color:#FFFFFF,stroke:#26B2BE,stroke-width:3px
    style MCP fill:#00A4B3,color:#FFFFFF,stroke:#C7D42E,stroke-width:2px
    style Vertex fill:#F0F4F8,color:#0A324E,stroke:#004772,stroke-width:2px
    style GCS fill:#F0F4F8,color:#0A324E,stroke:#004772,stroke-width:2px
```

---

## 3. Zoi Brand Specification Summary

| Element | Palette Token | Hex Code | Purpose |
|---------|---------------|----------|---------|
| **System Node** | `PRIMARY` Dark Blue | `#0A324E` | Main SGB Contract Agent application container fill |
| **Microservice Node** | `SECONDARY` Turquoise | `#00A4B3` | Docx Templater MCP server container fill & primary flow lines |
| **Person Node** | `DARK_ACCENT` Blue | `#004772` | SGB Legal Team / User node fill |
| **External Systems** | Light Accent | `#F0F4F8` | Cloud Storage Bucket and Vertex AI Gemini background fills |
| **Signed URLs / Calls** | `LIME` Accent | `#C7D42E` | Signed download URL response connectors |
