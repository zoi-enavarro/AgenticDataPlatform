import asyncio
import base64
import json
import time
from typing import Any
import unittest
from unittest.mock import MagicMock

from sgb_agent_auth import (
    GeminiEnterpriseUserAuthorizedTool,
    ToolContext,
    cache_session_auth,
    clear_session_auth,
    ge_authorized_tool,
    get_cached_session_auth,
    get_invocation_auth,
    normalize_authorizations,
    set_invocation_auth,
)
from sgb_agent_auth.ge_authorized_tool import (
    _coerce_state_mapping,
    _extract_tokens_from_state,
    _normalize_auth_key,
    _strip_scope_prefix,
    _token_is_expired,
)


def _make_jwt(exp_timestamp: int) -> str:
    header = base64.urlsafe_b64encode(b'{"alg":"none"}').decode().rstrip("=")
    payload = base64.urlsafe_b64encode(json.dumps({"exp": exp_timestamp}).encode()).decode().rstrip("=")
    return f"{header}.{payload}.sig"


class TestGeAuthorizedTool(unittest.TestCase):

    def setUp(self):
        set_invocation_auth(None)
        clear_session_auth("test-session")

    def tearDown(self):
        set_invocation_auth(None)
        clear_session_auth("test-session")

    def test_strip_scope_prefix(self):
        self.assertEqual(_strip_scope_prefix("temp:google_913874839406"), "google_913874839406")
        self.assertEqual(_strip_scope_prefix("app:google_user"), "google_user")
        self.assertEqual(_strip_scope_prefix("user:google_user"), "google_user")
        self.assertEqual(_strip_scope_prefix("session:google_user"), "google_user")
        self.assertEqual(_strip_scope_prefix("google_user"), "google_user")

    def test_normalize_auth_key(self):
        self.assertEqual(_normalize_auth_key("temp:google_913874839406"), "google-913874839406")
        self.assertEqual(_normalize_auth_key("google_legal_agent"), "google-legal-agent")

    def test_extract_tokens_top_level_access_token(self):
        state = {"google_user": "mock-token-valid"}
        tokens = _extract_tokens_from_state(state)
        self.assertEqual(tokens, {"access_token": "mock-token-valid"})

    def test_extract_tokens_scoped_prefixes(self):
        state = {"temp:google_123456": {"access_token": "mock-token-turn"}}
        tokens = _extract_tokens_from_state(state)
        self.assertEqual(tokens, {"access_token": "mock-token-turn"})

        state_session = {"session:google_test": {"access_token": "mock-token-session"}}
        tokens_session = _extract_tokens_from_state(state_session)
        self.assertEqual(tokens_session, {"access_token": "mock-token-session"})

    def test_extract_tokens_redacted_disregarded(self):
        state = {"google_user": "[REDACTED_SECRET:oauth_access_token]"}
        tokens = _extract_tokens_from_state(state)
        self.assertEqual(tokens, {})

    def test_extract_tokens_from_invocation_context(self):
        state = {"google_user": "[REDACTED_SECRET:oauth_access_token]"}
        set_invocation_auth({"google_user": {"access_token": "mock-token-unredacted"}})  # gitleaks:allow
        tokens = _extract_tokens_from_state(state)
        self.assertEqual(tokens, {"access_token": "mock-token-unredacted"})  # gitleaks:allow

    def test_extract_tokens_from_session_cache(self):
        cache_session_auth("test-session", {"google_user": {"access_token": "mock-token-cached"}})
        tokens = _extract_tokens_from_state({}, session_id="test-session")
        self.assertEqual(tokens, {"access_token": "mock-token-cached"})

    def test_jwt_expiry(self):
        future_jwt = _make_jwt(int(time.time()) + 3600)
        past_jwt = _make_jwt(int(time.time()) - 3600)
        self.assertFalse(_token_is_expired(future_jwt))
        self.assertTrue(_token_is_expired(past_jwt))

    def test_tool_execution_with_token(self):
        @ge_authorized_tool
        def sample_tool(query: str, credential: Any = None):
            return {"status": "ok", "query": query, "has_cred": credential is not None}

        context = MagicMock()
        context.state = {"google_user": "mock-token-test"}
        result = asyncio.run(sample_tool.run_async(args={"query": "contracts"}, tool_context=context))
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["has_cred"])

    def test_tool_execution_missing_token_returns_auth_required(self):
        @ge_authorized_tool
        def sample_tool(query: str, credential: Any = None):
            return {"status": "ok"}

        context = MagicMock()
        context.state = {}
        result = asyncio.run(sample_tool.run_async(args={"query": "contracts"}, tool_context=context))
        self.assertEqual(result["error"], "AuthenticationRequired")

    def test_normalize_authorizations_strips_redacted(self):
        raw = {
            "google_user": {"access_token": "mock-token-real"},
            "other": "[REDACTED_SECRET:oauth_access_token]",
        }
        normalized = normalize_authorizations(raw)
        self.assertEqual(normalized, {"google_user": {"access_token": "mock-token-real"}})

    def test_coerce_state_mapping_handles_plain_dict(self):
        self.assertEqual(_coerce_state_mapping({"a": 1}), {"a": 1})
        self.assertIsNone(_coerce_state_mapping(None))


