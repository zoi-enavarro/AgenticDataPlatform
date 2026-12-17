# tests/test_mcp_docx.py
from __future__ import annotations
import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from sgb_contract_agent import mcp_docx
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams


class TestCloudRunAudience(unittest.TestCase):
    def test_extracts_scheme_and_host_only(self):
        self.assertEqual(
            mcp_docx._cloud_run_audience("https://docx-mcp-abc123-ew.a.run.app/mcp"),
            "https://docx-mcp-abc123-ew.a.run.app",
        )

    def test_no_path_is_unchanged(self):
        self.assertEqual(
            mcp_docx._cloud_run_audience("https://docx-mcp-abc123-ew.a.run.app"),
            "https://docx-mcp-abc123-ew.a.run.app",
        )


class TestGoogleIdTokenAuth(unittest.TestCase):
    def test_attaches_bearer_header_fetching_token_once_within_ttl(self):
        with patch.object(mcp_docx.id_token, "fetch_id_token", return_value="fake-token") as fetch:
            auth = mcp_docx._GoogleIdTokenAuth("https://example.run.app")
            request = MagicMock()
            request.headers = {}
            list(auth.auth_flow(request))
            list(auth.auth_flow(request))  # second call within TTL: no refetch
            self.assertEqual(request.headers["Authorization"], "Bearer fake-token")
            fetch.assert_called_once_with(mcp_docx.id_token.fetch_id_token.call_args[0][0], "https://example.run.app")

    def test_refreshes_after_ttl_expires(self):
        with patch.object(mcp_docx.id_token, "fetch_id_token", side_effect=["token-1", "token-2"]) as fetch, \
             patch.object(mcp_docx.time, "monotonic", side_effect=[0.0, 0.0, 5000.0, 5000.0]):
            auth = mcp_docx._GoogleIdTokenAuth("https://example.run.app", refresh_seconds=3000.0)
            request = MagicMock()
            request.headers = {}
            list(auth.auth_flow(request))
            self.assertEqual(request.headers["Authorization"], "Bearer token-1")
            list(auth.auth_flow(request))
            self.assertEqual(request.headers["Authorization"], "Bearer token-2")
            self.assertEqual(fetch.call_count, 2)


class TestAuthenticatedHttpxClientFactory(unittest.TestCase):
    def test_factory_builds_client_with_google_id_token_auth(self):
        factory = mcp_docx._authenticated_httpx_client_factory("https://example.run.app")
        client = factory(headers={"X-Test": "1"}, timeout=None, auth=None)
        try:
            self.assertIsInstance(client.auth, mcp_docx._GoogleIdTokenAuth)
        finally:
            asyncio.run(client.aclose())

    def test_factory_cleans_empty_authorization_header_so_auth_flow_is_not_bypassed(self):
        factory = mcp_docx._authenticated_httpx_client_factory("https://example.run.app")
        client = factory(headers={"Authorization": "", "X-Test": "1"}, timeout=None, auth=None)
        try:
            self.assertNotIn("authorization", client.headers)
            self.assertEqual(client.headers["x-test"], "1")
        finally:
            asyncio.run(client.aclose())


class TestBuildDocxMcpToolsetHttpPath(unittest.TestCase):
    def test_url_set_uses_authenticated_streamable_http(self):
        with patch.dict(mcp_docx.os.environ, {"DOCX_MCP_URL": "https://example.run.app/mcp"}, clear=False):
            toolset = mcp_docx.build_docx_mcp_toolset()
        params = toolset._connection_params
        self.assertIsInstance(params, StreamableHTTPConnectionParams)
        self.assertEqual(params.url, "https://example.run.app/mcp")
        self.assertIsNotNone(params.httpx_client_factory)
        client = params.httpx_client_factory(headers=None, timeout=None, auth=None)
        try:
            self.assertIsInstance(client.auth, mcp_docx._GoogleIdTokenAuth)
            self.assertEqual(client.auth._audience, "https://example.run.app")
        finally:
            asyncio.run(client.aclose())


class TestDocxMcpUrlRequired(unittest.TestCase):
    def test_unset_url_raises_with_remediation(self):
        env_without_url = {k: v for k, v in mcp_docx.os.environ.items() if k != "DOCX_MCP_URL"}
        with patch.dict(mcp_docx.os.environ, env_without_url, clear=True):
            with self.assertRaises(RuntimeError) as ctx:
                mcp_docx.build_docx_mcp_toolset()
        self.assertIn("DOCX_MCP_URL is not set", str(ctx.exception))


class TestLocalhostSkipsAuth(unittest.TestCase):
    def test_localhost_url_sends_no_id_token(self):
        url = "http://localhost:8080/mcp"
        with patch.object(mcp_docx, "_fetch_id_token_safe") as fetch:
            self.assertIsNone(mcp_docx.docx_mcp_headers(url))
            client = mcp_docx.docx_mcp_client_factory(url)(headers=None, timeout=None, auth=None)
            try:
                self.assertIsNone(client.auth)
            finally:
                asyncio.run(client.aclose())
        fetch.assert_not_called()

    def test_no_header_when_token_unavailable(self):
        with patch.object(mcp_docx, "_fetch_id_token_safe", return_value=None):
            auth = mcp_docx._GoogleIdTokenAuth("https://example.run.app")
            request = MagicMock()
            request.headers = {}
            list(auth.auth_flow(request))
        self.assertNotIn("Authorization", request.headers)

    def test_wif_impersonation_fallback_when_metadata_server_unavailable(self):
        ge_mod = sys.modules["sgb_agent_auth.ge_authorized_tool"]

        fake_source_creds = MagicMock()
        with patch.object(mcp_docx.id_token, "fetch_id_token", side_effect=RuntimeError("no metadata server")), \
             patch.dict(mcp_docx.os.environ, {"GCP_SERVICE_ACCOUNT": "sa-ado-agents-dev@ssg-prj-agent-apps-prod.iam.gserviceaccount.com"}, clear=False), \
             patch.object(ge_mod.google.auth, "default", return_value=(fake_source_creds, "ssg-prj-agents-dev")), \
             patch.object(ge_mod.impersonated_credentials, "Credentials") as mock_target_creds, \
             patch.object(ge_mod.impersonated_credentials, "IDTokenCredentials") as mock_id_creds_cls:
            mock_id_creds = MagicMock()
            mock_id_creds.token = "wif-oidc-token"
            mock_id_creds_cls.return_value = mock_id_creds

            tok = mcp_docx._fetch_id_token_safe("https://example.run.app")
            self.assertEqual(tok, "wif-oidc-token")
            mock_target_creds.assert_called_once()
            mock_id_creds.refresh.assert_called_once()


if __name__ == "__main__":
    unittest.main()
