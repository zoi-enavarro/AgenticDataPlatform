"""Every tool name the model is told to call must be a registered tool.

The model calls what the prompt names. A name that is only a Python alias,
or an MCP tool outside mcp_docx._MCP_TOOLS, produces a tool-not-found error,
and the model then guesses."""

from __future__ import annotations

import ast
import re
import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.agent_bootstrap import register_agent_package  # noqa: E402

register_agent_package()

from sgb_contract_agent import mcp_docx  # noqa: E402
from sgb_contract_agent.agent import root_agent  # noqa: E402

_PKG = _REPO / "sgb_contract_agent"
_TOOL_NAME = re.compile(
    r"\b((?:extract|generate|fill|load|validate|append|verify)_[a-z0-9_]+)\b"
)
# Python helpers named in prose that are not tools.
_NOT_TOOLS = {"load_memory"}


def _registered() -> set[str]:
    names = set(mcp_docx._MCP_TOOLS) | {"load_memory", "preload_memory"}
    for tool in root_agent.tools:
        name = getattr(tool, "__name__", None) or getattr(tool, "name", None)
        if name:
            names.add(name)
    return names


def _prose_strings(path: Path) -> list[str]:
    """String constants that read like instructions (contain a space)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and " " in node.value
    ]


class TestToolNameConsistency(unittest.TestCase):
    def setUp(self):
        self.registered = _registered()

    def _unknown(self, text: str) -> set[str]:
        return {
            n for n in _TOOL_NAME.findall(text)
            if n not in self.registered and n not in _NOT_TOOLS
        }

    def test_instruction_names_only_registered_tools(self):
        text = (_PKG / "instructions" / "contract_review.md").read_text(encoding="utf-8")
        self.assertEqual(self._unknown(text), set())

    def test_callback_instructions_name_only_registered_tools(self):
        unknown: set[str] = set()
        for s in _prose_strings(_PKG / "callbacks.py"):
            unknown |= self._unknown(s)
        self.assertEqual(unknown, set())


if __name__ == "__main__":
    unittest.main()
