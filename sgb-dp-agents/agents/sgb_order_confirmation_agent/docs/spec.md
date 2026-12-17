# SGB Order Confirmation Agent — Spec

| | |
|---|---|
| **Agent** | `sgb_order_confirmation_agent` |
| **Business owner** | Tino Schwartz (Head of Sales DT, Neumark) |
| **Business units** | DT (`dt`) |
| **Engineering owner** | Daniel Rauser |
| **Status** | Approved for PoC (AB#55295) |
| **Approved by / date** | Tino Schwartz / 2026-11-05 |

## 1. Problem

In SGB's Distribution Transformers (DT) business unit in Neumark, order execution specialists manually compare customer purchase orders (PO), SAP-generated order confirmations (AB), email correspondence/approvals, and internal control sheets (`Übersicht.docx` / `<order_id>.odt`) across heterogeneous formats (`.pdf`, `.msg`, `.docx`, `.odt`). Mistakes such as unapplied price escalations, wrong payment terms in SAP (`10 Tage` vs. `30 Tage`), shifted calendar weeks (`KW`), unspotted customer T&C counter-offers (`AEB`/`ZVEI` vs. `Orgalime S`), or misplaced files from foreign orders lead to costly commercial and legal discrepancies.

## 2. Users and entry point

Order execution specialists and DT sales managers in Gemini Enterprise invoke the agent `SGB Order Confirmation Agent`, starting with an SAP order number (e.g., `212073800`, `212074266`) or a folder name/path, and ask the agent to audit and reconcile the order confirmation package. Before the first M365 search, each user must open a **new Gemini Enterprise chat** and **connect Microsoft 365 in the chat when asked**. Without M365 authorization, the connector search returns nothing; chat uploads still work. The order folder is found folder-agnostically through the standard M365 connectors: the user's own OneDrive, folders shared by other users (e.g. `Ablage_Angebotsordner`, any depth) and, as a fallback, SharePoint document libraries. Alternatively the user uploads the documents (PO, AB, mails, control sheets) directly in the Gemini Enterprise chat — direct chat uploads work even without M365 connector authorization; uploaded files are read first and go through the same classification, precedence and readability checks as folder files, and the connector search runs only when nothing was uploaded. The user chats in German or English; the report follows the user's language (`language` = `de`/`en`).

## 3. Output

A structured audit report (`Prüfbericht — Auftragsbestätigungs-Abgleich` / review report, German or English) with fixed, sequentially numbered sections, published as PDF (V4 signed GCS link with 4-hour TTL via oc-report-signer service account / GCS_REPORT_SIGNER_SA, falling back to console URL backed by bucket roles/storage.objectViewer derived from agent.yaml listing_users per ADR-014 §2.1-2.2, one object per run) and, after the user names a folder, copied to OneDrive. The header carries the official SGB-SMIT logo, bundled with the agent package (`assets/sgb_smit_logo.png`), never fetched at runtime. The chat shows the report verbatim; the model does not rewrite it. It contains:
- **Overall Traffic Light Status**: `GREEN` (Freigabe möglich), `YELLOW` (Hinweis / Toleranz / Freigabe nach Sichtung), or `RED` (Korrektur oder Klärung erforderlich).
- **Summary**: finding counts (red/yellow/green), whether PO and AB are present, and the open points, at the top of every report.
- **Document basis & readability**: evaluated files, files outside the review, every unreadable or skipped file with its reason (size, format, scan) and files classified by rules only after the AI check limit. The report never claims that all files were read when some were not, or when no file was read at all; a PDF whose font mapping is broken counts as unreadable.
- **Fail closed**: when no readable position was extracted from the PO and none from the AB (neither has a position), no comparison took place and the status is `RED` (`SALES_CLARIFICATION_REQUIRED`), never `GREEN`. A file name the model names without extracted data does not count as a present PO or AB.
- **Header fallback**: header fields the model leaves empty are filled in code from the document text (`rules/header_hints.py`); values the model supplies are never overwritten. PO: customer, customer order number, order date, payment terms, Incoterms, delivery address and postal code ("Lieferadresse:"), offer reference. AB: payment terms ("Zahlungsbedingungen:" / "Zahlungsziel:", e.g. "Innerhalb 30 Tagen ohne Abzug"), order date ("Ihre Bestellung … vom <date>", not the AB's own date), delivery address and postal code ("Warenempfänger:"), offer reference, Incoterms, warranty.
- **Unread payment terms**: a payment term the model passes in `po_header` / `ab_header` whose day count ("21 Tage") is in no readable document of that side (AB side: SGB documents; PO side: every other in-scope file) was not read from the documents. Code replaces it by the term found in the document text, or leaves it empty and reports one `YELLOW` finding "Zahlungsbedingungen … nicht lesbar" (`SALES_CLARIFICATION_REQUIRED`) instead of comparing it. Unreadable files (broken font, scan without text layer) do not count as evidence.
- **Missing PO**: when the AB has positions but no position was read from a customer PO, the report shows one `YELLOW` finding "Kundenbestellung (PO)" (`SALES_CLARIFICATION_REQUIRED`) instead of one "additional AB item" per AB position. It says whether no PO was recognised or the PO had no readable positions, and names `01_*` files that were classified out of scope.
- **Document classification**: out-of-scope files (invoice, delivery note, test protocol, drawing, shop order) are recognised by their title, not by a mention in the text, so an AB whose terms name the test protocol or a PO that describes e-invoicing stays in the review. A PO or AB filename wins over an out-of-scope content hit, and a customer change e-mail counts as a PO amendment (`docs/generic_document_inference_spec.md` §4.2a).
- **Extracted PO and AB data**: header fields (source, order date, quotation reference, payment terms, Incoterms, delivery address, warranty, price escalation clause) and the position table of each document, so the reader sees what was read even when no AB exists (the AB section then says so).
- **Offer / tender folders (`1100xxxxx`)**: no AB exists there, so the report replaces the PO/AB data sections by "Award & offer" (customer, customer order number, offer and award dates, award value versus offer price, sources) and the detail table compares each customer requirement with the offer. The model supplies the facts (`offer_review`); code applies the evidence rule (a requirement counts as met only with a source file of the folder), the value and deadline checks and the traffic light. An open evidence item (for example a requested type-test certificate) keeps the report YELLOW. Offer letter, costing, tender requirements and the customer's clarification letter are classified in scope (`offer_letter`, `offer_calculation`, `tender_requirements`, `offer_clarification`); ticked PDF form fields are part of the extracted text.
- **Document Inventory & Precedence Table**: Active PO baseline, active AB (`Änderung zur AB` superseding initial `AB`), `STORNO` positions (`0,00 EUR`), and quarantined foreign files (`CONTAMINATION_QUARANTINED`).
- **Position & Header Reconciliation Table**: Field-by-field comparison with explicit escalation categories (`MATCH`, `WITHIN_TOLERANCE`, `SGB_BASELINE_ALLOWED`, `SAP_CORRECTION_REQUIRED`, `SALES_CLARIFICATION_REQUIRED`, `LEGAL_BATTLE_OF_FORMS`, `CONTAMINATION_QUARANTINED`).
- **Actionable Next Steps & Optional Outlook Clarification Draft**: Ready-to-stage email draft (`stage_order_clarification_draft`) for SAP correction or customer/sales clarification.

## 4. Decisions made in code

Every decision with one right answer is computed in `sgb_order_confirmation_agent/rules/` from `sgb_order_confirmation_agent/knowledge/dt_reconciliation_policy.yaml`:

| Decision | Rule | Source of the values | Owner of the values |
|----------|------|----------------------|---------------------|
| Document scope & foreign file quarantine | Document-type inference (SPEC-DOC-INFER-001) scopes customer POs, ABs, commercial/technical email correspondence, and control sheets; files referencing foreign SAP order IDs or foreign POs are quarantined as `CONTAMINATION_QUARANTINED` | `sgb_order_confirmation_agent/knowledge/dt_reconciliation_policy.yaml` | Tino Schwartz |
| Document precedence & STORNO handling | `Änderung zur AB` supersedes `AB`; `Bestelländerung` and email correspondence price/date overrides supersede initial PO; `STORNO` positions with `0,00 EUR` are excluded from active line items | `sgb_order_confirmation_agent/knowledge/dt_reconciliation_policy.yaml` | Tino Schwartz |
| Bipartite position matching & consolidated accessories | Match positions by technical identity (`enr_code`, `power_kva`, `type_model`, `serial_numbers`), including multi-line PO consolidation (e.g. transformer + Ester oil filling summed into single AB position) | `sgb_order_confirmation_agent/knowledge/dt_reconciliation_policy.yaml` | Tino Schwartz |
| Commercial, technical & legal tolerances | Price `0,00 EUR`, quantity `0`, weight/dimensions `±10 %`, calendar week (`KW`) conversion, SGB standard clauses (`Orgalime S`, `CBAM`, liability cap, software clause) allowed as `SGB_BASELINE_ALLOWED` | `sgb_order_confirmation_agent/knowledge/dt_reconciliation_policy.yaml` | Tino Schwartz |

Gemini capacity errors (HTTP 429/503) are retried with exponential backoff (`workflow/model_errors.py`); if the model is still busy afterwards, the agent answers the user with a short "service busy, please send again" message instead of ending the turn without a reply. The vision OCR of an unreadable PDF gets a 120 s timeout (text classification keeps 25 s).

## 5. Judgement left to the model

Reading unstructured PDFs (including multimodal vision fallback on scanned or broken-CMap PDFs), `.msg` emails, `.docx`/`.dotx`/`.odt` control sheets and `.xlsx`/`.xlsm` calculations to extract structured PO and AB headers/positions, and phrasing human-readable explanations and clarification email drafts.

## 6. Tools

| Type | Name | Why | Data it touches |
|------|------|-----|-----------------|
| own | `inspect_uploaded_documents` | Read the files uploaded in the chat (same formats, 10 MB limit, classification, precedence and `readability` as the folder inspection); inline file parts of a message are saved as session artifacts first and their bytes kept out of the model request | ADK session artifacts of the current chat |
| own | `list_onedrive_order_folders` | List order folders (own and shared drives) | M365 OneDrive standard connector (`list_folders`) |
| own | `inspect_order_folder_documents` | Read every file in the order folder (`.pdf`, `.msg`, `.docx`/`.dotx`/`.odt`, `.xlsx`/`.xlsm`, text), detect scanned/broken-CMap PDFs, quarantine foreign files and return `readability` (what was not read and why) | OneDrive standard connector (`get_item_by_path`, `list_folders`, `list_files`, `get_item_by_id`, `download_file`); files are found by `list_files` path search in encoded and decoded URL spelling, and when search returns none (fresh uploads not yet indexed) by browsing the folder tree with `get_item_by_id("<id>/children")`; SharePoint `search_sharepoint` / `download_document` as fallback |
| own | `reconcile_order_confirmation` | Deterministic precedence, contamination guard, position matching, tolerances; renders the report (DE/EN) and the PDF | Structured PO/AB order data; GCS output bucket |
| own | `search_order_emails` | Search Outlook mails by SAP order number, customer PO number and customer name; reads body and attachments (attachments that cannot be read are listed with a reason) | M365 Outlook (`search_messages`, `download_attachments`) |
| own | `stage_order_clarification_draft` | Prepare or stage an Outlook clarification draft (never sends mail directly) | M365 Outlook (`stage_draft`) |
| own | `stage_order_report_pdf_to_onedrive` | Copy the PDF report to the OneDrive folder the user named | OneDrive standard connector (`upload_file`) |

Limits: files up to 10 MB are downloaded or read from the chat; up to 40 files per review may get a model check (10 in parallel, 25 s each), the rest keep the rule result and are listed in the report; up to 8 mails with attachments are read per search.

## 7. Data, privacy, and FinOps

Files uploaded in the chat are held as session artifacts of the agent runtime (`europe-west1`) for the session only. Order documents remain in EU-resident M365 OneDrive/SharePoint/Outlook and Vertex AI (`eu` / `europe-west1`). Report links are generated as V4 signed GCS links (4-hour TTL) via `oc-report-signer` (`GCS_REPORT_SIGNER_SA`), with a console URL fallback that requires `roles/storage.objectViewer` matching the `agent.yaml` `listing_users` (ADR-014 §2.1-2.2; group: principals forbidden by org policy). All M365 calls execute with per-user OAuth delegation (`user_authorization: true`) via `eu-discoveryengine.googleapis.com` after connecting Microsoft 365 in the chat. Reconciliation runs, tool invocations, and feedback events are logged via `sgb_agent_monitoring` to BigQuery table `agent_feedback.sgb_agent_feedback` with row-level security governed by `feedback_readers`. No prompt or response bodies are logged in production traces (`OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false`). ADK context caching is enabled to improve latency and reduce input token costs for large documents, and M365 connectors are configured dynamically via environment overrides for staging flexibility.

FinOps billing attribution labels (`adk_agent_name`, `environment`, `workload`, `team`, `cost_center`) are attached via `sgb_agent_monitoring` across all Vertex AI inference paths:
- **Runtime ADK calls (`root_agent`)**: `with_feedback(...)` wires `generate_content_config.labels` and attaches dynamic labels per turn in `before_model_callback` (`attach_finops_labels`), keeping `root_agent.before_model_callback` as a single callable.
- **Direct Vertex AI SDK calls (`classify_document_llm_fallback`)**: Passes `labels=get_finops_labels("sgb_order_confirmation_agent")` inside `types.GenerateContentConfig(...)` when `client.vertexai` is enabled for multimodal vision / low-confidence document classification.
- **Workload classification**: Local development (`.env.example` / `deploy/dev.env`) sets `SGB_WORKLOAD=development` (`environment=dev`, `adk_agent_name=sgb_order_confirmation_agent`, `team=agent-engineering`, `cost_center=sgb-dp`); `adk eval` invocations trigger `configure_eval_finops_env(...)` before `with_feedback(...)` to override `SGB_WORKLOAD=evaluation` and tag `SGB_AGENT_NAME=sgb_order_confirmation_agent_eval`; production (`deploy/prod.env`) sets `SGB_WORKLOAD=production` (`environment=prod`, `adk_agent_name=sgb_order_confirmation_agent`).

## 8. Quality

1. Reconcile clean or amended orders (`212073561` with `STORNO` Pos 10 and active Pos 20; `212074122` with consolidated Ester filling `11.491,75 + 450,00 = 11.941,75 EUR`).
2. Catch commercial & SAP entry discrepancies (`212073800` payment terms `10 Tage` vs `30 Tage` and price escalation `39.320 EUR` vs `44.996 EUR`; `212073962` delivery week `KW 38` vs `KW 42`).
3. Quarantine foreign order contamination (`212074266` foreign file `281134329.pdf` for `212074267`; `212074336` loose `AB_212074266.pdf`; `212074977` loose `AB_212073561.pdf`).
4. Detect broken CMap / scanned PDFs (`Bestellung - UESA - BES385510.pdf` in `212073561`, `Maßbild_*.pdf` in `212074266`) and run Layer 3 multimodal vision OCR fallback.
5. Catch RED electrical parameter mismatches (kV, V, uk % tolerances) between customer PO, AB and Technical Control Sheet.

## 9. Out of scope

Direct write-backs to SAP ERP, automatic sending of emails without human review, and auditing of factory work orders, test protocols, or final invoices.
