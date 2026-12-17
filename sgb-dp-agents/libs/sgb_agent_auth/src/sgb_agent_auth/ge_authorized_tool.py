from __future__ import annotations

import base64
from collections.abc import Callable, Mapping as MappingABC, MutableMapping
from contextvars import ContextVar
import functools
import inspect
import json
import logging
import os
import time
from typing import Any
from urllib.parse import urlsplit

import google.auth
import google.auth.credentials
import google.auth.exceptions
import google.auth.impersonated_credentials as impersonated_credentials
import google.auth.transport
from google.oauth2 import id_token

try:
    import httpx

    _HttpxAuthBase = httpx.Auth
except ImportError:  # pragma: no cover

    class _HttpxAuthBase:  # type: ignore[no-redef]
        pass

logger = logging.getLogger("sgb_agent." + __name__)

# Context variable holding unredacted turn authorizations for the active async task context
_CURRENT_INVOCATION_AUTH: ContextVar[dict[str, Any] | None] = ContextVar(
    "_CURRENT_INVOCATION_AUTH", default=None
)

# Context variable holding the resolved active user OAuth access token for Vertex AI LLM calls (ADR-016)
_CURRENT_USER_ACCESS_TOKEN: ContextVar[str | None] = ContextVar(
    "_CURRENT_USER_ACCESS_TOKEN", default=None
)

# In-memory process session auth cache: session_id -> {auth_id: {"access_token": "ya29...", ...}}
_SESSION_AUTH_CACHE: dict[str, dict[str, Any]] = {}


def set_invocation_auth(auth_map: dict[str, Any] | None) -> None:
    """Set unredacted turn authorizations for the current async task context."""
    _CURRENT_INVOCATION_AUTH.set(auth_map)


def get_invocation_auth() -> dict[str, Any] | None:
    """Get unredacted turn authorizations for the current async task context."""
    return _CURRENT_INVOCATION_AUTH.get()


def set_active_user_access_token(token: str | None) -> None:
    """Set the active user OAuth access token for Vertex AI LLM calls in the current async task context."""
    _CURRENT_USER_ACCESS_TOKEN.set(token.strip() if isinstance(token, str) and token.strip() else None)


def get_active_user_access_token() -> str | None:
    """Get the active user OAuth access token for Vertex AI LLM calls in the current async task context."""
    return _CURRENT_USER_ACCESS_TOKEN.get()


def cache_session_auth(session_id: str, auth_map: dict[str, Any]) -> None:
    """Cache unredacted authorizations for a session in process memory."""
    if session_id and auth_map:
        existing = _SESSION_AUTH_CACHE.setdefault(str(session_id), {})
        existing.update(auth_map)


def get_cached_session_auth(session_id: str) -> dict[str, Any] | None:
    """Get cached unredacted authorizations for a session."""
    return _SESSION_AUTH_CACHE.get(str(session_id))


def clear_session_auth(session_id: str) -> None:
    """Clear cached authorizations for a session."""
    _SESSION_AUTH_CACHE.pop(str(session_id), None)


