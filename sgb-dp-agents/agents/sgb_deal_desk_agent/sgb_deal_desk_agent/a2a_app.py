"""A2A server: the root agent served over A2A, with the negotiation screen sent as A2UI.

On Agent Runtime, fast_api_app.py mounts it at /a2a/sgb_deal_desk_agent (agent.yaml a2a: true), and the pipeline
registers it in Gemini Enterprise as an A2A agent.

Gemini Enterprise shows A2UI only for an agent that is registered as an A2A agent whose card declares the A2UI
extension (https://docs.cloud.google.com/gemini/enterprise/docs/a2ui-agents). The ADK agent is the same one the
Agent Runtime container serves; only the transport differs. After a turn, the screen `build_negotiation_view` built in
that turn is added to the final A2A status message, one A2UI message per data part with the MIME type the A2UI A2A
extension uses for v0.9 (`application/json+a2ui`). Screens are kept in a process box keyed by user and session, not in
the session state, so the chart images do not pile up in the session; the box is emptied at the start of every turn,
so a turn never shows an older screen.

Who is calling (ADR-016): Gemini Enterprise registers this agent with an authorization, signs the user in, and sends the
user's OAuth access token in the HTTP `Authorization: Bearer` header (the Agent Runtime passthrough passes it on). `UserTokenMiddleware`
makes it the token of the request and asks Google's tokeninfo endpoint whose token it is (verified e-mail; with
SGB_EXPECTED_OAUTH_CLIENT set, only tokens issued to that OAuth client count). The verified e-mail is the ADK user id,
so a session, and a stored task, belong to that user only: someone else sending the same conversation id gets a new,
empty session and cannot read the task. Without a verified user there is no model call, and never the service account.

Run: uvicorn sgb_deal_desk_agent.a2a_app:app --host 0.0.0.0 --port 8080   (AGENT_URL = the public service URL)
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
import uuid
from contextvars import ContextVar

import httpx
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentExtension, AgentSkill, DataPart, Message, Part, Role
from google.adk.a2a.converters.part_converter import convert_a2a_part_to_genai_part
from google.adk.a2a.converters.request_converter import convert_a2a_request_to_agent_run_request
from google.adk.a2a.executor.a2a_agent_executor import A2aAgentExecutor
from google.adk.a2a.executor.config import A2aAgentExecutorConfig, ExecuteInterceptor
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.artifacts import InMemoryArtifactService
from google.adk.memory import InMemoryMemoryService
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from sgb_agent_auth import is_adk_local_dev, set_active_user_access_token

from .tools import negotiation_tool
from .view import a2ui

logger = logging.getLogger("sgb_deal_desk")

A2UI_MIME_TYPE = "application/json+a2ui"  # the A2UI A2A extension's MIME type for v0.8 and v0.9 messages
A2UI_EXTENSION_URI = "https://a2ui.org/a2a-extension/a2ui/v0.9"
AGENT_VERSION = os.environ.get("AGENT_VERSION", "0.1.0")
TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
ENV_EXPECTED_CLIENT = "SGB_EXPECTED_OAUTH_CLIENT"
UNVERIFIED_USER = "unverified"
SCREEN_WARN_BYTES = 800_000
MAX_TASKS = 200  # finished tasks kept in memory (each holds its screen); the oldest go first

_USER: ContextVar[str | None] = ContextVar("sgb_deal_desk_a2a_user", default=None)
_IDENTITIES: dict[str, tuple[str | None, float]] = {}  # sha256(token) -> (verified e-mail or None, valid until)
_SCREENS: dict[tuple[str, str], list[dict]] = {}  # (user id, session id) -> A2UI messages of the current turn


def current_user() -> str | None:
    """The verified e-mail of the user this request belongs to, or None."""
    return _USER.get()


async def verified_email(token: str) -> str | None:
    """Whose token is this? The verified e-mail from Google's tokeninfo, or None. Cached per token, never logged."""
    key = hashlib.sha256(token.encode()).hexdigest()
    now = time.time()
    cached = _IDENTITIES.get(key)
    if cached and cached[1] > now:
        return cached[0]
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(TOKENINFO_URL, data={"access_token": token})
    except httpx.HTTPError as exc:
        logger.warning("tokeninfo not reachable (%s); the request is treated as unverified", type(exc).__name__)
        return None
    if response.status_code != 200:
        _IDENTITIES[key] = (None, now + 60)
        return None
    info = response.json()
    email = info.get("email") if str(info.get("email_verified", "")).lower() == "true" else None
    expected = os.environ.get(ENV_EXPECTED_CLIENT, "").strip()
    if email and expected and expected not in (info.get("azp"), info.get("aud")):
        logger.warning("a token issued to another OAuth client was refused")
        email = None
    _IDENTITIES[key] = (email, now + max(0, min(int(info.get("expires_in", 60) or 60), 3600)))
    if len(_IDENTITIES) > 2000:  # drop expired entries
        for k in [k for k, (_, until) in _IDENTITIES.items() if until <= now]:
            _IDENTITIES.pop(k, None)
    return email


