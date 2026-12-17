"""User-authorized tool wrapper that also hands `tool_context` to the function."""

from __future__ import annotations

import inspect
from typing import Any

from sgb_agent_auth import GeminiEnterpriseUserAuthorizedTool


class StatefulUserAuthorizedTool(GeminiEnterpriseUserAuthorizedTool):
    """Like the shared wrapper, but passes `tool_context` to functions that declare it.

    The shared wrapper calls `func(**args)` with the model's arguments only, so `save_to_onedrive(tool_context)`
    crashed in the live runtime with "missing 1 required positional argument: 'tool_context'". The same fix is
    in the order confirmation agent (copied on purpose: agents do not import from each other).
    """

    async def run_async(self, *, args: dict[str, Any], tool_context: Any) -> Any:
        if "tool_context" in inspect.signature(self.func).parameters:
            args = {**args, "tool_context": tool_context}
        return await super().run_async(args=args, tool_context=tool_context)
