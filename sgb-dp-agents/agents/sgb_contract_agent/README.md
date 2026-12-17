# SGB contract review (ADK)

Multi-BU contract review agent with **two workflows**:

| Stage | Input | Output |
|-------|--------|--------|
| **Stage 1 — Initial review** | Contract PDF(s) + BU + Law | Customer negotiation report + internal checklist report |
| **Stage 2 — Follow-up (Nachverhandlung)** | Previous internal report + optionally a new/updated contract | Updated internal 3-section report |

Stage 2 can run an arbitrary number of times in sequence (negotiate → re-run → negotiate → re-run → ...) — each internal report carries its own iteration/`Durchlauf` marker, so the round number is detected automatically even across separate sessions.

Stage detection is automatic (see `callbacks.py`): contract PDF → Stage 1; previous SGB report / negotiation protocol → Stage 2. The agent always states its detected stage and iteration explicitly and waits for confirmation before proceeding — it no longer acts on a silent guess.

Instructions: [`sgb_contract_agent/instructions/contract_review.md`](sgb_contract_agent/instructions/contract_review.md)

## Repository layout

This project lives at `agents/sgb_contract_agent/` in the `sgb-dp-agents`
repo. The DOCX MCP server it depends on lives in the separate **sgb-dp-mcp**
repo at `mcp/sgb-docx-templater-mcp/` (Cloud Run service
`sgb-docx-templater-mcp`); the agent only talks to it over HTTP.

| Path | Purpose |
|------|---------|
| `sgb_contract_agent/` | ADK agent (`root_agent` in `agent.py`) |
| `sgb_contract_agent/mcp_docx.py` | HTTP-only MCP connection (`DOCX_MCP_URL`, ID-token auth) |
| `sgb_contract_agent/report_labels.py` | Copy of the MCP engine's `_INTERNAL_LABELS` for parsing uploaded reports — keep in sync |
| `tests/` | Unit tests (`tests/fixtures/` holds checked-in Stage 2 report `.docx` files) |
| `docs/DEPLOYMENT.md` | GCP deployment guide |

## Setup

From this directory (`agents/sgb_contract_agent/`):

```bash
uv sync
```

API key / Vertex (see `sgb_contract_agent/.env`):

```text
GOOGLE_GENAI_USE_VERTEXAI=TRUE
GOOGLE_CLOUD_PROJECT=...
GOOGLE_CLOUD_LOCATION=eu
SGB_CONTRACT_AGENT_MODEL=gemini-3.8-flash
```

Required:

```text
DOCX_MCP_URL=http://localhost:8080/mcp   # full endpoint incl. /mcp; no local fallback
```

`GCS_BUCKET` is configured on the MCP service, not on the agent.

## Run

From this directory (`agents/sgb_contract_agent/`):

First start the MCP server from a checkout of the sgb-dp-mcp repo:

```bash
# in sgb-dp-mcp/mcp/sgb-docx-templater-mcp/
uv run python src/docx_templater_mcp/server.py dev --port 8080
```

Then, with `DOCX_MCP_URL=http://localhost:8080/mcp` (localhost URLs get no ID token):

```bash
uv run adk web
```

Select agent **`sgb_contract_agent`** (or `sgb_contract_review`).

CLI:

```bash
uv run adk run sgb_contract_agent
```

## Stage 1 — Initial contract review

**Input:** Contract PDF(s) uploaded in chat (or disk path) + BU + Law, e.g. `BU: PT, Law: DE`

**Output (two Word files):**

| File | Tool | Purpose |
|------|------|---------|
| `SGB_Report_<Customer>_*.docx` | `generate_review_reports` | Customer-facing negotiation proposals |
| `SGB_Internal_<Customer>_*.docx` | `generate_review_reports` | Internal checklist overview (Section A + B) |

**Flow:**

1. Agent greets → user selects BU + Law.
2. Agent calls `load_bu`, evaluates every checklist row against the contract.
3. Agent calls **`generate_review_reports(reports_json)`** with full `section_a` + `section_b` payload.
4. Chat shows only the two file-path lines; full tables are in the Word files.

`generate_review_reports` is a thin async forwarder to the MCP tool `generate_contract_review_reports_json`; all rendering happens in the MCP server. Reports are written inside the sgb-dp-mcp checkout (local `server.py dev`) or returned as GCS signed URLs (deployed, `GCS_BUCKET` on the service). If the service is unreachable the tool returns an explicit "could not reach the DOCX report service" error — a connection problem, not a storage/permission one.

**Why not full tables in chat?** Large PT/LPT reviews exceed the model output token limit and abort before export. The compact preview is in the tool response; full detail is in Word.

**Recovery:** If export was aborted, reply `generate reports` / `Berichte erstellen` — the agent calls `generate_review_reports` without repeating tables.

## Stage 2 — Follow-up review (second checklist / Nachverhandlung)

**Input:** Previous report from Stage 1 — **no contract re-upload needed**. Accepted formats:

- **SGB internal report `.docx`** (`SGB_Internal_*.docx`) — parsed deterministically (preferred)
- **Negotiation protocol / checklist PDF** — read by the model
- **Free-text outcomes in chat** (e.g. "1.2 accepted, 1.4 rejected")