class UserTokenMiddleware:
    """For the length of a request: the user's access token (Authorization: Bearer) and the verified user behind it."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        value = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
        scheme, _, token = value.partition(" ")
        token = token.strip() if scheme.lower() == "bearer" else ""
        set_active_user_access_token(token or None)
        user = _USER.set(await verified_email(token) if token else None)
        try:
            await self.app(scope, receive, send)
        finally:
            _USER.reset(user)
            set_active_user_access_token(None)


def header_token_guard(feedback_callback, state_guard):
    """Model guard for the A2A path: allow the turn only for a verified user with a token, else the standard guard.

    `feedback_callback` (the /feedback command) always runs first, as in the Agent Runtime path. The standard guard finds
    no token in the session on this path, so it answers that the user has to authorize (no model call).
    """
    from sgb_agent_auth import get_active_user_access_token

    def guard(callback_context, llm_request):
        response = feedback_callback(callback_context, llm_request)
        if response is not None:
            return response
        if get_active_user_access_token() and current_user():
            return None
        return state_guard(callback_context, llm_request)

    return guard


def user_bound_request_converter(request, part_converter=convert_a2a_part_to_genai_part):
    """ADK's own conversion, with the verified user as the user id (ADK's default is A2A_USER_<context id>)."""
    run_request = convert_a2a_request_to_agent_run_request(request, part_converter)
    run_request.user_id = current_user() or UNVERIFIED_USER
    return run_request


class UserBoundTaskStore(InMemoryTaskStore):
    """Tasks are readable only by the verified user who created them; at most MAX_TASKS are kept."""

    def __init__(self, max_tasks: int = MAX_TASKS):
        super().__init__()
        self.owners: dict[str, str | None] = {}
        self.max_tasks = max_tasks

    async def save(self, task, context=None) -> None:
        user = current_user()
        async with self.lock:
            owner = self.owners.setdefault(task.id, user)
            if owner != user:
                logger.warning("a task update from another user was refused")
                return
            self.tasks[task.id] = task
            while len(self.tasks) > self.max_tasks:
                oldest = next(iter(self.tasks))
                self.tasks.pop(oldest, None)
                self.owners.pop(oldest, None)

    async def get(self, task_id, context=None):
        user = current_user()
        async with self.lock:
            if user is None or self.owners.get(task_id) != user:
                return None
            return self.tasks.get(task_id)


def _screen_key(context) -> tuple[str, str]:
    return (context.user_id, context.session.id)


def keep_screen(tool_context, messages: list[dict]) -> None:
    """Screen sink for build_negotiation_view: the screen of this turn, outside the session state."""
    _SCREENS[_screen_key(tool_context)] = messages


def clear_screen(callback_context):
    """Before every turn: forget a screen a failed earlier turn may have left."""
    _SCREENS.pop(_screen_key(callback_context), None)
    return None


def _prepare_agent_ge(root_agent) -> None:
    """Gemini Enterprise path: the model guard accepts a verified user's token from the request header (ADR-016)."""
    from sgb_agent_auth import require_user_oauth_before_model_callback

    from . import agent as agent_module

    root_agent.before_model_callback = header_token_guard(
        agent_module._feedback_before_model_callback, require_user_oauth_before_model_callback
    )


def _prepare_agent_local(root_agent) -> None:
    """Laptop (ADK_LOCAL_DEV=1): the agent module already has no user guard and uses ambient credentials."""