if __name__ == "__main__":
    unittest.main()


import sys
from sgb_agent_auth import (
    DelegatedUserCredentials,
    get_active_user_access_token,
    get_delegated_access_token,
    is_adk_local_dev,
    require_user_oauth_before_model_callback,
    set_active_user_access_token,
)

_ge_mod = sys.modules["sgb_agent_auth.ge_authorized_tool"]


def test_get_delegated_access_token_reads_ge_state(monkeypatch):
    monkeypatch.delenv("ADK_LOCAL_DEV", raising=False)
    monkeypatch.setenv("AUTH_ID", "sgb-ge-user-auth")
    set_invocation_auth(None)
    state = {"temp:sgb-ge-user-auth": "ya29.test-token"}
    assert get_delegated_access_token(state) == "ya29.test-token"


def test_get_delegated_access_token_none_without_authorization(monkeypatch):
    monkeypatch.delenv("ADK_LOCAL_DEV", raising=False)
    monkeypatch.setenv("AUTH_ID", "sgb-ge-user-auth")
    set_invocation_auth(None)
    assert get_delegated_access_token({}) is None
    assert get_delegated_access_token(None) is None


def test_get_delegated_access_token_never_falls_back_to_local_bearer_even_when_adk_local_dev(monkeypatch):
    monkeypatch.setenv("ADK_LOCAL_DEV", "1")
    monkeypatch.setenv("AUTH_ID", "sgb-ge-user-auth")
    monkeypatch.setattr(_ge_mod, "get_local_bearer_token", lambda: "ya29.local-adc-token")
    set_invocation_auth(None)
    assert is_adk_local_dev() is True
    assert get_delegated_access_token({}) is None
    assert get_delegated_access_token({"temp:sgb-ge-user-auth": "ya29.ge-user-token"}) == "ya29.ge-user-token"


def test_tool_execution_never_falls_back_to_local_bearer_even_when_adk_local_dev(monkeypatch):
    monkeypatch.setenv("ADK_LOCAL_DEV", "1")
    monkeypatch.setattr(_ge_mod, "get_local_bearer_token", lambda: "ya29.local-adc-token")
    set_invocation_auth(None)

    @ge_authorized_tool
    def sample_tool(query: str, credential: Any = None):
        return {"status": "ok", "query": query, "has_cred": credential is not None}

    context = MagicMock()
    context.state = {}
    result = asyncio.run(sample_tool.run_async(args={"query": "contracts"}, tool_context=context))
    assert result["error"] == "AuthenticationRequired"


def test_delegated_user_credentials_binds_active_user_token(monkeypatch):
    monkeypatch.delenv("ADK_LOCAL_DEV", raising=False)
    set_invocation_auth(None)
    set_active_user_access_token("ya29.user-llm-token")
    try:
        creds = DelegatedUserCredentials()
        headers: dict[str, str] = {}
        creds.before_request(None, "POST", "https://eu-aiplatform.googleapis.com/v1/models", headers)
        assert headers["authorization"] == "Bearer ya29.user-llm-token"
    finally:
        set_active_user_access_token(None)


def test_delegated_user_credentials_raises_without_user_token_even_in_local_dev(monkeypatch):
    import google.auth.exceptions

    monkeypatch.setenv("ADK_LOCAL_DEV", "1")
    monkeypatch.setattr(_ge_mod, "get_local_bearer_token", lambda: "ya29.local-adc-token")
    set_invocation_auth(None)
    set_active_user_access_token(None)
    creds = DelegatedUserCredentials()
    try:
        creds.refresh(None)
        raise AssertionError("Expected RefreshError when no user token is present")
    except google.auth.exceptions.RefreshError:
        pass


