"""Reverse tool check in `check`: a tool registered on an agent must be listed in tools.own."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import tasks

TOOLS_PY = '''
def sync_tool(x):
    """CRITICAL: Never use this tool if nothing applies."""


async def async_tool(x):
    """CRITICAL: Never use this tool if nothing applies."""


def tool(x):
    pass


def tool_local(x):
    pass


def lonely_local(x):
    pass


def _private(x):
    pass
'''


class TestRegisteredToolsDeclared(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.agent_dir = Path(self._tmp.name) / "demo_agent"
        pkg = self.agent_dir / "demo_agent"
        (pkg / "tools").mkdir(parents=True)
        (pkg / "workflow").mkdir()
        (pkg / "tools" / "tools.py").write_text(TOOLS_PY, encoding="utf-8")

    def problems(self, agent_py: str, own: list[str], workflow: str | None = None) -> list[str]:
        pkg = self.agent_dir / "demo_agent"
        (pkg / "agent.py").write_text(agent_py, encoding="utf-8")
        if workflow is not None:
            (pkg / "workflow" / "sub.py").write_text(workflow, encoding="utf-8")
        return tasks._check_registered_tools_declared(self.agent_dir, {"own": own})

    def test_all_declared_passes(self) -> None:
        agent = "root = LlmAgent(tools=[sync_tool, async_tool])\n"
        self.assertEqual(self.problems(agent, ["sync_tool", "async_tool"]), [])

    def test_async_tool_missing_from_manifest_fails(self) -> None:
        agent = "root = LlmAgent(tools=[sync_tool, async_tool])\n"
        found = self.problems(agent, ["sync_tool"])
        self.assertEqual(len(found), 1)
        self.assertIn("async_tool", found[0])

    def test_tools_variable_is_followed(self) -> None:
        agent = "_tools = [sync_tool, async_tool]\nroot = LlmAgent(tools=_tools)\n"
        self.assertIn("async_tool", self.problems(agent, ["sync_tool"])[0])

    def test_branches_assigning_the_variable_are_all_scanned(self) -> None:
        agent = (
            "if LOCAL:\n    _tools = [sync_tool]\nelse:\n    _tools = [sync_tool, async_tool]\n"
            "root = LlmAgent(tools=_tools)\n"
        )
        self.assertIn("async_tool", self.problems(agent, ["sync_tool"])[0])

    def test_wrapped_tool_is_unwrapped(self) -> None:
        agent = "root = LlmAgent(tools=[UserAuthorizedTool(func=async_tool)])\n"
        self.assertIn("async_tool", self.problems(agent, [])[0])

    def test_workflow_modules_are_scanned(self) -> None:
        found = self.problems("root = LlmAgent(tools=[])\n", [], workflow="sub = LlmAgent(tools=[async_tool])\n")
        self.assertIn("async_tool", found[0])

    def test_toolsets_agent_tools_and_splats_are_ignored(self) -> None:
        agent = "root = LlmAgent(tools=[PreloadMemoryTool(), AgentTool(agent=sub), build_mcp(), google_search, *OTHER])\n"
        self.assertEqual(self.problems(agent, []), [])

    def test_local_twin_of_a_declared_tool_and_private_helpers_are_ignored(self) -> None:
        agent = "root = LlmAgent(tools=[tool_local, _private])\n"
        self.assertEqual(self.problems(agent, []), [])

    def test_local_function_without_a_base_tool_is_reported(self) -> None:
        agent = "root = LlmAgent(tools=[lonely_local])\n"
        self.assertIn("lonely_local", self.problems(agent, [])[0])

    def test_syntax_error_in_agent_module_is_reported(self) -> None:
        found = self.problems("def broken(:\n", [])
        self.assertEqual(len(found), 1)
        self.assertIn("cannot read agent code", found[0])

class TestGuardrailMatchesAsyncDef(unittest.TestCase):
    def test_async_tool_without_guardrail_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "demo_agent"
            tools = agent_dir / "demo_agent" / "tools"
            tools.mkdir(parents=True)
            names = [f"t{i}" for i in range(tasks._GUARDRAIL_THRESHOLD)] + ["async_tool"]
            body = "".join(f'def {n}(x):\n    """CRITICAL: Never use this tool if x."""\n\n\n' for n in names[:-1])
            body += 'async def async_tool(x):\n    """Does something."""\n'
            (tools / "t.py").write_text(body, encoding="utf-8")
            found = tasks._check_tool_guardrails(agent_dir, {"own": names})
            self.assertEqual(len(found), 1)
            self.assertIn("async_tool", found[0])

    def test_async_tool_with_guardrail_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "demo_agent"
            tools = agent_dir / "demo_agent" / "tools"
            tools.mkdir(parents=True)
            names = [f"t{i}" for i in range(tasks._GUARDRAIL_THRESHOLD)] + ["async_tool"]
            body = "".join(f'async def {n}(x):\n    """CRITICAL: Never use this tool if x."""\n\n\n' for n in names)
            (tools / "t.py").write_text(body, encoding="utf-8")
            self.assertEqual(tasks._check_tool_guardrails(agent_dir, {"own": names}), [])


if __name__ == "__main__":
    unittest.main()
