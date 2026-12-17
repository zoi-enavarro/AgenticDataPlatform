"""Unit tests for artifact event registration in callbacks.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.agent_bootstrap import register_agent_package  # noqa: E402

register_agent_package()

from sgb_contract_agent.callbacks import NO_PDF_REPLY_DE, after_tool_callback  # noqa: E402
from sgb_contract_agent.state_keys import LOADED_BU_STATE_KEY  # noqa: E402


class TestCallbacksArtifactEvents(unittest.TestCase):
    def test_after_tool_callback_registers_artifact_events(self) -> None:
        tool_mock = MagicMock()
        tool_mock.name = "generate_review_reports"

        tool_context = MagicMock()
        tool_context.state = {}
        
        tool_response = (
            "[📄 Download Customer Word Report (SGB_Report_Stage1.docx)](https://storage.googleapis.com/b/SGB_Report_Stage1.docx?t=1)\n"
            "[📥 Download Internal Legal Report (SGB_Internal_Stage1.docx)](https://storage.googleapis.com/b/SGB_Internal_Stage1.docx?t=1)\n\n"
            "**11 green / 11 red (22 items)**"
        )

        result = after_tool_callback(
            tool=tool_mock,
            args={},
            tool_context=tool_context,
            tool_response=tool_response,
        )
        self.assertIsNone(result)
        self.assertIn("reports_generated", tool_context.state)
        self.assertTrue(tool_context.state["reports_generated"])


class TestLoadedBuState(unittest.TestCase):
    def _run(self, args, response):
        ctx = SimpleNamespace(state={}, invocation_id="inv-1")
        tool = SimpleNamespace(name="load_business_unit_checklist")
        after_tool_callback(tool, args, ctx, {"result": response})
        return ctx.state

    def test_successful_load_records_bu(self):
        state = self._run({"bu_name": "DT"}, "## BU: SGB Distribution Transformers\n**Country / Law:** DE")
        self.assertEqual(state.get(LOADED_BU_STATE_KEY), "DT")

    def test_picker_does_not_record_bu(self):
        state = self._run({"bu_name": "XYZ"}, "## BU selection required - 'XYZ' is not a registered BU code")
        self.assertNotIn(LOADED_BU_STATE_KEY, state)

    def test_placeholder_does_not_record_bu(self):
        state = self._run({"bu_name": "PT"}, "## BU: Power Transformers\n**Status: CHECKLIST PLACEHOLDER** - source file not yet provided.")
        self.assertNotIn(LOADED_BU_STATE_KEY, state)


class TestStage1WithoutPdfCallback(unittest.IsolatedAsyncioTestCase):
    async def test_stage1_without_pdf_instructs_only_bu_load_first(self) -> None:
        from google.adk.models.llm_request import LlmRequest
        from google.genai import types as genai_types
        from sgb_contract_agent.callbacks import before_model_callback

        ctx = SimpleNamespace(
            state={"review_stage": "1"},
            invocation_id="inv-1",
            list_artifacts=lambda: self._empty_list(),
        )
        req = LlmRequest(
            contents=[
                genai_types.Content(
                    role="user",
                    parts=[
                        genai_types.Part.from_text(
                            text="Erstprüfung (Stage 1): Bitte prüfe den beigefügten Vertrag für die BU: DT."
                        )
                    ],
                )
            ]
        )
        res = await before_model_callback(ctx, req)
        self.assertIsNone(res)
        sys_inst = req.config.system_instruction or ""
        self.assertIn("Call ONLY load_business_unit_checklist", sys_inst)
        self.assertIn("Do NOT call load_memory", sys_inst)

    async def test_stage1_without_pdf_returns_confirmation_after_bu_loaded(self) -> None:
        from google.adk.models.llm_request import LlmRequest
        from google.genai import types as genai_types
        from sgb_contract_agent.callbacks import before_model_callback

        ctx = SimpleNamespace(
            state={"review_stage": "1", LOADED_BU_STATE_KEY: "DT"},
            invocation_id="inv-1",
            list_artifacts=lambda: self._empty_list(),
        )
        req = LlmRequest(
            contents=[
                genai_types.Content(
                    role="user",
                    parts=[
                        genai_types.Part.from_text(
                            text="Erstprüfung (Stage 1): Bitte prüfe den beigefügten Vertrag für die BU: DT."
                        )
                    ],
                ),
                genai_types.Content(
                    role="model",
                    parts=[
                        genai_types.Part.from_function_call(
                            name="load_business_unit_checklist", args={"bu_name": "DT"}
                        )
                    ],
                ),
                genai_types.Content(
                    role="user",
                    parts=[
                        genai_types.Part.from_function_response(
                            name="load_business_unit_checklist",
                            response={"result": "## BU: SGB Distribution Transformers"},
                        )
                    ],
                ),
            ]
        )
        res = await before_model_callback(ctx, req)
        self.assertIsNotNone(res)
        text = res.content.parts[0].text
        self.assertEqual(text, NO_PDF_REPLY_DE.format(bu="DT", law="DE"))
        self.assertNotIn("beigefügten Vertrag", text)

    async def test_no_pdf_reply_english_and_law_from_registry(self) -> None:
        from google.adk.models.llm_request import LlmRequest
        from google.genai import types as genai_types
        from sgb_contract_agent.callbacks import NO_PDF_REPLY_EN, before_model_callback

        for bu, law in (("LPT", "EN"), ("PT", "DE")):
            ctx = SimpleNamespace(
                state={"review_stage": "1", LOADED_BU_STATE_KEY: bu},
                invocation_id="inv-1",
                list_artifacts=lambda: self._empty_list(),
            )
            req = LlmRequest(
                contents=[
                    genai_types.Content(
                        role="user",
                        parts=[genai_types.Part.from_text(text=f"Initial review (Stage 1) for BU: {bu}")],
                    )
                ]
            )
            res = await before_model_callback(ctx, req)
            self.assertEqual(res.content.parts[0].text, NO_PDF_REPLY_EN.format(bu=bu, law=law))

    @staticmethod
    async def _empty_list() -> list[str]:
        return []


if __name__ == "__main__":
    unittest.main()