def test_require_user_oauth_before_model_callback_sets_token_or_blocks(monkeypatch):
    monkeypatch.delenv("ADK_LOCAL_DEV", raising=False)
    monkeypatch.setenv("AUTH_ID", "sgb-ge-user-auth")
    set_invocation_auth(None)
    set_active_user_access_token(None)

    # 1. Missing token -> blocks LLM call and returns LlmResponse prompt
    ctx_missing = MagicMock()
    ctx_missing.state = {}
    resp = require_user_oauth_before_model_callback(ctx_missing, MagicMock())
    assert resp is not None
    assert get_active_user_access_token() is None

    # 2. Present token -> sets active user token and returns None so LLM proceeds
    ctx_ok = MagicMock()
    ctx_ok.state = {"temp:sgb-ge-user-auth": "ya29.first-turn-user-token"}
    resp_ok = require_user_oauth_before_model_callback(ctx_ok, MagicMock())
    assert resp_ok is None
    assert get_active_user_access_token() == "ya29.first-turn-user-token"
    set_active_user_access_token(None)




def test_per_agent_authorization_key_is_found_without_auth_id(monkeypatch):
    # Each agent has its own authorization ("sgb-ge-user-auth-<agent>"); the token arrives under that state key.
    monkeypatch.delenv("AUTH_ID", raising=False)
    monkeypatch.delenv("DELEGATED_AUTH_ID", raising=False)
    state = {"temp:sgb-ge-user-auth-sgb-deal-desk-agent": "ya29.deal-desk-token"}
    assert get_delegated_access_token(state) == "ya29.deal-desk-token"


def test_per_agent_authorization_key_is_found_with_auth_id(monkeypatch):
    monkeypatch.setenv("AUTH_ID", "sgb-ge-user-auth-sgb-deal-desk-agent")
    state = {"temp:sgb-ge-user-auth-sgb-deal-desk-agent": "ya29.deal-desk-token"}
    assert get_delegated_access_token(state) == "ya29.deal-desk-token"


def test_cloud_run_audience_strips_path():
    from sgb_agent_auth import cloud_run_audience

    assert (
        cloud_run_audience("https://sgb-docx-templater-mcp-abc123-ew.a.run.app/mcp?foo=bar")
        == "https://sgb-docx-templater-mcp-abc123-ew.a.run.app"
    )


def test_fetch_cloud_run_id_token_wif_impersonation_fallback(monkeypatch):
    from sgb_agent_auth import fetch_cloud_run_id_token

    def _fail_metadata(*_args, **_kwargs):
        raise RuntimeError("No metadata server in ADO WIF runner")

    monkeypatch.setattr(_ge_mod.id_token, "fetch_id_token", _fail_metadata)
    monkeypatch.setenv("GCP_SERVICE_ACCOUNT", "sa-ado-agents-dev@ssg-prj-agent-apps-prod.iam.gserviceaccount.com")
    monkeypatch.delenv("MCP_INVOKER_SERVICE_ACCOUNT", raising=False)

    fake_source_creds = MagicMock()
    monkeypatch.setattr(_ge_mod.google.auth, "default", lambda scopes=None: (fake_source_creds, "ssg-prj-agents-dev"))

    captured: dict[str, Any] = {}

    class _FakeTargetCreds:
        def __init__(self, source_credentials, target_principal, target_scopes):
            captured["target_principal"] = target_principal

    class _FakeIDTokenCreds:
        def __init__(self, target_credentials, target_audience, include_email):
            captured["target_audience"] = target_audience
            captured["include_email"] = include_email
            self.token = None

        def refresh(self, _request):
            self.token = "eyJ.wif-id-token.sig"

    monkeypatch.setattr(_ge_mod.impersonated_credentials, "Credentials", _FakeTargetCreds)
    monkeypatch.setattr(_ge_mod.impersonated_credentials, "IDTokenCredentials", _FakeIDTokenCreds)

    tok = fetch_cloud_run_id_token("https://sgb-docx-templater-mcp-abc123-ew.a.run.app")
    assert tok == "eyJ.wif-id-token.sig"
    assert captured["target_principal"] == "sa-ado-agents-dev@ssg-prj-agent-apps-prod.iam.gserviceaccount.com"
    assert captured["target_audience"] == "https://sgb-docx-templater-mcp-abc123-ew.a.run.app"
    assert captured["include_email"] is True


