"""The A2A server around the agent: its card, how the A2UI screen is attached to the reply, and where data comes from."""

from __future__ import annotations

import asyncio
import shutil
from types import SimpleNamespace

import pytest
from a2a.types import TaskState, TaskStatus, TaskStatusUpdateEvent
from google.adk.sessions import InMemorySessionService

from sgb_deal_desk_agent import a2a_app
from sgb_deal_desk_agent.tools import history_store, negotiation_tool as nt, rfq_source
from sgb_deal_desk_agent.tools._http import SourceError
from sgb_deal_desk_agent.view import a2ui, store

import test_negotiation_tool as helpers


def _screen():
    s = a2ui.Surface()
    return s.messages(s.column([s.text("hello", "h1")]))


def test_the_card_declares_a2a_0_3_json_rpc_and_the_a2ui_extension():
    card = a2a_app.build_agent_card("https://deal-desk.example/")
    assert card.protocol_version == "0.3.0" and card.preferred_transport == "JSONRPC" and card.capabilities.streaming
    ext = card.capabilities.extensions[0]
    assert ext.uri == "https://a2ui.org/a2a-extension/a2ui/v0.9" and ext.required is False
    assert ext.params["supportedCatalogIds"] == [a2ui.CATALOG_ID] and card.url == "https://deal-desk.example/"


def test_each_a2ui_message_is_its_own_data_part_with_the_extension_mime_type():
    messages = _screen()
    parts = a2a_app.a2ui_parts(messages)
    assert [p.root.data for p in parts] == messages
    assert all(p.root.metadata == {"mimeType": "application/json+a2ui"} for p in parts)


def _run_hook(screen, user="u", session_id="s"):
    a2a_app._SCREENS.clear()
    if screen is not None:
        a2a_app._SCREENS[(user, session_id)] = screen
    ctx = SimpleNamespace(app_name="a", user_id=user, session_id=session_id)
    event = TaskStatusUpdateEvent(task_id="t1", context_id="c1", status=TaskStatus(state=TaskState.completed), final=True)
    return asyncio.run(a2a_app._attach_screen(ctx, event))


def test_the_screen_is_attached_to_the_final_message_and_taken_out_of_the_box():
    event = _run_hook(_screen())
    assert len(event.status.message.parts) == 2 and event.status.message.task_id == "t1"
    assert not a2a_app._SCREENS, "an old screen must not be sent again on the next turn"


def test_a_turn_without_a_screen_is_left_alone():
    assert _run_hook(None).status.message is None


def test_an_invalid_screen_is_not_sent_and_not_kept():
    broken = _screen()
    broken[1]["updateComponents"]["components"][0]["component"] = "Chart"
    assert _run_hook(broken).status.message is None and not a2a_app._SCREENS


def test_another_users_screen_is_never_attached():
    a2a_app._SCREENS.clear()
    a2a_app._SCREENS[("a@x", "s")] = _screen()
    ctx = SimpleNamespace(app_name="a", user_id="b@x", session_id="s")
    event = TaskStatusUpdateEvent(task_id="t1", context_id="c1", status=TaskStatus(state=TaskState.completed), final=True)
    assert asyncio.run(a2a_app._attach_screen(ctx, event)).status.message is None
    a2a_app._SCREENS.clear()


def test_the_tool_hands_the_screen_to_the_sink_not_to_the_state():
    a2a_app._SCREENS.clear()
    ctx = SimpleNamespace(user_id="a@x", session=SimpleNamespace(id="s"), state={})
    a2a_app.keep_screen(ctx, _screen())
    assert ("a@x", "s") in a2a_app._SCREENS and ctx.state == {}
    a2a_app.clear_screen(ctx)
    assert not a2a_app._SCREENS, "a new turn starts without the screen of an earlier, failed turn"


def test_the_chart_store_returns_data_urls_when_asked(monkeypatch):
    monkeypatch.setenv("SGB_CHART_STORE", "data_url")
    url = store.chart_store_from_env().save("c", b"\x89PNG")
    assert url.startswith("data:image/png;base64,")


