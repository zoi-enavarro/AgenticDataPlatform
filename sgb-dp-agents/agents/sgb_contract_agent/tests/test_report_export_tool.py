"""generate_contract_review_reports forwards to the DOCX MCP over HTTP.

Rendering behaviour itself is tested in sgb-dp-mcp
(tests/test_contract_review_reports*.py)."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.agent_bootstrap import register_agent_package  # noqa: E402

register_agent_package()

from sgb_contract_agent.tools import report_export_tool  # noqa: E402

_URL = "https://sgb-docx-templater-mcp-abc-ew.a.run.app/mcp"
_CTX = SimpleNamespace(state={})


class _FakeSession:
    calls: list[tuple[str, dict]] = []
    result = None

    def __init__(self, read, write):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def initialize(self):
        pass

    async def call_tool(self, name, arguments, read_timeout_seconds=None):
        _FakeSession.calls.append((name, arguments))
        return _FakeSession.result


@asynccontextmanager
async def _fake_client(url, **kwargs):
    _fake_client.kwargs = {"url": url, **kwargs}
    yield (None, None, lambda: None)


def _result(text: str, is_error: bool = False):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], isError=is_error)


class TestForwarder(unittest.TestCase):
    def setUp(self):
        _FakeSession.calls = []
        self.env = patch.dict(os.environ, {"DOCX_MCP_URL": _URL})
        self.env.start()
        self.addCleanup(self.env.stop)
        for target, value in (
            ("streamablehttp_client", _fake_client),
            ("ClientSession", _FakeSession),
            ("docx_mcp_headers", lambda url: {"Authorization": "Bearer t"}),
            ("delegated_auth_headers", lambda state, session_id=None: {"X-Delegated-Authorization": "Bearer ya29.test-token"}),
        ):
            p = patch.object(report_export_tool, target, value)
            p.start()
            self.addCleanup(p.stop)

    def test_returns_mcp_text_unchanged(self):
        _FakeSession.result = _result("[📄 Download Customer Word Report (a.docx)](https://x)\n\n**1 green / 0 red (1 items)**")
        out = asyncio.run(report_export_tool.generate_contract_review_reports('{"section_a": []}', tool_context=_CTX))
        self.assertEqual(out, _FakeSession.result.content[0].text)
        self.assertEqual(_FakeSession.calls, [("generate_contract_review_reports_json", {"reports_json": '{"section_a": []}'})])
        self.assertEqual(_fake_client.kwargs["url"], _URL)
        self.assertEqual(
            _fake_client.kwargs["headers"],
            {"Authorization": "Bearer t", "X-Delegated-Authorization": "Bearer ya29.test-token"},
        )

    def test_alias_forwards_too(self):
        _FakeSession.result = _result("ok")
        self.assertEqual(asyncio.run(report_export_tool.generate_review_reports("{}", tool_context=_CTX)), "ok")

    def test_tool_error_is_labelled(self):
        _FakeSession.result = _result("boom", is_error=True)
        out = asyncio.run(report_export_tool.generate_contract_review_reports("{}", tool_context=_CTX))
        self.assertEqual(out, "Error: DOCX MCP tool generate_contract_review_reports_json failed: boom")

    def test_connection_failure_names_the_real_cause(self):
        @asynccontextmanager
        async def _failing_client(url, **kwargs):
            raise ExceptionGroup("tg", [ConnectionError("403 Forbidden")])
            yield

        with patch.object(report_export_tool, "streamablehttp_client", _failing_client):
            out = asyncio.run(report_export_tool.generate_contract_review_reports("{}", tool_context=_CTX))
        self.assertIn("could not reach the DOCX report service at sgb-docx-templater-mcp-abc-ew.a.run.app", out)
        self.assertIn("ConnectionError: 403 Forbidden", out)
        self.assertIn("not a storage or permission problem", out)

    def test_blocked_payload_never_reaches_the_mcp(self):
        payload = json.dumps({"section_a": [{"nr": "1.1", "status": "🔴", "freigabe": ""}], "section_b": []})
        ctx = SimpleNamespace(state={"loaded_bu": "DT"})
        out = asyncio.run(report_export_tool.generate_contract_review_reports(payload, tool_context=ctx))
        self.assertTrue(out.startswith("Error: export blocked"))
        self.assertEqual(_FakeSession.calls, [])

    def test_gate_reads_bu_from_state(self):
        captured = {}

        def _fake_gate(reports_json, bu_code):
            captured["bu"] = bu_code
            return None

        _FakeSession.result = _result("ok")
        with patch.object(report_export_tool, "check_stage1_reports", _fake_gate):
            asyncio.run(report_export_tool.generate_contract_review_reports("{}", tool_context=SimpleNamespace(state={"loaded_bu": "LPT"})))
        self.assertEqual(captured["bu"], "LPT")

    def test_missing_user_token_fails_closed(self):
        with patch.object(report_export_tool, "delegated_auth_headers", lambda state, session_id=None: {}):
            out = asyncio.run(report_export_tool.generate_contract_review_reports("{}", tool_context=_CTX))
        self.assertEqual(out, report_export_tool.AUTH_REQUIRED_MESSAGE)
        self.assertEqual(_FakeSession.calls, [])

    def test_no_tool_context_fails_closed(self):
        out = asyncio.run(report_export_tool.generate_contract_review_reports("{}"))
        self.assertEqual(out, report_export_tool.AUTH_REQUIRED_MESSAGE)


if __name__ == "__main__":
    unittest.main()
