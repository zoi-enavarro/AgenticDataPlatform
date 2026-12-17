---
type: concept
name: flow
related: [decisions]
---

## Summary

User uploads weld photos; the model only reports findings; code decides; a PDF with the photo embedded is saved to the user's OneDrive.

## Details

1. Before-model callback `tools/images.py` saves each uploaded image part as session artifact `weld_img_N` (deduplicated by sha1) and adds a text note with the image id. The image stays visible to the model.
2. `evaluate_findings` takes the model's findings per photo (surface, openings, quality) and returns verdict, title, rows, ISO lines and material number; result kept in session state.
3. `build_inspection_pdf` loads the photo artifacts and builds one PDF with ReportLab (`tools/pdf.py`), photo embedded, batch = one combined PDF; stored as artifact `weld_report_pdf`.
4. `save_to_onedrive` uploads PDF and the original photos with the signed-in user's token through the Gemini Enterprise OneDrive connector (`upload_file`, base64, max 1 MB, never replaces, folder must exist). Same route as `stage_order_report_pdf_to_onedrive` in the order-confirmation agent. Local dev uses `save_to_onedrive_local`. In the deployed agent the tool is wired with `StatefulUserAuthorizedTool` (`tools/authorized.py`): the shared GE wrapper calls `func(**args)` without `tool_context`, so this subclass passes it on (same fix as in the order-confirmation agent).

## Open risks

- Image hand-over from Gemini Enterprise is verified in dev (2026-11-23): the uploaded photo arrives as inline bytes and is embedded in the PDF.
- The live OneDrive upload through the per-user OAuth connector (folder `/Welding_Evaluation_Reports`) works in dev since the `StatefulUserAuthorizedTool` fix (2026-11-24: PDF and photos saved).
- Vision judgement is model-based. Repeat runs on the 14 labeled photos (A1-A7 acceptable, U1-U7 not) are in the log (2026-11-24). Weakest photo: U7 (thin dark line along the seam), about 90% caught. One dev run judged U1 (hole seen in an inspection mirror) acceptable; it did not reproduce locally in 60+ runs, so its cause in dev is open (check the engine log of that request for the `openings` the model sent).