BU is auto-detected from the report (`BU: <code>` in the introduction). Optional: user can still specify law.

**Output (one Word file):**

`SGB_Internal_<Customer>_*.docx` — **3-section internal report:**

| Section | Content |
|---------|---------|
| **A — Aktualisierte Checkliste** | New checklist with **Status Initial** + **Status** columns; hyperlink to Section B per row |
| **B — Abweichungen der ursprünglichen Prüfung** | Previous red-row deviations (verbatim historical record) |
| **C — Bisherige Checkliste** | Previous full Section A (verbatim historical record) |

**Status logic:** For each previously red row, the agent re-applies checklist escalation rules using negotiation evidence (*Kommentierung*, signed protocol, and/or revised contract). Concrete proposals in a Kommentierung that address a row's recommended wording flip that row to green unless a structural trigger applies. Items with structural triggers (e.g. deal volume requiring CEO sign-off) stay **two red dots** (Status Initial 🔴 + Status 🔴) even when wording was proposed/accepted. No customer negotiation report in Stage 2.

**Tool:** MCP `fill_internal_report_json` with `section_a` (v2 rows: `status_initial`, `status`), `section_b`, and `section_c`.

Re-running Stage 2 with **zero new negotiation input** is valid — it re-surfaces which items remain structurally open.

## Tools

| Tool | Stage | Purpose |
|------|-------|---------|
| `load_bu` | 1 + 2 | BU checklist + law (`knowledge/bu_registry.yaml`) |
| `extract_text_from_pdf_path` | 1 | Local PDF path (not needed when PDF is attached in chat) |
| `extract_report_from_docx_path` | 2 | Local path to previous `SGB_Internal_*.docx` |
| **`generate_review_reports`** | **1** | **Preferred** — customer + internal Word reports in one call |
| **MCP** `fill_docx_json` | 1 | Customer report (fallback) |
| **MCP** `fill_internal_report_json` | 1 + 2 | Internal report (Stage 1: Sec A+B; Stage 2: Sec A v2 + B + C) |
| **MCP** `fill_internal_report_section_b_json` | 1 + 2 | Append Section B batches (large reviews) |
| **MCP** `fill_internal_report_section_c_json` | 2 | Append Section C batches (large follow-up reviews) |

`.docx` uploads of our own `SGB_Internal_*.docx` in chat are intercepted and parsed to structured markdown automatically (`tools/docx_report_tool.py`).

### MCP connection (HTTP only)

There is no stdio mode. `DOCX_MCP_URL` (full endpoint incl. `/mcp`) is required;
the agent fails at startup without it.

- **Local:** `http://localhost:8080/mcp` against `server.py dev` (see Run). No auth header.
- **Deployed:** `https://sgb-docx-templater-mcp-<hash>-ew.a.run.app/mcp`. A
  Google-signed ID token (audience = scheme+host) is attached via the Vertex AI
  Agent Identity metadata server (`AGENT_IDENTITY`), alongside the connected
  user's delegated OAuth access token (`X-User-Access-Token`).
  The Agent Identity needs `roles/run.invoker` on the service.

## Deploy

Deploying to Vertex AI Agent Engine and registering in Gemini Enterprise happens
only through the Azure DevOps pipeline `sgb-dp-agents`
([`../../.azuredevops/azure-pipelines.yml`](../../.azuredevops/azure-pipelines.yml),
code in `sgb-dp-pipeline-templates`). See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)
for runtime environment details, `deploy/{dev,prod}.env`, and `agent.yaml` slot
configuration.

From the repository root, run local quality gates and evaluations before
opening a PR into `develop`:

```bash
uv run tasks.py check sgb_contract_agent
uv run tasks.py eval sgb_contract_agent
```

## Business units

Configured in `knowledge/bu_registry.yaml`:

- **DT** (consolidated — covers DRY, OIL, and CS via alias matching; aliases include `DT_DIST`), **LPT**, **PT** — ready

Checklists under `knowledge/checklists/*.md` are the source of truth going
forward; there is no Excel regeneration step in this project (that tooling
stays in the internal `legal-agent-sgb` dev repo).

## Contract / report input

| Input | Stage | Notes |
|-------|-------|-------|
| Contract PDF in chat | 1 | Read directly by Gemini |
| Contract PDF disk path | 1 | `extract_text_from_pdf_path` |
| SGB internal `.docx` in chat | 2 | Parsed deterministically |
| SGB internal `.docx` disk path | 2 | `extract_report_from_docx_path` |
| Negotiation protocol PDF | 2 | Model reads attachment |
| Other `.docx` | — | Convert to PDF or use our internal report format |

## Developer Guidelines & Metadata

Read [`fact_sheet.yaml`](fact_sheet.yaml), [`docs/spec.md`](docs/spec.md), and
[`AGENTS.md`](AGENTS.md) before modifying agent instructions, MCP schemas, or
report templates, and keep them aligned with any code or manifest changes.
Platform-wide ADRs, runbooks, and playbooks live under `../../docs/`.
