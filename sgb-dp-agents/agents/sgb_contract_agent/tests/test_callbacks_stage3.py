"""Unit tests for Stage-3 (final closing checklist) detection in callbacks.py."""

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
    _resolve_review_stage,
    _user_explicit_stage3,
)


class TestUserExplicitStage3(unittest.TestCase):
    def test_detects_german_trigger_phrase(self) -> None:
        self.assertTrue(_user_explicit_stage3("Bitte erstelle jetzt die finale Checkliste."))

    def test_detects_english_trigger_phrase(self) -> None:
        self.assertTrue(_user_explicit_stage3("Please generate the final checklist now."))

    def test_does_not_fire_on_unrelated_text(self) -> None:
        self.assertFalse(_user_explicit_stage3("Here is the updated contract, please review it."))


class TestResolveReviewStageStage3(unittest.TestCase):
    def test_explicit_stage3_hint_wins(self) -> None:
        stage, _detail = _resolve_review_stage(
            has_contract_pdf=False,
            has_report_pdf=False,
            parsed_report_matched=False,
            user_explicit_stage2=False,
            user_selected_bu=False,
            has_source_documents=False,
            prior_stage=None,
            user_explicit_stage3=True,
        )
        self.assertEqual(stage, "3")

    def test_explicit_stage3_hint_overrides_stage2_evidence(self) -> None:
        """Regression guard: a prior internal report is present in the same
        turn (parsed_report_matched=True would normally mean Stage 2), but the
        user explicitly asked for the final checklist -- Stage 3 must win."""
        stage, _detail = _resolve_review_stage(
            has_contract_pdf=False,
            has_report_pdf=True,
            parsed_report_matched=True,
            user_explicit_stage2=False,
            user_selected_bu=False,
            has_source_documents=False,
            prior_stage=None,
            user_explicit_stage3=True,
        )
        self.assertEqual(stage, "3")

    def test_no_stage3_hint_falls_through_to_existing_stage2_detection(self) -> None:
        """Regression guard for the opposite direction: without an explicit
        Stage-3 hint, a parsed report must still resolve to Stage 2 as before."""
        stage, _detail = _resolve_review_stage(
            has_contract_pdf=False,
            has_report_pdf=False,
            parsed_report_matched=True,
            user_explicit_stage2=False,
            user_selected_bu=False,
            has_source_documents=False,
            prior_stage=None,
            user_explicit_stage3=False,
        )
        self.assertEqual(stage, "2")

    def test_no_hints_at_all_falls_through_to_unclear(self) -> None:
        stage, _detail = _resolve_review_stage(
            has_contract_pdf=False,
            has_report_pdf=False,
            parsed_report_matched=False,
            user_explicit_stage2=False,
            user_selected_bu=False,
            has_source_documents=False,
            prior_stage=None,
            user_explicit_stage3=False,
        )
        self.assertEqual(stage, "unclear")


class TestLatestUserChatText(unittest.TestCase):
    def test_latest_user_chat_text_ignores_parsed_docx_and_prior_turns(self) -> None:
        from google.adk.models.llm_request import LlmRequest
        from google.genai import types as genai_types
        from sgb_contract_agent.callbacks import _latest_user_chat_text, _user_explicit_stage3

        req = LlmRequest(
            contents=[
                genai_types.Content(role="user", parts=[genai_types.Part.from_text(text="Previous turn requested final checklist (Stage 3)")]),
                genai_types.Content(role="model", parts=[genai_types.Part.from_text(text="Understood.")]),
                genai_types.Content(
                    role="user",
                    parts=[
                        genai_types.Part.from_text(text="Stage 1, BU: DT, LAW: DE"),
                        genai_types.Part.from_text(text="[Deterministically parsed from uploaded SGB internal report] Section A — Final Checklist"),
                    ],
                ),
            ]
        )
        latest_text = _latest_user_chat_text(req)
        self.assertEqual(latest_text, "Stage 1, BU: DT, LAW: DE")
        self.assertFalse(_user_explicit_stage3(latest_text))

    def test_explicit_stage1_overrides_stage3(self) -> None:
        from sgb_contract_agent.callbacks import _resolve_review_stage

        stage, detail = _resolve_review_stage(
            has_contract_pdf=True,
            has_report_pdf=False,
            parsed_report_matched=False,
            user_explicit_stage1=True,
            user_explicit_stage2=False,
            user_selected_bu=True,
            has_source_documents=True,
            prior_stage=None,
            user_explicit_stage3=False,
        )
        self.assertEqual(stage, "1")


if __name__ == "__main__":
    unittest.main()
