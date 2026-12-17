"""A finished report ends the turn with the report tool's own output.

Regression for 2026-09-29/30: after a successful report the model re-called
the tool every ~18-30s (Stage 1 and Stage 2) or replied with commentary about
another attachment instead of the download links."""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock

from google.adk.models.llm_request import LlmRequest
from google.genai import types as genai_types

from sgb_contract_agent import callbacks

_COMBINED = (
    "[📄 Kundenbericht herunterladen (SGB_Report_Stage1_X.docx)](https://storage.googleapis.com/b/r.docx?s=1)\n"
    "[📥 Internen Prüfbericht herunterladen (SGB_Internal_Stage1_X.docx)](https://storage.googleapis.com/b/i.docx?s=1)\n\n"
    "**13 grün / 9 rot (22 Punkte)**"
)


def _tool(name: str) -> MagicMock:
    t = MagicMock()
    t.name = name
    return t


def _ctx(state: dict, invocation_id: str) -> MagicMock:
    ctx = MagicMock()
    ctx.state = state
    ctx.invocation_id = invocation_id
    ctx.list_artifacts = AsyncMock(return_value=[])
    return ctx


def _mcp(text: str) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": False}


def _after(state: dict, name: str, response, invocation_id: str = "inv-1") -> None:
    callbacks.after_tool_callback(_tool(name), {}, _ctx(state, invocation_id), response)


def _before_model(state: dict, invocation_id: str = "inv-1"):
    request = LlmRequest(
        contents=[genai_types.Content(role="user", parts=[genai_types.Part.from_text(text="weiter")])]
    )
    return asyncio.run(callbacks.before_model_callback(_ctx(state, invocation_id), request))


def _reply_text(response) -> str:
    return "".join(p.text for p in response.content.parts if p.text)


class TestReportEndsTheTurn(unittest.TestCase):
    def test_stage1_combined_report_is_the_reply(self) -> None:
        state: dict = {}
        _after(state, "generate_contract_review_reports", {"result": _COMBINED})
        response = _before_model(state)
        self.assertIsNotNone(response)
        self.assertEqual(_reply_text(response), _COMBINED)
        self.assertFalse(any(p.function_call for p in response.content.parts))

    def test_stage1_fallback_replies_with_both_mcp_reports(self) -> None:
        state: dict = {}
        _after(state, "fill_docx_json", _mcp("Successfully generated report.\n\n[📄 Kundenbericht herunterladen (c.docx)](https://s/c.docx)"))
        self.assertIsNone(_before_model(state), "customer report alone must not end the turn")
        _after(state, "fill_internal_report_json", _mcp("Successfully generated internal report.\n\n[📥 Internen Prüfbericht herunterladen (i.docx)](https://s/i.docx)"))
        reply = _reply_text(_before_model(state))
        self.assertIn("(https://s/c.docx)", reply)
        self.assertIn("(https://s/i.docx)", reply)
        self.assertNotIn("Successfully generated", reply)

    def test_stage2_negotiation_report_is_the_reply(self) -> None:
        state: dict = {}
        text = (
            "Successfully generated internal report.\n\n[📥 Internen Prüfbericht herunterladen (s2.docx)](https://s/s2.docx)\n\n"
            "**19 grün / 3 rot (22 Punkte)**\n\nVerhandlungsergebnis:\n\n- 4 Punkte gelöst (1.1, 1.2, 1.3, 1.9)"
        )
        _after(state, "fill_internal_report_json", _mcp(text))
        reply = _reply_text(_before_model(state))
        self.assertTrue(reply.startswith("[📥 Internen Prüfbericht herunterladen"))
        self.assertIn("Verhandlungsergebnis", reply)

    def test_drafts_and_errors_do_not_end_the_turn(self) -> None:
        state: dict = {}
        _after(state, "fill_internal_report_json", _mcp("Section A written. draft_path: /tmp/x_draft.docx\nNext: call fill_internal_report_section_b_json"))
        _after(state, "fill_internal_report_json", _mcp("Error: Stage 2 status flip(s) missing valid change_evidence"))
        _after(state, "generate_contract_review_reports", {"result": "Error generating reports: 403 POST https://storage.googleapis.com/upload"})
        _after(state, "generate_contract_review_reports", {"result": "Error: export blocked — fix section_a\n\nMissing Nr.: 1.1"})
        self.assertIsNone(_before_model(state))

    def test_next_turn_runs_normally(self) -> None:
        state: dict = {}
        _after(state, "generate_contract_review_reports", {"result": _COMBINED})
        self.assertIsNone(_before_model(state, "inv-2"))

    def test_local_run_without_bucket_counts_as_finished(self) -> None:
        state: dict = {}
        _after(state, "generate_contract_review_reports", {"result": "Word report created: C:\\x\\SGB_Report.docx\nInternal report created: C:\\x\\SGB_Internal.docx"})
        self.assertIsNotNone(_before_model(state))


if __name__ == "__main__":
    unittest.main()
