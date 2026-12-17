---
type: log
---

## Change Log

- 2026-11-16 | Created from templates/agent version 1.4.0

  - **Change**: scaffolded with `uv run tasks.py new-agent sgb_weld_inspection_agent`.
  - **Verified**: `uv run tasks.py check sgb_weld_inspection_agent` passed.

## 2026-11-16 - Initial agent (AB#56222)

Scaffolded from the approved spec: verdict/title/ISO/material/file-name rules with tests, upload callback, PDF with embedded photo, OneDrive staging via the GE connector (per-user OAuth), German prompt, six eval cases. Verified with `uv run tasks.py check sgb_weld_inspection_agent` (passed). Not yet verified: image hand-over from Gemini Enterprise in dev, live OneDrive upload, real-photo eval.

## 2026-11-16 - Local run and drawing number fallback (AB#56222)

Ran the agent locally on 14 labeled photos (7 acceptable, 7 not acceptable), once with original names and once with random names: 14 of 14 verdicts matched. Drawing number ("Zeich.-Nr.") now counts as material number when no material field exists (`material_number_fallback_labels`), accepted by Omar Safi. `uv run tasks.py check sgb_weld_inspection_agent` passed.

## 2026-11-17 - PR review fixes (AB#56222)

Fixed: PDFs over the 1 MB OneDrive limit no longer go through the image resizer (photos are shrunk inside the PDF step by step until the PDF fits, otherwise a clear error); eval cases now carry real downsized photos so the PDF and verdict tools can run; local tool name aligned with the deployed one; eval ignores `save_to_onedrive` (needs the user's OneDrive token); cost center and bucket name in `infra/environments` aligned with the order confirmation agent. Verified with unit tests and `tasks.py check` (passed). The local eval could not be run (local model permission), the pipeline runs it.

## 2026-11-17 - Eval scoring and review findings (AB#56222)

Eval quality metrics switched to in-order tool matching plus a rubric per case (like the order confirmation agent); the word-overlap metric does not fit free-form German reports. Restored the `-prod` output bucket in `prod.tfvars` (matches `deploy/prod.env`), updated `decisions.md` for the drawing number fallback, and made the GE project number, location and OneDrive connector id explicit in `deploy/*.env`. Verified: `tasks.py check` passed and `tasks.py eval` passed 6 of 6 cases locally.

## 2026-11-23 - First dev run: OneDrive tool crash (AB#56222)

First test in the dev Gemini Enterprise app: the photo arrived and the PDF was built with the photo embedded, but `save_to_onedrive` crashed with `TypeError: missing 1 required positional argument: 'tool_context'` (dev engine log). Cause: the shared `GeminiEnterpriseUserAuthorizedTool` calls `func(**args)` and never passes `tool_context`. Fix: `tools/authorized.py` `StatefulUserAuthorizedTool` passes it on, wired in `agent.py`; two regression tests added in `tests/test_tools.py`. Verified: `uv run pytest -q` (48 passed) and `uv run tasks.py check sgb_weld_inspection_agent` (passed). Not yet verified: live OneDrive upload after the fix is deployed.

## 2026-11-24 - Stability runs on the labeled photos, prompt and image_id fixes (AB#56222)

Dev test showed two problems: U1 (small hole in an inspection mirror) judged acceptable in one dev request, and report rows that describe a defect rated "Zulässig" (the code rates every `features` row "Zulässig"; only `openings` block). Ran the agent locally (OneDrive upload stubbed) many times per photo. Baseline with the old prompt: 82 of 84 correct on A1-A7/U1-U7, U1 36 of 36 (single and in batches with U5), U7 16 of 21; 18 of 42 not-acceptable runs listed a defect in `features`; `evaluate_findings` was called with an empty `image_id` in 3 runs. The dev miss on U1 did not reproduce, also not with a wrong earlier verdict seeded into memory.

Changes: `instructions/agent.md` now says to check an inspection mirror's reflection first (small round dark spot = hole), names dark separation line / flank gap / poor connection as `gap` and openings/bores as `hole` (flat end craters and shadow edges are neither), keeps every defect out of `features`, requires `image_id` from the upload note, and says memory never decides a verdict. `evaluate_findings` resolves an empty `image_id` when only one photo is stored or the file name matches exactly one stored photo (a non-empty unknown id is still rejected). Three unit tests added. Result after the change: A and U photos 48 of 48 plus 12 of 12 multi-photo batches correct, U7 about 90% (16 of 18), A7 20 of 20 (an intermediate wording made A7 a false positive in 2 of 21 runs and was tightened), defect rows in `features` on not-acceptable photos down to 2 of 54, no tool errors. Verified: `uv run pytest -q`, `uv run tasks.py check sgb_weld_inspection_agent`. Not verified in dev yet: the deployed behaviour after this change.

## 2026-11-25 - Stakeholder reports as expected results, prompt refinement (AB#56222)

The folder `Pictures_weld-Ai/Fertig` holds the stakeholder's expected reports (PDF/ODT) for several photos. Used as expected results: IMG_1666 and IMG_1796 good, IMG_1662 and IMG_1668 OK (IMG_1662 maybe with a human re-check, IMG_1668 "prüfpflichtig"), IMG_1664 OK. On the old prompt IMG_1662 was judged not acceptable in 5 of 8 runs (a closed glassy repair spot read as a hole, partly through a handwritten marker the model read as "Leck"), IMG_1668 in 6 of 8 and IMG_1664 in 8 of 8 (hairline along a corner joint read as a gap).

`instructions/agent.md` now names what is not an opening (closed glassy weld or repair spot, end bead, a hairline in paint on a sheet or corner joint, spatter, grinding marks), says a gap has visible width (dark band beside the seam, also on bare steel), and says handwritten marks and labels are not findings. Final run, 174 runs: the 14 labeled photos A1-A7/U1-U7 112 of 112 correct, 12 of 12 multi-photo batches, IMG_1662/1666/1668/1796 40 of 40, no tool errors, no empty replies, defects listed as features on not-acceptable photos 3 of 56. Known open case: IMG_1664 stays flagged as a gap in 6 of 10 runs; the crop shows a fine dark line with staining along the vertical corner joint, so flagging is defensible and tuning it away risks hiding real hairline cracks (decision with the welding owner). Tried and dropped: a "call load_memory at most once" line, it made U7 drop from 11 of 12 to 1 of 12; the rare empty reply after repeated load_memory calls (1 in about 850 runs) stays open. Verified: `uv run pytest -q`, `uv run tasks.py check sgb_weld_inspection_agent`.

## 2026-11-26 - Dev repeated its old wrong verdicts: memory removed, label matching tolerant (AB#56222)

Dev app: U5 and U7 were rated acceptable twice in a row (and a drawing number was misread), while local runs found U5 8 of 8. Tests that sent the photos smaller (1024 and 640 px) did not reproduce the U5 miss. Seeding the dev report as a past session in memory did: U5 acceptable in 15 of 16 runs, U7 in 16 of 16. Cause: `PreloadMemoryTool` injects earlier reports into each request, so a wrong answer feeds the next one; the prompt line "memory never decides" did not prevent it.

Changes: `agent.py` no longer has `PreloadMemoryTool`, `LoadMemoryTool` or the `add_session_to_memory` callback; the prompt says the agent has no memory of earlier checks; `rules/verdict.py` compares datasheet labels after dropping case, spaces, dots and hyphens ("Zeichnungs-Nummer" now matches the drawing-number fallback). Tests: the memory test now asserts the tools are absent; two label tests added. Result with the poisoned memory: U5 8 of 8 not acceptable, material number VT800-Q5E1 8 of 8. Regression: labeled photos 81 of 84, stakeholder photos 26 of 30 (IMG_1664 stays flagged in about half the runs, see 2026-11-25). Open: U7 is missed in about a third of single runs and in 4-photo batches (8 of 8 acceptable with U1, U5 and a datasheet). Verified: `uv run pytest -q` (53 passed), `uv run tasks.py check sgb_weld_inspection_agent`. Not verified in dev yet.

## 2026-12-07 - FinOps billing attribution labels (AB#57005, AB#56672)

Wired standardized Vertex AI FinOps billing labels (`adk_agent_name`, `environment`, `workload`, `team`, `cost_center`) via `sgb_agent_monitoring` (`with_feedback`) across `.env.example` (`development`), `deploy/dev.env` (`development`), and `deploy/prod.env` (`production`), added `configure_eval_finops_env` in `agent.py` to tag `adk eval` CLI runs (`workload=evaluation`, `sgb_weld_inspection_agent_eval`), passed `agent_version` to `with_feedback`, updated `docs/spec.md`, and added `tests/test_finops_labels.py`. Verified: `uv run pytest -q` and `uv run tasks.py check sgb_weld_inspection_agent`.

