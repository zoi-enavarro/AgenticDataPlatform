"""Markdown summary of an agent's newest eval results, for the pipeline run page.

Reads the same `*.evalset_result.json` files as `scripts/build_eval_report.py` and reuses its pass rule:
the result is PASS only when every case passed and no metric was NOT_EVALUATED. It prints no questions,
replies or tool inputs, only case ids, metric scores against thresholds and the failure reasons.

Standard library only, so this summary runs in environments without python-docx.

    python eval_summary.py agents/<name>        # prints Markdown; exit 0 even when there is nothing to report
"""

from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import eval_scorecard as report  # noqa: E402

_REASON_LIMIT = 220


def _clip(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= _REASON_LIMIT else text[: _REASON_LIMIT - 1] + "…"


def summary(agent_dir: Path) -> str:
    history = agent_dir / agent_dir.name / ".adk" / "eval_history"
    results = report.load_results(history, None) if history.is_dir() else []
    if not results:
        return f"## Evaluation of {agent_dir.name}\n\nNo eval results were found, so no report was built.\n"

    expect_map = report.load_expect_map(agent_dir)
    floors = report.load_floors(agent_dir)
    baseline = report.load_baseline(agent_dir)
    cases = [(r["eval_set_id"], c) for _, r in results for c in r["eval_case_results"]]
    states = [report.case_state(c, expect_map.get(c.get("eval_id", ""))) for _, c in cases]
    passed = sum(s == report.PASSED for s in states)
    scorecard = report.compute_adr017_scorecard(cases, expect_map)
    sc_failures = report.scorecard_failures(scorecard, floors, baseline) if cases else []
    verdict = "PASS" if (passed == len(cases) and not sc_failures) else "FAIL"

    lines = [
        f"## Evaluation of {agent_dir.name}: {verdict}",
        "",
        f"{passed} of {len(cases)} cases passed. "
        f"ADR-017 Composite Score: **{report._fmt(scorecard['composite_score'])}** "
        f"(Safety Floor: {report._fmt(scorecard['safety_floor'])}).",
        "",
    ]
    lines += ["| Eval set | Case | Result | Metrics (score / threshold) |", "|---|---|---|---|"]
    for (set_id, case), state in zip(cases, states):
        metrics = "; ".join(
            f"{m['metric_name']} {report._fmt(m.get('score'))} / {report._fmt(m.get('threshold'))}"
            for m in report.case_metrics(case)
            if m.get("threshold") is not None
        )
        lines.append(f"| {set_id} | {case.get('eval_id', '?')} | {report.STATUS_WORD.get(state, '?')} | {metrics or '-'} |")

    failing = [(set_id, case) for (set_id, case), state in zip(cases, states) if state != report.PASSED]
    if failing or sc_failures:
        lines += ["", "### Why cases failed", ""]
        for set_id, case in failing:
            exp = expect_map.get(case.get("eval_id", ""))
            for reason in report.why_failed(case, exp) or ["ADK marked the case failed without a metric below its threshold."]:
                lines.append(f"- `{case.get('eval_id', '?')}`: {_clip(reason)}")
        for reason in sc_failures:
            lines.append(f"- `scorecard`: {_clip(reason)}")
    lines += ["", "The full Word report is in the run's artifact, under `eval-report/`.", ""]
    return "\n".join(lines)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: eval_summary.py agents/<name>", file=sys.stderr)
        return 2
    print(summary(Path(sys.argv[1]).resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
