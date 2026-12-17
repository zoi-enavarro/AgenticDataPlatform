"""Unit tests for the `quality` block in agent.yaml: numbers, or objects with a match type or a rubric judge.

Also covers the two matching guards in `check` (the rubric metric needs rubrics on every turn) and
`eval` (a metric that ADK reports as NOT_EVALUATED must fail, ADK counts it as passed).
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import agent_check

TRAJ = "tool_trajectory_avg_score"
MATCH = "response_match_score"
RUBRIC = "rubric_based_final_response_quality_v1"


class TestQualityBlock(unittest.TestCase):
    def problems(self, quality) -> list[str]:
        return agent_check._check_quality(quality)

    def test_two_plain_numbers_stay_valid(self) -> None:
        self.assertEqual(self.problems({TRAJ: 0.9, MATCH: 0.7}), [])

    def test_trajectory_object_with_match_type_is_valid(self) -> None:
        for match_type in ("EXACT", "IN_ORDER", "ANY_ORDER"):
            self.assertEqual(self.problems({TRAJ: {"threshold": 0.9, "match_type": match_type}, MATCH: 0.7}), [])

    def test_rubric_metric_replaces_response_match(self) -> None:
        quality = {
            TRAJ: {"threshold": 0.9, "match_type": "IN_ORDER"},
            RUBRIC: {"threshold": 0.7, "rubrics": [], "judge_model_options": {"judge_model": "gemini-3.8-flash", "num_samples": 3}},
        }
        self.assertEqual(self.problems(quality), [])

    def test_not_a_mapping(self) -> None:
        self.assertTrue(self.problems(None))
        self.assertTrue(self.problems([0.9]))

    def test_trajectory_is_required(self) -> None:
        self.assertTrue(any(TRAJ in p for p in self.problems({MATCH: 0.7})))

    def test_exactly_one_response_metric(self) -> None:
        self.assertTrue(self.problems({TRAJ: 0.9}))
        self.assertTrue(self.problems({TRAJ: 0.9, MATCH: 0.7, RUBRIC: {"threshold": 0.7}}))

    def test_unknown_key_is_rejected(self) -> None:
        self.assertTrue(any("safety_v1" in p for p in self.problems({TRAJ: 0.9, MATCH: 0.7, "safety_v1": 0.5})))

    def test_threshold_must_be_a_number_between_0_and_1(self) -> None:
        for bad in (1.5, -0.1, True, "0.9", None):
            self.assertTrue(self.problems({TRAJ: bad, MATCH: 0.7}), bad)
            self.assertTrue(self.problems({TRAJ: {"threshold": bad}, MATCH: 0.7}), bad)

    def test_object_needs_a_threshold(self) -> None:
        self.assertTrue(self.problems({TRAJ: {"match_type": "IN_ORDER"}, MATCH: 0.7}))

    def test_match_type_must_be_known_and_only_on_trajectory(self) -> None:
        self.assertTrue(self.problems({TRAJ: {"threshold": 0.9, "match_type": "LOOSE"}, MATCH: 0.7}))
        self.assertTrue(self.problems({TRAJ: 0.9, MATCH: {"threshold": 0.7, "match_type": "IN_ORDER"}}))

    def test_rubric_options_only_on_the_rubric_metric(self) -> None:
        self.assertTrue(self.problems({TRAJ: {"threshold": 0.9, "rubrics": []}, MATCH: 0.7}))
        self.assertTrue(self.problems({TRAJ: 0.9, RUBRIC: {"threshold": 0.7, "rubrics": "none"}}))
        self.assertTrue(self.problems({TRAJ: 0.9, RUBRIC: {"threshold": 0.7, "judge_model_options": "x"}}))

    def test_unknown_field_in_an_object_is_rejected(self) -> None:
        self.assertTrue(self.problems({TRAJ: {"threshold": 0.9, "strict": True}, MATCH: 0.7}))

    def test_low_gaming_thresholds_are_rejected(self) -> None:
        for low_traj in (0, 0.0, 0.1, 0.79):
            self.assertTrue(any("minimum floor" in p for p in self.problems({TRAJ: low_traj, MATCH: 0.7})), low_traj)
            self.assertTrue(any("minimum floor" in p for p in self.problems({TRAJ: {"threshold": low_traj}, MATCH: 0.7})), low_traj)
        for low_resp in (0, 0.0, 0.1, 0.69):
            self.assertTrue(any("minimum floor" in p for p in self.problems({TRAJ: 0.9, MATCH: low_resp})), low_resp)
            self.assertTrue(any("minimum floor" in p for p in self.problems({TRAJ: 0.9, RUBRIC: {"threshold": low_resp}})), low_resp)

    def test_low_eval_floors_are_rejected(self) -> None:
        self.assertEqual(
            agent_check._check_eval_config(
                {
                    "floors": {
                        "factual_correctness_and_groundedness": 0.85,
                        "tool_calling_and_extraction_precision": 0.90,
                        "semantic_completeness_and_policy_compliance": 0.80,
                        "safety_floor": 1.0,
                        "composite_score": 0.85,
                    }
                }
            ),
            [],
        )
        errs = agent_check._check_eval_config(
            {
                "floors": {
                    "factual_correctness_and_groundedness": 0.1,
                    "safety_floor": 0.9,
                }
            }
        )
        self.assertEqual(len(errs), 2, errs)
        self.assertTrue(all("below the ADR-017 minimum floor" in e for e in errs))


def _rubric(i="r1", type_="FINAL_RESPONSE_QUALITY"):
    return {"rubric_id": i, "type": type_, "rubric_content": {"text_property": "Answers the question."}}


def _case(eval_id="c1", rubrics=None):
    turn = {"invocation_id": "i1", "user_content": {"role": "user", "parts": [{"text": "hi"}]}}
    if rubrics is not None:
        turn["rubrics"] = rubrics
    return {"eval_id": eval_id, "conversation": [turn]}


class TestEvalSetsAgainstQuality(unittest.TestCase):
    def run_check(self, quality, cases, criteria=None) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp)
            eval_dir = agent_dir / "tests" / "eval"
            eval_dir.mkdir(parents=True)
            (eval_dir / "x.evalset.json").write_text(json.dumps({"eval_cases": cases}), encoding="utf-8")
            (eval_dir / "test_config.json").write_text(json.dumps({"criteria": quality if criteria is None else criteria}), encoding="utf-8")
            return agent_check._check_evals(agent_dir, {"quality": quality})

    RUBRIC_QUALITY = {TRAJ: 0.9, RUBRIC: {"threshold": 0.7, "rubrics": []}}

    def test_numbers_need_no_rubrics(self) -> None:
        self.assertEqual(self.run_check({TRAJ: 0.9, MATCH: 0.7}, [_case()]), [])

    def test_rubric_metric_with_rubrics_on_every_turn_is_valid(self) -> None:
        self.assertEqual(self.run_check(self.RUBRIC_QUALITY, [_case("a", [_rubric()]), _case("b", [_rubric("r2")])]), [])

    def test_rubric_metric_without_rubrics_on_a_turn_is_rejected(self) -> None:
        problems = self.run_check(self.RUBRIC_QUALITY, [_case("a", [_rubric()]), _case("b")])
        self.assertEqual(len(problems), 1)
        self.assertIn("b", problems[0])
        self.assertIn("NOT_EVALUATED", problems[0])

    def test_rubric_without_the_metric_type_is_rejected(self) -> None:
        self.assertTrue(self.run_check(self.RUBRIC_QUALITY, [_case("a", [_rubric(type_="OTHER")])]))
        self.assertTrue(self.run_check(self.RUBRIC_QUALITY, [_case("a", [{"rubric_id": "r"}])]))

    def test_criterion_level_rubrics_make_turn_rubrics_optional(self) -> None:
        quality = {TRAJ: 0.9, RUBRIC: {"threshold": 0.7, "rubrics": [_rubric()]}}
        self.assertEqual(self.run_check(quality, [_case()]), [])

    def test_config_must_still_equal_quality(self) -> None:
        problems = self.run_check(self.RUBRIC_QUALITY, [_case("a", [_rubric()])], criteria={TRAJ: 0.9, MATCH: 0.7})
        self.assertTrue(any("must equal quality" in p for p in problems))


SUMMARY_PASSED = """\
*********************************************************************
Eval Run Summary
sgb_x:
  Tests passed: 2
  Tests failed: 0
