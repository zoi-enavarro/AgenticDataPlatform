# SGB MCP Tool & Service Catalog

> [!NOTE]
> This human-facing catalog is generated directly from `mcp/*/mcp.yaml` manifests.
> For autonomous agents and Gemini Enterprise discovery, **Agent Registry** (`agentregistry.googleapis.com`)
> remains the canonical live machine-facing discovery source.

## Summary

- **Total MCP Services**: 1
- **Generated At**: local-build

## Deployed MCP Services

| Service | Display Name | Owner | Category | LeanIX ID | Cloud Run Service |
|---|---|---|---|---|---|
| `sgb-docx-templater-mcp` | Legal Contract DOCX Templater | `sgb-legal-team` | internal | `LX-SGB-DOCX-001` | `legal-agent-docx-templater-mcp` |

## Registered Tools

| Service | Tool Name | Version | Risk Tier | Access | Description |
|---|---|---|---|---|---|
| `sgb-docx-templater-mcp` | `generate_contract_review_reports_json` | `1.0.0` | `tier2_mutate` | `write` | Stage 1 primary entrypoint: generates both customer-facing and internal legal review Word documents in one atomic call from structured review JSON |
| `sgb-docx-templater-mcp` | `generate_customer_word_report` | `1.0.0` | `tier2_mutate` | `write` | Generates the customer-facing Word document containing project info and document comments from structured review JSON payload |
| `sgb-docx-templater-mcp` | `fill_customer_docx_template` | `1.0.0` | `tier2_mutate` | `write` | Generates customer Word document from a Python dictionary data structure and returns local file path or GCS signed URL |
| `sgb-docx-templater-mcp` | `fill_docx` | `1.0.0` | `tier2_mutate` | `write` | Convenience alias for fill_customer_docx_template injecting dictionary data into customer Word review template |
| `sgb-docx-templater-mcp` | `fill_docx_json` | `1.0.0` | `tier2_mutate` | `write` | Convenience alias for generate_customer_word_report parsing JSON string data into customer Word review template |
| `sgb-docx-templater-mcp` | `generate_internal_legal_report` | `1.0.0` | `tier2_mutate` | `write` | Generates internal legal review Word document containing Section A checklist and Section B risk comments for Stage 1 or Stage 2 negotiations |
| `sgb-docx-templater-mcp` | `fill_internal_report_json` | `1.0.0` | `tier2_mutate` | `write` | Convenience alias for generate_internal_legal_report parsing JSON string payload for internal legal contract evaluation |
| `sgb-docx-templater-mcp` | `append_internal_report_section_b` | `1.0.0` | `tier2_mutate` | `write` | Appends batched Section B risk comments to an existing draft internal legal report and optionally finalizes the document |
| `sgb-docx-templater-mcp` | `fill_internal_report_section_b_json` | `1.0.0` | `tier2_mutate` | `write` | Convenience alias for append_internal_report_section_b appending batched Section B comments to an internal report draft |
| `sgb-docx-templater-mcp` | `fill_internal_report_section_c_json` | `1.0.0` | `tier2_mutate` | `write` | Appends batched Section C previous checklist comparison table to a negotiation follow-up draft and optionally finalizes the document |
| `sgb-docx-templater-mcp` | `generate_final_signed_checklist` | `1.0.0` | `tier2_mutate` | `write` | Stage 3 closing entrypoint: generates the final signed closing checklist document with Section A single status column and uploads to Cloud Storage |
| `sgb-docx-templater-mcp` | `fill_final_checklist_json` | `1.0.0` | `tier2_mutate` | `write` | Convenience alias for generate_final_signed_checklist generating final signed checklist Word document from JSON string |
