"""Unit tests for the eval-report skill's builder (.agents/skills/eval-report/scripts/build_eval_report.py)."""

from __future__ import annotations

import datetime
import importlib.util
import os
import sys
import json
from pathlib import Path

import pytest

pytest.importorskip("docx")  # CI's factory tests do not install python-docx; run with `--with python-docx`

REPO = Path(__file__).resolve().parents[1]
for _candidate in (os.environ.get("SGB_PIPELINE_TEMPLATES"), REPO.parent / "sgb-dp-pipeline-templates"):
    _scripts = Path(_candidate) / "agents" / "scripts" if _candidate else None
    if _scripts and (_scripts / "eval_scorecard.py").is_file():
        if str(_scripts) not in sys.path:
            sys.path.insert(0, str(_scripts))
        break

SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/eval-report/scripts/build_eval_report.py"
spec = importlib.util.spec_from_file_location("build_eval_report", SCRIPT)
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


def _text(value: str) -> dict:
    return {"role": "model", "parts": [{"text": value}]}


def _case(eval_id: str, status: int, trajectory: float) -> dict:
    m_traj = {"metric_name": "tool_trajectory_avg_score", "threshold": 0.9, "score": trajectory, "eval_status": status}
    m_resp = {"metric_name": "response_match_score", "threshold": 0.8, "score": trajectory, "eval_status": status}
    event = {"content": {"role": "model", "parts": [{"function_call": {"name": "wrong_tool", "args": {"x": 1}}}]}}
    return {
        "eval_id": eval_id,
        "final_eval_status": status,
        "overall_eval_metric_results": [m_traj, m_resp],
        "eval_metric_result_per_invocation": [{
            "actual_invocation": {"user_content": _text("Q?"), "final_response": _text("actual\nreply"),
                                  "intermediate_data": {"invocation_events": [event]}},
            "expected_invocation": {"user_content": _text("Q?"), "final_response": _text("expected reply"),
                                    "intermediate_data": {"tool_uses": [{"name": "right_tool", "args": {}}]}},
            "eval_metric_results": [m_traj, m_resp],
        }],
    }


def _write(history: Path, cases: list[dict]) -> None:
    history.mkdir(parents=True)
    result = {"eval_set_id": "demo", "eval_case_results": cases}
    (history / "demo_1.evalset_result.json").write_text(json.dumps(result), encoding="utf-8")


def _build(tmp_path: Path, cases: list[dict]) -> Path:
    agent = tmp_path / "demo_agent"
    _write(agent / "demo_agent" / ".adk" / "eval_history", cases)
    results = report.load_results(agent / "demo_agent" / ".adk" / "eval_history", None)
    return report.build(agent, results, agent / "docs" / "eval-reports", datetime.datetime(2026, 10, 20, 9, 5))


def _all_text(path: Path) -> str:
    import docx
    doc = docx.Document(str(path))
    cells = [c.text for t in doc.tables for r in t.rows for c in r.cells]
    return "\n".join([p.text for p in doc.paragraphs] + cells)


def test_failed_run_names_the_missing_tool_and_says_fail(tmp_path):
    out = _build(tmp_path, [_case("c1", 2, 0.0)])
    assert out.name == "2026-10-20_0905.docx"
    assert out.parent == tmp_path / "demo_agent" / "docs" / "eval-reports"
    text = _all_text(out)
    assert "RESULT: FAIL" in text
    assert "Expected tool never called: right_tool" in text


def test_all_cases_passing_says_pass(tmp_path):
    text = _all_text(_build(tmp_path, [_case("c1", 1, 1.0)]))
    assert "RESULT: PASS" in text
    assert "Why it failed".upper() not in text


def test_a_metric_that_was_not_evaluated_is_not_a_pass(tmp_path):
    case = _case("c1", 1, 1.0)
    case["overall_eval_metric_results"][0]["eval_status"] = 3
    assert "RESULT: FAIL" in _all_text(_build(tmp_path, [case]))


def test_no_results_folder_is_reported(tmp_path, capsys):
    (tmp_path / "demo_agent").mkdir()
    import sys
    sys.argv = ["x", str(tmp_path / "demo_agent")]
    assert report.main() == 1
    assert "Run `uv run tasks.py eval demo_agent` first" in capsys.readouterr().err


def _two_turn_case() -> dict:
    """Turn 1 is fine; on turn 2 the expected tool is never called."""
    metric = {"metric_name": "tool_trajectory_avg_score", "threshold": 0.9, "score": 0.5, "eval_status": 2}

    def inv(expected_tool: str, actual_tool: str) -> dict:
        event = {"content": {"role": "model", "parts": [{"function_call": {"name": actual_tool, "args": {}}}]}}
        return {
            "actual_invocation": {"user_content": _text("Q"), "final_response": _text("a"),
                                  "intermediate_data": {"invocation_events": [event]}},
            "expected_invocation": {"user_content": _text("Q"), "final_response": _text("e"),
                                    "intermediate_data": {"tool_uses": [{"name": expected_tool, "args": {}}]}},
            "eval_metric_results": [metric],
        }

    return {"eval_id": "two_turns", "final_eval_status": 2, "overall_eval_metric_results": [metric],
            "eval_metric_result_per_invocation": [inv("load_checklist", "load_checklist"), inv("export_report", "other_tool")]}


