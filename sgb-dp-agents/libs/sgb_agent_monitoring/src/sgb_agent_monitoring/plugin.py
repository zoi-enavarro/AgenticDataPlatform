"""FeedbackPlugin: ADR-011 operational telemetry (latency/tokens/tool calls).

New code — Omar's interim /feedback work (templates/agent/{{name}}/) only
covers user-submitted feedback, not this half of ADR-011. Emits through the
same shared log name as emitter.py's emit_feedback_event, via
emit_interaction_event, so both event types land in the same BigQuery table
(see docs/01-agent-architecture/feedback-and-telemetry.md).
"""
from __future__ import annotations

import logging
import time
from typing import Any

from google.adk.plugins.base_plugin import BasePlugin

from .emitter import emit_interaction_event

_logger = logging.getLogger("sgb_agent_monitoring.plugin")


class _TurnState:
    def __init__(self) -> None:
        self.start = time.monotonic()
        self.tool_calls: list[dict[str, Any]] = []
        self._tool_starts: dict[str, list[float]] = {}
        self.input_tokens = 0
        self.output_tokens = 0
        self.model = ""
        self.error = False
        self.finalized = False

    def start_tool(self, name: str) -> None:
        self._tool_starts.setdefault(name, []).append(time.monotonic())

    def finish_tool(self, name: str, success: bool) -> None:
        starts = self._tool_starts.get(name)
        start = starts.pop() if starts else time.monotonic()
        duration_ms = int((time.monotonic() - start) * 1000)
        self.tool_calls.append({"name": name, "success": success, "duration_ms": duration_ms})

    def add_usage(self, model: str | None, usage_metadata: Any) -> None:
        if model:
            self.model = model
        if usage_metadata is not None:
            self.input_tokens += getattr(usage_metadata, "prompt_token_count", None) or 0
            self.output_tokens += getattr(usage_metadata, "candidates_token_count", None) or 0


class FeedbackPlugin(BasePlugin):
    """ADK plugin emitting one `agent_interaction` event per turn (ADR-011)."""

    def __init__(
        self, *, agent_name: str, agent_version: str, environment: str, salt: str, completions_offloader: Any = None
    ) -> None:
        super().__init__(name="sgb_agent_monitoring")
        self._agent_name = agent_name
        self._agent_version = agent_version
        self._environment = environment
        self._salt = salt
        self._turns: dict[str, _TurnState] = {}
        self._completions_offloader = completions_offloader

    async def before_run_callback(self, *, invocation_context):
        self._turns[invocation_context.invocation_id] = _TurnState()

    async def before_tool_callback(self, *, tool, tool_args, tool_context):
        turn = self._turns.get(tool_context.invocation_id)
        if turn:
            turn.start_tool(tool.name)

    async def after_tool_callback(self, *, tool, tool_args, tool_context, result):
        turn = self._turns.get(tool_context.invocation_id)
        if turn:
            turn.finish_tool(tool.name, success=True)

    async def on_tool_error_callback(self, *, tool, tool_args, tool_context, error):
        turn = self._turns.get(tool_context.invocation_id)
        if turn:
            turn.finish_tool(tool.name, success=False)

    async def after_model_callback(self, *, callback_context, llm_response):
        turn = self._turns.get(callback_context.invocation_id)
        if turn:
            turn.add_usage(llm_response.model_version, llm_response.usage_metadata)
            if getattr(llm_response, "error_code", None):
                turn.error = True

    async def after_run_callback(self, *, invocation_context):
        self._finalize(invocation_context)

    async def on_run_error_callback(self, *, invocation_context, error):
        turn = self._turns.get(invocation_context.invocation_id)
        if turn:
            turn.error = True
        self._finalize(invocation_context)

    def _finalize(self, invocation_context) -> None:
        turn = self._turns.pop(invocation_context.invocation_id, None)
        if turn is None or turn.finalized:
            return
        turn.finalized = True
        try:
            event_id = emit_interaction_event(
                ctx=invocation_context,
                agent_name=self._agent_name,
                agent_version=self._agent_version,
                environment=self._environment,
                salt=self._salt,
                latency_ms=int((time.monotonic() - turn.start) * 1000),
                model=turn.model,
                input_tokens=turn.input_tokens,
                output_tokens=turn.output_tokens,
                error=turn.error,
                tool_calls=turn.tool_calls,
            )
            if self._completions_offloader is not None:
                self._completions_offloader.offload(event_id, {"tool_calls": turn.tool_calls})
        except Exception:  # noqa: BLE001 - telemetry must never break a user turn
            _logger.warning("sgb_agent_monitoring: failed to emit interaction event", exc_info=True)
