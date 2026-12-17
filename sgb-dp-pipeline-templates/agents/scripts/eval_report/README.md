# eval_report

Builds the Word evaluation report of an agent from the `*.evalset_result.json` files that `adk eval` writes.
The pipeline runs it right after the eval gate (always, so a failed eval gets a report too) and publishes the
`.docx` in the run's artifact, plus a short summary on the run page.

It lives here, in the templates repo, on purpose: the pipeline must not run the report builder from the branch
under test, because a branch could change what the report says. `build_eval_report.py`, `zoi_docx.py`, `assets/`
and `brand-guide.md` are a copy of the skill `.agents/skills/eval-report/` in `sgb-dp-agents`; a test in that repo
(`tests/pipeline_scripts/test_eval_report_in_step.py`) fails when the two copies differ.
