"""Verify that quality gates in sgb-dp-agents/tasks.py and sgb-dp-pipeline-templates/agents/scripts/ stay in lockstep."""

from __future__ import annotations

import ast
import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _candidate_templates_repos(repo_root: Path = REPO_ROOT) -> list[Path]:
    candidates: list[Path] = []
    env_path = os.environ.get("SGB_PIPELINE_TEMPLATES")
    if env_path:
        candidates.append(Path(env_path))
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "--git-common-dir"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        common_dir = Path(proc.stdout.strip())
        if not common_dir.is_absolute():
            common_dir = repo_root / common_dir
        candidates.append(common_dir.resolve().parent.parent / "sgb-dp-pipeline-templates")
    candidates.append(repo_root.parent / "sgb-dp-pipeline-templates")
    return candidates


def _resolve_templates_repo(repo_root: Path = REPO_ROOT) -> Path | None:
    for candidate in _candidate_templates_repos(repo_root):
        scripts = candidate / "agents" / "scripts"
        if (scripts / "agent_check.py").is_file():
            return candidate
    return None


TEMPLATES_REPO = _resolve_templates_repo()
if TEMPLATES_REPO is not None:
    scripts = TEMPLATES_REPO / "agents" / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))

import agent_check
import agent_manifest
import tasks

SHARED_CONSTANTS = (
    "SEMVER",
    "DISPLAY_NAME",
    "PLACEHOLDER",
    "TOOL_KINDS",
    "_MONITORING_LIBS",
    "OPTIONAL_TOOL_KINDS",
    "GOOGLE_TOOLS",
    "SLOT_NAMES",
    "SLOT_KEYS",
    "OPTIONAL_SLOT_KEYS",
    "LISTINGS",
    "_SGB_USER_EMAIL",
    "TRAJECTORY_KEY",
    "RUBRIC_KEY",
    "RESPONSE_KEYS",
    "QUALITY_KEYS",
    "MATCH_TYPES",
    "QUALITY_OBJECT_KEYS",
    "RUBRIC_TYPE",
    "_EXPECT_KEYS",
    "_EVAL_CONFIG_KEYS",
    "_MIN_QUALITY_THRESHOLDS",
    "_MIN_EVAL_FLOORS",
    "SKIP_DIRS",
    "_NEGATIVE_GUARDRAIL",
    "_GUARDRAIL_THRESHOLD",
    "_USES_USER_AUTH",
    "_CROSS_ENV_MARKERS",
    "_EXPECTED_PROJECTS",
    "CHECK_STEPS",
    "EVAL_COUNT",
    "EVAL_NOT_EVALUATED",
)

MANIFEST_FUNCTIONS = (
    "_strip_comment",
    "_scalar",
    "_block",
    "_map",
    "_list",
    "read_manifest",
    "_env_values",
)

CHECK_FUNCTIONS = (
    "_source_files",
    "_check_sources",
    "_required_paths",
    "_agent_files",
    "_check_layout",
    "_is_str",
    "_check_manifest",
    "_is_threshold",
    "_check_eval_config",
    "_check_quality",
    "_tool_def",
    "_tools_dir",
    "_defined_tool_names",
    "_tool_names_in",
    "_element_tool_name",
    "_registered_tool_names",
    "_check_registered_tools_declared",
    "_check_tools",
    "_check_environments",
    "_check_placeholders",
    "_check_evals",
    "_check_feedback_wired",
    "_check_tool_guardrails",
    "_check_user_authorization",
    "_check_env_isolation",
    "_run",
    "_write_junit_xml",
    "check_agent",
    "check_all",
    "_eval_outcome",
    "_evalset_target",
    "_check_expect_results",
    "eval_agent",
)


def _function_asts(path: Path) -> dict[str, str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        node.name: ast.dump(node, include_attributes=False)
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


class TestGatesInStep(unittest.TestCase):
    def setUp(self) -> None:
        self.tasks_path = REPO_ROOT / "tasks.py"
        self.check_path = Path(agent_check.__file__).resolve()
        self.manifest_path = Path(agent_manifest.__file__).resolve()
        self.tasks_funcs = _function_asts(self.tasks_path)
        self.check_funcs = _function_asts(self.check_path)
        self.manifest_funcs = _function_asts(self.manifest_path)

    def test_shared_constants_match_between_tasks_and_agent_check(self) -> None:
        for name in SHARED_CONSTANTS:
            self.assertTrue(hasattr(tasks, name), f"tasks.py is missing constant {name}")
            self.assertTrue(hasattr(agent_check, name), f"agent_check.py is missing constant {name}")
            self.assertEqual(
                getattr(tasks, name),
                getattr(agent_check, name),
                f"Constant {name} differs between tasks.py and agent_check.py",
            )

    def test_manifest_functions_match_between_tasks_and_agent_manifest(self) -> None:
        for fn in MANIFEST_FUNCTIONS:
            self.assertIn(fn, self.tasks_funcs, f"tasks.py is missing function {fn}")
            self.assertIn(fn, self.manifest_funcs, f"agent_manifest.py is missing function {fn}")
            self.assertEqual(
                self.tasks_funcs[fn],
                self.manifest_funcs[fn],
                f"Function {fn} AST differs between tasks.py and agent_manifest.py",
            )

    def test_check_and_eval_functions_match_between_tasks_and_agent_check(self) -> None:
        for fn in CHECK_FUNCTIONS:
            self.assertIn(fn, self.tasks_funcs, f"tasks.py is missing function {fn}")
            self.assertIn(fn, self.check_funcs, f"agent_check.py is missing function {fn}")
            self.assertEqual(
                self.tasks_funcs[fn],
                self.check_funcs[fn],
                f"Function {fn} AST differs between tasks.py and agent_check.py",
            )

    def test_eval_stamp_code_is_removed(self) -> None:
        for removed in (
            "EVAL_STAMP",
            "_fingerprint_files",
            "_behaviour_env",
            "_eval_fingerprint",
            "_write_eval_stamp",
            "_eval_stamp_problem",
        ):
            self.assertFalse(hasattr(tasks, removed), f"tasks.py still defines {removed}")
            self.assertFalse(hasattr(agent_check, removed), f"agent_check.py still defines {removed}")


if __name__ == "__main__":
    unittest.main()