def normalize_authorizations(authorizations: Any) -> dict[str, Any]:
    """Normalize authorizations from request_json, state, or kwargs into a clean dictionary."""
    if not authorizations or not isinstance(authorizations, (dict, MappingABC)):
        return {}
    normalized: dict[str, Any] = {}
    for auth_id, auth_val in authorizations.items():
        if isinstance(auth_val, (dict, MappingABC)):
            acc = auth_val.get("access_token") or auth_val.get("accessToken")
            idt = auth_val.get("id_token") or auth_val.get("idToken")
            item: dict[str, str] = {}
            if acc and isinstance(acc, str) and not (acc.startswith("[REDACTED") or "[REDACTED_SECRET" in acc):
                item["access_token"] = acc
            if idt and isinstance(idt, str) and not (idt.startswith("[REDACTED") or "[REDACTED_SECRET" in idt):
                item["id_token"] = idt
            if item:
                normalized[str(auth_id)] = item
        elif isinstance(auth_val, str) and auth_val.strip() and not (auth_val.startswith("[REDACTED") or "[REDACTED_SECRET" in auth_val):
            val = auth_val.strip()
            if val.startswith("{") and val.endswith("}"):
                try:
                    parsed = json.loads(val)
                    if isinstance(parsed, (dict, MappingABC)):
                        inner_norm = normalize_authorizations({auth_id: parsed})
                        normalized.update(inner_norm)
                        continue
                except Exception:
                    pass
            if val.startswith("eyJ"):
                normalized[str(auth_id)] = {"id_token": val}
            else:
                normalized[str(auth_id)] = {"access_token": val}
        elif hasattr(auth_val, "model_dump") and callable(getattr(auth_val, "model_dump")):
            try:
                dumped = auth_val.model_dump()
                if isinstance(dumped, (dict, MappingABC)):
                    inner_norm = normalize_authorizations({auth_id: dumped})
                    normalized.update(inner_norm)
            except Exception:
                pass
        elif hasattr(auth_val, "access_token"):
            acc = getattr(auth_val, "access_token", None)
            if isinstance(acc, str) and not (acc.startswith("[REDACTED") or "[REDACTED_SECRET" in acc):
                normalized[str(auth_id)] = {"access_token": acc}
    return normalized


_TOKEN_EXPIRY_GRACE_SECONDS = 30

# ADK scopes session-state keys with a prefix indicating persistence scope.
# Strip these before matching so keys like 'temp:google_913874839406' match.
_ADK_STATE_SCOPE_PREFIXES = ("temp:", "app:", "user:", "session:")


def _strip_scope_prefix(key: str) -> str:
    for prefix in _ADK_STATE_SCOPE_PREFIXES:
        if key.startswith(prefix):
            return key[len(prefix):]
    return key


def _normalize_auth_key(key: str) -> str:
    return _strip_scope_prefix(key.strip()).lower().replace("_", "-")


# Each agent has its own authorization, "sgb-ge-user-auth-<agent>" (the contract agent keeps the bare ID); the
# deploy also sets AUTH_ID, so this prefix only matters when AUTH_ID is missing.
_DEFAULT_DELEGATED_AUTH_ID = "sgb-ge-user-auth"


def _is_google_delegation_key(key: Any) -> bool:
    """True if this state key is used by Gemini Enterprise for delegated OAuth."""
    if not isinstance(key, str):
        return False
    norm = _normalize_auth_key(key)
    return norm.startswith("google") or norm.startswith(_DEFAULT_DELEGATED_AUTH_ID)


def _matches_auth_key(key: Any, delegated_auth_id: str | None = None) -> bool:
    """True if key matches Google delegation or an explicit delegated auth ID."""
    if not isinstance(key, str):
        return False
    if _is_google_delegation_key(key):
        return True
    if delegated_auth_id and _normalize_auth_key(key) == _normalize_auth_key(delegated_auth_id):
        return True
    return False


def _token_is_expired(token: str) -> bool:
    """Return True if token is a JWT and its exp claim is in the past."""
    parts = token.split(".")
    if len(parts) != 3:
        return False  # Opaque access tokens have no exp claim; assume valid
    try:
        padded = parts[1] + "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        exp = payload.get("exp")
        if exp is None:
            return False
        return time.time() >= (int(exp) - _TOKEN_EXPIRY_GRACE_SECONDS)
    except Exception:
        return False


def _coerce_state_mapping(state: Any) -> dict[str, Any] | None:
    if state is None:
        return None
    if isinstance(state, dict):
        return state
    if isinstance(state, MappingABC):
        return dict(state)
    if hasattr(state, "items") and callable(getattr(state, "items")):
        try:
            return dict(state.items())
        except Exception:
            pass
    return None


