"""Stage 2/3 confirmation handshake: a "ja" after the detection question must proceed, not re-detect or re-ask."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.agent_bootstrap import register_agent_package  # noqa: E402

register_agent_package()

from google.adk.models.llm_request import LlmRequest  # noqa: E402
from google.genai import types as genai_types  # noqa: E402

from sgb_contract_agent.callbacks import (  # noqa: E402
    REVIEW_ITERATION_STATE_KEY,
    REVIEW_STAGE_STATE_KEY,
    STAGE_HANDSHAKE_KEY,
    _extract_chat_iteration,
    _is_affirmative,
    _resolve_review_stage,
    _stage_handshake,
    after_tool_callback,
    before_model_callback,
)


def _pdf(name: str) -> genai_types.Part:
    return genai_types.Part(
        inline_data=genai_types.Blob(data=b"%PDF-1.4\n%%EOF", mime_type="application/pdf", display_name=name)
    )


def _text(role: str, text: str) -> genai_types.Content:
    return genai_types.Content(role=role, parts=[genai_types.Part.from_text(text=text)])


async def _no_artifacts() -> list[str]:
    return []


def _ctx(state: dict, invocation_id: str) -> SimpleNamespace:
    return SimpleNamespace(state=state, invocation_id=invocation_id, list_artifacts=_no_artifacts)


class TestIsAffirmative(unittest.TestCase):
    def test_short_confirmations(self) -> None:
        for text in ("ja", "Ja, bitte.", "Passt", "yes", "Yes, go ahead", "korrekt", "OK", "genau so"):
            self.assertTrue(_is_affirmative(text), text)

    def test_not_confirmations(self) -> None:
        for text in ("nein", "No, this is Stage 1", "Ich habe eine Frage zur Haftung", ""):
            self.assertFalse(_is_affirmative(text), text)

    def test_qualified_confirmations_are_not_affirmative(self) -> None:
        """A message starting with 'ja' but qualified by 'aber', 'eigentlich', etc. must not be a plain confirmation."""
        for text in (
            "ja, aber das ist eigentlich Durchlauf 3",
            "yes, but I actually have a question",
            "ja, allerdings nicht dafür",
            "Ja doch, warte mal",
            "ok, aber halt",
        ):
            self.assertFalse(_is_affirmative(text), text)

    def test_extract_chat_iteration(self) -> None:
        self.assertEqual(_extract_chat_iteration("ja, aber das ist eigentlich Durchlauf 3"), 3)
        self.assertEqual(_extract_chat_iteration("bitte Iteration 2"), 2)
        self.assertEqual(_extract_chat_iteration("round 4"), 4)
        self.assertIsNone(_extract_chat_iteration("plain message without iteration number"))


class TestStageHandshake(unittest.TestCase):
    def test_first_detection_asks(self) -> None:
        state, confirmed = _stage_handshake(None, stage="2", invocation_id="i1", affirmative=False, new_documents=True)
        self.assertFalse(confirmed)
        self.assertEqual(state, {"stage": "2", "invocation": "i1", "confirmed": False})

    def test_affirmative_next_turn_confirms(self) -> None:
        prev = {"stage": "3", "invocation": "i1", "confirmed": False}
        state, confirmed = _stage_handshake(prev, stage="3", invocation_id="i2", affirmative=True, new_documents=False)
        self.assertTrue(confirmed)
        self.assertEqual(state, {"stage": "3", "invocation": "i2", "confirmed": True})

    def test_confirmation_holds_for_later_model_calls_in_same_invocation(self) -> None:
        prev = {"stage": "2", "invocation": "i2", "confirmed": True}
        _state, confirmed = _stage_handshake(prev, stage="2", invocation_id="i2", affirmative=True, new_documents=False)
        self.assertTrue(confirmed)

    def test_affirmative_in_same_invocation_as_question_does_not_confirm(self) -> None:
        prev = {"stage": "2", "invocation": "i1", "confirmed": False}
        _state, confirmed = _stage_handshake(prev, stage="2", invocation_id="i1", affirmative=True, new_documents=False)
        self.assertFalse(confirmed)

    def test_new_documents_reopen_the_question(self) -> None:
        prev = {"stage": "2", "invocation": "i1", "confirmed": False}
        _state, confirmed = _stage_handshake(prev, stage="2", invocation_id="i2", affirmative=True, new_documents=True)
        self.assertFalse(confirmed)

    def test_stage_change_resets(self) -> None:
        prev = {"stage": "2", "invocation": "i1", "confirmed": True}
        state, confirmed = _stage_handshake(prev, stage="3", invocation_id="i2", affirmative=True, new_documents=False)
        self.assertFalse(confirmed)
        self.assertEqual(state["stage"], "3")

    def test_stage1_has_no_handshake(self) -> None:
        state, confirmed = _stage_handshake(None, stage="1", invocation_id="i1", affirmative=True, new_documents=False)
        self.assertEqual((state, confirmed), ({}, False))

    def test_explicit_confirmed_skips_question(self) -> None:
        state, confirmed = _stage_handshake(
            None,
            stage="2",
            invocation_id="i1",
            affirmative=False,
            new_documents=True,
            explicit_confirmed=True,
        )
        self.assertTrue(confirmed)
        self.assertEqual(state, {"stage": "2", "invocation": "i1", "confirmed": True})


class TestStageContinuation(unittest.TestCase):
    def test_prior_stage3_without_new_documents_stays_stage3(self) -> None:
        stage, _ = _resolve_review_stage(
            has_contract_pdf=True,
            has_report_pdf=True,
            parsed_report_matched=True,
            prior_stage="3",
            new_documents=False,
        )
        self.assertEqual(stage, "3")

    def test_prior_stage2_without_new_documents_stays_stage2(self) -> None:
        """A Kommentierung PDF classifies as a contract; the "ja" turn must not fall back to Stage 1."""
        stage, _ = _resolve_review_stage(
            has_contract_pdf=True,
            has_report_pdf=False,
            parsed_report_matched=False,
            prior_stage="2",
            new_documents=False,
        )
        self.assertEqual(stage, "2")

    def test_prior_stage3_with_new_documents_is_redetected(self) -> None:
        stage, _ = _resolve_review_stage(
            has_contract_pdf=True,
            has_report_pdf=False,
            parsed_report_matched=False,
            prior_stage="3",
            new_documents=True,
        )
        self.assertEqual(stage, "1")

    def test_explicit_stage2_after_stage3_switches(self) -> None:
        stage, _ = _resolve_review_stage(
            has_contract_pdf=False,
            has_report_pdf=True,
            parsed_report_matched=False,
            user_explicit_stage2=True,
            prior_stage="3",
            new_documents=False,
        )
        self.assertEqual(stage, "2")


class TestHandshakeThroughCallback(unittest.IsolatedAsyncioTestCase):
    async def test_explicit_stage3_with_attachments_proceeds_immediately(self) -> None:
        state: dict = {}
        history = [
            genai_types.Content(role="user", parts=[genai_types.Part.from_text(text="BU: DT"), _pdf("Liefervertrag.pdf")]),
            _text("model", "Word report created: SGB_Internal_Stage1_X.docx"),
            _text("user", "Stage 3"),
        ]
        req = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i2"), req)
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "3")
        self.assertTrue(state[STAGE_HANDSHAKE_KEY]["confirmed"])
        instructions = req.config.system_instruction or ""
        self.assertIn("STAGE CONFIRMED: 3", instructions)
        self.assertNotIn("wait for confirmation", instructions)
        self.assertIn("fill_final_checklist_json", instructions)

    async def test_explicit_stage2_with_attachments_proceeds_immediately(self) -> None:
        state: dict = {}
        history = [
            genai_types.Content(
                role="user",
                parts=[genai_types.Part.from_text(text="Stage 2"), _pdf("Kommentierung_Los2.pdf")],
            ),
        ]
        req = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i1"), req)
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "2")
        self.assertTrue(state[STAGE_HANDSHAKE_KEY]["confirmed"])
        instructions = req.config.system_instruction or ""
        self.assertIn("STAGE CONFIRMED: 2", instructions)
        self.assertNotIn("wait for confirmation", instructions)
        self.assertIn("fill_internal_report_json", instructions)

    async def test_stage3_without_attachments_asks_then_ja_proceeds(self) -> None:
        state: dict = {}
        history = [
            _text("user", "Bitte erstelle jetzt die finale Checkliste."),
        ]
        await before_model_callback(_ctx(state, "i2"), LlmRequest(contents=list(history)))
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "3")
        self.assertFalse(state[STAGE_HANDSHAKE_KEY]["confirmed"])

        history += [_text("model", "Ich gehe von Stage 3 (finale Checkliste) aus. Passt das?"), _text("user", "Ja")]
        req = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i3"), req)
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "3")
        self.assertTrue(state[STAGE_HANDSHAKE_KEY]["confirmed"])
        instructions = req.config.system_instruction or ""
        self.assertIn("STAGE CONFIRMED: 3", instructions)
        self.assertNotIn("wait for confirmation", instructions)
        self.assertIn("fill_final_checklist_json", instructions)

    async def test_stage2_without_attachments_asks_then_ja_proceeds(self) -> None:
        state: dict = {}
        history = [
            _text("user", "Nachverhandlung"),
        ]
        await before_model_callback(_ctx(state, "i1"), LlmRequest(contents=list(history)))
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "2")
        self.assertFalse(state[STAGE_HANDSHAKE_KEY]["confirmed"])

        history += [_text("model", "Ich gehe von Stage 2, Durchlauf 1 aus. Passt das?"), _text("user", "passt")]
        req = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i2"), req)
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "2")
        self.assertTrue(state[STAGE_HANDSHAKE_KEY]["confirmed"])
        instructions = req.config.system_instruction or ""
        self.assertIn("STAGE CONFIRMED: 2", instructions)
        self.assertNotIn("wait for confirmation", instructions)
        self.assertIn("fill_internal_report_json", instructions)

    async def test_ge_reinjected_artifacts_are_not_new_documents(self) -> None:
        """Gemini Enterprise re-adds session artifacts on every model call; that must not reopen the question."""
        state: dict = {}
        artifact = _pdf("Verhandlungsprotokoll.pdf")

        async def artifacts() -> list[str]:
            return ["Verhandlungsprotokoll.pdf"]

        async def load(name: str) -> genai_types.Part:
            return artifact

        def ctx(inv: str) -> SimpleNamespace:
            return SimpleNamespace(state=state, invocation_id=inv, list_artifacts=artifacts, load_artifact=load)

        await before_model_callback(ctx("i1"), LlmRequest(contents=[_text("user", "Hier die Unterlage")]))
        self.assertFalse(state[STAGE_HANDSHAKE_KEY]["confirmed"])
        req = LlmRequest(
            contents=[
                _text("user", "Hier die Unterlage"),
                _text("model", "Ich gehe von Stage 2 aus. Passt das?"),
                _text("user", "ja"),
            ]
        )
        await before_model_callback(ctx("i2"), req)
        self.assertIn("STAGE CONFIRMED: 2", req.config.system_instruction or "")

    async def test_terminal_report_consumes_handshake_so_subsequent_chat_does_not_retrigger_stage3(self) -> None:
        """Issue 1 from Omar: Once report is generated, 'ok, danke' must not re-trigger STAGE CONFIRMED: 3."""
        state: dict = {}
        history = [
            genai_types.Content(role="user", parts=[genai_types.Part.from_text(text="BU: DT"), _pdf("Vertrag.pdf")]),
            _text("model", "Word report created: SGB_Internal_Stage1_X.docx"),
            _text("user", "Bitte erstelle jetzt die finale Checkliste."),
        ]
        # Turn 1: user requests final checklist with attachments in session -> Stage 3 confirmed immediately
        await before_model_callback(_ctx(state, "i2"), LlmRequest(contents=list(history)))
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "3")
        self.assertTrue(state[STAGE_HANDSHAKE_KEY]["confirmed"])

        # Tool execution finishes Stage 3 terminal report
        tool = SimpleNamespace(name="fill_final_checklist_json")
        tool_ctx = SimpleNamespace(state=state, invocation_id="i2")
        res = {"output": "Final checklist created: https://storage.googleapis.com/b/final.docx"}
        after_tool_callback(tool, {}, tool_ctx, res)

        # Handshake should be consumed
        self.assertIsNone(state.get(STAGE_HANDSHAKE_KEY))
        self.assertTrue(state.get("reports_generated"))

        # Subsequent user message: "ok, danke!"
        history += [
            _text("model", "Final checklist created at /tmp/final.docx"),
            _text("user", "ok, danke!"),
        ]
        req = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i4"), req)

        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "completed")
        instructions = req.config.system_instruction or ""
        self.assertIn("REVIEW COMPLETE", instructions)
        self.assertNotIn("STAGE CONFIRMED: 3", instructions)
        self.assertNotIn("call fill_final_checklist_json", instructions)
        self.assertIn("Do NOT call any report generation tool", instructions)

    async def test_terminal_report_consumes_handshake_so_subsequent_chat_does_not_retrigger_stage2(self) -> None:
        """Issue 1 from Omar (Stage 2): Once report is generated, 'ok, danke' must not re-trigger STAGE CONFIRMED: 2."""
        state: dict = {}
        history = [
            genai_types.Content(
                role="user",
                parts=[genai_types.Part.from_text(text="Nachverhandlung"), _pdf("Kommentierung.pdf")],
            ),
        ]
        # Turn 1: user attaches Kommentierung and indicates Nachverhandlung -> Stage 2 confirmed immediately
        await before_model_callback(_ctx(state, "i1"), LlmRequest(contents=list(history)))
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "2")
        self.assertTrue(state[STAGE_HANDSHAKE_KEY]["confirmed"])

        # Tool execution finishes Stage 2 terminal report
        tool = SimpleNamespace(name="fill_internal_report_json")
        tool_ctx = SimpleNamespace(state=state, invocation_id="i1")
        res = {"output": "Report created: https://storage.googleapis.com/b/report2.docx"}
        after_tool_callback(tool, {}, tool_ctx, res)

        self.assertIsNone(state.get(STAGE_HANDSHAKE_KEY))
        self.assertTrue(state.get("reports_generated"))

        # Subsequent user message: "vielen Dank!"
        history += [
            _text("model", "Stage 2 report created at /tmp/report2.docx"),
            _text("user", "vielen Dank!"),
        ]
        req = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i3"), req)

        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "completed")
        instructions = req.config.system_instruction or ""
        self.assertIn("REVIEW COMPLETE", instructions)
        self.assertNotIn("STAGE CONFIRMED: 2", instructions)
        self.assertNotIn("call fill_internal_report_json", instructions)
        self.assertIn("Do NOT call any report generation tool", instructions)

    async def test_stage3_no_exits_stage3_without_reasking(self) -> None:
        """Issue 2 from Omar: Saying 'no, I just have a question' must not stay trapped in Stage 3."""
        state: dict = {"reports_generated": True}
        history = [
            _text("user", "Bitte erstelle jetzt die finale Checkliste."),
        ]
        # Turn 1: user asked for finale Checkliste without attachments -> detected stage 3 (unconfirmed)
        await before_model_callback(_ctx(state, "i2"), LlmRequest(contents=list(history)))
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "3")
        self.assertFalse(state[STAGE_HANDSHAKE_KEY]["confirmed"])

        # Turn 2: user says "no, I actually just have a question about liability"
        history += [
            _text("model", "Ich gehe von Stage 3 (finale Checkliste) aus. Passt das?"),
            _text("user", "no, I actually just have a question about liability"),
        ]
        req = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i3"), req)

        # Stage 3 must not be sticky; user should exit to completed review Q&A
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "completed")
        self.assertFalse(state.get(STAGE_HANDSHAKE_KEY, {}).get("confirmed", False))
        instructions = req.config.system_instruction or ""
        self.assertIn("REVIEW COMPLETE", instructions)
        self.assertNotIn("STAGE DETECTED: 3", instructions)
        self.assertNotIn("wait for confirmation", instructions)

    async def test_qualified_reply_updates_iteration_instead_of_silently_dropping(self) -> None:
        """Issue 3 from Omar: 'ja, aber das ist eigentlich Durchlauf 3' should extract iteration 3."""
        state: dict = {}
        history = [
            genai_types.Content(
                role="user",
                parts=[genai_types.Part.from_text(text="Hier das Protokoll"), _pdf("Verhandlungsprotokoll.pdf")],
            ),
        ]
        # Turn 1: Stage 2 auto-detected (unconfirmed)
        await before_model_callback(_ctx(state, "i1"), LlmRequest(contents=list(history)))
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "2")
        self.assertFalse(state[STAGE_HANDSHAKE_KEY]["confirmed"])

        # Turn 2: user confirms with explicit iteration 3: "ja, aber das ist eigentlich Durchlauf 3"
        history += [
            _text("model", "Ich gehe von Stage 2, Durchlauf 1 aus. Passt das?"),
            _text("user", "ja, aber das ist eigentlich Durchlauf 3"),
        ]
        req = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i2"), req)
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "2")
        self.assertEqual(state[REVIEW_ITERATION_STATE_KEY], 3)
        self.assertTrue(state[STAGE_HANDSHAKE_KEY]["confirmed"])

    async def test_confirmed_stage3_survives_mid_turn_tool_call_when_reports_generated_is_true(self) -> None:
        """Confirmed Stage 3 turn must not drop to 'completed' mid-turn if model calls a helper tool before terminal tool."""
        state: dict = {"reports_generated": True}
        history = [
            genai_types.Content(role="user", parts=[genai_types.Part.from_text(text="BU: DT"), _pdf("Vertrag.pdf")]),
            _text("model", "Word report created: SGB_Internal_Stage1_X.docx"),
            _text("user", "Bitte erstelle jetzt die finale Checkliste."),
        ]
        # Turn 1 (i2), first model call: explicit Stage 3 with attachments -> confirmed immediately
        req1 = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i2"), req1)
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "3")
        self.assertTrue(state[STAGE_HANDSHAKE_KEY]["confirmed"])

        # Same Turn 1 (i2), second model call after non-terminal tool (e.g. load_business_unit_checklist):
        # Must remain Stage 3 confirmed and NOT drop to "completed".
        req2 = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i2"), req2)
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "3")
        self.assertTrue(state[STAGE_HANDSHAKE_KEY]["confirmed"])
        self.assertIn("STAGE CONFIRMED: 3", req2.config.system_instruction or "")

    async def test_ja_after_no_is_not_ignored(self) -> None:
        """After a 'no' exits Stage 3 to answer a question, a subsequent 'ja' confirms without getting ignored once."""
        state: dict = {"reports_generated": True}
        history = [
            _text("user", "Bitte erstelle jetzt die finale Checkliste."),
        ]
        await before_model_callback(_ctx(state, "i2"), LlmRequest(contents=list(history)))
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "3")
        self.assertFalse(state[STAGE_HANDSHAKE_KEY]["confirmed"])

        # User says "no, I have a question first"
        history += [
            _text("model", "Ich gehe von Stage 3 aus. Passt das?"),
            _text("user", "no, I actually just have a question about liability"),
        ]
        await before_model_callback(_ctx(state, "i3"), LlmRequest(contents=list(history)))
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "completed")

        # Next turn: user says "ja" to proceed with the final checklist after getting their answer
        history += [
            _text("model", "Liability is capped at 100%."),
            _text("user", "ja"),
        ]
        req = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i4"), req)
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "3")
        self.assertTrue(state[STAGE_HANDSHAKE_KEY]["confirmed"])
        self.assertIn("STAGE CONFIRMED: 3", req.config.system_instruction or "")

    async def test_qualified_ja_to_pending_stage2_does_not_get_stuck_in_completed(self) -> None:
        """A qualified 'ja' (without iteration number) to a pending Stage 2 question stays in Stage 2 and next 'ja' confirms."""
        state: dict = {"reports_generated": True}
        history = [
            genai_types.Content(
                role="user",
                parts=[genai_types.Part.from_text(text="Hier das Protokoll"), _pdf("Verhandlungsprotokoll.pdf")],
            ),
        ]
        await before_model_callback(_ctx(state, "i1"), LlmRequest(contents=list(history)))
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "2")
        self.assertFalse(state[STAGE_HANDSHAKE_KEY]["confirmed"])

        # User replies with a qualified "ja, aber bitte beachte Punkt 4.1" (not a plain confirmation, no iteration number)
        history += [
            _text("model", "Ich gehe von Stage 2, Durchlauf 1 aus. Passt das?"),
            _text("user", "ja, aber bitte beachte besonders Punkt 4.1"),
        ]
        req = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i2"), req)
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "2")
        self.assertFalse(state[STAGE_HANDSHAKE_KEY]["confirmed"])

        # Subsequent "ja" confirms immediately on the first try
        history += [
            _text("model", "Verstanden, ich beachte Punkt 4.1. Soll ich mit Stage 2 Durchlauf 1 starten?"),
            _text("user", "ja"),
        ]
        req2 = LlmRequest(contents=list(history))
        await before_model_callback(_ctx(state, "i3"), req2)
        self.assertEqual(state[REVIEW_STAGE_STATE_KEY], "2")
        self.assertTrue(state[STAGE_HANDSHAKE_KEY]["confirmed"])
        self.assertIn("STAGE CONFIRMED: 2", req2.config.system_instruction or "")


if __name__ == "__main__":
    unittest.main()