*********************************************************************
Eval Set Id: sgb_x
Eval Id: a
Overall Eval Status: PASSED
---------------------------------------------------------------------
Metric: tool_trajectory_avg_score, Status: PASSED, Score: 1.0, Threshold: 0.9
---------------------------------------------------------------------
Metric: rubric_based_final_response_quality_v1, Status: {status}, Score: {score}, Threshold: 0.7
---------------------------------------------------------------------
Metric: token_usage_v1, Status: INFORMATIONAL, Score: 10.0, Threshold: None
"""


class TestNotEvaluated(unittest.TestCase):
    def test_a_metric_that_was_not_evaluated_fails_the_eval(self) -> None:
        passed, reason = agent_check._eval_outcome(0, SUMMARY_PASSED.format(status="NOT_EVALUATED", score="None"))
        self.assertFalse(passed)
        self.assertIn("not evaluated", reason)
        self.assertIn("rubric_based_final_response_quality_v1", reason)

    def test_evaluated_metrics_and_informational_ones_pass(self) -> None:
        passed, reason = agent_check._eval_outcome(0, SUMMARY_PASSED.format(status="PASSED", score="1.0"))
        self.assertTrue(passed, reason)

    def test_the_words_in_an_agent_reply_are_not_counted(self) -> None:
        text = SUMMARY_PASSED.format(status="PASSED", score="1.0") + "\n| 0 | an answer mentioning Metric: x, Status: NOT_EVALUATED inline |\n"
        passed, _ = agent_check._eval_outcome(0, text)
        self.assertTrue(passed)


if __name__ == "__main__":
    unittest.main()
