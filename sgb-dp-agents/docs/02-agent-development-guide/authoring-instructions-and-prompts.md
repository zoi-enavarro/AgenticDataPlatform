---
type: TechnicalConcept
title: "Authoring Instructions, Prompts, and Multi-Stage Reasoning"
status: stable
---

# Authoring Instructions, Prompts, and Multi-Stage Reasoning

## 1. Multi-Stage Reasoning Architecture

Production agents at SGB-SMIT handle complex, high-liability business processes (such as legal contract arbitration and multi-million Euro supply chain validation). Rather than relying on single-shot prompt completions, agents employ multi-stage reasoning flows structured across distinct phases:

```mermaid
flowchart TD
    P1["Stage 1: Intent & Intake<br/>(Extract BU, Document Type, Language)"] --> P2["Stage 2: Deterministic Extraction<br/>(Invoke OCR/PDF Tools, Load Checklists)"]
    P2 --> P3["Stage 3: Rule Evaluation<br/>(Execute Python Rules over Knowledge Tables)"]
    P3 --> P4["Stage 4: Synthesis & Reporting<br/>(Invoke FastMCP Templater, Return Artifacts)"]
```

## 2. System Prompt Design Principles

System prompts are authored under `agents/<name>/<name>/instructions/agent.md`.

### 2.1 The Principle: Separation of Logic and Policy
- **What stays in the prompt**: Persona framing, conversation tone, intent classification instructions, tool calling sequence guidance, and conversational clarification strategies.
- **What NEVER enters the prompt**: Specific euro thresholds, percentage caps, legal approver email addresses, penalty matrices, or SLA formulas. All such quantitative policies belong exclusively in `rules/` and `knowledge/`.

### 2.2 Standard Prompt Structure
Every prompt must incorporate:
1. **Persona & Scope**: Concise definition of the agent's role and business purpose.
2. **Operational Constraints**: Boundaries of authority, language requirements, and prohibited conversational topics.
3. **Execution Pipeline**: Step-by-step instructions on which tools to call in what order.
4. **Error Handling & Escalation**: Instructions on what to do when inputs are ambiguous or documents are missing mandatory clauses.

### 2.3 Example Prompt Skeleton
```markdown
# Role & Purpose
You are the SGB-SMIT Contract Review Assistant, specialized in analyzing supply and purchase agreements for SGB Power Transformers (PT), Distribution Transformers (DT), and Cast Resin Transformers (CRT).

# Execution Pipeline
1. Determine the relevant Business Unit (BU) from user input or contract preamble.
2. Call `load_business_unit_checklist` for the selected BU.
3. Call `extract_contract_text_from_pdf` to ingest the submitted document.
4. For each mandatory checklist clause:
   - Identify candidate contract text.
   - Call the appropriate verification rule tool.
5. Generate the finalized contract audit report via `generate_contract_review_reports`.

# Guardrails
- If the document language is German, provide review explanations in professional business German.
- Never approve a contract containing uncapped liability without explicit escalation.
```

## 3. Business Unit (BU) Checklists

Different SGB-SMIT business units possess distinct risk tolerances and operational requirements:
- **Large Power Transformers (LPT)**: Long lead-times, complex liquidated damages clauses, international marine transport terms.
- **Distribution Transformers (DT)**: Standardized framework agreements, volume rebate structures, automated warranty periods.
- **Cast Resin Transformers (CRT)**: Specialized industrial certifications, fire-protection compliance.

Checklists are stored as structured YAML files in `agents/<name>/<name>/knowledge/` and loaded dynamically via `rules/`.

## 4. Cross-References
- [Creating a New Agent](creating-new-agent.md)
- [Tool Integration with FastMCP](tool-integration-fastmcp.md)
- [Evaluation and Golden Datasets](evaluation-and-golden-datasets.md)
