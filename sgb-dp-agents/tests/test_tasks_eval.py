"""Unit tests for tasks.py eval: pass/fail must come from the eval summary, not the exit code.

`adk eval` exits 0 even when eval cases fail (google-adk 2.9.1, cli_eval), so the
exit code alone cannot be trusted.
"""

from __future__ import annotations

import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import tasks

# The summary block exactly as `adk eval` prints it.
SUMMARY_ONE_FAILED = """\
*********************************************************************
Eval Run Summary
sgb_example_agent_smoke:
  Tests passed: 2
  Tests failed: 1
"""

SUMMARY_ALL_PASSED = """\
*********************************************************************
Eval Run Summary
sgb_example_agent_smoke:
  Tests passed: 3
  Tests failed: 0
"""


class TestEvalOutcome(unittest.TestCase):
    def test_failed_case_with_exit_code_zero_is_a_failure(self) -> None:
        passed, reason = tasks._eval_outcome(0, SUMMARY_ONE_FAILED)
        self.assertFalse(passed)
        self.assertIn("1 of 3", reason)

    def test_all_cases_passed(self) -> None:
        passed, reason = tasks._eval_outcome(0, SUMMARY_ALL_PASSED)
        self.assertTrue(passed)
        self.assertIn("3 of 3", reason)

    def test_non_zero_exit_code_is_a_failure(self) -> None:
        passed, _ = tasks._eval_outcome(1, SUMMARY_ALL_PASSED)
        self.assertFalse(passed)

    def test_missing_summary_is_a_failure(self) -> None:
        passed, reason = tasks._eval_outcome(0, "some output without a summary\n")
        self.assertFalse(passed)
        self.assertIn("Eval Run Summary", reason)

    def test_no_cases_run_is_a_failure(self) -> None:
        summary = "Eval Run Summary\nset:\n  Tests passed: 0\n  Tests failed: 0\n"
        passed, _ = tasks._eval_outcome(0, summary)
        self.assertFalse(passed)

    def test_agent_reply_in_detailed_results_is_not_counted(self) -> None:
        detailed = (
            "********************************************************************\n"
            "Eval Set Id: sgb_example_agent_smoke\nOverall Eval Status: PASSED\n"
            "Tests passed: 99\nTests failed: 0\n"
        )
        passed, reason = tasks._eval_outcome(0, SUMMARY_ONE_FAILED + detailed)
        self.assertFalse(passed)
        self.assertIn("1 of 3", reason)

    def test_counts_are_summed_across_eval_sets(self) -> None:
        summary = (
            "Eval Run Summary\nset_a:\n  Tests passed: 2\n  Tests failed: 0\n"
            "set_b:\n  Tests passed: 1\n  Tests failed: 1\n"
        )
        passed, reason = tasks._eval_outcome(0, summary)
        self.assertFalse(passed)
        self.assertIn("1 of 4", reason)