def test_the_chart_store_is_a_local_folder_by_default(monkeypatch, tmp_path):
    monkeypatch.delenv("SGB_CHART_STORE", raising=False)
    assert store.chart_store_from_env(tmp_path).save("c", b"x") == "charts/c.png"


def test_the_rfq_workbook_is_read_from_a_bucket(tmp_path, monkeypatch):
    source = tmp_path / "rfq.xlsx"
    helpers.workbook(source, helpers.ROWS)

    class Blob:
        def __init__(self, name):
            self.name = name

        def download_to_filename(self, target):
            assert self.name == "pilot/rfq.xlsx"
            shutil.copy(source, target)

    class Bucket:
        def __init__(self, name):
            assert name == "my-bucket"

        def blob(self, name):
            return Blob(name)

    monkeypatch.setattr(history_store, "_gcs_client", lambda: SimpleNamespace(bucket=Bucket))
    rows = rfq_source.read_rows("gs://my-bucket/pilot/rfq.xlsx")
    assert rows[0]["supplier"] == "LTC, IT" and rows[0]["price"] == 3.35


def test_a_bucket_failure_is_a_source_error(monkeypatch):
    def boom():
        raise RuntimeError("403 forbidden")

    monkeypatch.setattr(history_store, "_gcs_client", boom)
    with pytest.raises(SourceError, match="cannot be read from gs://b/x.xlsx"):
        rfq_source.read_rows("gs://b/x.xlsx")
    with pytest.raises(SourceError, match="not a gs://"):
        rfq_source.read_rows("gs://bucket-only")


# --- the user's token and identity (ADR-016) -------------------------------------------------------------------------------


def _call_through_middleware(headers, monkeypatch, email="a@sgb-smit.group"):
    from sgb_agent_auth import get_active_user_access_token

    async def fake_verified(token):
        return email if token == "ya29.abc" else None

    monkeypatch.setattr(a2a_app, "verified_email", fake_verified)
    seen = []

    async def inner(scope, receive, send):
        seen.append((get_active_user_access_token(), a2a_app.current_user()))

    async def go():
        await a2a_app.UserTokenMiddleware(inner)({"type": "http", "headers": headers}, None, None)

    asyncio.run(go())
    return seen[0], (get_active_user_access_token(), a2a_app.current_user())


def test_the_bearer_token_and_its_verified_user_hold_for_the_length_of_the_request(monkeypatch):
    during, after = _call_through_middleware([(b"authorization", b"Bearer ya29.abc")], monkeypatch)
    assert during == ("ya29.abc", "a@sgb-smit.group") and after == (None, None)


def test_a_missing_or_other_authorization_header_gives_no_token_and_no_user(monkeypatch):
    assert _call_through_middleware([], monkeypatch)[0] == (None, None)
    assert _call_through_middleware([(b"authorization", b"Basic abc")], monkeypatch)[0] == (None, None)


def test_a_token_google_does_not_know_gives_no_user(monkeypatch):
    during, _ = _call_through_middleware([(b"authorization", b"Bearer ya29.fake")], monkeypatch)
    assert during == ("ya29.fake", None)


class _Reply:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


def _fake_tokeninfo(monkeypatch, status, body, calls):
    class Client:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, data):
            calls.append((url, sorted(data)))
            return _Reply(status, body)

    monkeypatch.setattr(a2a_app.httpx, "AsyncClient", Client)
    a2a_app._IDENTITIES.clear()


def test_the_user_is_the_verified_email_and_the_token_is_sent_in_the_body_not_the_url(monkeypatch):
    calls = []
    _fake_tokeninfo(monkeypatch, 200, {"email": "a@x", "email_verified": "true", "azp": "client-1", "expires_in": "3000"}, calls)
    monkeypatch.delenv(a2a_app.ENV_EXPECTED_CLIENT, raising=False)
    assert asyncio.run(a2a_app.verified_email("ya29.abc")) == "a@x"
    assert asyncio.run(a2a_app.verified_email("ya29.abc")) == "a@x" and len(calls) == 1, "cached per token"
    assert calls[0] == (a2a_app.TOKENINFO_URL, ["access_token"])


