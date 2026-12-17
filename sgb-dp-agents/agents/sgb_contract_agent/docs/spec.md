# SGB Contract Review Agent — Spec

One page. Written with the business owner before any code, approved before
scaffolding (`.agents/skills/agent-spec/SKILL.md`).

| | |
|---|---|
| **Agent** | `sgb_contract_agent` |
| **Business owner** | Legal & Compliance Team |
| **Business units** | DT (Distribution Transformers), PT (Power Transformers), LPT (Large Power Transformers) |
| **Engineering owner** | SGB Platform Engineering |
| **Status** | Active |
| **Approved by / date** | Bernhard Kühn (Head of Legal & Compliance) / 2026-09-15 |

## 1. Problem

Manual contract and tender review against SGB-SMIT business unit checklists takes hours per contract, leading to inconsistent clause interpretations, missed deviation clauses, and delayed tender submissions.

## 2. Users and entry point

Sales, Project Managers, and Legal Officers enter via Gemini Enterprise.
- **Stage 1**: Upload contract document (PDF/DOCX) + specify Business Unit and governing law.
- **Stage 2**: Upload previous SGB internal report for follow-up review / negotiation rounds.

## 3. Output

- Generated Word document reports via the external `sgb-docx-templater-mcp` service on Cloud Run:
  1. Customer Proposal Report (Word `.docx`)
  2. Internal Review Report with Sections A, B, and C (Word `.docx`)
- Inline chat summaries with structured deviation tables and traffic light ratings.

## 4. Decisions made in code

Every decision with one right answer. These go to `rules/`, never the prompt.

| Decision | Rule | Source of the values | Owner of the values |
|----------|------|----------------------|---------------------|
| Output language | Requested language if supported, else default | `sgb_contract_agent/knowledge/` | Legal |
| Stage detection | Detect Stage 1 vs Stage 2 from uploaded documents and iteration context | `sgb_contract_agent/rules/` | Platform |
| Report filenames | Canonical naming syntax based on BU, customer, stage | `sgb_contract_agent/rules/` | Legal / Operations |

## 5. Judgement left to the model

- Semantic comparison between contract clauses and SGB business unit checklist items.
- Risk level assessment (Red / Yellow / Green) for non-standard deviations.
- Draft wording recommendations for customer counter-proposals.

## 6. Tools

| Type | Name | Why | Data it touches |
|------|------|-----|-----------------|
| own | `load_business_unit_checklist` | Retrieve checklist for specific BU | Read BU checklists |
| own | `extract_contract_text_from_pdf` | Extract text from uploaded contract PDF | Read uploaded PDFs |
| own | `extract_previous_report_from_docx` | Parse prior report for Stage 2 iteration | Read uploaded DOCX |
| own | `generate_contract_review_reports` | Generate Customer & Internal Word reports in one call | Send payload to MCP |
| own | `validate_contract_review_data` | Validate Section A/B/C JSON schema before export | Payload validation |
| mcp | `sgb-docx-templater-mcp` | External DOCX templating service | Report documents |

Types: own, mcp, google, apis, agents.

## 7. Data and privacy

- Contract texts and reports are classified as Confidential under SGB Dataplex policies.
- Output Word reports are stored in GCS bucket `agents-sgb-contract-agent-output`.
- Telemetry feedback is pseudonymized and stored in the shared BigQuery table `agent_feedback.sgb_agent_feedback`; only the `feedback_readers` named in `agent.yaml` see this agent's rows.
- Vertex AI FinOps billing attribution labels (`adk_agent_name`, `environment`, `workload`, `team`, `cost_center`) are attached automatically via `sgb_agent_monitoring` (`with_feedback` / `attach_finops_labels`) on both `generate_content_config` and every `LlmRequest`:
  - `workload` classifies calls across `development` (`.env.example`, `deploy/dev.env`, `ADK_LOCAL_DEV`), `evaluation` (`adk eval` CLI invocations), and `production` (`deploy/prod.env`, `.env.prod.example`).
  - During `adk eval` runs, `configure_eval_finops_env` overrides `SGB_WORKLOAD=evaluation` and defaults `SGB_AGENT_NAME` to `sgb_contract_agent_eval` so evaluation token spend is attributed separately from interactive traffic.

## 8. Quality

Three to five example conversations that must work. Each becomes an eval case
in `tests/eval/`.

## 9. Out of scope

- Direct automated signing of contracts.
- Automated sending of reports to counterparties without human review.