def _extract_tokens_from_state(
    state: dict[str, Any] | None,
    reject_expired: bool = True,
    delegated_auth_id: str | None = None,
    session_id: str | None = None,
) -> dict[str, str]:
    """Extract delegated OAuth access and/or ID tokens from session state or process cache."""
    tokens: dict[str, str] = {}

    def _pull_tokens(v: Any) -> None:
        if isinstance(v, str) and v.strip():
            val = v.strip()
            if val.startswith("[REDACTED") or "[REDACTED_SECRET" in val:
                logger.warning("Disregarding redaction placeholder in state: %s", val)
                return
            if val.startswith("{") and val.endswith("}"):
                try:
                    parsed = json.loads(val)
                    if isinstance(parsed, (dict, MappingABC)):
                        _pull_tokens(parsed)
                        return
                except Exception:
                    pass
            if val.startswith("eyJ"):
                if "id_token" not in tokens:
                    tokens["id_token"] = val
            elif "access_token" not in tokens:
                tokens["access_token"] = val

        elif isinstance(v, (dict, MappingABC)):
            acc = v.get("access_token") or v.get("accessToken")
            idt = v.get("id_token") or v.get("idToken")
            if acc and isinstance(acc, str) and not (acc.startswith("[REDACTED") or "[REDACTED_SECRET" in acc):
                if acc.startswith("eyJ"):
                    if "id_token" not in tokens:
                        tokens["id_token"] = acc
                elif "access_token" not in tokens:
                    tokens["access_token"] = acc
            if idt and isinstance(idt, str) and not (idt.startswith("[REDACTED") or "[REDACTED_SECRET" in idt):
                if "id_token" not in tokens:
                    tokens["id_token"] = idt

    # 1. Direct state search
    if state and isinstance(state, (dict, MappingABC)):
        for k, v in state.items():
            bare_k = _strip_scope_prefix(str(k))
            if bare_k == "authorizations" and isinstance(v, (dict, MappingABC)):
                for sub_k, sub_v in v.items():
                    if _matches_auth_key(sub_k, delegated_auth_id):
                        _pull_tokens(sub_v)
            elif _matches_auth_key(k, delegated_auth_id):
                _pull_tokens(v)

    # 2. Invocation auth context (unredacted turn context)
    inv_auth = get_invocation_auth()
    if inv_auth:
        for k, v in inv_auth.items():
            if _matches_auth_key(k, delegated_auth_id):
                _pull_tokens(v)

    # 3. Process-level session cache
    if session_id:
        sess_auth = get_cached_session_auth(session_id)
        if sess_auth:
            for k, v in sess_auth.items():
                if _matches_auth_key(k, delegated_auth_id):
                    _pull_tokens(v)

    if reject_expired and "id_token" in tokens and _token_is_expired(tokens["id_token"]):
        tokens.pop("id_token", None)

    return tokens


# Try importing ADK FunctionTool and AuthCredential if available, else define compatibility shims
try:
    from google.adk.tools import FunctionTool, ToolContext
    from google.adk.auth.auth_credential import AuthCredential, AuthCredentialTypes, OAuth2Auth
    _HAS_ADK = True
except ImportError:
    _HAS_ADK = False

    class FunctionTool:  # type: ignore
        def __init__(self, func: Callable[..., Any]):
            self.func = func
            self._ignore_params = []

        async def run_async(self, *, args: dict[str, Any], tool_context: Any) -> Any:
            if inspect.iscoroutinefunction(self.func):
                return await self.func(**args)
            return self.func(**args)

    class ToolContext:  # type: ignore
        def __init__(self, state: dict[str, Any] | None = None, session: Any = None):
            self.state = state or {}
            self.session = session