def test_an_unverified_email_or_another_oauth_client_is_refused(monkeypatch):
    _fake_tokeninfo(monkeypatch, 200, {"email": "a@x", "email_verified": "false"}, [])
    assert asyncio.run(a2a_app.verified_email("t1")) is None
    _fake_tokeninfo(monkeypatch, 200, {"email": "a@x", "email_verified": "true", "azp": "gcloud-client"}, [])
    monkeypatch.setenv(a2a_app.ENV_EXPECTED_CLIENT, "our-client")
    assert asyncio.run(a2a_app.verified_email("t2")) is None
    _fake_tokeninfo(monkeypatch, 400, {"error": "invalid_token"}, [])
    assert asyncio.run(a2a_app.verified_email("t3")) is None


def test_the_session_belongs_to_the_verified_user_not_to_the_conversation_id(monkeypatch):
    request = SimpleNamespace(context_id="ctx-1")
    monkeypatch.setattr(a2a_app, "convert_a2a_request_to_agent_run_request",
                        lambda req, conv: SimpleNamespace(user_id=f"A2A_USER_{req.context_id}", session_id=req.context_id))
    token = a2a_app._USER.set("b@x")
    try:
        run = a2a_app.user_bound_request_converter(request)
    finally:
        a2a_app._USER.reset(token)
    assert run.user_id == "b@x" and run.session_id == "ctx-1"
    assert a2a_app.user_bound_request_converter(request).user_id == a2a_app.UNVERIFIED_USER


def test_a_task_is_readable_only_by_its_user_and_old_tasks_are_dropped():
    store_ = a2a_app.UserBoundTaskStore(max_tasks=2)

    async def as_user(user, coro_fn):
        token = a2a_app._USER.set(user)
        try:
            return await coro_fn()
        finally:
            a2a_app._USER.reset(token)

    async def go():
        task = SimpleNamespace(id="t1")
        await as_user("a@x", lambda: store_.save(task))
        assert await as_user("a@x", lambda: store_.get("t1")) is task
        assert await as_user("b@x", lambda: store_.get("t1")) is None
        assert await as_user(None, lambda: store_.get("t1")) is None
        await as_user("b@x", lambda: store_.save(SimpleNamespace(id="t1")))  # another user cannot overwrite it
        assert await as_user("a@x", lambda: store_.get("t1")) is task
        for i in (2, 3):
            await as_user("a@x", lambda i=i: store_.save(SimpleNamespace(id=f"t{i}")))
        assert await as_user("a@x", lambda: store_.get("t1")) is None and len(store_.tasks) == 2

    asyncio.run(go())


def test_the_guard_lets_a_turn_through_only_for_a_verified_user_with_a_token():
    from sgb_agent_auth import set_active_user_access_token

    blocked = object()
    guard = a2a_app.header_token_guard(lambda c, r: None, lambda c, r: blocked)
    set_active_user_access_token(None)
    assert guard(None, None) is blocked, "no token: the standard guard decides (and blocks)"
    set_active_user_access_token("ya29.abc")
    try:
        assert guard(None, None) is blocked, "a token nobody could verify is not enough"
        user = a2a_app._USER.set("a@x")
        try:
            assert guard(None, None) is None
        finally:
            a2a_app._USER.reset(user)
    finally:
        set_active_user_access_token(None)


def test_a_feedback_command_is_answered_before_the_token_check():
    answer = object()
    guard = a2a_app.header_token_guard(lambda c, r: answer, lambda c, r: pytest.fail("must not be reached"))
    assert guard(None, None) is answer


def test_the_deployed_store_reaches_cloud_storage_with_the_engines_identity(monkeypatch):
    # ADR-010 §10: the engine's Agent Identity (application default credentials on Agent Runtime) reads its own
    # bucket, never the user's token, so no user needs a binding on the bucket.
    from google.cloud import storage
    from sgb_agent_auth import DelegatedUserCredentials, set_active_user_access_token

    captured: dict = {}
    monkeypatch.setattr(storage, "Client", lambda **kw: captured.update(kw) or "client")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "some-project")
    set_active_user_access_token("ya29.abc")
    try:
        assert history_store._gcs_client_ge() == "client"
    finally:
        set_active_user_access_token(None)
    assert captured == {"project": "some-project"}
    assert not any(isinstance(v, DelegatedUserCredentials) for v in captured.values())