# One path or the other, chosen once at import time (ADR-016), never mixed inside a function.
_prepare_agent = _prepare_agent_local if is_adk_local_dev() else _prepare_agent_ge


def build_agent_card(url: str) -> AgentCard:
    """The card Gemini Enterprise reads. Protocol 0.3 over JSON-RPC, streaming, and the A2UI v0.9 extension."""
    return AgentCard(
        name="SGB Deal Desk Agent",
        description=(
            "Negotiation preparation for lead buyers: price, volume, price-driver and CBAM trends for an RFQ, with news "
            "risk, shown as charts, tables and key messages. It never calculates or recommends a price."
        ),
        url=url,
        version=AGENT_VERSION,
        protocol_version="0.3.0",
        preferred_transport="JSONRPC",
        capabilities=AgentCapabilities(
            streaming=True,
            extensions=[
                AgentExtension(
                    uri=A2UI_EXTENSION_URI,
                    description="Ability to render A2UI v0.9",
                    required=False,
                    params={"supportedCatalogIds": [a2ui.CATALOG_ID]},
                )
            ],
        ),
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        skills=[
            AgentSkill(
                id="prepare_negotiation",
                name="Prepare a negotiation",
                description="Shows how prices, volumes, price drivers, CBAM cost and risk developed for one RFQ.",
                tags=["procurement", "negotiation", "RFQ", "GOES"],
                examples=["Prepare the negotiation for RFQ DRY-SGB-DE", "Bereite die Verhandlung für RFQ DRY-SGB-DE vor"],
            )
        ],
    )


def a2ui_parts(messages: list[dict]) -> list[Part]:
    """One A2A data part per A2UI message, as the A2UI extension requires."""
    return [Part(root=DataPart(data=message, metadata={"mimeType": A2UI_MIME_TYPE})) for message in messages]


async def _attach_screen(executor_context, final_event):
    """After-agent hook: put this turn's screen into the final status message (and take it out of the box)."""
    messages = _SCREENS.pop((executor_context.user_id, executor_context.session_id), None)
    if not messages:
        return final_event
    try:
        a2ui.validate(messages)
    except a2ui.A2uiError as exc:  # never send a screen the client would reject
        logger.error("A2UI screen not sent, it is not valid: %s", exc)
        return final_event
    size = sum(len(json.dumps(m)) for m in messages)
    if size > SCREEN_WARN_BYTES:  # Gemini Enterprise silently drops a screen above about 1 MB
        logger.warning("A2UI screen is %d KB, close to the size Gemini Enterprise still shows", size // 1024)
    final_event.status.message = Message(
        message_id=uuid.uuid4().hex,
        role=Role.agent,
        parts=a2ui_parts(messages),
        task_id=final_event.task_id,
        context_id=final_event.context_id,
    )
    return final_event


def build_app(url: str | None = None):
    """The A2A application (Starlette, behind the user middleware). `url` is the public service URL (AGENT_URL)."""
    from .agent import app as adk_app

    _prepare_agent(adk_app.root_agent)
    adk_app.root_agent.before_agent_callback = clear_screen
    negotiation_tool.SCREEN_SINK = keep_screen

    service_url = (url or os.environ.get("AGENT_URL") or "http://localhost:8080").rstrip("/")

    def executor(runner: Runner) -> A2aAgentExecutor:
        config = A2aAgentExecutorConfig(
            request_converter=user_bound_request_converter,
            execute_interceptors=[ExecuteInterceptor(after_agent=_attach_screen)],
        )
        return A2aAgentExecutor(runner=runner, config=config)

    runner = Runner(
        app=adk_app,
        session_service=InMemorySessionService(),
        artifact_service=InMemoryArtifactService(),
        memory_service=InMemoryMemoryService(),
    )
    return UserTokenMiddleware(
        to_a2a(
            adk_app.root_agent,
            agent_card=build_agent_card(service_url + "/"),
            runner=runner,
            task_store=UserBoundTaskStore(),
            agent_executor_factory=executor,
        )
    )


def __getattr__(name: str):  # `app` is built on first use, so importing this module for its helpers stays cheap
    if name == "app":
        built = build_app()
        globals()["app"] = built
        return built
    raise AttributeError(name)