class GeminiEnterpriseUserAuthorizedTool(FunctionTool):
    """Tool wrapper that extracts delegated OAuth credentials from Gemini Enterprise session state."""

    def __init__(
        self,
        *,
        func: Callable[..., Any],
        response_for_auth_required: dict[str, Any] | str | None = None,
        forward_credential: bool = True,
        delegated_auth_id: str | None = None,
    ):
        super().__init__(func=func)
        self._ignore_params.append("credential")
        self._response_for_auth_required = response_for_auth_required
        self._forward_credential = forward_credential
        self._delegated_auth_id = (
            delegated_auth_id
            or os.environ.get("AUTH_ID")
            or os.environ.get("DELEGATED_AUTH_ID")
        )

    async def run_async(
        self, *, args: dict[str, Any], tool_context: ToolContext
    ) -> Any:
        _direct = _coerce_state_mapping(getattr(tool_context, "state", None))
        session_obj = getattr(tool_context, "session", None)
        session_id = str(session_obj.id) if (session_obj and getattr(session_obj, "id", None)) else None
        _session = _coerce_state_mapping(
            getattr(session_obj, "state", None) if session_obj else None
        )
        combined: dict[str, Any] = {}
        if _direct:
            combined.update(_direct)
        if _session:
            combined.update(_session)
        chosen_state = combined if combined else None

        tokens = _extract_tokens_from_state(
            chosen_state,
            reject_expired=self._forward_credential,
            delegated_auth_id=self._delegated_auth_id,
            session_id=session_id,
        )

        access_token = tokens.get("access_token") if self._forward_credential else (tokens.get("access_token") or tokens.get("id_token"))

        if not access_token:
            logger.warning("No delegated OAuth credentials found in session context.")
            if self._response_for_auth_required:
                return self._response_for_auth_required
            return {
                "error": "AuthenticationRequired",
                "message": "User authorization required to access corporate resources in Gemini Enterprise.",
            }

        # Inject credential into args if the target function accepts 'credential'
        sig = inspect.signature(self.func)
        if "credential" in sig.parameters:
            if _HAS_ADK:
                cred = AuthCredential(
                    auth_type=AuthCredentialTypes.OAUTH2,
                    oauth2=OAuth2Auth(access_token=access_token),
                )
            else:
                cred = {"access_token": access_token}
            args["credential"] = cred

        if inspect.iscoroutinefunction(self.func):
            return await self.func(**args)
        return self.func(**args)


def ge_authorized_tool(
    func: Callable[..., Any] | None = None,
    *,
    response_for_auth_required: dict[str, Any] | str | None = None,
    forward_credential: bool = True,
    delegated_auth_id: str | None = None,
) -> Any:
    """Decorator to mark an agent tool as requiring Gemini Enterprise delegated OAuth credentials."""
    def decorator(f: Callable[..., Any]) -> GeminiEnterpriseUserAuthorizedTool:
        return GeminiEnterpriseUserAuthorizedTool(
            func=f,
            response_for_auth_required=response_for_auth_required,
            forward_credential=forward_credential,
            delegated_auth_id=delegated_auth_id,
        )

    if func is not None:
        return decorator(func)
    return decorator


_LOCAL_DEV_SCOPES = ("https://www.googleapis.com/auth/cloud-platform",)


def is_adk_local_dev() -> bool:
    """True when ADK_LOCAL_DEV is enabled (Path 1: local dev / CI pipeline eval).

    Used exclusively at module import time in `agent.py` to select between local-dev
    tools/credentials and Gemini Enterprise user-authorized tools/credentials.
    """
    return os.environ.get("ADK_LOCAL_DEV", "").strip().lower() in ("1", "true", "yes")