def test_fetch_cloud_run_id_token_reads_wif_service_account_email_when_env_unset(monkeypatch):
    from sgb_agent_auth import fetch_cloud_run_id_token

    monkeypatch.setattr(_ge_mod.id_token, "fetch_id_token", lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("no metadata")))
    monkeypatch.delenv("GCP_SERVICE_ACCOUNT", raising=False)
    monkeypatch.delenv("MCP_INVOKER_SERVICE_ACCOUNT", raising=False)

    fake_source_creds = MagicMock()
    fake_source_creds.service_account_email = "sa-ado-agents-prod@ssg-prj-agent-apps-prod.iam.gserviceaccount.com"
    monkeypatch.setattr(_ge_mod.google.auth, "default", lambda scopes=None: (fake_source_creds, "ssg-prj-agents-prod"))

    captured: dict[str, Any] = {}

    class _FakeTargetCreds:
        def __init__(self, source_credentials, target_principal, target_scopes):
            captured["target_principal"] = target_principal

    class _FakeIDTokenCreds:
        def __init__(self, target_credentials, target_audience, include_email):
            self.token = "eyJ.prod-wif-id-token.sig"

        def refresh(self, _request):
            pass

    monkeypatch.setattr(_ge_mod.impersonated_credentials, "Credentials", _FakeTargetCreds)
    monkeypatch.setattr(_ge_mod.impersonated_credentials, "IDTokenCredentials", _FakeIDTokenCreds)

    tok = fetch_cloud_run_id_token("https://sgb-docx-templater-mcp-prod-ew.a.run.app")
    assert tok == "eyJ.prod-wif-id-token.sig"
    assert captured["target_principal"] == "sa-ado-agents-prod@ssg-prj-agent-apps-prod.iam.gserviceaccount.com"


def test_fetch_cloud_run_id_token_rejects_cross_stage_sa(monkeypatch):
    from sgb_agent_auth import fetch_cloud_run_id_token

    monkeypatch.setattr(
        _ge_mod.id_token,
        "fetch_id_token",
        lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("no metadata")),
    )
    monkeypatch.setenv("TF_BUILD", "True")
    monkeypatch.setenv("MCP_INVOKER_SERVICE_ACCOUNT", "sa-ado-agents-dev@ssg-prj-agent-apps-prod.iam.gserviceaccount.com")
    monkeypatch.setenv("GCP_SERVICE_ACCOUNT", "sa-ado-agents-prod@ssg-prj-agent-apps-prod.iam.gserviceaccount.com")

    fake_source_creds = MagicMock()
    fake_source_creds.service_account_email = None
    monkeypatch.setattr(_ge_mod.google.auth, "default", lambda scopes=None: (fake_source_creds, "ssg-prj-agents-prod"))

    attempted_principals: list[str] = []

    class _FakeTargetCreds:
        def __init__(self, source_credentials, target_principal, target_scopes):
            attempted_principals.append(target_principal)

    class _FakeIDTokenCreds:
        def __init__(self, target_credentials, target_audience, include_email):
            self.token = "eyJ.prod-only-token.sig"

        def refresh(self, _request):
            pass

    monkeypatch.setattr(_ge_mod.impersonated_credentials, "Credentials", _FakeTargetCreds)
    monkeypatch.setattr(_ge_mod.impersonated_credentials, "IDTokenCredentials", _FakeIDTokenCreds)

    tok = fetch_cloud_run_id_token("https://sgb-docx-templater-mcp-prod-ew.a.run.app")
    assert tok == "eyJ.prod-only-token.sig"
    assert attempted_principals == ["sa-ado-agents-prod@ssg-prj-agent-apps-prod.iam.gserviceaccount.com"]


def test_fetch_cloud_run_id_token_skips_gcloud_subprocess_in_ci(monkeypatch):
    import shutil
    from sgb_agent_auth import fetch_cloud_run_id_token

    monkeypatch.setattr(
        _ge_mod.id_token,
        "fetch_id_token",
        lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("no metadata")),
    )
    monkeypatch.setenv("TF_BUILD", "True")
    monkeypatch.setenv("GCP_SERVICE_ACCOUNT", "sa-ado-agents-dev@ssg-prj-agent-apps-prod.iam.gserviceaccount.com")

    fake_source_creds = MagicMock()
    monkeypatch.setattr(_ge_mod.google.auth, "default", lambda scopes=None: (fake_source_creds, "ssg-prj-agents-dev"))
    monkeypatch.setattr(
        _ge_mod.impersonated_credentials,
        "Credentials",
        lambda **_kw: (_ for _ in ()).throw(RuntimeError("WIF IAM Credentials failed")),
    )

    which_called = False

    def _forbid_which(_cmd):
        nonlocal which_called
        which_called = True
        raise AssertionError("shutil.which('gcloud') must not be called in CI/WIF environments")

    monkeypatch.setattr(shutil, "which", _forbid_which)

    tok = fetch_cloud_run_id_token("https://sgb-docx-templater-mcp-dev-ew.a.run.app")
    assert tok is None
    assert which_called is False


