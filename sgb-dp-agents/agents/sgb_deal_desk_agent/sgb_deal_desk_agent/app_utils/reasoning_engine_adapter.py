"""Serve the reasoning_engine ``{class_method, input}`` contract over HTTP.

Adapted from agents-cli 1.9.0. Gemini Enterprise (ADK registration) and the
Vertex AI console playground call a deployed engine through this contract:
Agent Engine forwards to ``/api/reasoning_engine`` and
``/api/stream_reasoning_engine``. Without these routes the agent deploys but
cannot be used from Gemini Enterprise.
"""

from __future__ import annotations

import inspect
import json

from typing import Any

from fastapi import FastAPI, HTTPException, Request, encoders, responses
from sgb_agent_auth import (
    cache_session_auth,
    normalize_authorizations,
    set_active_user_access_token,
    set_invocation_auth,
)
from starlette.concurrency import iterate_in_threadpool, run_in_threadpool
from vertexai.agent_engines.templates.adk import AdkApp

from . import services


def _no_op_instrumentor_builder(*args: Any, **kwargs: Any) -> None:
    """No-op so set_up() keeps the startup instrumentor and generate_content spans."""
    return None


def _capture_invocation_auth(kwargs: dict[str, Any]) -> None:
    """Extract unredacted authorizations from reasoning_engine request kwargs (ADR-016)."""
    raw_auth: dict[str, Any] = {}
    if isinstance(kwargs.get("authorizations"), dict):
        raw_auth.update(kwargs["authorizations"])
    req_json = kwargs.get("request_json")
    if isinstance(req_json, str) and req_json.strip():
        try:
            parsed = json.loads(req_json)
            if isinstance(parsed, dict) and isinstance(parsed.get("authorizations"), dict):
                raw_auth.update(parsed["authorizations"])
        except Exception:
            pass
    elif isinstance(req_json, dict) and isinstance(req_json.get("authorizations"), dict):
        raw_auth.update(req_json["authorizations"])

    norm = normalize_authorizations(raw_auth)
    set_invocation_auth(norm or None)
    session_id = kwargs.get("session_id")
    if not session_id and isinstance(req_json, str) and req_json.strip():
        try:
            parsed = json.loads(req_json)
            if isinstance(parsed, dict):
                session_id = parsed.get("session_id") or parsed.get("session")
        except Exception:
            pass
    if session_id and norm:
        cache_session_auth(str(session_id), norm)


def attach_reasoning_engine_routes(app: FastAPI) -> None:
    """Register reasoning_engine routes that dispatch to an AdkApp."""
    runtime: AdkApp | None = None
    streaming_methods: set[str] = set()
    sync_methods: set[str] = set()

    def get_runtime() -> AdkApp:
        nonlocal runtime, streaming_methods, sync_methods
        if runtime is None:
            from ..agent import app as adk_app

            # Reuse the process-wide services so sessions and memories are shared
            # with the ADK web routes (see services.py).
            runtime = AdkApp(
                app=adk_app,
                session_service_builder=services.get_session_service,
                artifact_service_builder=services.get_artifact_service,
                memory_service_builder=services.get_memory_service,
                instrumentor_builder=_no_op_instrumentor_builder,
            )
            runtime.set_up()
            operations = runtime.register_operations()
            streaming_methods = set(operations.get("stream", [])) | set(operations.get("async_stream", []))
            sync_methods = set(operations.get("", [])) | set(operations.get("async", []))
        return runtime

    def resolve_method(class_method: str, *, streaming: bool):
        allowed_runtime = get_runtime()
        allowed = streaming_methods if streaming else sync_methods
        if class_method not in allowed:
            raise HTTPException(status_code=404, detail=f"Unsupported reasoning_engine method: {class_method!r}")
        return getattr(allowed_runtime, class_method)

    @app.post("/api/stream_reasoning_engine")
    async def stream_query(request: Request) -> responses.StreamingResponse:
        body = await request.json()
        if isinstance(body, str):
            body = json.loads(body)
        class_method = body.get("class_method", "stream_query")
        method = resolve_method(class_method, streaming=True)
        kwargs = body.get("input") or body.get("kwargs") or {}
        if isinstance(kwargs, str):
            kwargs = json.loads(kwargs)
        _capture_invocation_auth(kwargs)
        stream = await method(**kwargs) if inspect.iscoroutinefunction(method) else method(**kwargs)

        async def generator():
            try:
                if hasattr(stream, "__aiter__"):
                    async for event in stream:
                        yield json.dumps(encoders.jsonable_encoder(event)) + "\n"
                else:
                    async for event in iterate_in_threadpool(stream):
                        yield json.dumps(encoders.jsonable_encoder(event)) + "\n"
            finally:
                set_invocation_auth(None)
                set_active_user_access_token(None)

        return responses.StreamingResponse(content=generator(), media_type="application/json")

    @app.post("/api/reasoning_engine")
    async def query(request: Request) -> responses.JSONResponse:
        body = await request.json()
        if isinstance(body, str):
            body = json.loads(body)
        class_method = body.get("class_method", "query")
        method = resolve_method(class_method, streaming=False)
        kwargs = body.get("input") or body.get("kwargs") or {}
        if isinstance(kwargs, str):
            kwargs = json.loads(kwargs)
        _capture_invocation_auth(kwargs)
        try:
            if inspect.iscoroutinefunction(method):
                output = await method(**kwargs)
            else:
                output = await run_in_threadpool(method, **kwargs)
        finally:
            set_invocation_auth(None)
            set_active_user_access_token(None)
        return responses.JSONResponse(content=encoders.jsonable_encoder({"output": output}))