def get_local_bearer_token() -> str | None:
    """Obtain an OAuth 2.0 Bearer token from local ADC or active gcloud credentials (Path 1).

    Used exclusively by dedicated `*_local` tool functions when `ADK_LOCAL_DEV=1`
    (local development or Azure DevOps WIF evaluation pipeline). Never called from
    production-registered tools or `ge_authorized_tool` / `get_delegated_access_token`.
    """
    # When GOOGLE_APPLICATION_CREDENTIALS is set (e.g. Azure DevOps WIF pipeline), use ADC directly.
    if os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        try:
            creds, _ = google.auth.default(scopes=list(_LOCAL_DEV_SCOPES))
            if not getattr(creds, "valid", False) or not getattr(creds, "token", None):
                creds.refresh(_get_auth_request())
            token = getattr(creds, "token", None)
            if isinstance(token, str) and token.strip():
                return token.strip()
        except Exception as exc:
            logger.debug("google.auth.default() token refresh failed in ADK_LOCAL_DEV: %s", exc)

    import shutil
    import subprocess

    exe = shutil.which("gcloud")
    if exe:
        for cmd in (
            [exe, "auth", "print-access-token"],
            [exe, "auth", "application-default", "print-access-token"],
        ):
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
                if res.returncode == 0 and res.stdout.strip():
                    return res.stdout.strip()
            except Exception:
                continue

    try:
        creds, _ = google.auth.default(scopes=list(_LOCAL_DEV_SCOPES))
        if not getattr(creds, "valid", False) or not getattr(creds, "token", None):
            creds.refresh(_get_auth_request())
        token = getattr(creds, "token", None)
        if isinstance(token, str) and token.strip():
            return token.strip()
    except Exception as exc:
        logger.debug("google.auth.default() fallback failed in ADK_LOCAL_DEV: %s", exc)
    return None


def get_delegated_access_token(state: Any, *, session_id: str | None = None) -> str | None:
    """The connected Gemini Enterprise user's OAuth access token, or None if the user has not authorized.

    Strictly extracts the user's OAuth token injected by Gemini Enterprise into ADK session
    state (`temp:<auth_id>`). Never falls back to ambient Service Account or local ADC credentials.
    Expired tokens count as missing. Never log the value.
    """
    tokens = _extract_tokens_from_state(
        _coerce_state_mapping(state),
        reject_expired=True,
        delegated_auth_id=os.environ.get("AUTH_ID") or os.environ.get("DELEGATED_AUTH_ID"),
        session_id=session_id,
    )
    token = tokens.get("access_token")
    if token:
        return token
    return None


class DelegatedUserCredentials(google.auth.credentials.Credentials):
    """Dynamic Google Auth Credentials bound strictly to the active Gemini Enterprise user's OAuth token (ADR-016).

    Passed to `Gemini(model=..., client_kwargs={"credentials": DelegatedUserCredentials()})` in production
    so every Vertex AI `generateContent` request executes under the connected human user's OAuth access token,
    with zero fallback to the Reasoning Engine's ambient service account or local ADC.
    """

    def __init__(self, *, quota_project_id: str | None = None) -> None:
        self._initializing = True
        super().__init__()
        self._initializing = False
        self._quota_project_id = quota_project_id

    def _resolve_token(self) -> str | None:
        tok = get_active_user_access_token()
        if tok:
            return tok
        inv_tokens = _extract_tokens_from_state(
            None,
            reject_expired=True,
            delegated_auth_id=os.environ.get("AUTH_ID") or os.environ.get("DELEGATED_AUTH_ID"),
        )
        if inv_tokens.get("access_token"):
            return inv_tokens["access_token"]
        return None

    @property
    def token(self) -> str | None:  # type: ignore[override]
        return self._resolve_token()

    @token.setter
    def token(self, value: str | None) -> None:
        if getattr(self, "_initializing", False):
            return
        set_active_user_access_token(value)

    @property
    def expired(self) -> bool:
        return self._resolve_token() is None

    @property
    def valid(self) -> bool:
        return self._resolve_token() is not None

    def refresh(self, request: Any) -> None:
        tok = self._resolve_token()
        if not tok:
            raise google.auth.exceptions.RefreshError(
                "User OAuth access token is required for Gemini model invocation (ADR-016). "
                "Please authorize the agent in Gemini Enterprise."
            )

    def before_request(
        self,
        request: Any,
        method: str,
        url: str,
        headers: MutableMapping[str, str],
    ) -> None:
        tok = self._resolve_token()
        if not tok:
            raise google.auth.exceptions.RefreshError(
                "User OAuth access token is required for Gemini model invocation (ADR-016). "
                "Please authorize the agent in Gemini Enterprise."
            )
        headers["authorization"] = f"Bearer {tok}"
        if self._quota_project_id:
            headers["x-goog-user-project"] = self._quota_project_id


