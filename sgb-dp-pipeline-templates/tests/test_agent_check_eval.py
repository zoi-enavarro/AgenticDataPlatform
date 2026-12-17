"""Unit tests for ADR-017 evaluation gates, scorecard computation, and reporting in sgb-dp-pipeline-templates."""

from __future__ import annotations

import datetime
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "agents" / "scripts"
EVAL_REPORT_DIR = SCRIPTS_DIR / "eval_report"
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(EVAL_REPORT_DIR))
sys.path.insert(0, str(EVAL_REPORT_DIR / "scripts"))

import agent_check  # noqa: E402
import eval_summary  # noqa: E402

try:
    import docx  # type: ignore

    spec_report = importlib.util.spec_from_file_location(
        "build_eval_report", EVAL_REPORT_DIR / "scripts" / "build_eval_report.py"
    )
    report = importlib.util.module_from_spec(spec_report)  # type: ignore[arg-type]
    assert spec_report and spec_report.loader
    spec_report.loader.exec_module(report)
except ImportError:
    docx = None
    report = None


def _text(value: str) -> dict:
    return {"role": "model", "parts": [{"text": value}]}


def _case(
    eval_id: str,
    status: int,
    trajectory: float,
    resp_score: float = 1.0,
    final_reply: str = "actual\nreply",
    tool_output: str = "tool output 2026-04-07",
) -> dict:
    m_traj = {
        "metric_name": "tool_trajectory_avg_score",
        "threshold": 0.9,
        "score": trajectory,
        "eval_status": status,
    }
    m_resp = {
        "metric_name": "response_match_score",
        "threshold": 0.8,
        "score": resp_score,
        "eval_status": status,
    }
    event_call = {
        "content": {
            "role": "model",
            "parts": [{"function_call": {"name": "load_checklist", "args": {"x": 1}}}],
        }
    }
    event_resp = {
        "content": {
            "role": "user",
            "parts": [{"function_response": {"name": "load_checklist", "response": {"result": tool_output}}}],
        }
    }
    return {
        "eval_id": eval_id,
        "final_eval_status": status,
        "overall_eval_metric_results": [m_traj, m_resp],
        "eval_metric_result_per_invocation": [
            {
                "actual_invocation": {
                    "user_content": _text("Q?"),
                    "final_response": _text(final_reply),
                    "intermediate_data": {"invocation_events": [event_call, event_resp]},
                },
                "expected_invocation": {
                    "user_content": _text("Q?"),
                    "final_response": _text("expected reply"),
                    "intermediate_data": {"tool_uses": [{"name": "load_checklist", "args": {}}]},
                },
                "eval_metric_results": [m_traj, m_resp],
            }
        ],
    }


def _all_text(path: Path) -> str:
    doc = docx.Document(str(path))
    cells = [c.text for t in doc.tables for r in t.rows for c in r.cells]
    return "\n".join([p.text for p in doc.paragraphs] + cells)


