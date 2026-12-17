# Design Specification: Gemini Enterprise Artifacts & Canvas Integration

**Date:** 2026-09-16  
**Agent:** `sgb_contract_agent`  
**Target Platform:** Gemini Enterprise (Vertex AI Agent Engine / ADK)  

---

## 1. Executive Summary

This design specification details the upgrade to artifact delivery and Canvas rendering in `sgb_contract_agent` for Gemini Enterprise.

Currently, generated report links are formatted with raw GCS bucket URLs as their display text (e.g. `Word report created: [https://storage.googleapis.com/...](https://storage.googleapis.com/...)`), causing Gemini Enterprise and Google Chat to display huge, cryptic text strings wrapped in redirect proxies.

This upgrade implements:
1. **Clean Action Hyperlinks & Markdown Artifact Cards** in chat responses.
2. **ADK Artifact Event Streaming** for native Gemini Enterprise Canvas drawer rendering and programmatic session artifact tracking.
3. **Knowledge Base Documentation** capturing Google Workspace / Drive artifact trade-offs for future reference.

---

## 2. Component Changes

### 2.1 Tool Link & Summary Card Formatting (`report_export_tool.py`)

#### `_format_report_link` Refactoring (Bilingual & Multi-Report Aware)
Both report types (**Customer Report** `SGB_Report_*.docx` and **Internal Report** `SGB_Internal_*.docx`) are handled explicitly, adapting link titles to the review's `output_language` (`"de"` vs `"en"`):

```python
def _format_report_link(label: str, target: str, is_internal: bool = False, lang: str = "en") -> str:
    target = (target or "").strip()
    if not target.startswith(("http://", "https://")):
        return f"{label}: {target}"
    
    clean_filename = target.split("?")[0].split("/")[-1]
    is_de = lang.lower().startswith("de")
    
    if is_internal:
        action_text = (
            f"📥 Internen Prüfbericht herunterladen ({clean_filename})"
            if is_de
            else f"📥 Download Internal Legal Report ({clean_filename})"
        )
    else:
        action_text = (
            f"📄 Kundenbericht herunterladen ({clean_filename})"
            if is_de
            else f"📄 Download Customer Word Report ({clean_filename})"
        )
    
    return f"[{action_text}]({target})"
```

#### Artifact Summary Card
In `generate_review_reports`, wrap both report links with a structured Markdown card:

```markdown
### 📄 Generated Review Reports / Erstellte Prüfberichte

| Report Type / Berichtstyp | Filename | Download Link |
| :--- | :--- | :--- |
| **Customer Report / Kundenbericht** | `SGB_Report_Stage1_SMA.docx` | [📄 Download Customer Word Report](<signed_url>) |
| **Internal Report / Interner Bericht** | `SGB_Internal_Stage1_SMA.docx` | [📥 Download Internal Legal Report](<signed_url>) |
```


---

### 2.2 ADK Artifact Event & Canvas Streaming (`callbacks.py` & `agent.py`)

In `callbacks.py`'s `after_tool_callback`:
When `generate_review_reports` (or docx MCP tools) returns successfully:
1. Extract report file paths, filenames, and GCS URIs.
2. Register an ADK `Artifact` event on the `ToolContext` / `CallbackContext`:
   - `artifact_id`: `report_customer_stage1_<timestamp>` / `report_internal_stage1_<timestamp>`
   - `mime_type`: `application/vnd.openxmlformats-officedocument.wordprocessingml.document`
   - `uri`: GCS Signed URL / GCS URI
   - `metadata`: `{ "stage": "1", "bu": bu_code, "red_count": 11, "green_count": 11 }`
3. Yield/emit a Canvas artifact payload containing the Section A & Section B Markdown preview, enabling Gemini Enterprise to render the interactive report side-by-side in the Canvas drawer.

---

### 2.3 Knowledge Bundle Updates (`.okf/`)

1. **`concepts/agent-tool-calls.md`**:
   Document the updated return contracts for `generate_review_reports`, including clean link title structures and ADK `Artifact` event schemas.

2. **`concepts/e2e-flow.md`**:
   Document Gemini Enterprise Canvas rendering flow, ADK artifact event handling, and a note on Google Workspace / Drive integration options for non-Workspace vs Workspace enterprise tenants.

3. **`log.md`**:
   Append a dated log entry describing the changes, motivation, and verification steps.

---

## 3. Verification Plan

### Automated Verification
- Run existing test suite: `pytest tests/test_report_export_tool.py`
- Add unit tests verifying `_format_report_link` produces clean anchor text without raw URL labels.
- Verify ADK callback event creation with mock tool outputs.

### Manual Live Verification
- Deploy updated agent via `make deploy-agent`.
- Verify in Vertex AI Agent Engine Playground and Gemini Enterprise UI that download links render as clean buttons (`📄 Download Customer Report (Word)`).
