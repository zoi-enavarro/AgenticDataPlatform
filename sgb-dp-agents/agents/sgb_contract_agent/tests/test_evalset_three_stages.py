"""Verify that the canonical ADK evalset covers Stage 1, Stage 2, and Stage 3 MCP report flows."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import unittest
from unittest.mock import MagicMock

from google.adk.models.llm_request import LlmRequest
from google.genai import types as genai_types

from sgb_contract_agent.callbacks import before_model_callback

AGENT_ROOT = Path(__file__).resolve().parent.parent
EVALSET_PATH = AGENT_ROOT / "tests" / "eval" / "sgb_contract_agent.evalset.json"


class TestEvalsetThreeStages(unittest.TestCase):
    def test_evalset_has_all_three_e_netz_stages_and_routes_to_mcp_tools(self) -> None:
        evalset = json.loads(EVALSET_PATH.read_text(encoding="utf-8"))
        cases = {c["eval_id"]: c for c in evalset.get("eval_cases", [])}
        self.assertEqual(
            list(cases.keys()),
            ["e_netz_dt_de_stage1", "e_netz_dt_de_stage2", "e_netz_dt_de_stage3"],
        )

        async def _check() -> None:
            for eval_id, expected_stage, expected_instr in (
                ("e_netz_dt_de_stage1", "1", "generate_contract_review_reports(reports_json)"),
                ("e_netz_dt_de_stage2", "2", "fill_internal_report_json"),
                ("e_netz_dt_de_stage3", "3", "fill_final_checklist_json"),
            ):
                case = cases[eval_id]
                turn = case["conversation"][0]
                state = dict(case["session_input"]["state"])
                ctx = MagicMock()
                ctx.state = state
                ctx.invocation_id = turn["invocation_id"]

                async def _empty_artifacts() -> list[str]:
                    return []

                ctx.list_artifacts = _empty_artifacts
                parts = [
                    genai_types.Part.from_text(text=p["text"])
                    for p in turn["user_content"]["parts"]
                ]
                req = LlmRequest(contents=[genai_types.Content(role="user", parts=parts)])
                resp = await before_model_callback(ctx, req)
                self.assertIsNone(resp, f"{eval_id} unexpectedly short-circuited before model call")
                self.assertEqual(state.get("review_stage"), expected_stage)
                sys_instr = req.config.system_instruction if req.config else ""
                self.assertIn(expected_instr, sys_instr)
                if expected_stage in ("2", "3"):
                    self.assertTrue(state.get("stage_handshake", {}).get("confirmed"))
                    self.assertIn(f"STAGE CONFIRMED: {expected_stage}", sys_instr)

        asyncio.run(_check())


if __name__ == "__main__":
    unittest.main()
