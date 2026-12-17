"""Unit tests for Stage-2 iteration resolution in callbacks.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.agent_bootstrap import register_agent_package  # noqa: E402

register_agent_package()

from sgb_contract_agent.callbacks import (  # noqa: E402
    _extract_parsed_iteration,
    _resolve_review_iteration,
    _resolve_review_stage,
)


class TestExtractParsedIteration(unittest.TestCase):
    def test_extracts_iteration_line(self) -> None:
        markdown = "Detected BU: LPT\nIteration: 3\n\n[Section A]"
        self.assertEqual(_extract_parsed_iteration(markdown), 3)

    def test_returns_none_when_absent(self) -> None:
        markdown = "Detected BU: LPT\n\n[Section A]"
        self.assertIsNone(_extract_parsed_iteration(markdown))


class TestResolveReviewIteration(unittest.TestCase):
    def test_stage_1_has_no_iteration(self) -> None:
        result = _resolve_review_iteration(stage="1", parsed_iteration=None, prior_iteration=None)
        self.assertIsNone(result)

    def test_first_stage2_run_defaults_to_1(self) -> None:
        result = _resolve_review_iteration(stage="2", parsed_iteration=None, prior_iteration=None)
        self.assertEqual(result, 1)

    def test_parsed_iteration_takes_precedence_over_session_counter(self) -> None:
        result = _resolve_review_iteration(stage="2", parsed_iteration=2, prior_iteration=5)
        self.assertEqual(result, 3)

    def test_stays_pinned_at_session_counter_when_no_new_document_marker(self) -> None:
        result = _resolve_review_iteration(stage="2", parsed_iteration=None, prior_iteration=1)
        self.assertEqual(result, 1)

    def test_stays_pinned_across_repeated_callback_invocations_within_one_turn(self) -> None:
        """Regression guard: before_model_callback fires once per internal model
        call within a single user turn (e.g. load_bu -> fill_internal_report_json
        -> final text response). With no new report parsed in between, repeated
        invocations must not drift the iteration upward."""
        iteration: int | None = 1
        for _ in range(5):
            iteration = _resolve_review_iteration(
                stage="2", parsed_iteration=None, prior_iteration=iteration
            )
            self.assertEqual(iteration, 1)


class TestResolveReviewStage(unittest.TestCase):
    def test_report_evidence_wins_over_attached_contract_pdf(self) -> None:
        """Iterative Stage-2 re-run: previous report .docx + new contract PDF
        uploaded together must resolve to Stage 2, not Stage 1."""
        stage, _detail = _resolve_review_stage(
            has_contract_pdf=True,
            has_report_pdf=False,
            parsed_report_matched=True,
            user_explicit_stage2=False,
            user_selected_bu=False,
            has_source_documents=False,
            prior_stage=None,
        )
        self.assertEqual(stage, "2")

    def test_contract_pdf_only_still_resolves_to_stage_1(self) -> None:
        """No report evidence at all: a contract PDF alone must still mean
        Stage 1 (regression guard for the opposite direction)."""
        stage, _detail = _resolve_review_stage(
            has_contract_pdf=True,
            has_report_pdf=False,
            parsed_report_matched=False,
            user_explicit_stage2=False,
            user_selected_bu=False,
            has_source_documents=False,
            prior_stage=None,
        )
        self.assertEqual(stage, "1")


if __name__ == "__main__":
    unittest.main()
