"""The DOCX MCP acts as the signed-in user: the agent forwards the user's token (ADR-010 §10)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.agent_bootstrap import register_agent_package  # noqa: E402

register_agent_package()

from sgb_contract_agent import mcp_docx  # noqa: E402


class TestDelegatedHeaders(unittest.TestCase):
    def test_token_becomes_delegated_header(self):
        with patch.object(mcp_docx, "get_delegated_access_token", return_value="ya29.test-token") as get:
            headers = mcp_docx.delegated_auth_headers({"k": "v"}, "session-1")
        self.assertEqual(headers, {"X-Delegated-Authorization": "Bearer ya29.test-token"})
        get.assert_called_once_with({"k": "v"}, session_id="session-1")

    def test_no_token_no_header(self):
        with patch.object(mcp_docx, "get_delegated_access_token", return_value=None):
            self.assertEqual(mcp_docx.delegated_auth_headers({}), {})

    def test_session_id_of_reads_invocation_session(self):
        ctx = SimpleNamespace(_invocation_context=SimpleNamespace(session=SimpleNamespace(id="s-42")))
        self.assertEqual(mcp_docx.session_id_of(ctx), "s-42")
        self.assertIsNone(mcp_docx.session_id_of(SimpleNamespace()))

    def test_toolset_sends_the_user_token_on_every_call(self):
        toolset = mcp_docx.build_docx_mcp_toolset()
        provider = toolset._header_provider
        self.assertIsNotNone(provider)
        ctx = SimpleNamespace(state={}, _invocation_context=SimpleNamespace(session=SimpleNamespace(id="s-1")))
        with patch.object(mcp_docx, "get_delegated_access_token", return_value="ya29.test-token"):
            self.assertEqual(provider(ctx), {"X-Delegated-Authorization": "Bearer ya29.test-token"})


if __name__ == "__main__":
    unittest.main()
