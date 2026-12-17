"""Evaluation Benchmark Comparator for Model Upgrade Validation."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class EvalMetrics:
    accuracy: float
    latency_ms: float
    cost_per_1k: float


@dataclass
class EvalSummary:
    has_regressions: bool
    markdown_table: str




def compare_eval_results(
    baseline_model: str,
    candidate_model: str,
    baseline: EvalMetrics,
    candidate: EvalMetrics,
    accuracy_tolerance: float = 0.02,
) -> EvalSummary:
    """
    Compare evaluation metrics between a baseline and candidate model.

    Computes differences:
    - acc_diff = candidate.accuracy - baseline.accuracy
    - lat_diff = candidate.latency_ms - baseline.latency_ms
    - cost_diff = candidate.cost_per_1k - baseline.cost_per_1k

    Flags regression if acc_diff < -accuracy_tolerance.
    Generates a GitHub-flavored markdown summary table with quality gate status badge.
    """
    acc_diff = candidate.accuracy - baseline.accuracy
    lat_diff = candidate.latency_ms - baseline.latency_ms
    cost_diff = candidate.cost_per_1k - baseline.cost_per_1k

    # Regressed if accuracy dropped beyond tolerance
    has_regressions = acc_diff < -accuracy_tolerance

    status_badge = (
        "⚠️ **WARNING: Accuracy regressed**"
        if has_regressions
        else "✅ **Passed Quality Gate**"
    )

    acc_diff_str = f"{acc_diff:+.2%}" if acc_diff != 0 else "0.00%"
    lat_diff_str = f"{lat_diff:+.1f} ms" if lat_diff != 0 else "0.0 ms"
    if cost_diff > 0:
        cost_diff_str = f"+${cost_diff:.4f}"
    elif cost_diff < 0:
        cost_diff_str = f"-${abs(cost_diff):.4f}"
    else:
        cost_diff_str = "$0.0000"

    markdown_lines = [
        f"### Model Evaluation Comparison: `{candidate_model}` vs `{baseline_model}`",
        "",
        f"**Status**: {status_badge}",
        "",
        "| Metric | Baseline (`" + baseline_model + "`) | Candidate (`" + candidate_model + "`) | Difference |",
        "| --- | --- | --- | --- |",
        f"| **Accuracy** | {baseline.accuracy:.2%} | {candidate.accuracy:.2%} | {acc_diff_str} |",
        f"| **Latency (p50/avg)** | {baseline.latency_ms:.1f} ms | {candidate.latency_ms:.1f} ms | {lat_diff_str} |",
        f"| **Cost / 1k tokens** | ${baseline.cost_per_1k:.4f} | ${candidate.cost_per_1k:.4f} | {cost_diff_str} |",
    ]

    return EvalSummary(
        has_regressions=has_regressions,
        markdown_table="\n".join(markdown_lines),
    )
