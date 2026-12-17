"""Build the Zoi-branded evaluation report for one agent from the results `adk eval` just wrote.

    uv run --with python-docx python .agents/skills/eval-report/scripts/build_eval_report.py agents/<name>

Reads <agent>/<name>/.adk/eval_history/*.evalset_result.json (the newest result per eval set, or every
result written in the last --since-minutes), and writes
<agent>/docs/eval-reports/<YYYY-MM-DD_HHMM>.docx. Prints the path of the file.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SCRIPTS_DIR = HERE.parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from docx import Document  # noqa: E402

from eval_scorecard import (  # noqa: E402
    DEFAULT_FLOORS,
    FAILED,
    INFORMATIONAL,
    METRIC_MEANING,
    NOT_EVALUATED,
    PASSED,
    REGRESSION_TOLERANCE,
    STATUS_WORD,
    case_metrics,
    case_state,
    compute_adr017_scorecard,
    evaluate_expect,
    load_baseline,
    load_expect_map,
    load_floors,
    load_results,
    scorecard_failures,
    verify_case_expect,
)
from zoi_docx import (  # noqa: E402
    add_body, add_bullet, add_closing_note, add_code_box, add_heading, add_highlighted_text,
    add_section_break, add_takeaway_box, add_title_page, add_zoi_table, clear_template_body,
    setup_zoi_styles,
)

TEMPLATE = HERE.parent / "assets" / "Zoi Documentation Template.docx"
MAX_REPLY, MAX_ARGS = 1500, 160


def _clip(text: str, limit: int, collapse: bool = True) -> str:
    """Shorten to `limit` characters. `collapse` flattens line breaks (a Word run must not contain them)."""
    text = " ".join(str(text).split()) if collapse else str(text).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _texts(content: dict | None) -> str:
    parts = (content or {}).get("parts") or []
    return "\n".join(p["text"] for p in parts if p.get("text") and not p.get("thought"))


def _calls(invocation: dict | None, expected: bool) -> list[tuple[str, str]]:
    """(tool name, short args) in call order. Expected calls are in tool_uses, actual ones in the events."""
    data = (invocation or {}).get("intermediate_data") or {}
    if expected:
        raw = [(c.get("name"), c.get("args")) for c in data.get("tool_uses") or []]
    else:
        raw = [
            (p["function_call"].get("name"), p["function_call"].get("args"))
            for event in data.get("invocation_events") or []
            for p in (event.get("content") or {}).get("parts") or []
            if p.get("function_call")
        ]
    return [(name or "unknown_tool", _clip(json.dumps(args, ensure_ascii=False), MAX_ARGS) if args else "") for name, args in raw]


def _tool_errors(invocation: dict | None) -> list[str]:
    data = (invocation or {}).get("intermediate_data") or {}
    found = []
    for event in data.get("invocation_events") or []:
        for p in (event.get("content") or {}).get("parts") or []:
            response = (p.get("function_response") or {}).get("response")
            text = response.get("result") if isinstance(response, dict) else response
            if isinstance(text, str) and text.lstrip().lower().startswith(("error", "file not found")):
                found.append(f"{p['function_response'].get('name')}: {_clip(text, 220)}")
    return found


def _models(result: dict) -> set[str]:
    out = set()
    for case in result["eval_case_results"]:
        for inv in case.get("eval_metric_result_per_invocation") or []:
            for ev in ((inv.get("actual_invocation") or {}).get("intermediate_data") or {}).get("invocation_events") or []:
                if ev.get("model_version"):
                    out.add(ev["model_version"])
    return out


def _fmt(score) -> str:
    if score is None:
        return "–"
    return f"{score:.0f}" if float(score).is_integer() and abs(score) >= 10 else f"{score:.2f}"


def why_failed(case: dict, expect: dict | None = None) -> list[str]:
    reasons = []
    for m in case_metrics(case):
        if m.get("eval_status") == NOT_EVALUATED:
            reasons.append(f"{m['metric_name']} was not evaluated (for rubric metrics: the rubrics are missing). The gate counts this as a failure.")
        elif m.get("eval_status") == FAILED:
            reasons.append(f"{m['metric_name']} scored {_fmt(m.get('score'))}, below the threshold {_fmt(m.get('threshold'))}.")
    trajectory_failed = any(m["metric_name"] == "tool_trajectory_avg_score" and m.get("eval_status") == FAILED
                            for m in case_metrics(case))
    invocations = case.get("eval_metric_result_per_invocation") or [{}]
    many = len(invocations) > 1
    for turn, inv in enumerate(invocations, start=1):
        where = f" (turn {turn})" if many else ""
        expected = [n for n, _ in _calls(inv.get("expected_invocation"), True)]
        actual = [n for n, _ in _calls(inv.get("actual_invocation"), False)]
        missing = [n for n in expected if n not in actual]
        if missing:
            reasons.append("Expected tool never called" + where + ": " + ", ".join(dict.fromkeys(missing)) + ".")
        elif trajectory_failed and expected != actual:
            reasons.append(f"The tool calls did not match the expected list{where} (expected {len(expected)}, made {len(actual)}): "
                           "extra, reordered or differently-argued calls.")
        for line in _tool_errors(inv.get("actual_invocation"))[:3]:
            reasons.append("Tool error during the run" + where + ": " + line)
    if expect:
        reasons.extend(evaluate_expect(case, expect)["failures"])
    return reasons


def build(agent_dir: Path, results: list[tuple[Path, dict]], out_dir: Path, now: datetime.datetime) -> Path:
    name = agent_dir.name
    expect_map = load_expect_map(agent_dir)
    floors = load_floors(agent_dir)
    baseline = load_baseline(agent_dir)
    cases = [(r["eval_set_id"], c) for _, r in results for c in r["eval_case_results"]]
    states = [case_state(c, expect_map.get(c.get("eval_id", ""))) for _, c in cases]
    n_pass = sum(s == PASSED for s in states)
    models = sorted({m for _, r in results for m in _models(r)})
    scorecard = compute_adr017_scorecard(cases, expect_map)
    sc_failures = scorecard_failures(scorecard, floors, baseline) if cases else []
    overall_pass = bool(cases) and n_pass == len(cases) and not sc_failures

    doc = Document(str(TEMPLATE))
    clear_template_body(doc)
    setup_zoi_styles(doc)

    add_title_page(
        doc, accent_words="EVALUATION", primary_words="REPORT", subtitle=name,
        meta=f"{now:%d %B %Y, %H:%M} | {', '.join(models) or 'model not recorded'}",
    )

    # --- summary (for everyone) ---
    add_heading(doc, "Summary", level=1)
    verdict = "PASS" if overall_pass else "FAIL"
    if overall_pass:
        sentence = f"All {len(cases)} evaluation cases passed. The agent meets the quality thresholds set in its manifest."
    else:
        sentence = (f"{n_pass} of {len(cases)} evaluation cases passed. The agent does not yet meet the quality "
                    "thresholds set in its manifest and must not be deployed until this is fixed.")
    add_takeaway_box(doc, f"RESULT: {verdict}", sentence)

    add_heading(doc, "Three-pillar scorecard (ADR-017)", level=2)
    p1 = scorecard["factual_correctness_and_groundedness"]
    p2 = scorecard["tool_calling_and_extraction_precision"]
    p3 = scorecard["semantic_completeness_and_policy_compliance"]
    sf = scorecard["safety_floor"]
    comp = scorecard["composite_score"]
    f_p1 = floors["factual_correctness_and_groundedness"]
    f_p2 = floors["tool_calling_and_extraction_precision"]
    f_p3 = floors["semantic_completeness_and_policy_compliance"]
    f_sf = floors["safety_floor"]
    f_comp = floors["composite_score"]
    pillar_rows = [
        ["Factual Correctness & Groundedness", "45%", _fmt(p1), _fmt(f_p1), "PASSED" if p1 >= f_p1 else "FAILED"],
        ["Tool Calling & Extraction Precision", "25%", _fmt(p2), _fmt(f_p2), "PASSED" if p2 >= f_p2 else "FAILED"],
        ["Semantic Completeness & Policy Compliance", "30%", _fmt(p3), _fmt(f_p3), "PASSED" if p3 >= f_p3 else "FAILED"],
        ["Safety Floor (Fail-Closed)", "Gate", _fmt(sf), _fmt(f_sf), "PASSED" if sf >= f_sf else "FAILED"],
        ["Weighted Composite Score", "100%", _fmt(comp), _fmt(f_comp), "PASSED" if comp >= f_comp else "FAILED"],
    ]
    add_zoi_table(doc, ["PILLAR", "WEIGHT", "SCORE", "FLOOR", "RESULT"], pillar_rows,
                  col_widths=[6.2, 2.0, 2.2, 2.2, 2.4])

    if isinstance(baseline, dict):
        add_heading(doc, "Baseline vs. candidate comparison", level=2)
        comp_rows = []
        for key, label in (
            ("factual_correctness_and_groundedness", "Factual Correctness & Groundedness"),
            ("tool_calling_and_extraction_precision", "Tool Calling & Extraction Precision"),
            ("semantic_completeness_and_policy_compliance", "Semantic Completeness & Policy Compliance"),
            ("safety_floor", "Safety Floor"),
            ("composite_score", "Weighted Composite Score"),
        ):
            b_val = baseline.get(key)
            c_val = scorecard.get(key)
            if isinstance(b_val, (int, float)) and isinstance(c_val, (int, float)):
                delta = c_val - b_val
                comp_rows.append([
                    label,
                    _fmt(b_val),
                    _fmt(c_val),
                    f"{delta:+.2f}",
                    "NO REGRESSION" if (delta >= REGRESSION_TOLERANCE - 1e-6) else "REGRESSION",
                ])
        if comp_rows:
            add_zoi_table(doc, ["PILLAR / METRIC", "BASELINE", "CANDIDATE", "DELTA", "STATUS"], comp_rows,
                          col_widths=[6.0, 2.2, 2.2, 2.0, 2.6])

    add_heading(doc, "Results by eval set", level=2)
    per_set = Counter()
    per_set_pass = Counter()
    for (set_id, _), s in zip(cases, states):
        per_set[set_id] += 1
        per_set_pass[set_id] += s == PASSED
    add_zoi_table(doc, ["EVAL SET", "CASES", "PASSED", "FAILED"],
                  [[s, str(per_set[s]), str(per_set_pass[s]), str(per_set[s] - per_set_pass[s])] for s in per_set])

    add_heading(doc, "Scores against thresholds", level=2)
    by_metric: dict[str, list[dict]] = {}
    for _, c in cases:
        for m in case_metrics(c):
            by_metric.setdefault(m["metric_name"], []).append(m)
    gated, info = [], []
    for metric, ms in by_metric.items():
        scores = [m["score"] for m in ms if m.get("score") is not None]
        avg = sum(scores) / len(scores) if scores else None
        threshold = next((m["threshold"] for m in ms if m.get("threshold") is not None), None)
        if threshold is None:
            info.append((metric, avg, sum(scores)))
            continue
        ok = sum(m.get("eval_status") == PASSED for m in ms)
        gated.append([metric, METRIC_MEANING.get(metric, ""), _fmt(avg), _fmt(threshold),
                      f"{ok} of {len(ms)} passed"])
    if gated:
        add_zoi_table(doc, ["METRIC", "WHAT IT MEASURES", "AVERAGE", "THRESHOLD", "RESULT"], gated,
                      col_widths=[4.2, 6.0, 2.0, 2.2, 2.6])

    if info:
        add_heading(doc, "Effort and cost", level=2)
        rows = []
        for metric, avg, total in info:
            label = {"tool_call_count_v1": "Tool calls", "inference_call_count_v1": "Model calls",
                     "token_usage_v1": "Tokens used", "invocation_duration_v1": "Seconds to answer"}.get(metric, metric)
            value = total if metric in ("tool_call_count_v1", "inference_call_count_v1", "token_usage_v1") else avg
            rows.append([label, f"{value:,.0f}" if metric != "invocation_duration_v1" else f"{value:,.1f}"])
        add_zoi_table(doc, ["MEASURE", "ACROSS ALL CASES (SECONDS: AVERAGE)"], rows)

    failed_ids = [f"{sid} / {c['eval_id']}" for (sid, c), s in zip(cases, states) if s != PASSED]
    if failed_ids or sc_failures:
        add_heading(doc, "What needs attention", level=2)
        for (sid, c), s in zip(cases, states):
            if s != PASSED:
                first = (why_failed(c, expect_map.get(c.get("eval_id", ""))) or ["See the case details."])[0]
                add_bullet(doc, first, bold_prefix=c["eval_id"])
        for reason in sc_failures:
            add_bullet(doc, reason, bold_prefix="Scorecard")

    # --- case details (for the builder) ---
    add_section_break(doc)
    add_heading(doc, "Case details", level=1)
    add_body(doc, "One block per evaluation case: what was asked, what the agent did, and why it passed or failed.")
    for (set_id, case), state in zip(cases, states):
        cid = case["eval_id"]
        case_expect = expect_map.get(cid)
        add_heading(doc, f"{cid} — {STATUS_WORD.get(state, '?')}", level=2)
        add_body(doc, f"Eval set: {set_id}")
        for inv in case.get("eval_metric_result_per_invocation") or []:
            actual, expected = inv.get("actual_invocation"), inv.get("expected_invocation")
            add_heading(doc, "Question", level=4)
            add_body(doc, _clip(_texts((expected or actual or {}).get("user_content")), MAX_REPLY, collapse=False))
            exp_calls, act_calls = _calls(expected, True), _calls(actual, False)
            add_heading(doc, "Tool calls", level=4)
            add_body(doc, "Expected: " + (", ".join(n for n, _ in exp_calls) or "none listed"))
            if act_calls:
                add_body(doc, f"Actual ({len(act_calls)} calls):")
                for n, a in act_calls[:12]:
                    add_bullet(doc, a or "no arguments", bold_prefix=n)
                if len(act_calls) > 12:
                    add_body(doc, f"…and {len(act_calls) - 12} more.")
            else:
                add_body(doc, "Actual: no tool calls.")
            add_heading(doc, "Agent reply", level=4)
            add_code_box(doc, _clip(_texts((actual or {}).get("final_response")), MAX_REPLY, collapse=False) or "(no reply)")
            if expected and _texts(expected.get("final_response")):
                add_heading(doc, "Expected reply", level=4)
                add_code_box(doc, _clip(_texts(expected.get("final_response")), MAX_REPLY, collapse=False))
            rows = [[m["metric_name"], _fmt(m.get("score")), _fmt(m.get("threshold")), STATUS_WORD.get(m.get("eval_status"), "?")]
                    for m in inv.get("eval_metric_results") or case_metrics(case)]
            add_zoi_table(doc, ["METRIC", "SCORE", "THRESHOLD", "RESULT"], rows)
        if case_expect:
            exp_eval = evaluate_expect(case, case_expect)
            if exp_eval["checks"]:
                add_heading(doc, "Deterministic expect assertions (ADR-017)", level=4)
                add_zoi_table(
                    doc,
                    ["ASSERTION TYPE", "EXPECTED VALUE / PATTERN", "RESULT"],
                    [[kind, _clip(val, 120), st] for kind, val, st in exp_eval["checks"]],
                    col_widths=[4.0, 8.5, 2.5],
                )
        if state != PASSED:
            add_heading(doc, "Why it failed", level=4)
            for reason in why_failed(case, case_expect) or ["ADK marked the case failed without a metric below its threshold."]:
                add_bullet(doc, reason)

    add_closing_note(doc, contact="the team that built this agent")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{now:%Y-%m-%d_%H%M}.docx"
    doc.save(str(out))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("agent_dir", type=Path, help="agents/<name>")
    parser.add_argument("--since-minutes", type=float, default=None,
                        help="use every result written in the last N minutes (default: newest per eval set)")
    parser.add_argument("--out-dir", type=Path, default=None, help="default: <agent_dir>/docs/eval-reports")
    args = parser.parse_args()

    agent_dir = args.agent_dir.resolve()
    history = agent_dir / agent_dir.name / ".adk" / "eval_history"
    if not history.is_dir():
        print(f"No eval results at {history}. Run `uv run tasks.py eval {agent_dir.name}` first.", file=sys.stderr)
        return 1
    results = load_results(history, args.since_minutes)
    if not results:
        print(f"No eval results in {history} for that time window.", file=sys.stderr)
        return 1
    out = build(agent_dir, results, args.out_dir or agent_dir / "docs" / "eval-reports", datetime.datetime.now())
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