class TestEvalAgent(unittest.TestCase):
    """eval_agent must report failure when adk eval exits 0 with failed cases."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        agents_dir = Path(self.temp_dir.name)
        agent_dir = agents_dir / "sgb_example_agent"
        (agent_dir / "sgb_example_agent").mkdir(parents=True)
        (agent_dir / "sgb_example_agent" / ".env").write_text("X=1\n", encoding="utf-8")
        (agent_dir / "tests" / "eval").mkdir(parents=True)
        (agent_dir / "tests" / "eval" / "sgb_example_agent.evalset.json").write_text("{}", encoding="utf-8")
        self.patches = [
            patch.object(tasks, "AGENTS_DIR", agents_dir),
            patch.object(tasks, "check_agent", return_value=0),
            patch.object(tasks.shutil, "which", return_value="uv"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()
        self.temp_dir.cleanup()

    def _run_with_adk_output(self, output: str, returncode: int = 0) -> tuple[int, str]:
        process = MagicMock()
        process.stdout = io.StringIO(output)
        process.wait.return_value = returncode
        process.returncode = returncode
        with patch.object(tasks.subprocess, "Popen", return_value=process), patch(
            "sys.stdout", new_callable=io.StringIO
        ) as printed:
            result = tasks.eval_agent("sgb_example_agent")
        return result, printed.getvalue()

    def test_failed_case_with_exit_code_zero_fails_the_command(self) -> None:
        result, printed = self._run_with_adk_output(SUMMARY_ONE_FAILED)
        self.assertEqual(result, 1)
        self.assertIn("eval sgb_example_agent: failed", printed)

    def test_all_passed_passes_the_command(self) -> None:
        result, printed = self._run_with_adk_output(SUMMARY_ALL_PASSED)
        self.assertEqual(result, 0)
        self.assertIn("eval sgb_example_agent: passed", printed)

    def test_no_eval_sets_fails_the_command(self) -> None:
        for evalset in (tasks.AGENTS_DIR / "sgb_example_agent" / "tests" / "eval").glob("*.evalset.json"):
            evalset.unlink()
        with patch.object(tasks.subprocess, "Popen") as popen, patch("sys.stdout", new_callable=io.StringIO) as printed:
            result = tasks.eval_agent("sgb_example_agent")
        self.assertEqual(result, 1)
        popen.assert_not_called()
        self.assertIn("eval sgb_example_agent: failed", printed.getvalue())

    def test_non_ascii_reply_does_not_crash_a_cp1252_stdout(self) -> None:
        """Redirected Windows stdout is cp1252; the agent's replies contain characters such as CO₂."""
        process = MagicMock()
        process.stdout = io.StringIO("Emissions in tCO₂ per ton\n" + SUMMARY_ALL_PASSED)
        process.wait.return_value = 0
        stream = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="strict")
        with patch.object(tasks.subprocess, "Popen", return_value=process), patch("sys.stdout", stream):
            result = tasks.eval_agent("sgb_example_agent")
        self.assertEqual(result, 0)

    def test_adk_output_is_still_shown(self) -> None:
        _, printed = self._run_with_adk_output(SUMMARY_ONE_FAILED)
        self.assertIn("Tests failed: 1", printed)

    def test_sgb_feedback_disabled_env_is_set(self) -> None:
        process = MagicMock()
        process.stdout = io.StringIO(SUMMARY_ALL_PASSED)
        process.wait.return_value = 0
        with patch.object(tasks.subprocess, "Popen", return_value=process) as popen, patch(
            "sys.stdout", new_callable=io.StringIO
        ):
            result = tasks.eval_agent("sgb_example_agent")
        self.assertEqual(result, 0)
        called_env = popen.call_args.kwargs["env"]
        self.assertEqual(called_env.get("SGB_FEEDBACK_DISABLED"), "true")
        self.assertEqual(called_env.get("ADK_LOCAL_DEV"), "1")


