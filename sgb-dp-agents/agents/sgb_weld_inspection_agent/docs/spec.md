# SGB Weld Inspection Agent — Spec

| | |
|---|---|
| **Agent** | `sgb_weld_inspection_agent` |
| **Business owner** | open (see "Open questions") |
| **Business units** | open (proposed: dt) |
| **Engineering owner** | Omar Safi (EXT-Safi@sgb-trafo.de) |
| **Status** | Approved |
| **Approved by / date** | Omar Safi, 2026-11-16 |
| **Work item** | AB#56222 |

## 1. Problem

The Gemini Enterprise skill `weld-seam-inspection` (v3.1e) judges weld photos, but it cannot embed the uploaded photo in the PDF (the platform document generator has no images), it saves to OneDrive unreliably, and the model ignores long rules: holes and gaps in painted seams are often judged acceptable. Welding and quality staff get unreliable reports and build the PDF by hand.

## 2. Users and entry point

Welding / quality staff in Gemini Enterprise. They upload one or more weld seam photos, optionally one datasheet image (material number), and ask for an inspection.

## 3. Output

- Per photo, in German: verdict ✅ Akzeptabel / ❌ Nicht akzeptabel / 🔎 Menschliche Begutachtung erforderlich, in the skill's fixed report template (title, metadata table, intro, feature table, Fazit, optional Verbesserungshinweis).
- On ❌: ISO/norm block (from the knowledge base) and a German e-mail draft in chat (not in the PDF).
- One PDF per request (batch = one combined PDF: summary first, then one report per photo) with the uploaded photo embedded.
- PDF and original photo(s) saved to the user's own OneDrive; one status line in chat with name and link, or the reason it was not saved.

## 4. Decisions made in code

| Decision | Rule | Source of the values | Owner of the values |
|----------|------|----------------------|---------------------|
| Final verdict | Any observed opening (hole, gap, dark line along the seam), crack or burn-through => ❌, regardless of paint. 🔎 only if no opening is seen AND image quality blocks the check. Else ✅. The model reports findings; code computes the verdict. | `knowledge/verdict_rules.yaml` | welding owner |
| Title | Painted/coated => "Bewertung der Oberflächenbeschichtung (<Datei>)", bare => "Bewertung der Schweißnahtqualität (<Datei>)" | `knowledge/verdict_rules.yaml` | welding owner |
| Feature rating word | Opening/crack/burn-through => "Nicht zulässig"; unassessable => "Nicht beurteilbar"; else "Zulässig" | `knowledge/verdict_rules.yaml` | welding owner |
| ISO/norm block | Defect type -> ISO 6520-1 number and ISO 5817 admissibility per group B/C/D, only what the table says; no match => no number | `knowledge/iso_defects.yaml` (from `WELDING_KNOWLEDGE_BASE.md`) | welding owner |
| Photo vs document | A datasheet/label/certificate is never rated; its material number is used. Material number from "Materialnummer / Material-Nr. / Mat.-Nr. / Artikelnummer"; if none, the drawing number ("Zeich.-Nr.", accepted by Omar 2026-11-16); a Werkstoffnummer (e.g. 1.4301) or order number is not a material number | `knowledge/verdict_rules.yaml` | welding owner |
| Date | Today (Europe/Berlin) from the system clock, never from image, EXIF or file name | code | engineering |
| File names | `Pruefbericht_Schweissnaht_<name>_<YYYYMMDD-HHMMSS>.pdf`, batch `..._Batch_<ts>.pdf`; always a new file | code | engineering |
| OneDrive target | `/Welding_Evaluation_Reports` (root-relative), must exist, never created; upload never replaces (OneDrive renames) | `knowledge/verdict_rules.yaml` | engineering |
| Upload size | Connector limit 1 MB: photo and PDF images are downscaled to fit | code | engineering |
| Output language | German only | code | engineering |

## 5. Judgement left to the model

Looking at each photo: painted vs bare, finding holes/gaps/cracks/burn-through with place and size, image quality, reading the datasheet, phrasing report sentences and the e-mail draft. The model returns structured findings per photo; it does not choose the verdict.

## 6. Tools

| Type | Name | Why | Data it touches |
|------|------|-----|-----------------|
| own | before-model callback (not a tool) | stores uploaded images as session artifacts and tells the model their ids | uploaded photos |
| own | `evaluate_findings` | findings -> verdict, title, rating words, ISO block (deterministic) | none |
| own | `build_inspection_pdf` | ReportLab PDF with the stored photo embedded, summary first for a batch | photos, report text |
| own | `save_to_onedrive` | uploads PDF + original photo to the signed-in user's OneDrive with per-user OAuth through the GE OneDrive connector `upload_file`, like `stage_order_report_pdf_to_onedrive` of the order-confirmation agent | PDF, photos |
| mcp | none in v1 | `sgb-onedrive-mcp` exists, but the order-confirmation agent reaches OneDrive through the GE connector; we reuse that route | |

Reused: `GeminiEnterpriseUserAuthorizedTool`, `sgb_ge_connectors` (`invokeConnectorMcp`, `upload_file`, base64, max 1 MB), reportlab and the SGB header style of `report_pdf.py`. Per-user OAuth, dev -> dev, no new environments.

## 7. Data and privacy

Photos and reports are company data. Photos live only in the session and the user's own OneDrive; nothing goes to a shared drive. No tokens in files or logs. The agent never searches OneDrive or mail for other files.

## 8. Quality

1. Painted corner plate with a hole seen via inspection mirror (U1) => ❌, title "Oberflächenbeschichtung", feature "Nicht zulässig".
2. Painted seam with dark gap along the edge (U5) => ❌.
3. Clean bare seam => ✅, no norm block, no e-mail, no praise.
4. Two photos + a datasheet image => one combined PDF, material number in each report, datasheet not rated.
5. Blurry/dark photo without a visible opening => 🔎 with a concrete reason.

Vision judgement is model-based, so U1/U5 are the regression pair. Unit tests cover verdict rules, ISO table, file names, image embedding in the PDF and OneDrive staging (mocked).

## 9. Out of scope

Certifying welds, non-visual testing, welder qualification, general welding Q&A, searching OneDrive/SharePoint/mail, prod deployment in this change, deleting or overwriting OneDrive files.

## 10. FinOps billing attribution and telemetry

Vertex AI `generateContent` calls are tagged with standardized GCP billing labels via `sgb_agent_monitoring` (`with_feedback` and `configure_eval_finops_env` in `sgb_weld_inspection_agent/agent.py`; see `docs/01-agent-architecture/feedback-and-telemetry.md`). No direct unlabelled `google.genai` model calls exist in `tools/`.

- `adk_agent_name`: `sgb_weld_inspection_agent` in local dev and deployed runtimes; `sgb_weld_inspection_agent_eval` when invoked via `adk eval` (unless `SGB_AGENT_NAME` is explicitly set).
- `environment`: `dev` or `prod`.
- `workload`: `development` (`.env.example` / `deploy/dev.env`), `evaluation` (`adk eval` / `tasks.py eval`), or `production` (`deploy/prod.env`).
- `team`: `agent-engineering`.
- `cost_center`: `sgb-dp`.

## Open questions

1. Department/branch: I used `quality/sgb_weld_inspection_agent`. OK?
2. Business owner, business units, and `listing_users` (named people besides you and Daniel)?
3. OneDrive folder `/Welding_Evaluation_Reports` as in the skill. OK?
4. First spike: how Gemini Enterprise hands uploaded images to an agent (expected: inline parts, stored by the callback). If it only gives text, photos cannot be embedded.
