"""Uploads run as the calling user (X-Delegated-Authorization), never as the runtime SA (ADR-010 §10)."""

from __future__ import annotations

import ast
import asyncio
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sgb_mcp_core.auth import AuthenticationRequiredError

from docx_templater_mcp import server, storage

_SERVER = Path(server.__file__).read_text(encoding="utf-8")


def _ctx(headers):
    return SimpleNamespace(request_context=SimpleNamespace(request=SimpleNamespace(headers=headers)))


class TestDelegatedStorage(unittest.TestCase):
    def test_missing_user_token_fails_closed(self):
        with self.assertRaises(AuthenticationRequiredError):
            storage.delegated_storage("bucket", {})
        with self.assertRaises(AuthenticationRequiredError):
            storage.delegated_storage("bucket", None)

    def test_user_token_builds_user_credentials(self):
        with patch.object(storage.storage, "Client") as client:
            storage.delegated_storage("bucket", {"X-Delegated-Authorization": "Bearer ya29.test-token"})
        creds = client.call_args.kwargs["credentials"]
        self.assertEqual(creds.token, "ya29.test-token")

    def test_report_storage_uses_bound_request_headers(self):
        server._bind_request(_ctx({"x-delegated-authorization": "Bearer ya29.test-token"}))
        with patch.object(storage.storage, "Client") as client:
            server._report_storage()
        self.assertEqual(client.call_args.kwargs["credentials"].token, "ya29.test-token")

    def test_bind_request_without_http_request_keeps_headers(self):
        server._bind_request(_ctx({"x-delegated-authorization": "Bearer ya29.test-token"}))
        server._bind_request(None)
        self.assertEqual(server._REQUEST_HEADERS.get()["x-delegated-authorization"], "Bearer ya29.test-token")


class TestNoAmbientStorage(unittest.TestCase):
    def test_server_never_builds_storage_from_ambient_credentials(self):
        self.assertNotIn("GCSStorage(BUCKET_NAME)", _SERVER)
        self.assertNotIn("generate_signed_url(", _SERVER)
        self.assertFalse(hasattr(storage.GCSStorage, "generate_signed_url"))

    def test_every_tool_binds_its_request(self):
        tree = ast.parse(_SERVER)
        for fn in [n for n in tree.body if isinstance(n, ast.FunctionDef)]:
            if not any("mcp.tool" in ast.unparse(d) for d in fn.decorator_list):
                continue
            self.assertIn("ctx", [a.arg for a in fn.args.args], fn.name)
            body = fn.body[1:] if isinstance(fn.body[0], ast.Expr) and isinstance(getattr(fn.body[0], "value", None), ast.Constant) else fn.body
            self.assertEqual(ast.unparse(body[0]), "_bind_request(ctx)", fn.name)

    def test_ctx_is_not_part_of_any_tool_schema(self):
        tools = asyncio.run(server.mcp.list_tools())
        for tool in tools:
            self.assertNotIn("ctx", tool.inputSchema.get("properties", {}), tool.name)


if __name__ == "__main__":
    unittest.main()