def test_why_failed_looks_at_every_turn_not_only_the_first():
    reasons = " ".join(report.why_failed(_two_turn_case()))
    assert "export_report" in reasons


def test_tool_call_without_a_name_does_not_crash_the_report(tmp_path):
    case = _case("nameless", 2, 0.0)
    case["eval_metric_result_per_invocation"][0]["actual_invocation"]["intermediate_data"]["invocation_events"] = [
        {"content": {"role": "model", "parts": [{"function_call": {"args": {"x": 1}}}]}}]
    path = _build(tmp_path, [case])
    assert path.exists() and "unknown_tool" in _all_text(path)


def test_adr017_scorecard_and_expect_assertions_render_in_report(tmp_path):
    agent = tmp_path / "demo_agent"
    eval_dir = agent / "tests" / "eval"
    eval_dir.mkdir(parents=True)
    (eval_dir / "demo.evalset.json").write_text(
        json.dumps({
            "eval_set_id": "demo",
            "eval_cases": [{
                "eval_id": "c1",
                "gate": True,
                "expect": {
                    "required_tools": ["wrong_tool"],
                    "expected_fields": ["actual"],
                    "forbidden_substrings": ["Traceback"],
                },
            }],
        }),
        encoding="utf-8",
    )
    (eval_dir / "baseline_scorecard.json").write_text(
        json.dumps({
            "baseline_version": "0.1.0",
            "factual_correctness_and_groundedness": 0.90,
            "tool_calling_and_extraction_precision": 0.95,
            "semantic_completeness_and_policy_compliance": 0.90,
            "safety_floor": 1.00,
            "composite_score": 0.9125,
        }),
        encoding="utf-8",
    )
    _write(agent / "demo_agent" / ".adk" / "eval_history", [_case("c1", 1, 1.0)])
    results = report.load_results(agent / "demo_agent" / ".adk" / "eval_history", None)
    out = report.build(agent, results, agent / "docs" / "eval-reports", datetime.datetime(2026, 10, 30, 10, 0))
    text = _all_text(out)
    assert "THREE-PILLAR SCORECARD (ADR-017)" in text
    assert "BASELINE VS. CANDIDATE COMPARISON" in text
    assert "DETERMINISTIC EXPECT ASSERTIONS (ADR-017)" in text
    assert "Weighted Composite Score" in text


def test_failed_expect_turns_passing_adk_case_into_fail(tmp_path):
    agent = tmp_path / "demo_agent"
    eval_dir = agent / "tests" / "eval"
    eval_dir.mkdir(parents=True)
    (eval_dir / "demo.evalset.json").write_text(
        json.dumps({
            "eval_set_id": "demo",
            "eval_cases": [{
                "eval_id": "c1",
                "expect": {"required_tools": ["never_called_tool"]},
            }],
        }),
        encoding="utf-8",
    )
    _write(agent / "demo_agent" / ".adk" / "eval_history", [_case("c1", 1, 1.0)])
    results = report.load_results(agent / "demo_agent" / ".adk" / "eval_history", None)
    out = report.build(agent, results, agent / "docs" / "eval-reports", datetime.datetime(2026, 10, 30, 10, 0))
    text = _all_text(out)
    assert "RESULT: FAIL" in text
    assert "never_called_tool" in text


def test_scorecard_is_fail_closed_and_enforces_floors_and_baseline_regression(tmp_path):
    # Missing metrics -> fail-closed 0.0
    empty_case = {"eval_id": "c1", "final_eval_status": 1, "overall_eval_metric_results": [], "eval_metric_result_per_invocation": []}
    sc_empty = report.compute_adr017_scorecard([("demo", empty_case)], {})
    assert sc_empty["tool_calling_and_extraction_precision"] == 0.0
    assert sc_empty["factual_correctness_and_groundedness"] == 0.0
    assert sc_empty["composite_score"] == 0.0

    # Distinct Pillar 1 vs Pillar 3: expected_fields fails (det_fact=0) while forbidden_substrings passes (det_policy=1)
    c = _case("c1", 1, 1.0)
    sc = report.compute_adr017_scorecard([("demo", c)], {"c1": {"expected_fields": ["not_in_reply"], "forbidden_substrings": ["Traceback"]}})
    assert sc["factual_correctness_and_groundedness"] == 0.4
    assert sc["semantic_completeness_and_policy_compliance"] == 1.0

    # Custom floor or baseline regression fails the report
    agent = tmp_path / "demo_agent"
    eval_dir = agent / "tests" / "eval"
    eval_dir.mkdir(parents=True)
    (agent / "agent.yaml").write_text("eval:\n  floors:\n    composite_score: 0.99\n", encoding="utf-8")
    (eval_dir / "baseline_scorecard.json").write_text(
        json.dumps({"composite_score": 1.0, "factual_correctness_and_groundedness": 1.0}),
        encoding="utf-8",
    )
    c_low = _case("c1", 1, 0.85)
    _write(agent / "demo_agent" / ".adk" / "eval_history", [c_low])
    results = report.load_results(agent / "demo_agent" / ".adk" / "eval_history", None)
    out = report.build(agent, results, agent / "docs" / "eval-reports", datetime.datetime(2026, 10, 30, 10, 0))
    text = _all_text(out)
    assert "RESULT: FAIL" in text
    assert "0.99" in text
    assert "REGRESSION" in text
