"""Unit tests for scripts/eval_comparator.py."""

from __future__ import annotations

import unittest

from scripts.eval_comparator import (
    EvalMetrics,
    EvalSummary,
    compare_eval_results,
)


class TestEvalComparator(unittest.TestCase):
    def test_passing_comparison_no_regression(self) -> None:
        """Test candidate model with equal or improved accuracy passes quality gate."""
        baseline = EvalMetrics(accuracy=0.92, latency_ms=450.0, cost_per_1k=0.0015)
        candidate = EvalMetrics(accuracy=0.95, latency_ms=420.0, cost_per_1k=0.0012)

        summary = compare_eval_results(
            baseline_model="gemini-3.8-flash",
            candidate_model="gemini-3.9-flash",
            baseline=baseline,
            candidate=candidate,
            accuracy_tolerance=0.02,
        )

        self.assertFalse(summary.has_regressions)
        self.assertIn("✅ **Passed Quality Gate**", summary.markdown_table)
        self.assertNotIn("⚠️ **WARNING: Accuracy regressed**", summary.markdown_table)
        self.assertIn("+3.00%", summary.markdown_table)
        self.assertIn("-30.0 ms", summary.markdown_table)
        self.assertIn("-$0.0003", summary.markdown_table)

    def test_passing_comparison_within_tolerance(self) -> None:
        """Test accuracy drop strictly within tolerance still passes quality gate."""
        # 0.90 -> 0.885 is -0.015, which is within tolerance of 0.02
        baseline = EvalMetrics(accuracy=0.90, latency_ms=500.0, cost_per_1k=0.0020)
        candidate = EvalMetrics(accuracy=0.885, latency_ms=480.0, cost_per_1k=0.0018)

        summary = compare_eval_results(
            baseline_model="gemini-2.5-pro",
            candidate_model="gemini-2.6-pro",
            baseline=baseline,
            candidate=candidate,
            accuracy_tolerance=0.02,
        )

        self.assertFalse(summary.has_regressions)
        self.assertIn("✅ **Passed Quality Gate**", summary.markdown_table)
        self.assertIn("-1.50%", summary.markdown_table)

    def test_regression_detection_exceeding_tolerance(self) -> None:
        """Test accuracy drop greater than tolerance flags regression and warning badge."""
        # 0.95 -> 0.92 is -0.03, which is worse than -0.02 tolerance
        baseline = EvalMetrics(accuracy=0.95, latency_ms=400.0, cost_per_1k=0.0010)
        candidate = EvalMetrics(accuracy=0.92, latency_ms=380.0, cost_per_1k=0.0009)

        summary = compare_eval_results(
            baseline_model="gemini-3.8-flash",
            candidate_model="gemini-3.9-flash",
            baseline=baseline,
            candidate=candidate,
            accuracy_tolerance=0.02,
        )

        self.assertTrue(summary.has_regressions)
        self.assertIn("⚠️ **WARNING: Accuracy regressed**", summary.markdown_table)
        self.assertNotIn("✅ **Passed Quality Gate**", summary.markdown_table)
        self.assertIn("-3.00%", summary.markdown_table)

    def test_markdown_formatting_and_headers(self) -> None:
        """Test table structure, column headers, model names, and metric rows."""
        baseline = EvalMetrics(accuracy=0.80, latency_ms=300.0, cost_per_1k=0.0050)
        candidate = EvalMetrics(accuracy=0.80, latency_ms=300.0, cost_per_1k=0.0050)

        summary = compare_eval_results(
            baseline_model="base-v1",
            candidate_model="cand-v2",
            baseline=baseline,
            candidate=candidate,
        )

        self.assertFalse(summary.has_regressions)
        table = summary.markdown_table

        self.assertIn("### Model Evaluation Comparison: `cand-v2` vs `base-v1`", table)
        self.assertIn("| Metric | Baseline (`base-v1`) | Candidate (`cand-v2`) | Difference |", table)
        self.assertIn("| **Accuracy** | 80.00% | 80.00% | 0.00% |", table)
        self.assertIn("| **Latency (p50/avg)** | 300.0 ms | 300.0 ms | 0.0 ms |", table)
        self.assertIn("| **Cost / 1k tokens** | $0.0050 | $0.0050 | $0.0000 |", table)


if __name__ == "__main__":
    unittest.main()