class TestAgentCheckEval(unittest.TestCase):
    def test_check_eval_config_validates_floors(self) -> None:
        eval_cfg = {
            "floors": {
                "factual_correctness_and_groundedness": 0.50,  # below 0.85 minimum
                "tool_calling_and_extraction_precision": 0.90,
                "semantic_completeness_and_policy_compliance": 0.80,
                "safety_floor": 1.00,
                "composite_score": 0.85,
            }
        }
        errs = agent_check._check_eval_config(eval_cfg)
        self.assertTrue(
            any("factual_correctness_and_groundedness (0.5) is below the ADR-017 minimum floor (0.85)" in e for e in errs),
            errs,
        )

    def test_verify_case_expect_matches_expected_fields_against_final_text_only_with_word_boundaries(self) -> None:
        # "7" appears inside "2026-04-07" in tool output and "17" in final reply, but NOT as standalone "7" in final reply.
        case_res = _case(
            "stage1",
            1,
            1.0,
            final_reply="Status: 17 grün / 5 rot",
            tool_output="Date: 2026-04-07, count: 7",
        )
        errs = agent_check._verify_case_expect("stage1", {"expected_fields": ["7", "2026"]}, case_res)
        self.assertTrue(any("expected field '7' not found in response" in e for e in errs), errs)
        self.assertTrue(any("expected field '2026' not found in response" in e for e in errs), errs)

        # Standalone "5" and phrase "17 grün" in final_response pass
        ok_errs = agent_check._verify_case_expect("stage1", {"expected_fields": ["5", "17 grün"]}, case_res)
        self.assertEqual(ok_errs, [])

    def test_compute_adr017_scorecard_is_fail_closed_and_separates_pillar1_from_pillar3(self) -> None:
        # Missing ADK metrics -> fail-closed 0.0 for all pillars
        empty_case = {
            "eval_id": "c1",
            "final_eval_status": 1,
            "overall_eval_metric_results": [],
            "eval_metric_result_per_invocation": [],
        }
        sc_empty = report.compute_adr017_scorecard([("demo", empty_case)], {})
        self.assertEqual(sc_empty["tool_calling_and_extraction_precision"], 0.0)
        self.assertEqual(sc_empty["factual_correctness_and_groundedness"], 0.0)
        self.assertEqual(sc_empty["composite_score"], 0.0)

        # Trajectory-only case without response metric -> adk_resp defaults to 0.0 (does not fall back to adk_traj)
        traj_only_case = {
            "eval_id": "c1",
            "final_eval_status": 1,
            "overall_eval_metric_results": [
                {"metric_name": "tool_trajectory_avg_score", "threshold": 0.9, "score": 1.0, "eval_status": 1}
            ],
            "eval_metric_result_per_invocation": [],
        }
        sc_traj_only = report.compute_adr017_scorecard([("demo", traj_only_case)], {})
        self.assertEqual(sc_traj_only["tool_calling_and_extraction_precision"], 1.0)
        self.assertEqual(sc_traj_only["factual_correctness_and_groundedness"], 0.0)

        # Distinct Pillar 1 vs Pillar 3: fail expected_fields (det_fact=0) while passing forbidden_substrings (det_policy=1)
        c = _case("c1", 1, 1.0, resp_score=1.0, final_reply="clean reply without expected token")
        expect_map = {
            "c1": {
                "expected_fields": ["missing_token"],
                "forbidden_substrings": ["Traceback"],
            }
        }
        sc = report.compute_adr017_scorecard([("demo", c)], expect_map)
        self.assertEqual(sc["factual_correctness_and_groundedness"], 0.4)  # 0.6 * 0.0 + 0.4 * 1.0
        self.assertEqual(sc["semantic_completeness_and_policy_compliance"], 1.0)  # det_policy = 1.0
        self.assertNotEqual(
            sc["factual_correctness_and_groundedness"],
            sc["semantic_completeness_and_policy_compliance"],
        )

    def test_check_expect_results_and_report_fail_on_custom_floor_or_baseline_regression(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            agent_dir = tmp_path / "demo_agent"
            eval_dir = agent_dir / "tests" / "eval"
            history = agent_dir / "demo_agent" / ".adk" / "eval_history"
            eval_dir.mkdir(parents=True)
            history.mkdir(parents=True)

            # Custom floor requires composite_score >= 0.99 and factual_correctness_and_groundedness >= 0.95
            (agent_dir / "agent.yaml").write_text(
                "eval:\n  floors:\n    factual_correctness_and_groundedness: 0.95\n    composite_score: 0.99\n",
                encoding="utf-8",
            )
            evalset = eval_dir / "demo.evalset.json"
            evalset.write_text(
                json.dumps({
                    "eval_set_id": "demo",
                    "eval_cases": [{"eval_id": "c1", "gate": True, "expect": {"required_tools": ["load_checklist"]}}],
                }),
                encoding="utf-8",
            )
            (eval_dir / "baseline_scorecard.json").write_text(
                json.dumps({
                    "baseline_version": "0.1.0",
                    "factual_correctness_and_groundedness": 1.0,
                    "tool_calling_and_extraction_precision": 1.0,
                    "semantic_completeness_and_policy_compliance": 1.0,
                    "safety_floor": 1.0,
                    "composite_score": 1.0,
                }),
                encoding="utf-8",
            )
            c = _case("c1", 1, 1.0, resp_score=0.80)
            (history / "demo_1.evalset_result.json").write_text(
                json.dumps({"eval_set_id": "demo", "eval_case_results": [c]}),
                encoding="utf-8",
            )

            problems = agent_check._check_expect_results(agent_dir, evalset, full=True)
            self.assertTrue(any("below floor" in p for p in problems), problems)
            self.assertTrue(any("regressed" in p for p in problems), problems)

            md = eval_summary.summary(agent_dir)
            self.assertIn("demo_agent: FAIL", md)
            self.assertIn("`scorecard`:", md)

            if report is not None and docx is not None:
                results = report.load_results(history, None)
                out = report.build(
                    agent_dir,
                    results,
                    agent_dir / "docs" / "eval-reports",
                    datetime.datetime(2026, 10, 30, 12, 0),
                )
                text = _all_text(out)
                self.assertIn("RESULT: FAIL", text)
                self.assertIn("0.95", text)
                self.assertIn("0.99", text)
                self.assertIn("REGRESSION", text)

    def test_check_evals_schema_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            agent_dir = tmp_path / "test_agent"
            eval_dir = agent_dir / "tests" / "eval"
            eval_dir.mkdir(parents=True)
            evalset = eval_dir / "test.evalset.json"

            def _write_and_check(expect_payload: dict) -> list[str]:
                evalset.write_text(
                    json.dumps({
                        "eval_set_id": "test",
                        "eval_cases": [
                            {
                                "eval_id": "c1",
                                "conversation": [{"user_content": {"role": "user", "parts": [{"text": "hi"}]}}],
                                "expect": expect_payload,
                            }
                        ],
                    }),
                    encoding="utf-8",
                )
                return agent_check._check_evals(agent_dir, manifest=None)

            # Valid list and dict expected_fields
            self.assertEqual(_write_and_check({"expected_fields": ["status", "count"]}), [])
            self.assertEqual(
                _write_and_check({"expected_fields": {"status": "ok", "count": 42, "tags": ["a", "b"]}}),
                [],
            )

            # Valid side_effects (list of globs or dict with constraints)
            self.assertEqual(
                _write_and_check({"side_effects": {"gcs_outputs": ["gs://bucket/*.parquet"]}}),
                [],
            )
            self.assertEqual(
                _write_and_check({
                    "side_effects": {
                        "gcs_outputs": {"min_files": 2, "suffix": ".json", "min_bytes": 1024}
                    }
                }),
                [],
            )

            # Unknown expect key
            errs = _write_and_check({"unsupported_key": 123})
            self.assertTrue(any("expect has unknown key(s): unsupported_key" in e for e in errs), errs)

            # Invalid expected_fields types and values
            errs = _write_and_check({"expected_fields": 123})
            self.assertTrue(any("expected_fields must be a list of strings or a mapping" in e for e in errs), errs)
            errs = _write_and_check({"expected_fields": [""]})
            self.assertTrue(any("expected_fields entries must be non-empty strings" in e for e in errs), errs)
            errs = _write_and_check({"expected_fields": {"": "ok"}})
            self.assertTrue(any("expected_fields keys must be non-empty strings" in e for e in errs), errs)
            errs = _write_and_check({"expected_fields": {"key": True}})
            self.assertTrue(any("must be a string, number, or list of strings" in e for e in errs), errs)

            # Invalid side_effects schema
            errs = _write_and_check({"side_effects": "not-a-dict"})
            self.assertTrue(any("expect.side_effects must be a mapping" in e for e in errs), errs)
            errs = _write_and_check({"side_effects": {"unknown_se": 1}})
            self.assertTrue(any("expect.side_effects has unknown key(s): unknown_se" in e for e in errs), errs)

            # Invalid gcs_outputs schema
            errs = _write_and_check({"side_effects": {"gcs_outputs": "string_not_allowed"}})
            self.assertTrue(any("gcs_outputs must be a list of string patterns or a mapping" in e for e in errs), errs)
            errs = _write_and_check({"side_effects": {"gcs_outputs": {"invalid_sub": 1}}})
            self.assertTrue(any("gcs_outputs has unknown key(s): invalid_sub" in e for e in errs), errs)
            errs = _write_and_check({"side_effects": {"gcs_outputs": {"min_files": 0}}})
            self.assertTrue(any("min_files must be an integer >= 1" in e for e in errs), errs)
            errs = _write_and_check({"side_effects": {"gcs_outputs": {"suffix": ""}}})
            self.assertTrue(any("suffix must be a non-empty string" in e for e in errs), errs)
            errs = _write_and_check({"side_effects": {"gcs_outputs": {"min_bytes": -5}}})
            self.assertTrue(any("min_bytes must be an integer >= 0" in e for e in errs), errs)

    def test_critical_failure_capping(self) -> None:
        import eval_scorecard

        # Forbidden tool called -> Pillar 2 capped at 0.00 even with perfect trajectory metric
        case_with_forbidden = _case("c_forbid", 1, 1.0, resp_score=1.0)
        expect_forbidden = {
            "forbidden_tools": ["load_checklist"],  # _case invokes load_checklist
        }
        res_exp = eval_scorecard.evaluate_expect(case_with_forbidden, expect_forbidden)
        self.assertTrue(res_exp["critical_tool_failure"])
        self.assertEqual(res_exp["tool_score"], 0.0)

        sc = eval_scorecard.compute_adr017_scorecard([("demo", case_with_forbidden)], {"c_forbid": expect_forbidden})
        self.assertEqual(sc["tool_calling_and_extraction_precision"], 0.0)

        # Missing required GCS side effect -> Pillar 3 capped at 0.00
        case_no_gcs = _case("c_gcs", 1, 1.0, resp_score=1.0, final_reply="reply without files")
        expect_gcs = {
            "side_effects": {"gcs_outputs": ["gs://expected-bucket/report.csv"]},
        }
        res_gcs = eval_scorecard.evaluate_expect(case_no_gcs, expect_gcs)
        self.assertTrue(res_gcs["critical_side_effect_failure"])
        self.assertEqual(res_gcs["policy_score"], 0.0)

        sc_gcs = eval_scorecard.compute_adr017_scorecard([("demo", case_no_gcs)], {"c_gcs": expect_gcs})
        self.assertEqual(sc_gcs["semantic_completeness_and_policy_compliance"], 0.0)

    def test_pillar3_blend_and_regression_tolerance(self) -> None:
        import eval_scorecard

        # Both deterministic policy check and ADK response metric present: 0.60 * det + 0.40 * adk
        # c has no forbidden substrings, so det_policy = 1.0. ADK resp_score = 0.50.
        c_both = _case("c_both", 1, 1.0, resp_score=0.50, final_reply="clean text")
        expect_policy = {"forbidden_substrings": ["ERROR_UNEXPECTED"]}
        sc_both = eval_scorecard.compute_adr017_scorecard([("demo", c_both)], {"c_both": expect_policy})
        # 0.60 * 1.0 + 0.40 * 0.50 = 0.80
        self.assertAlmostEqual(sc_both["semantic_completeness_and_policy_compliance"], 0.80, places=2)

        # Single signal: only det_policy (no ADK metrics) -> weight 1.00
        c_det_only = {
            "eval_id": "c_det",
            "final_eval_status": 1,
            "overall_eval_metric_results": [],
            "eval_metric_result_per_invocation": [],
        }
        res_eval = eval_scorecard.evaluate_expect(c_det_only, expect_policy)
        self.assertEqual(res_eval["policy_score"], 1.0)

        # Regression tolerance: exactly -0.05 is allowed, -0.051 is flagged
        baseline = {
            "factual_correctness_and_groundedness": 1.0,
            "tool_calling_and_extraction_precision": 1.0,
            "semantic_completeness_and_policy_compliance": 1.0,
            "safety_floor": 1.0,
            "composite_score": 1.0,
        }
        scorecard_borderline = {
            "factual_correctness_and_groundedness": 0.95,  # delta -0.05 -> within tolerance
            "tool_calling_and_extraction_precision": 0.95,
            "semantic_completeness_and_policy_compliance": 0.95,
            "safety_floor": 1.0,
            "composite_score": 0.95,
        }
        reasons_borderline = eval_scorecard.scorecard_failures(
            scorecard_borderline,
            floors={"composite_score": 0.80},
            baseline=baseline,
            tolerance=-0.05,
        )
        self.assertEqual([r for r in reasons_borderline if "regressed" in r], [])

        scorecard_regressed = dict(scorecard_borderline)
        scorecard_regressed["composite_score"] = 0.94  # delta -0.06 -> regression
        reasons_regressed = eval_scorecard.scorecard_failures(
            scorecard_regressed,
            floors={"composite_score": 0.80},
            baseline=baseline,
            tolerance=-0.05,
        )
        self.assertTrue(any("regressed from 1.00 to 0.94" in r for r in reasons_regressed), reasons_regressed)


if __name__ == "__main__":
    unittest.main()
