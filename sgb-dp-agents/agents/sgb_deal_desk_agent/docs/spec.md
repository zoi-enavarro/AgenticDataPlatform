# SGB Deal Desk Agent v2 — Spec

One page. Draft written from the requirements workshop and Florian's document (2026-11). Not approved yet:
every value marked "proposed" still has to be confirmed by the business owner.

| | |
|---|---|
| **Agent** | `sgb_deal_desk_agent` (replaces the v1 price-range calculator) |
| **Business owner** | Florian (to be confirmed) |
| **Business units** | DRY (pilot RFQ DRY-SGB-DE) |
| **Engineering owner** | Omar Safi |
| **Status** | Draft |
| **Approved by / date** | not approved |

## 1. Problem

Lead buyers prepare supplier negotiations for the cores of transformers (RFQ preparation, six RFQs, quarterly and
half-yearly). They need to see how prices, volumes and price drivers developed before they set their own targets. The
agent shows trends and key messages. It does not calculate a price to pay. v1 (public data, GOES price ranges) is
replaced.

## 2. Users and entry point

Lead buyers in Gemini Enterprise. They name an **RFQ ID**. The pilot covers `DRY-SGB-DE` (volumes also DRY-SGB-CZ).
The pilot reads a copy of the Excel workbook `Cores_Overview_Prices`; later the live SharePoint file via BigQuery.

## 3. Output

Charts, tables and key messages on an A2UI screen (no Word report) under a one or two sentence answer, German or English:

1. **Prices per grade (M080, M095, M120):** every supplier and the averages of all, EU and China suppliers over the
   last two years, the most competitive supplier.
2. **Allocated volume** per supplier and period (DRY-SGB-DE and DRY-SGB-CZ combined, said in the text), with each supplier's share.
3. **Price drivers, read live up to today at every run:** T&D Europe GOES indices (Conventional next to M080, Super
   High Grade next to M120, proposed mapping), USD/EUR (ECB), Drewry World Container Index and WCI trade routes from
   Shanghai, SGB-SMIT's own GOES contract prices from the GOES master file (M070 for TKES, BAO and JFE, M120 for BAO,
   destination DT Neumark, by half-year), and inflation for the supplier countries of the RFQ with a cross-check against a
   second source. Key messages use the last 6 months (inflation: 6 and 12 months).
4. **CBAM** per ton for China, South Korea and Japan from 2026 to 2028 (costs arise from 2026 onwards): EU standard values
   and supplier-reported values, which are not verified by an accredited body (the regulation requires that before they
   can be used) and are therefore only an illustration.
5. **Risk** (advisory, news, HS codes, cores market, supplier countries): level and sourced items.
6. **Not built, by agreement:** delivered vs. allocated volume (source open) and OTD (after the pilot).

## 4. Decisions made in code

| Decision | Rule | Values | Owner |
|----------|------|--------|-------|
| RFQ scope | Pilot RFQ, plants, core type, grades, volume plants | `knowledge/rfq.yaml` | Florian |
| Review window | Today minus 2 years; key messages on the last 6 months | `knowledge/analysis.yaml` | Florian |
| Quarter shift | Q1 = Feb-Apr (one month shift) | `knowledge/analysis.yaml` | Florian |
| Region averages | Simple mean per period of EU / China / all suppliers; Turkey only in "all"; country = text after the comma (proposed) | `knowledge/analysis.yaml` | Florian |
| Allocation share | Supplier kg / period total kg, all grades together | none (arithmetic) | n/a |
| Ignored column | "Actual (kg)" is not read; delivered volumes come from Power BI | `knowledge/rfq.yaml` | Florian |
| CBAM scenario | Free-allocation formula of v1 for CN, KR, JP and 2026-2028; years with published certificate prices use them quarter by quarter (the year shows their mean); later years hold the latest year's mean price flat | `knowledge/cbam.yaml` | Florian |
| CBAM supplier-reported values | Reported emissions per country replace the default and carry no mark-up; shown as an illustration until an accredited body has verified them | `knowledge/cbam.yaml` | Florian |
| GOES contract prices | Series, destination and unit of the GOES master file; a half-year with several contracts shows their simple average | `knowledge/goes_prices.yaml` | Florian |
| Price-driver window | Today minus 2 years up to the newest value published, fetched at every run | `knowledge/analysis.yaml` | Florian |
| Inflation countries | The countries of the RFQ's supplier labels | none (derived) | n/a |
| Output language | Requested language if supported | `knowledge/output_languages.yaml` | TBD |
| Risk level | Thresholds on matched news items | `knowledge/risk.yaml` | TBD |

## 5. Judgement left to the model

Phrasing the answer around the tool sentences, explaining limits in plain words, judging whether a news item affects the
cores market. The model never computes a number, a price or a target.

## 6. Tools

| Type | Name | Why | Data |
|------|------|-----|------|
| own | `select_output_language` | Answer language | none |
| own | `analyze_rfq` | Price and allocation analysis of one RFQ | RFQ workbook copy |
| own | `analyze_price_drivers` | T&D Europe indices, USD/EUR, Drewry WCI, inflation (each source on its own; a failing one is named, the others still return) | public websites and APIs |
| own | `calculate_cbam_scenario` | CBAM per ton by country and year | EU Commission pages and files |
| own | `assess_risk_level` | Risk level from news items | none |
| own | `build_negotiation_view` | The A2UI surface from the state: interactive charts (VegaChart), tables (DataTable), collapsible notes | none |
| sub-agent | `risk_news_agent` | News via Google Search grounding | public |