_AUTH_REQUIRED_LLM_MESSAGE = (
    "Authorization required: Please click **Authorize** (or **Autorisieren**) in Gemini Enterprise "
    "to grant OAuth access before using this agent."
)


def require_user_oauth_before_model_callback(
    callback_context: Any,
    llm_request: Any,
) -> Any:
    """ADK `before_model_callback` enforcing user-bound OAuth credentials before any LLM call (ADR-016).

    On every model turn (including Turn 1 'Hello'):
      1. Extracts the delegated user OAuth token from `callback_context.state` / session / invocation
         context (`get_delegated_access_token`).
      2. Sets `_CURRENT_USER_ACCESS_TOKEN` so `DelegatedUserCredentials` attaches
         `Authorization: Bearer <user_token>` to the Vertex AI `generateContent` call.
      3. If no token is present (e.g., an unauthenticated caller bypassed Gemini Enterprise's
         `agentAuthorization` gate), clears `_CURRENT_USER_ACCESS_TOKEN` and returns an immediate
         `LlmResponse` instructing the user to authorize, preventing any ambient Service Account LLM call.
    """
    state = getattr(callback_context, "state", None)
    session = getattr(callback_context, "session", None)
    if session is None:
        inv_ctx = getattr(callback_context, "_invocation_context", None)
        session = getattr(inv_ctx, "session", None) if inv_ctx is not None else None
    session_id = str(session.id) if (session and getattr(session, "id", None)) else None

    token = get_delegated_access_token(state, session_id=session_id)
    if token:
        set_active_user_access_token(token)
        return None

    set_active_user_access_token(None)
    logger.warning(
        "Blocked LLM model call: no delegated user OAuth token in session state (session_id=%s).",
        session_id,
    )
    try:
        from google.adk.models.llm_response import LlmResponse
        from google.genai import types

        return LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=_AUTH_REQUIRED_LLM_MESSAGE)],
            )
        )
    except Exception:
        return {
            "content": {
                "role": "model",
                "parts": [{"text": _AUTH_REQUIRED_LLM_MESSAGE}],
            }
        }


_ID_TOKEN_REFRESH_SECONDS = 3000.0


def _get_auth_request() -> Any:
    """Return a google.auth.transport.Request instance (requests-backed when installed, urllib fallback)."""
    try:
        from google.auth.transport.requests import Request as GoogleAuthRequest

        return GoogleAuthRequest()
    except ImportError:
        import urllib.error
        import urllib.request

        class _UrllibResponse(google.auth.transport.Response):
            def __init__(self, status: int, headers: MappingABC[str, str], data: bytes) -> None:
                self._status = status
                self._headers = headers
                self._data = data

            @property
            def status(self) -> int:
                return self._status

            @property
            def headers(self) -> MappingABC[str, str]:
                return self._headers

            @property
            def data(self) -> bytes:
                return self._data

        class _UrllibRequest(google.auth.transport.Request):
            def __call__(
                self,
                url: str,
                method: str = "GET",
                body: bytes | None = None,
                headers: MappingABC[str, str] | None = None,
                timeout: float | None = None,
                **kwargs: Any,
            ) -> google.auth.transport.Response:
                req = urllib.request.Request(url, data=body, headers=dict(headers or {}), method=method)
                try:
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        return _UrllibResponse(resp.status, dict(resp.headers), resp.read())
                except urllib.error.HTTPError as exc:
                    return _UrllibResponse(exc.code, dict(exc.headers), exc.read())

        return _UrllibRequest()


