---
type: concept
name: decisions
related: []
---

## Summary

Decisions with one right answer that this agent computes in code instead of
leaving them to the model.

## Details

| Decision | Code | Values | Tool exposed to the model |
|----------|------|--------|---------------------------|
| Verdict (hole, gap, crack, burn-through => not acceptable; blurry only => human review) | `rules/verdict.py` `decide` | `knowledge/verdict_rules.yaml` | `evaluate_findings` |
| Title (painted => Oberflächenbeschichtung), rating words | `rules/verdict.py` `title`, `feature_rating` | `knowledge/verdict_rules.yaml` | `evaluate_findings` |
| ISO/norm block (only crack 100, burn-through 510 carry numbers; hole/gap none) | `rules/verdict.py` `iso_block` | `knowledge/iso_defects.yaml` | `evaluate_findings` |
| Material number (labelled material fields first; drawing number "Zeich.-Nr." only as fallback, accepted by Omar Safi 2026-11-16; never Werkstoff or Bestell number) | `rules/verdict.py` `material_number` | `knowledge/verdict_rules.yaml` | `evaluate_findings` |
| Date (Europe/Berlin) and PDF file name with timestamp | `rules/verdict.py` `today_berlin`, `pdf_name` | `knowledge/verdict_rules.yaml` | `evaluate_findings`, `build_inspection_pdf` |
| OneDrive folder, 1 MB upload limit, image downscale | `tools/inspection.py`, `tools/pdf.py` | `knowledge/verdict_rules.yaml` | `save_to_onedrive` |