No MCP, agent or Data Agent tool is used yet. A BigQuery Data Agent is a later step, once the RFQ data is in BigQuery.

## 7. Data and privacy

The RFQ workbook holds supplier prices and volumes: confidential. It is never committed; locally the path comes from
`SGB_RFQ_FILE`. Where the deployed agent reads it from is open. Nothing is stored beyond the session (Memory Bank off).

## 8. Quality

1. Happy path: prepare DRY-SGB-DE. 2. RFQ ID missing: the agent asks. 3. RFQ outside the pilot: declined.
4. Asked for a price to pay: declined, trends offered. 5. CBAM question: figures per country and year with the open parameters.

## 9. Out of scope

Calculating or recommending a price; Word reports; other RFQs than the pilot; OTD and raw material prices (phase 2).

## Data freshness (nothing the agent shows is static)

- **Read live at every run:** T&D Europe PDF (full history inside), ECB USD/EUR, IMF, Eurostat and OECD inflation, the
  Drewry page. Review windows and CBAM years are derived from today's date, never typed in.
- **Kept in a store, refreshed daily:** the Commission's CBAM default values and certificate prices (the site rate-limits,
  so they are read once a day and kept), and the weekly Drewry values (Drewry publishes only the newest week). When a
  source is down, the last read the agent kept itself is used, with its date in a warning; no table is frozen in the
  repository. Store: Cloud Storage (`SGB_STORE_BUCKET`) in production, local files on a laptop.
- **Daily collector:** `python -m sgb_deal_desk_agent.collector` reads those sources and keeps them, so the history keeps
  growing when nobody uses the agent. It needs a daily trigger (Cloud Scheduler plus a Cloud Run job on the agent image)
  and write access to the bucket: not created yet, a platform decision.
- **Static by design:** the client documents (the RFQ workbook, until BigQuery replaces it), the regulatory CBAM schedule
  (free share, mark-up, correction factor: confirmed by procurement for 2026 to 2028), the supplier-reported emissions (until Florian confirms the figures),
  the GOES master file copy, reference lists (EU countries, country-to-sheet map, HS codes, index grade mapping) and the pilot RFQ scope.

## 10. Telemetry and FinOps billing attribution

- **Feedback and telemetry (ADR-011):** `root_agent` is wrapped with `sgb_agent_monitoring.with_feedback(..., agent_version=AGENT_VERSION)`, emitting turn telemetry and `/feedback` events to the shared `sgb-agent-feedback` Cloud Logging sink (`agent_feedback.sgb_agent_feedback`). `a2a_app.py` preserves `_feedback_before_model_callback` in both `_prepare_agent_local` and `_prepare_agent_ge`.
- **Vertex AI FinOps labels:** Both `root_agent` (via `with_feedback`) and the `risk_news_agent` sub-agent (via `_risk_before_model_callback` calling `attach_finops_labels`) attach `adk_agent_name`, `environment`, `workload`, `team` (`agent-engineering`), and `cost_center` (`sgb-dp`) on every model request:
  - **Local dev (`.env.example`):** `environment=dev`, `workload=development`, `adk_agent_name=sgb_deal_desk_agent`.
  - **Evaluation (`adk eval`):** `configure_eval_finops_env("sgb_deal_desk_agent")` runs at module load before `root_agent` and `with_feedback(...)`, setting `SGB_WORKLOAD=evaluation` and `SGB_AGENT_NAME=sgb_deal_desk_agent_eval` so both root and sub-agent calls are billed as `evaluation` under `sgb_deal_desk_agent_eval`.
  - **Deployed (`deploy/dev.env`, `deploy/prod.env`):** `environment=dev` + `workload=development` in dev; `environment=prod` + `workload=production` in prod, with `adk_agent_name=sgb_deal_desk_agent`.

## Open points

- A2UI in Gemini Enterprise: the agent runs on Agent Runtime as an A2A agent (deployed by the pipeline) and declares the Gemini Enterprise composite catalog. It reads its bucket with its own Agent Identity.
  It uses DataTable, VegaChart (interactive charts, no images) and MaterialExpansionPanel from that catalog on top of the
  basic components; SGB_CHART_MODE=png switches back to image charts.
- Delivered volumes: the Power BI table looks like EUR, not kg; source and owner open (Ana, Karl).
- Pilot data location for the deployed agent; SharePoint to BigQuery credentials (Bastian).
- CBAM: source of the supplier-specific emissions. Confirmed by procurement (Sander Veldt, Dutch customs calculator, 2026-11-24): the four
  formula steps, the mark-up (not included in the default values) and free share for 2026 to 2028, benchmark 1.779. Not confirmed: the
  correction factor (1.0 is his understanding) and years after 2028. Steps are shown to 4 decimals (his remark on rounding).
- Drewry WCI: only the newest week is readable by code. The charts on Drewry's page are Canva embeds with about one year of weekly values, but Canva forbids automated reading (robots.txt). The history builds up from kept weeks in Cloud Storage; open: a one-time load of the past year and a daily collector. Terms: internal use, cite Drewry.
- T&D Europe: monthly PDF (one PDF holds the whole history, index base April 2017 = 100); CC BY-NC-SA 4.0. September 2026 Conventional fell 13.6% in one month: to be confirmed.
- Inflation: Eurostat (IT, SK) and IMF (CN, TR) as primary, cross-checked; China and Türkiye have no independent second source.
- Simple vs. volume-weighted averages; treatment of PTTX (rows count by their own country).