def cloud_run_audience(url: str) -> str:
    """Extract the Cloud Run OIDC audience (`scheme://host`) from a full service URL."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _target_environment_from_project(project_id: str | None) -> str | None:
    """Resolve target stage ('dev' or 'prod') from ADC project or environment variables."""
    for raw in (
        project_id,
        os.environ.get("GOOGLE_CLOUD_PROJECT"),
        os.environ.get("SGB_ENVIRONMENT"),
        os.environ.get("ENVIRONMENT"),
    ):
        val = (raw or "").strip().lower()
        if not val:
            continue
        if val == "dev" or val.endswith("-dev"):
            return "dev"
        if val == "prod" or val.endswith("-prod"):
            return "prod"
    return None


def _is_sa_allowed_for_project(sa_email: str, project_id: str | None) -> bool:
    """Validate that a candidate service account matches the target environment stage.

    Prevents cross-stage impersonation (e.g. a `-dev` SA used against a `-prod` project
    or vice versa) when `MCP_INVOKER_SERVICE_ACCOUNT` or `GCP_SERVICE_ACCOUNT` is set.
    """
    email = sa_email.strip().lower()
    if "@" not in email or not email.endswith(".iam.gserviceaccount.com"):
        return False
    target_env = _target_environment_from_project(project_id)
    if not target_env:
        return True
    local_part, domain = email.split("@", 1)
    sa_project = domain.removesuffix(".iam.gserviceaccount.com")
    other_env = "prod" if target_env == "dev" else "dev"
    if local_part.endswith(f"-{other_env}") or f"-{other_env}-" in local_part:
        logger.warning(
            "Rejecting cross-stage service account %s for target environment %s (project=%s)",
            sa_email,
            target_env,
            project_id,
        )
        return False
    if sa_project != "ssg-prj-agent-apps-prod" and sa_project.endswith(f"-{other_env}"):
        logger.warning(
            "Rejecting cross-project service account %s for target environment %s (project=%s)",
            sa_email,
            target_env,
            project_id,
        )
        return False
    return True


def _is_ci_or_wif_environment() -> bool:
    """Return True when running inside CI/CD (Azure DevOps) or with an explicit WIF/ADC credential file."""
    return bool(
        (os.environ.get("TF_BUILD") or "").strip()
        or (os.environ.get("SYSTEM_TEAMFOUNDATIONCOLLECTIONURI") or "").strip()
        or (os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") or "").strip()
    )


def fetch_cloud_run_id_token(audience: str) -> str | None:
    """Fetch a Google-signed OIDC ID token for `audience` across all 3 execution environments:
    1. Vertex AI Agent Runtime / Cloud Run metadata server (`id_token.fetch_id_token`).
    2. Azure DevOps WIF / ADC self-impersonation (`impersonated_credentials.IDTokenCredentials`
       via `MCP_INVOKER_SERVICE_ACCOUNT`, `GCP_SERVICE_ACCOUNT`, or WIF `service_account_email`).
    3. Local developer workstation (`gcloud auth print-identity-token` with `--audiences`).
    """
    req = _get_auth_request()
    try:
        tok = id_token.fetch_id_token(req, audience)
        if tok:
            return tok
    except Exception as first_err:
        candidate_sas: list[str] = []
        adc_project: str | None = None
        try:
            creds, adc_project = google.auth.default(scopes=list(_LOCAL_DEV_SCOPES))
            for candidate in (
                (os.environ.get("MCP_INVOKER_SERVICE_ACCOUNT") or "").strip(),
                (os.environ.get("GCP_SERVICE_ACCOUNT") or "").strip(),
                (getattr(creds, "service_account_email", None) or "").strip(),
            ):
                if (
                    candidate
                    and candidate not in candidate_sas
                    and _is_sa_allowed_for_project(candidate, adc_project)
                ):
                    candidate_sas.append(candidate)

            for target_sa in candidate_sas:
                try:
                    target_creds = impersonated_credentials.Credentials(
                        source_credentials=creds,
                        target_principal=target_sa,
                        target_scopes=list(_LOCAL_DEV_SCOPES),
                    )
                    id_creds = impersonated_credentials.IDTokenCredentials(
                        target_credentials=target_creds,
                        target_audience=audience,
                        include_email=True,
                    )
                    id_creds.refresh(req)
                    if id_creds.token:
                        return str(id_creds.token).strip()
                except Exception as imp_err:
                    logger.debug(
                        "IDTokenCredentials refresh failed for principal %s (audience=%s): %s",
                        target_sa,
                        audience,
                        imp_err,
                    )
        except Exception as adc_err:
            logger.debug("ADC discovery for Cloud Run ID token failed: %s", adc_err)
            for candidate in (
                (os.environ.get("MCP_INVOKER_SERVICE_ACCOUNT") or "").strip(),
                (os.environ.get("GCP_SERVICE_ACCOUNT") or "").strip(),
            ):
                if (
                    candidate
                    and candidate not in candidate_sas
                    and _is_sa_allowed_for_project(candidate, adc_project)
                ):
                    candidate_sas.append(candidate)

        if _is_ci_or_wif_environment():
            logger.warning(
                "Could not fetch a Cloud Run ID token for %s via metadata server or WIF IAM Credentials API "
                "(candidates=%s); skipping gcloud subprocess fallback in CI/WIF environment: %s",
                audience,
                candidate_sas,
                first_err,
            )
            return None

        import shutil
        import subprocess

        exe = shutil.which("gcloud")
        if exe:
            cmds: list[list[str]] = [
                [exe, "auth", "print-identity-token", f"--audiences={audience}", "--quiet"],
            ]
            sgb_accounts: list[str] = []
            try:
                acct_res = subprocess.run(
                    [exe, "auth", "list", "--format=value(account)", "--quiet"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if acct_res.returncode == 0:
                    sgb_accounts = [
                        line.strip()
                        for line in acct_res.stdout.splitlines()
                        if line.strip().endswith("@sgb-smit.group")
                    ]
            except Exception:
                pass

            for target_sa in candidate_sas:
                cmds.append(
                    [
                        exe,
                        "auth",
                        "print-identity-token",
                        f"--impersonate-service-account={target_sa}",
                        f"--audiences={audience}",
                        "--quiet",
                    ]
                )
                for acct in sgb_accounts:
                    cmds.append(
                        [
                            exe,
                            "auth",
                            "print-identity-token",
                            f"--account={acct}",
                            f"--impersonate-service-account={target_sa}",
                            f"--audiences={audience}",
                            "--quiet",
                        ]
                    )
            for cmd in cmds:
                try:
                    res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
                    if res.returncode == 0 and res.stdout.strip():
                        return res.stdout.strip()
                except Exception:
                    continue

        logger.warning("Could not fetch a Cloud Run ID token for %s: %s", audience, first_err)
        return None
    return None


class CloudRunIdTokenAuth(_HttpxAuthBase):
    """httpx.Auth handler that attaches a cached Google-signed OIDC ID token
    (`Authorization: Bearer <id_token>`) for Cloud Run IAM authentication."""

    def __init__(self, audience: str, refresh_seconds: float = _ID_TOKEN_REFRESH_SECONDS) -> None:
        self._audience = audience
        self._refresh_seconds = refresh_seconds
        self._token: str | None = None
        self._fetched_at: float = 0.0

    def _stale(self) -> bool:
        now = time.monotonic()
        return self._token is None or (now - self._fetched_at) >= self._refresh_seconds

    def _refresh(self) -> None:
        self._token = fetch_cloud_run_id_token(self._audience)
        self._fetched_at = time.monotonic()

    def auth_flow(self, request: Any):
        if self._stale():
            self._refresh()
        if self._token:
            request.headers["Authorization"] = f"Bearer {self._token}"
        yield request