class TestAdr017EvalFeatures(unittest.TestCase):
    def test_evalset_target_filters_gate_cases_unless_full(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "demo.evalset.json"
            p.write_text(
                '{"eval_set_id": "demo", "eval_cases": ['
                '{"eval_id": "c1", "gate": true, "conversation": []},'
                '{"eval_id": "c2", "gate": false, "conversation": []},'
                '{"eval_id": "c3", "gate": true, "conversation": []}'
                ']}',
                encoding="utf-8",
            )
            rel = "tests/eval/demo.evalset.json"
            self.assertEqual(tasks._evalset_target(p, rel, full=False), f"{rel}:c1,c3")
            self.assertEqual(tasks._evalset_target(p, rel, full=True), rel)

    def test_verify_case_expect_checks_tools_fields_and_side_effects(self) -> None:
        case_res = {
            "eval_id": "stage1",
            "eval_metric_result_per_invocation": [
                {
                    "actual_invocation": {
                        "final_response": {"parts": [{"text": "17 grün / 5 rot\nhttps://storage.cloud.google.com/b/SGB_Report_Stage1_x.docx"}]},
                        "intermediate_data": {
                            "invocation_events": [
                                {"content": {"parts": [{"function_call": {"name": "load_checklist"}}]}},
                            ]
                        },
                    }
                }
            ],
        }
        ok_expect = {
            "required_tools": ["load_checklist"],
            "forbidden_tools": ["delete_db"],
            "expected_fields": ["17 grün"],
            "forbidden_substrings": ["Traceback"],
            "side_effects": {"gcs_outputs": ["*SGB_Report_Stage1_*.docx"]},
        }
        self.assertEqual(tasks._verify_case_expect("stage1", ok_expect, case_res), [])

        bad_expect = {
            "required_tools": ["missing_tool"],
            "forbidden_tools": ["load_checklist"],
            "expected_fields": ["not_there", "7"],
            "forbidden_substrings": ["17 grün"],
            "side_effects": {"gcs_outputs": ["*NonExistent*.pdf"]},
        }
        errs = tasks._verify_case_expect("stage1", bad_expect, case_res)
        self.assertEqual(len(errs), 6)

    def test_check_evals_enforces_tool_coverage_and_gate_minimum(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "sgb_test_agent"
            eval_dir = agent_dir / "tests" / "eval"
            eval_dir.mkdir(parents=True)
            (eval_dir / "test_config.json").write_text(
                '{"criteria": {"tool_trajectory_avg_score": 1.0, "rubric_based_final_response_quality_v1": {"threshold": 0.8}}}',
                encoding="utf-8",
            )
            (eval_dir / "sgb_test_agent.evalset.json").write_text(
                '{"eval_set_id": "s", "eval_cases": ['
                '{"eval_id": "c1", "gate": true, "expect": {"required_tools": ["tool_a"]}, "conversation": [{"user_content": {"parts": [{"text": "hi"}]}}]},'
                '{"eval_id": "c2", "gate": true, "expect": {"required_tools": ["tool_a"]}, "conversation": [{"user_content": {"parts": [{"text": "hi"}]}}]},'
                '{"eval_id": "c3", "gate": true, "expect": {"required_tools": ["tool_a"]}, "conversation": [{"user_content": {"parts": [{"text": "hi"}]}}]}'
                ']}',
                encoding="utf-8",
            )
            manifest = {
                "tools": {"own": ["tool_a", "tool_b", "helper_ignored"]},
                "eval": {"ignore_tools": ["helper_ignored"]},
            }
            errs = tasks._check_evals(agent_dir, manifest)
            self.assertTrue(any("tool_b" in e for e in errs), errs)
            self.assertFalse(any("helper_ignored" in e for e in errs), errs)

            # Ignoring all tools in tools.own is rejected (anti-gaming)
            manifest_ignore_all = {
                "tools": {"own": ["tool_a", "tool_b"]},
                "eval": {"ignore_tools": ["tool_a", "tool_b"]},
            }
            errs_ignore_all = tasks._check_evals(agent_dir, manifest_ignore_all)
            self.assertTrue(any("must not ignore all tools" in e for e in errs_ignore_all), errs_ignore_all)

            # Prod-configured agent without `eval:` block still enforces >=3 gate cases & expect assertions
            (eval_dir / "sgb_test_agent.evalset.json").write_text(
                '{"eval_set_id": "s", "eval_cases": ['
                '{"eval_id": "c1", "gate": true, "conversation": [{"user_content": {"parts": [{"text": "hi"}]}}]}'
                ']}',
                encoding="utf-8",
            )
            prod_manifest = {
                "environments": {"dev": {}, "prod": {"live": {"engine": ""}}},
                "tools": {"own": ["tool_a"]},
            }
            prod_errs = tasks._check_evals(agent_dir, prod_manifest)
            self.assertTrue(any("needs at least 3 gate cases" in e for e in prod_errs), prod_errs)
            self.assertTrue(any("production gate cases require non-empty expect assertions" in e for e in prod_errs), prod_errs)

    def test_check_agent_only_and_junit_xml_and_vso_logissue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agents_dir = Path(tmp)
            agent_dir = agents_dir / "sgb_test_agent"
            agent_dir.mkdir(parents=True)
            junit_path = Path(tmp) / "junit-layout.xml"
            with (
                patch.object(tasks, "AGENTS_DIR", agents_dir),
                patch.object(tasks, "_check_manifest", return_value=([], {})),
                patch.object(tasks, "_check_layout", return_value=["missing README.md"]),
                patch.object(tasks, "_check_placeholders", return_value=[]),
                patch.dict("os.environ", {"TF_BUILD": "True"}),
                patch("sys.stdout", new_callable=io.StringIO) as printed,
            ):
                rc = tasks.check_agent("sgb_test_agent", only="layout", junit_xml=str(junit_path))
            self.assertEqual(rc, 1)
            self.assertIn("##vso[task.logissue type=error][sgb_test_agent][layout] missing README.md", printed.getvalue())
            self.assertTrue(junit_path.is_file())
            xml_text = junit_path.read_text(encoding="utf-8")
            self.assertIn('name="layout"', xml_text)
            self.assertIn("missing README.md", xml_text)


if __name__ == "__main__":
    unittest.main()
