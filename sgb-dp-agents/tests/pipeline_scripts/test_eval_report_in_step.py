"""The pipeline builds the evaluation report with the copy of the eval-report skill that lives in sgb-dp-pipeline-templates.

The copy must not drift from the skill in this repo, and the run-page summary must follow the same pass rule.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import agent_check  # the templates repo's scripts folder is on sys.path (see conftest.py)

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / ".agents" / "skills" / "eval-report"
COPY = Path(agent_check.__file__).resolve().parent / "eval_report"

TEXT_FILES = [("scripts/build_eval_report.py", "scripts/build_eval_report.py"),
              ("scripts/zoi_docx.py", "scripts/zoi_docx.py"),
              ("brand-guide.md", "brand-guide.md")]
BINARY_FILES = [("assets/Zoi Documentation Template.docx", "assets/Zoi Documentation Template.docx"),
                ("assets/logos/zoi-logo.jpg", "assets/logos/zoi-logo.jpg")]


@pytest.mark.parametrize("skill_rel,copy_rel", TEXT_FILES)
def test_text_files_are_identical_to_the_skill(skill_rel, copy_rel):
    skill = (SKILL / skill_rel).read_text(encoding="utf-8").replace("\r\n", "\n")
    copy = (COPY / copy_rel).read_text(encoding="utf-8").replace("\r\n", "\n")
    assert skill == copy, f"{copy_rel} differs from .agents/skills/eval-report/{skill_rel}: change both together"


@pytest.mark.parametrize("skill_rel,copy_rel", BINARY_FILES)
def test_assets_are_identical_to_the_skill(skill_rel, copy_rel):
    assert (SKILL / skill_rel).read_bytes() == (COPY / copy_rel).read_bytes(), f"{copy_rel} differs from the skill"


# --- the run-page summary -------------------------------------------------------------------------------------------

pytest.importorskip("docx")  # the summary imports the report builder, which needs python-docx


def _text(value: str) -> dict:
    return {"role": "model", "parts": [{"text": value}]}


def _case(eval_id: str, status: int, score: float, secret: str = "SECRET-REPLY") -> dict:
    m_traj = {"metric_name": "tool_trajectory_avg_score", "threshold": 0.9, "score": score, "eval_status": status}
    m_resp = {"metric_name": "response_match_score", "threshold": 0.8, "score": score, "eval_status": status}
    event = {"content": {"role": "model", "parts": [{"function_call": {"name": "wrong_tool", "args": {"x": secret}}}]}}
    return {
        "eval_id": eval_id, "final_eval_status": status, "overall_eval_metric_results": [m_traj, m_resp],
        "eval_metric_result_per_invocation": [{
            "actual_invocation": {"user_content": _text("SECRET-QUESTION"), "final_response": _text(secret),
                                  "intermediate_data": {"invocation_events": [event]}},
            "expected_invocation": {"user_content": _text("SECRET-QUESTION"), "final_response": _text("expected"),
                                    "intermediate_data": {"tool_uses": [{"name": "right_tool", "args": {}}]}},
            "eval_metric_results": [m_traj, m_resp],
        }],
    }


def _agent(tmp_path: Path, cases: list[dict]) -> Path:
    agent = tmp_path / "demo_agent"
    history = agent / "demo_agent" / ".adk" / "eval_history"
    history.mkdir(parents=True)
    (history / "demo_1.evalset_result.json").write_text(
        json.dumps({"eval_set_id": "demo", "eval_case_results": cases}), encoding="utf-8")
    return agent


@pytest.fixture
def summary_module():
    sys.path.insert(0, str(COPY))
    try:
        import eval_summary
        yield eval_summary
    finally:
        sys.path.remove(str(COPY))
        sys.modules.pop("eval_summary", None)
        sys.modules.pop("build_eval_report", None)


def test_summary_says_fail_and_lists_reasons(summary_module, tmp_path):
    text = summary_module.summary(_agent(tmp_path, [_case("ok", 1, 1.0), _case("bad", 2, 0.0)]))
    assert "demo_agent: FAIL" in text and "1 of 2 cases passed" in text
    assert "`bad`" in text and "tool_trajectory_avg_score" in text


def test_summary_says_pass_only_when_every_case_passed(summary_module, tmp_path):
    text = summary_module.summary(_agent(tmp_path, [_case("ok", 1, 1.0), _case("ok2", 1, 1.0)]))
    assert "demo_agent: PASS" in text and "2 of 2 cases passed" in text and "Why cases failed" not in text


def test_a_metric_that_was_not_evaluated_is_a_fail(summary_module, tmp_path):
    text = summary_module.summary(_agent(tmp_path, [_case("odd", 3, 0.0)]))
    assert "demo_agent: FAIL" in text


def test_summary_never_prints_questions_replies_or_tool_inputs(summary_module, tmp_path):
    text = summary_module.summary(_agent(tmp_path, [_case("bad", 2, 0.0)]))
    assert "SECRET" not in text


def test_summary_without_results_is_a_note_not_a_crash(summary_module, tmp_path):
    (tmp_path / "demo_agent").mkdir()
    assert "No eval results" in summary_module.summary(tmp_path / "demo_agent")
