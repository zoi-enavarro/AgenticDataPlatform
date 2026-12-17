"""Tool checks recognise async tools and require every registered tool in tools.own."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agents" / "scripts"))

import agent_check  # noqa: E402

GUARD = agent_check._NEGATIVE_GUARDRAIL


def _tool(name: str, guarded: bool, is_async: bool) -> str:
    keyword = "async def" if is_async else "def"
    line = f"    {GUARD} the user asks for something else.\n" if guarded else ""
    return f'{keyword} {name}(x):\n    """Does {name}.\n{line}    """\n    return x\n\n'


def _agent(tools_src: str, own: list[str], agent_py: str = "") -> tuple[tempfile.TemporaryDirectory, Path]:
    tmp = tempfile.TemporaryDirectory()
    agent_dir = Path(tmp.name) / "demo_agent"
    tools_dir = agent_dir / "demo_agent" / "tools"
    tools_dir.mkdir(parents=True)
    (tools_dir / "mod.py").write_text(tools_src, encoding="utf-8")
    (agent_dir / "demo_agent" / "agent.py").write_text(agent_py, encoding="utf-8")
    return tmp, agent_dir


class GuardrailTest(unittest.TestCase):
    def _guardrail(self, async_guarded: bool, is_async: bool = True) -> list[str]:
        src = "".join(_tool(f"t{i}", True, False) for i in range(5)) + _tool("t5", async_guarded, is_async)
        names = [f"t{i}" for i in range(6)]
        tmp, agent_dir = _agent(src, names)
        with tmp:
            return agent_check._check_tool_guardrails(agent_dir, {"own": names})

    def test_async_tool_with_guardrail_passes(self):
        self.assertEqual(self._guardrail(True), [])

    def test_async_tool_without_guardrail_fails(self):
        problems = self._guardrail(False)
        self.assertEqual(len(problems), 1)
        self.assertIn("'t5'", problems[0])

    def test_guardrail_of_following_async_tool_is_not_attributed(self):
        src = _tool("a", False, False) + _tool("b", True, True)
        names = ["a", "b", "c", "d", "e", "f"]
        tmp, agent_dir = _agent(src + "".join(_tool(n, True, False) for n in names[2:]), names)
        with tmp:
            problems = agent_check._check_tool_guardrails(agent_dir, {"own": names})
        self.assertEqual(len(problems), 1)
        self.assertIn("'a'", problems[0])

    def test_sync_tool_still_checked(self):
        self.assertEqual(self._guardrail(True, is_async=False), [])
        self.assertEqual(len(self._guardrail(False, is_async=False)), 1)


class RegisteredToolsTest(unittest.TestCase):
    SRC = (
        _tool("sync_tool", False, False)
        + _tool("async_tool", False, True)
        + _tool("save", False, False)
        + _tool("save_local", False, False)
        + "def _helper():\n    pass\n"
    )

    def _problems(self, own: list[str], agent_py: str, extra: dict[str, str] | None = None) -> list[str]:
        tmp, agent_dir = _agent(self.SRC, own, agent_py)
        with tmp:
            for rel, text in (extra or {}).items():
                target = agent_dir / "demo_agent" / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            return agent_check._check_registered_tools_declared(agent_dir, {"own": own})

    def test_all_declared_passes(self):
        code = "root_agent = LlmAgent(tools=[sync_tool, async_tool])\n"
        self.assertEqual(self._problems(["sync_tool", "async_tool"], code), [])

    def test_undeclared_async_tool_fails(self):
        code = "root_agent = LlmAgent(tools=[sync_tool, async_tool])\n"
        problems = self._problems(["sync_tool"], code)
        self.assertEqual(len(problems), 1)
        self.assertIn("'async_tool'", problems[0])

    def test_declared_but_unregistered_is_not_reported_here(self):
        self.assertEqual(self._problems(["sync_tool", "async_tool"], "root_agent = LlmAgent(tools=[sync_tool])\n"), [])

    def test_tools_variable_is_resolved(self):
        code = "_tools = [sync_tool, async_tool]\nroot_agent = LlmAgent(tools=_tools)\n"
        problems = self._problems(["sync_tool"], code)
        self.assertEqual(len(problems), 1)
        self.assertIn("'async_tool'", problems[0])

    def test_variable_assigned_in_both_branches_is_resolved(self):
        code = (
            "if LOCAL:\n    _tools = [sync_tool]\nelse:\n    _tools = [sync_tool, async_tool]\n"
            "root_agent = LlmAgent(tools=_tools)\n"
        )
        self.assertEqual(len(self._problems(["sync_tool"], code)), 1)

    def test_wrapped_tool_is_found(self):
        code = "root_agent = LlmAgent(tools=[Wrapper(func=sync_tool), OtherWrapper(func=async_tool)])\n"
        problems = self._problems(["sync_tool"], code)
        self.assertEqual(len(problems), 1)
        self.assertIn("'async_tool'", problems[0])

    def test_wrapped_tool_in_variable_is_found(self):
        code = "_tools = [Wrapper(func=async_tool)]\nroot_agent = LlmAgent(tools=_tools)\n"
        self.assertEqual(len(self._problems([], code)), 1)

    def test_agent_in_subfolder_is_scanned(self):
        extra = {"workflow/steps.py": "step = LlmAgent(tools=[async_tool])\n"}
        self.assertEqual(len(self._problems([], "", extra)), 1)

    def test_local_variant_does_not_need_declaring(self):
        code = (
            "if LOCAL:\n    _tools = [save_local]\nelse:\n    _tools = [Wrapper(func=save)]\n"
            "root_agent = LlmAgent(tools=_tools)\n"
        )
        self.assertEqual(self._problems(["save"], code), [])

    def test_local_variant_alone_does_not_hide_missing_deployed_tool(self):
        code = (
            "if LOCAL:\n    _tools = [save_local]\nelse:\n    _tools = [Wrapper(func=save)]\n"
            "root_agent = LlmAgent(tools=_tools)\n"
        )
        problems = self._problems([], code)
        self.assertEqual(len(problems), 1)
        self.assertIn("'save'", problems[0])

    def test_unresolvable_entries_are_ignored(self):
        code = "root_agent = LlmAgent(tools=[AgentTool(agent=x), imported_tool, _helper, *OTHER])\n"
        self.assertEqual(self._problems([], code), [])

    def test_syntax_error_is_reported_not_swallowed(self):
        problems = self._problems(["sync_tool"], "root_agent = LlmAgent(tools=[\n")
        self.assertEqual(len(problems), 1)
        self.assertIn("cannot read", problems[0])


if __name__ == "__main__":
    unittest.main()
