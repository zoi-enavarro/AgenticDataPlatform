---
name: eval-report
description: Build the Zoi-branded Word report for an agent evaluation run - a pass or fail verdict, scores against the thresholds and every eval case in detail - from the results tasks.py eval just wrote. Use right after every `tasks.py eval <name>` run, passed or failed, or when asked for an evaluation report.
---

# Evaluation report

One Word document per eval run, in Zoi style, for two readers: stakeholders read page 1 (verdict, ADR-017 Three-Pillar Scorecard, optional Baseline vs. Candidate comparison when `tests/eval/baseline_scorecard.json` is present, scores against thresholds, what needs attention); the builder reads the case details (question, expected and actual tool calls, deterministic `expect` assertion results, the agent's reply, per-metric scores, why it failed).

## When to use

- Straight after `uv run tasks.py eval <name>` finishes. Passed or failed: a failed run is when the builder
  most needs the report.
- Asked for "the evaluation report" of an agent that already has results.

It only reads what `adk eval` wrote (`agents/<name>/<name>/.adk/eval_history/*.evalset_result.json`). It makes
no model call. It runs in the chat with the developer; the pipeline's eval gate does not produce a report.

## Steps

1. Build the report. `python-docx` is not an agent dependency, so add it for this run:

       uv run --with python-docx python .agents/skills/eval-report/scripts/build_eval_report.py agents/<name>

   It prints the path: `agents/<name>/docs/eval-reports/<YYYY-MM-DD_HHMM>.docx` (newest result of each eval set).
2. Tell the developer the verdict and the path in one or two sentences. If the run failed, name the first
   reason from the report's "What needs attention" list.
3. The report is committed with the agent's other changes.

A real example (a failed run of `sgb_contract_agent`, 2026-10-20) is in `examples/sample-eval-report.docx`.

## Style (Zoi)

The look is the `zoi-docx` skill's: its template (logo and footer), palette, Montserrat fonts and helpers are
bundled in this folder (`assets/`, `scripts/zoi_docx.py`, `brand-guide.md`). When you change the layout:

- Use the helpers; never `Document()` without the template; never a colour outside the palette in `brand-guide.md`.
- Headings 1, 2 and 4 are ALL-CAPS (the helper does it); no line breaks inside a text run.
- The bundled `zoi_docx.py` differs from the upstream `zoi-docx` skill: the footer's lime (yellow-green) separator
  line is removed and not redrawn (upstream removes it, then redraws it with an undefined `LIME_HEX` and crashes).
  Re-apply that when you re-copy the upstream files.

## Check

The command printed a `.docx` path and the file exists. Page 1 says `RESULT: PASS` only when every case passed
and no metric was `NOT_EVALUATED` (the same rule as the eval gate).

## Done

The developer has been told the verdict and the path of the `.docx`, and the report sits in
`agents/<name>/docs/eval-reports/` ready to commit with the agent.

## Never

- Don't edit a report by hand to change a verdict or a score; run the eval again.
- Don't put real customer or personal data in eval cases: a committed report contains the questions, tool
  inputs and replies. Use synthetic data only.
- Don't build a report from results of an older run: if `tasks.py eval` printed `failed` before writing any
  result (check failures, missing `.env`), there is nothing new to report.
