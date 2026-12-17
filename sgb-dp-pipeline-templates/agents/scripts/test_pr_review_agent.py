#!/usr/bin/env python3
"""Unit tests for the SGB-DP Autonomous Antigravity SDK PR Review Agent (AB#55772 / AB#55774)."""

from __future__ import annotations

import asyncio
import contextlib
import io
import json
import logging
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch


def _ensure_test_dependencies() -> None:
    """Install unittest.mock stubs for google.antigravity (and pydantic in stdlib-only runners)."""
    try:
        import google.antigravity  # noqa: F401
    except ImportError:
        google_mod = sys.modules.setdefault("google", types.ModuleType("google"))
        ag_mod = types.ModuleType("google.antigravity")

        class _BuiltinTools:
            VIEW_FILE = "view_file"
            VIEW_FILE_OUTLINE = "view_file_outline"
            VIEW_CODE_ITEM = "view_code_item"
            GREP_SEARCH = "grep_search"
            FIND_BY_NAME = "find_by_name"
            LIST_RESOURCES = "list_resources"
            READ_RESOURCE = "read_resource"
            INVOKE_SUBAGENT = "invoke_subagent"
            RUN_COMMAND = "run_command"

            @classmethod
            def read_only(cls) -> list[str]:
                return [
                    cls.VIEW_FILE,
                    cls.VIEW_FILE_OUTLINE,
                    cls.VIEW_CODE_ITEM,
                    cls.GREP_SEARCH,
                    cls.FIND_BY_NAME,
                    cls.LIST_RESOURCES,
                    cls.READ_RESOURCE,
                ]

        class _KwargsHolder:
            def __init__(self, **kwargs: Any) -> None:
                self.__dict__.update(kwargs)

        ag_mod.BuiltinTools = _BuiltinTools  # type: ignore[attr-defined]
        ag_mod.CapabilitiesConfig = _KwargsHolder  # type: ignore[attr-defined]
        ag_mod.LocalAgentConfig = _KwargsHolder  # type: ignore[attr-defined]
        ag_mod.Agent = MagicMock()  # type: ignore[attr-defined]
        setattr(google_mod, "antigravity", ag_mod)
        sys.modules["google.antigravity"] = ag_mod

    try:
        import pydantic  # noqa: F401
    except ImportError:
        pyd_mod = types.ModuleType("pydantic")

        class _ValidationError(ValueError):
            pass

        def _Field(default: Any = None, *, default_factory: Any = None, **_kwargs: Any) -> Any:
            return default_factory() if default_factory is not None else default

        class _BaseModel:
            def __init__(self, **kwargs: Any) -> None:
                for k, v in kwargs.items():
                    setattr(self, k, v)

            @classmethod
            def model_validate(cls, data: Any) -> Any:
                if isinstance(data, cls):
                    return data
                if not isinstance(data, dict):
                    raise _ValidationError("Expected dict")
                d = dict(data)
                if cls.__name__ == "PRReviewResult":
                    StandardsFinding = sys.modules[cls.__module__].StandardsFinding
                    SpecFinding = sys.modules[cls.__module__].SpecFinding
                    d["standards_findings"] = [
                        StandardsFinding.model_validate(x) for x in d.get("standards_findings", [])
                    ]
                    d["spec_findings"] = [SpecFinding.model_validate(x) for x in d.get("spec_findings", [])]
                    d.setdefault("linked_work_item_ids", [])
                    d.setdefault("escalation_questions", [])
                return cls(**d)

            @classmethod
            def model_validate_json(cls, raw: str) -> Any:
                return cls.model_validate(json.loads(raw))

            def model_dump(self) -> dict[str, Any]:
                out: dict[str, Any] = {}
                for k, v in self.__dict__.items():
                    if isinstance(v, list):
                        out[k] = [item.model_dump() if hasattr(item, "model_dump") else item for item in v]
                    else:
                        out[k] = v
                return out

        pyd_mod.BaseModel = _BaseModel  # type: ignore[attr-defined]
        pyd_mod.Field = _Field  # type: ignore[attr-defined]
        pyd_mod.ValidationError = _ValidationError  # type: ignore[attr-defined]
        sys.modules["pydantic"] = pyd_mod


_ensure_test_dependencies()

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import pr_review_agent as pra  # noqa: E402

_AMBIENT_CI_ENV_VARS: tuple[str, ...] = (
    "SYSTEM_PULLREQUEST_PULLREQUESTID",
    "SYSTEM_PULLREQUEST_SOURCECOMMITID",
    "SYSTEM_PULLREQUEST_ISDRAFT",
    "SYSTEM_PULLREQUEST_TITLE",
    "SYSTEM_PULLREQUEST_DESCRIPTION",
    "SYSTEM_TEAMFOUNDATIONCOLLECTIONURI",
    "SYSTEM_COLLECTIONURI",
    "SYSTEM_TEAMPROJECT",
    "BUILD_REPOSITORY_ID",
    "BUILD_REPOSITORY_NAME",
    "SYSTEM_ACCESSTOKEN",
    "SGB_PR_REVIEW_TOKEN",
    "SGB_PR_REVIEW_MODE",
    "SGB_PR_REVIEW_TIMEOUT_SECONDS",
    "SGB_PR_REVIEW_MAX_DIFF_CHARS",
    "SGB_PR_REVIEW_MAX_FILE_DIFF_LINES",
    "SGB_PR_REVIEW_MAX_TOOL_CALLS",
    "SGB_PR_REVIEW_MODEL",
    "SGB_PR_ESCALATION_REVIEWER",
    "VERTEX_PROJECT_ID",
    "VERTEX_LOCATION",
)


class _IsolatedPrEnvTestCase(unittest.TestCase):
    """Scrub ambient Azure Pipelines PR / review env vars so unit tests run identically in CI PR builds."""

    def setUp(self) -> None:
        super().setUp()
        env_patcher = patch.dict(os.environ, {}, clear=False)
        env_patcher.start()
        self.addCleanup(env_patcher.stop)
        for key in _AMBIENT_CI_ENV_VARS:
            os.environ.pop(key, None)


class TestMakeGitTools(_IsolatedPrEnvTestCase):
    """Verify make_git_tools uses shell=False with `--` path separator and rejects flags/path traversal."""

    def test_git_diff_and_git_log_invoke_subprocess_without_shell(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            (repo_root / "infra").mkdir()
            (repo_root / "infra" / "main.tf").write_text("# tf\n", encoding="utf-8")

            git_diff, git_log = pra.make_git_tools(repo_root, "origin/main", "HEAD")

            with patch("subprocess.run") as mock_run:
                mock_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="diff-out", stderr="")
                out = git_diff("infra/main.tf")
                self.assertEqual(out, "diff-out")
                called_cmd = mock_run.call_args[0][0]
                self.assertEqual(
                    called_cmd,
                    ["git", "-C", str(repo_root.resolve()), "diff", "--no-renames", "origin/main...HEAD", "--", "infra/main.tf"],
                )

            with patch("subprocess.run") as mock_run:
                mock_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="log-out", stderr="")
                out = git_log(999)
                self.assertEqual(out, "log-out")
                called_cmd = mock_run.call_args[0][0]
                self.assertEqual(
                    called_cmd,
                    ["git", "-C", str(repo_root.resolve()), "log", "--oneline", "-n50", "origin/main..HEAD"],
                )

    def test_git_diff_rejects_leading_dash_and_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            git_diff, _ = pra.make_git_tools(repo_root, "origin/main", "HEAD")

            with self.assertRaises(ValueError):
                git_diff("--output=/tmp/leak")
            with self.assertRaises(ValueError):
                git_diff("-c")
            with self.assertRaises(ValueError):
                git_diff("../outside.txt")


class TestExecuteAntigravityReview(_IsolatedPrEnvTestCase):
    """Verify execute_antigravity_review configures read-only builtin tools + function tools without run_command."""

    def test_configures_local_agent_with_readonly_tools_and_git_functions(self) -> None:
        expected_payload = {
            "summary": "Clean PR.",
            "spec_status": "found_clear",
            "linked_work_item_ids": [55772],
            "standards_findings": [],
            "spec_findings": [],
            "escalation_questions": [],
            "overall_confidence": 0.96,
        }

        class _FakeAgentResponse:
            def __aiter__(self):
                return self

            async def __anext__(self):
                raise StopAsyncIteration

            def structured_output(self) -> dict[str, Any]:
                return expected_payload

        mock_agent_ctx = AsyncMock()
        mock_agent_ctx.__aenter__.return_value.chat = AsyncMock(return_value=_FakeAgentResponse())

        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / ".agents" / "skills" / "code-review"
            skill_dir.mkdir(parents=True)

            with patch.object(pra, "Agent", MagicMock(return_value=mock_agent_ctx)) as mock_agent_cls:
                result = asyncio.run(
                    pra.execute_antigravity_review(
                        repo_root=repo_root,
                        skill_dir=skill_dir,
                        prompt="Review PR",
                        base_ref="origin/main",
                        head_ref="HEAD",
                        vertex_project="ssg-prj-agents-dev",
                        vertex_location="europe-west1",
                    )
                )

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.summary, "Clean PR.")
        cfg = mock_agent_cls.call_args.args[0]
        self.assertEqual(cfg.skills_paths, [str(skill_dir)])
        self.assertEqual([fn.__name__ for fn in cfg.tools], ["git_diff", "git_log"])
        self.assertNotIn("run_command", cfg.capabilities.enabled_tools)
        self.assertFalse(cfg.capabilities.enable_subagents)
        self.assertNotIn(pra.BuiltinTools.INVOKE_SUBAGENT, cfg.capabilities.enabled_tools)
        self.assertIn("NEVER call invoke_subagent", cfg.system_instructions)

    def test_build_review_prompt_preloads_custom_rules_and_single_pass_directives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / ".agents" / "skills" / "code-review"
            (skill_dir / "custom").mkdir(parents=True)
            (skill_dir / "custom" / "rules.md").write_text("# Custom Rule INT-001\nEnforce europe-west3.\n", encoding="utf-8")

            loaded_rules = pra.load_custom_rules(Path(tmp), skill_dir)
            self.assertIn("Custom Rule INT-001", loaded_rules)

            prompt_with_rules = pra.build_review_prompt(
                pr_title="[SGB-DP][Integrations] Add Cloud Run worker",
                pr_description="Implements AB#56165",
                base_ref="origin/main",
                head_ref="HEAD",
                changed_files=["src/worker.py"],
                diff_patch="+print('ok')\n",
                work_items=[{"id": 56165, "title": "Fix timeout"}],
                custom_rules=loaded_rules,
            )
            self.assertIn("## Repository-Specific Custom Rules (`.agents/skills/code-review/custom/rules.md`)", prompt_with_rules)
            self.assertIn("Custom Rule INT-001", prompt_with_rules)
            self.assertIn("consolidated single-pass two-axis Pull Request review", prompt_with_rules)
            self.assertIn("Never regenerate, quote, or echo diff hunks", prompt_with_rules)
            self.assertNotIn("spawn `standards_reviewer` and `spec_reviewer`", prompt_with_rules)

            prompt_without_rules = pra.build_review_prompt(
                pr_title="No custom rules",
                pr_description="",
                base_ref="origin/main",
                head_ref="HEAD",
                changed_files=[],
                diff_patch="",
                work_items=[],
            )
            self.assertNotIn("## Repository-Specific Custom Rules", prompt_without_rules)

    def test_raises_runtime_error_when_sdk_logs_system_step_error_and_returns_none(self) -> None:
        class _BrokenStreamResponse:
            def __init__(self) -> None:
                self._emitted = False

            def __aiter__(self):
                return self

            async def __anext__(self):
                if not self._emitted:
                    self._emitted = True
                    logging.getLogger().warning(
                        'System step error (HTTP 2): Agent execution terminated due to error '
                        'status code 400: {"error":"invalid_grant","error_description":"ID Token issued at 1794493444 is stale"}'
                    )
                    return "chunk"
                raise StopAsyncIteration

            def structured_output(self) -> None:
                return None

        mock_agent_ctx = AsyncMock()
        mock_agent_ctx.__aenter__.return_value.chat = AsyncMock(return_value=_BrokenStreamResponse())
        root_handlers_before = list(logging.getLogger().handlers)

        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / ".agents" / "skills" / "code-review"
            skill_dir.mkdir(parents=True)
            with patch.object(pra, "Agent", MagicMock(return_value=mock_agent_ctx)):
                with self.assertRaises(RuntimeError) as ctx:
                    asyncio.run(
                        pra.execute_antigravity_review(
                            repo_root=repo_root,
                            skill_dir=skill_dir,
                            prompt="Review PR",
                            base_ref="origin/main",
                            head_ref="HEAD",
                            vertex_project="ssg-prj-agents-dev",
                            vertex_location="eu",
                        )
                    )

        self.assertIn("invalid_grant", str(ctx.exception))
        self.assertEqual(list(logging.getLogger().handlers), root_handlers_before)

    def test_enforces_timeout_seconds_and_main_records_execution_error(self) -> None:
        async def _slow_chat(_prompt: str):
            await asyncio.sleep(0.5)

        mock_agent_ctx = AsyncMock()
        mock_agent_ctx.__aenter__.return_value.chat = _slow_chat

        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / ".agents" / "skills" / "code-review"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            out_json = repo_root / "out.json"

            # 1. Direct async session enforces asyncio.wait_for timeout
            with patch.object(pra, "Agent", MagicMock(return_value=mock_agent_ctx)):
                with self.assertRaises(asyncio.TimeoutError):
                    asyncio.run(
                        pra.execute_antigravity_review(
                            repo_root=repo_root,
                            skill_dir=skill_dir,
                            prompt="Review PR",
                            base_ref="origin/main",
                            head_ref="HEAD",
                            vertex_project="ssg-prj-agents-dev",
                            vertex_location="eu",
                            timeout_seconds=0.05,
                        )
                    )

            # 2. CLI --timeout-seconds 0 clamps unconditionally to 15.0s (never disabling asyncio.wait_for) and escalates cleanly
            async def _timeout_wait_for(coro: Any, *, timeout: Optional[float] = None) -> Any:
                coro.close()
                raise asyncio.TimeoutError(f"Review timed out after {timeout}s")

            with patch.object(pra, "Agent", MagicMock(return_value=mock_agent_ctx)), patch.object(
                pra, "_git_changed_files", return_value=["src/app.py"]
            ), patch.object(pra, "_git_diff_patch", return_value="+x = 1\n"), patch.object(
                pra.asyncio, "wait_for", side_effect=_timeout_wait_for
            ) as mock_wait_for:
                rc = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--timeout-seconds",
                        "0",
                        "--dry-run",
                        "--output-json",
                        str(out_json),
                    ]
                )

            self.assertEqual(rc, 0)
            self.assertEqual(mock_wait_for.call_args.kwargs["timeout"], 15.0)
            payload = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(payload["verdict"], pra.AMBIGUOUS_ESCALATE_HUMAN)
            self.assertIn("TimeoutError", payload["execution_error"] or "")


class TestScrubAgentEnv(_IsolatedPrEnvTestCase):
    """Verify SYSTEM_ACCESSTOKEN and secret/PAT variables are scrubbed from the agent subprocess env."""

    def test_scrubs_system_accesstoken_and_pats(self) -> None:
        raw_env = {
            "PATH": "/usr/bin:/bin",
            "HOME": "/home/runner",
            "SYSTEM_ACCESSTOKEN": "secret-ado-oauth-token",
            "SYSTEM_OIDCREQUESTURI": "https://vstoken.dev.azure.com/_apis/distributedtask/hubs/build/plans/1/jobs/2/oidctoken",
            "UV_EXTRA_INDEX_URL": "https://oauth2accesstoken:ya29.secret@europe-west1-python.pkg.dev/proj/repo/simple/",
            "PIP_EXTRA_INDEX_URL": "https://oauth2accesstoken:ya29.secret@europe-west1-python.pkg.dev/proj/repo/simple/",
            "CUSTOM_REGISTRY": "https://oauth2accesstoken:ya29.secret@europe-west1-python.pkg.dev/proj/repo/simple/",
            "ADO_PAT": "secret-pat-1",
            "PERSONAL_ACCESS_TOKEN": "secret-pat-2",
            "AZURE_DEVOPS_EXT_PAT": "secret-pat-3",
            "CUSTOM_API_SECRET": "secret-val",
            "GOOGLE_APPLICATION_CREDENTIALS": "/tmp/gcp_wif_credentials.json",
        }
        scrubbed = pra.scrub_agent_env(raw_env)
        self.assertNotIn("SYSTEM_ACCESSTOKEN", scrubbed)
        self.assertNotIn("SYSTEM_OIDCREQUESTURI", scrubbed)
        self.assertNotIn("UV_EXTRA_INDEX_URL", scrubbed)
        self.assertNotIn("PIP_EXTRA_INDEX_URL", scrubbed)
        self.assertNotIn("CUSTOM_REGISTRY", scrubbed)
        self.assertNotIn("ADO_PAT", scrubbed)
        self.assertNotIn("PERSONAL_ACCESS_TOKEN", scrubbed)
        self.assertNotIn("AZURE_DEVOPS_EXT_PAT", scrubbed)
        self.assertNotIn("CUSTOM_API_SECRET", scrubbed)
        self.assertEqual(scrubbed["PATH"], "/usr/bin:/bin")
        self.assertEqual(scrubbed["GOOGLE_APPLICATION_CREDENTIALS"], "/tmp/gcp_wif_credentials.json")


class TestResolveSkillDirAndEscalationReviewer(_IsolatedPrEnvTestCase):
    """Verify central fallback skill isolation (FR-013), custom rules loading, and escalation reviewer fallback."""

    def test_prefers_central_fallback_skill_dir_over_legacy_consumer_repo_skill_while_loading_repo_custom_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_root = tmp_path / "repo"
            repo_skill_dir = repo_root / ".agents" / "skills" / "code-review"
            (repo_skill_dir / "custom").mkdir(parents=True)
            (repo_skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\nLegacy invoke_subagent\n", encoding="utf-8")
            (repo_skill_dir / "custom" / "rules.md").write_text("# Repo Custom Rule MCP-001\n", encoding="utf-8")

            fallback_dir = tmp_path / "fallback"
            fallback_dir.mkdir(parents=True)
            (fallback_dir / "SKILL.md").write_text("---\nname: code-review\n---\nConsolidated single-pass\n", encoding="utf-8")

            resolved = pra.resolve_skill_dir(repo_root, fallback_dir)
            self.assertEqual(resolved, fallback_dir)

            rules_text = pra.load_custom_rules(repo_root, fallback_dir)
            self.assertIn("Repo Custom Rule MCP-001", rules_text)

    def test_falls_back_to_repo_skill_dir_when_fallback_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_root = tmp_path / "repo"
            repo_skill_dir = repo_root / ".agents" / "skills" / "code-review"
            repo_skill_dir.mkdir(parents=True)
            (repo_skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            fallback_dir = tmp_path / "missing-fallback"

            resolved = pra.resolve_skill_dir(repo_root, fallback_dir)
            self.assertEqual(resolved, repo_skill_dir)

    def test_falls_back_to_central_template_when_repo_skill_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_root = tmp_path / "empty-repo"
            repo_root.mkdir()
            fallback_dir = tmp_path / "fallback"
            fallback_dir.mkdir()
            (fallback_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")

            resolved = pra.resolve_skill_dir(repo_root, fallback_dir)
            self.assertEqual(resolved, fallback_dir)

    def test_resolve_escalation_reviewer_falls_back_when_cli_arg_is_empty(self) -> None:
        self.assertEqual(
            pra.resolve_escalation_reviewer("", env={"SGB_PR_ESCALATION_REVIEWER": "EXT-Navarr@sgb-trafo.de"}),
            "EXT-Navarr@sgb-trafo.de",
        )
        self.assertEqual(
            pra.resolve_escalation_reviewer("   ", env={}),
            pra.DEFAULT_ESCALATION_REVIEWER,
        )
        self.assertEqual(
            pra.resolve_escalation_reviewer("EXT-Rauser@sgb-trafo.de", env={"SGB_PR_ESCALATION_REVIEWER": "other"}),
            "EXT-Rauser@sgb-trafo.de",
        )


class TestComputeDeterministicVerdict(_IsolatedPrEnvTestCase):
    """Verify Clarity Matrix enforcement, git diff failure handling, and protected-path escalation."""

    def test_git_changed_files_raises_on_nonzero_returncode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch("subprocess.run") as mock_run:
                mock_run.return_value = subprocess.CompletedProcess(
                    args=[], returncode=128, stdout="", stderr="fatal: bad revision"
                )
                with self.assertRaises(RuntimeError):
                    pra._git_changed_files(Path(tmp), "origin/main", "HEAD")

    def test_git_diff_failed_forces_ambiguous_escalate_human(self) -> None:
        clean_result = pra.PRReviewResult.model_validate(
            {
                "summary": "Clean change.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55772],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.99,
            }
        )
        verdict = pra.compute_deterministic_verdict(
            clean_result,
            changed_files=[],
            git_diff_failed=True,
        )
        self.assertEqual(verdict, pra.AMBIGUOUS_ESCALATE_HUMAN)

    def test_clear_pass_when_clean_and_no_protected_paths(self) -> None:
        result = pra.PRReviewResult.model_validate(
            {
                "summary": "All standards and work item requirements satisfied.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55772],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.94,
            }
        )
        verdict = pra.compute_deterministic_verdict(
            result,
            changed_files=["agents/sgb_contract_agent/src/tools.py", "tests/test_tools.py"],
        )
        self.assertEqual(verdict, pra.CLEAR_PASS)

    def test_clear_fail_on_high_confidence_hard_violation(self) -> None:
        result = pra.PRReviewResult.model_validate(
            {
                "summary": "Missing mandatory FinOps labels.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55773],
                "standards_findings": [
                    {
                        "category": "hard_violation",
                        "rule_id": "FINOPS-LABELS",
                        "file_path": "infra/main.tf",
                        "line_number": 42,
                        "message": "Resource is missing mandatory cost_center and team labels.",
                        "confidence": 0.95,
                    }
                ],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.95,
            }
        )
        verdict = pra.compute_deterministic_verdict(result, changed_files=["infra/main.tf"])
        self.assertEqual(verdict, pra.CLEAR_FAIL)

    def test_clear_fail_on_high_confidence_spec_defect(self) -> None:
        result = pra.PRReviewResult.model_validate(
            {
                "summary": "To-Do item omitted.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55774],
                "standards_findings": [],
                "spec_findings": [
                    {
                        "category": "spec_defect",
                        "work_item_id": 55774,
                        "file_path": "agents/sgb_contract_agent/src/agent.py",
                        "line_number": 10,
                        "message": "Missing unit test coverage required by Definition of Done.",
                        "confidence": 0.90,
                    }
                ],
                "escalation_questions": [],
                "overall_confidence": 0.90,
            }
        )
        verdict = pra.compute_deterministic_verdict(result, changed_files=["agents/sgb_contract_agent/src/agent.py"])
        self.assertEqual(verdict, pra.CLEAR_FAIL)

    def test_escalates_on_protected_governance_paths_even_when_llm_says_clean(self) -> None:
        clean_result = pra.PRReviewResult.model_validate(
            {
                "summary": "Clean change.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55773],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.99,
            }
        )
        protected_files = [
            "infra/workload_identity.tf",
            "modules/core/infra/workload_identity.tf",
            "infra/locals.tf",
            "docs/adrs/ADR-020-new-decision.md",
            ".azuredevops/azure-pipelines.yml",
            "azure-pipelines.yml",
            "pipelines/agent-delivery.yml",
            ".agents/skills/code-review/custom/rules.md",
            "agents/skills/code-review/SKILL.md",
            "agents/scripts/pr_review_agent.py",
            "agents/deploy.yml",
            "gcp/wif-auth.yml",
            "mcp/deploy.yml",
            "mcp/scripts/mcp_deploy.py",
            "security/checkov.yml",
            "terraform/plan.yml",
        ]
        for path in protected_files:
            with self.subTest(path=path):
                verdict = pra.compute_deterministic_verdict(clean_result, changed_files=[path])
                self.assertEqual(
                    verdict,
                    pra.AMBIGUOUS_ESCALATE_HUMAN,
                    f"Protected path {path} must force AMBIGUOUS_ESCALATE_HUMAN",
                )

        workload_files = [
            "agents/sgb_contract_agent/src/agent.py",
            "agents/sgb_deal_desk_agent/agent.yaml",
            "mcp/sgb-docx-templater-mcp/src/server.py",
            "mcp/sgb-onedrive-mcp/mcp.yaml",
        ]
        for path in workload_files:
            with self.subTest(workload_path=path):
                self.assertEqual(pra.matched_protected_paths([path]), [])
                self.assertEqual(pra.compute_deterministic_verdict(clean_result, changed_files=[path]), pra.CLEAR_PASS)

    def test_protected_path_and_low_confidence_take_strict_precedence_over_clear_fail(self) -> None:
        violation_on_protected = pra.PRReviewResult.model_validate(
            {
                "summary": "Modified WIF configuration with violation.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55773],
                "standards_findings": [
                    {
                        "category": "hard_violation",
                        "rule_id": "PLT-WIF-001",
                        "file_path": "infra/workload_identity.tf",
                        "line_number": 15,
                        "message": "WIF pool modified.",
                        "confidence": 0.95,
                    }
                ],
                "spec_findings": [],
                "escalation_questions": ["Please confirm WIF trust condition change."],
                "overall_confidence": 0.95,
            }
        )
        self.assertEqual(
            pra.compute_deterministic_verdict(violation_on_protected, changed_files=["infra/workload_identity.tf"]),
            pra.AMBIGUOUS_ESCALATE_HUMAN,
        )

        low_overall_with_violation = pra.PRReviewResult.model_validate(
            {
                "summary": "Uncertain review with flagged finding.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55774],
                "standards_findings": [
                    {
                        "category": "hard_violation",
                        "rule_id": "FINOPS-LABELS",
                        "file_path": "infra/main.tf",
                        "line_number": 10,
                        "message": "Possible missing label.",
                        "confidence": 0.90,
                    }
                ],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.75,
            }
        )
        self.assertEqual(
            pra.compute_deterministic_verdict(low_overall_with_violation, changed_files=["infra/main.tf"]),
            pra.AMBIGUOUS_ESCALATE_HUMAN,
        )

    def test_escalates_on_missing_or_underspecified_spec_or_low_confidence_or_judgement_call(self) -> None:
        missing_spec = pra.PRReviewResult.model_validate(
            {
                "summary": "No linked work item.",
                "spec_status": "missing",
                "linked_work_item_ids": [],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": ["Which Azure DevOps work item authorizes this change?"],
                "overall_confidence": 0.92,
            }
        )
        self.assertEqual(
            pra.compute_deterministic_verdict(missing_spec, changed_files=["src/app.py"]),
            pra.AMBIGUOUS_ESCALATE_HUMAN,
        )

        low_conf = pra.PRReviewResult.model_validate(
            {
                "summary": "Uncertain domain mapping.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55775],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.78,
            }
        )
        self.assertEqual(
            pra.compute_deterministic_verdict(low_conf, changed_files=["models/staging/sap.sqlx"]),
            pra.AMBIGUOUS_ESCALATE_HUMAN,
        )

        judgement = pra.PRReviewResult.model_validate(
            {
                "summary": "Architectural trade-off detected.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55775],
                "standards_findings": [
                    {
                        "category": "judgement_call",
                        "rule_id": "FOWLER-LONG-PARAMETER-LIST",
                        "file_path": "src/service.py",
                        "line_number": 25,
                        "message": "Consider introducing a parameter object for 8 arguments.",
                        "confidence": 0.88,
                    }
                ],
                "spec_findings": [],
                "escalation_questions": ["Should these parameters be encapsulated in a config struct?"],
                "overall_confidence": 0.90,
            }
        )
        self.assertEqual(
            pra.compute_deterministic_verdict(judgement, changed_files=["src/service.py"]),
            pra.AMBIGUOUS_ESCALATE_HUMAN,
        )

        self.assertEqual(
            pra.compute_deterministic_verdict(None, changed_files=["src/service.py"]),
            pra.AMBIGUOUS_ESCALATE_HUMAN,
        )


class TestAdoPrClient(_IsolatedPrEnvTestCase):
    """Verify PR summary thread rendering, inline thread deduplication, status checks, and human escalation."""

    def setUp(self) -> None:
        super().setUp()
        self.client = pra.AdoPrClient(
            org_url="https://dev.azure.com/SGBSMIT",
            project="SGBSMIT Agentic Data and AI Platform",
            repo_id="repo-123",
            pr_id=42,
            access_token="dummy-token",
        )

    def test_clear_pass_updates_existing_summary_thread_to_closed_and_auto_approves_pr(self) -> None:
        result = pra.PRReviewResult.model_validate(
            {
                "summary": "Clean PR.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55772],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.95,
            }
        )
        calls: list[tuple[str, str, dict | None]] = []

        def fake_request(method: str, url: str, payload: dict | None = None) -> dict:
            calls.append((method, url, payload))
            if method == "GET" and "/threads" in url:
                return {
                    "value": [
                        {
                            "id": 77,
                            "status": "active",
                            "comments": [{"id": 1, "content": f"{pra.THREAD_MARKER}\nPrevious failure"}],
                        }
                    ]
                }
            if method == "GET" and "/_apis/connectionData" in url:
                return {"authenticatedUser": {"id": "guid-build-service-001"}}
            return {"id": 77}

        with patch.object(self.client, "_request", side_effect=fake_request):
            self.client.apply_verdict_actions(
                pra.CLEAR_PASS,
                result,
                escalation_reviewer="extern.Emerson.Navarro@sgb-smit.group",
            )

        methods_and_urls = [(m, u) for m, u, _ in calls]
        self.assertEqual(sum(1 for m, u in methods_and_urls if m == "GET" and "/threads" in u), 1)
        self.assertTrue(any(m == "PATCH" and "/threads/77/comments/1" in u for m, u in methods_and_urls))
        self.assertTrue(any(m == "PATCH" and u.endswith("/threads/77?api-version=7.1") for m, u in methods_and_urls))
        self.assertTrue(any(m == "POST" and "/statuses" in u for m, u in methods_and_urls))

        agent_vote_put = next((p for m, u, p in calls if m == "PUT" and "/reviewers/guid-build-service-001" in u), None)
        self.assertEqual(agent_vote_put, {"vote": 10})
        self.assertFalse(any("/_apis/identities" in u for _, u in methods_and_urls))

        status_payload = next(p for m, u, p in calls if m == "POST" and "/statuses" in u)
        assert status_payload is not None
        self.assertEqual(status_payload["state"], "succeeded")
        self.assertEqual(status_payload["context"], {"name": "code-review", "genre": "antigravity"})

    def test_ambiguous_escalate_human_renders_protected_paths_findings_and_assigns_default_reviewer(self) -> None:
        result = pra.PRReviewResult.model_validate(
            {
                "summary": "Protected path and judgement call detected.",
                "spec_status": "underspecified",
                "linked_work_item_ids": [55773],
                "standards_findings": [
                    {
                        "category": "judgement_call",
                        "rule_id": "FOWLER-LONG-METHOD",
                        "file_path": "src/service.py",
                        "line_number": 18,
                        "message": "Consider splitting helper.",
                        "confidence": 0.87,
                    }
                ],
                "spec_findings": [
                    {
                        "category": "spec_defect",
                        "work_item_id": 55773,
                        "file_path": None,
                        "line_number": None,
                        "message": "Work item DoD requires updating CHANGELOG.md.",
                        "confidence": 0.91,
                    }
                ],
                "escalation_questions": ["Please confirm IAM scope on ssg-prj-agents-dev."],
                "overall_confidence": 0.80,
            }
        )
        calls: list[tuple[str, str, dict | None]] = []

        def fake_request(method: str, url: str, payload: dict | None = None) -> dict:
            calls.append((method, url, payload))
            if method == "GET" and "/threads" in url:
                return {"value": []}
            if method == "GET" and "/_apis/connectionData" in url:
                return {"authenticatedUser": {"id": "guid-build-service-001"}}
            if method == "GET" and "/_apis/identities" in url:
                return {"value": [{"id": "guid-reviewer-001"}]}
            return {"id": 88}

        with patch.object(self.client, "_request", side_effect=fake_request):
            self.client.apply_verdict_actions(
                pra.AMBIGUOUS_ESCALATE_HUMAN,
                result,
                escalation_reviewer="",
                changed_files=["infra/workload_identity.tf", "src/service.py"],
            )

        self.assertEqual(sum(1 for m, u, _ in calls if m == "GET" and "/threads" in u), 1)
        summary_post = next(p for m, u, p in calls if m == "POST" and "/threads" in u)
        assert summary_post is not None
        summary_body = summary_post["comments"][0]["content"]
        self.assertIn("### PR Review: Needs Human Review", summary_body)
        self.assertIn("Protected Files Changed", summary_body)
        self.assertIn("`infra/workload_identity.tf`", summary_body)
        self.assertIn("FOWLER-LONG-METHOD", summary_body)
        self.assertIn("Work item DoD requires updating CHANGELOG.md.", summary_body)
        self.assertIn("Please confirm IAM scope on ssg-prj-agents-dev.", summary_body)

        agent_vote_put = next((p for m, u, p in calls if m == "PUT" and "/reviewers/guid-build-service-001" in u), None)
        self.assertEqual(agent_vote_put, {"vote": 0})

        reviewer_put = next((p for m, u, p in calls if m == "PUT" and "/reviewers/guid-reviewer-001" in u), None)
        self.assertEqual(reviewer_put, {"vote": 0, "isRequired": True})

        status_payload = next(p for m, u, p in calls if m == "POST" and "/statuses" in u)
        assert status_payload is not None
        self.assertEqual(status_payload["state"], "succeeded")
        self.assertTrue(status_payload["description"].startswith("Human Review Required: "))

    def test_clear_fail_deduplicates_active_inline_threads_and_resets_agent_vote(self) -> None:
        result = pra.PRReviewResult.model_validate(
            {
                "summary": "Two findings, one already posted.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55774],
                "standards_findings": [
                    {
                        "category": "hard_violation",
                        "rule_id": "FINOPS-LABELS",
                        "file_path": "infra/main.tf",
                        "line_number": 42,
                        "message": "Missing cost_center label.",
                        "confidence": 0.95,
                    },
                    {
                        "category": "hard_violation",
                        "rule_id": "EU-RESIDENCY",
                        "file_path": "infra/main.tf",
                        "line_number": 55,
                        "message": "Region us-central1 is forbidden.",
                        "confidence": 0.98,
                    },
                ],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.95,
            }
        )
        calls: list[tuple[str, str, dict | None]] = []

        def fake_request(method: str, url: str, payload: dict | None = None) -> dict:
            calls.append((method, url, payload))
            if method == "GET" and "/threads" in url:
                return {
                    "value": [
                        {
                            "id": 91,
                            "status": "active",
                            "threadContext": {
                                "filePath": "/infra/main.tf",
                                "rightFileStart": {"line": 42, "offset": 1},
                            },
                            "comments": [
                                {
                                    "id": 1,
                                    "content": "**[Hard Violation — `FINOPS-LABELS`]** (confidence `0.95`)\n\nMissing cost_center label.",
                                }
                            ],
                        },
                        {
                            "id": 92,
                            "status": "active",
                            "threadContext": {
                                "filePath": "/infra/main.tf",
                                "rightFileStart": {"line": 55, "offset": 1},
                            },
                            "comments": [
                                {
                                    "id": 1,
                                    "content": "Human question: does EU-RESIDENCY apply to this module variable?",
                                }
                            ],
                        },
                    ]
                }
            if method == "GET" and "/_apis/connectionData" in url:
                return {"authenticatedUser": {"id": "guid-build-service-001"}}
            return {"id": 99}

        with patch.object(self.client, "_request", side_effect=fake_request):
            self.client.apply_verdict_actions(pra.CLEAR_FAIL, result)

        self.assertEqual(sum(1 for m, u, _ in calls if m == "GET" and "/threads" in u), 1)
        self.assertFalse(
            any(m == "PATCH" and u.endswith("/threads/92?api-version=7.1") for m, u, _ in calls),
            "Human comment mentioning rule_id without INLINE_VIOLATION_PREFIXES must not be closed",
        )
        inline_posts = [p for m, u, p in calls if m == "POST" and "/threads" in u and p and "threadContext" in p]
        self.assertEqual(
            len(inline_posts),
            1,
            "Existing agent thread for FINOPS-LABELS must be skipped while human comment mentioning EU-RESIDENCY must not suppress agent finding",
        )
        self.assertIn("EU-RESIDENCY", inline_posts[0]["comments"][0]["content"])

        agent_vote_put = next((p for m, u, p in calls if m == "PUT" and "/reviewers/guid-build-service-001" in u), None)
        self.assertEqual(agent_vote_put, {"vote": 0})

        status_payload = next(p for m, u, p in calls if m == "POST" and "/statuses" in u)
        assert status_payload is not None
        self.assertEqual(status_payload["state"], "failed")

    def test_apply_verdict_actions_is_resilient_to_ado_http_errors(self) -> None:
        result = pra.PRReviewResult.model_validate(
            {
                "summary": "Escalated PR.",
                "spec_status": "missing",
                "linked_work_item_ids": [],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": ["Link work item."],
                "overall_confidence": 0.80,
            }
        )
        with patch.object(self.client, "_request", side_effect=RuntimeError("HTTP 403 Forbidden")):
            self.client.apply_verdict_actions(
                pra.AMBIGUOUS_ESCALATE_HUMAN,
                result,
                escalation_reviewer="extern.Emerson.Navarro@sgb-smit.group",
            )

    def test_assign_required_human_reviewer_falls_back_when_vssps_identities_returns_401(self) -> None:
        calls: list[tuple[str, str, dict | None]] = []

        def fake_request(method: str, url: str, payload: dict | None = None) -> dict:
            calls.append((method, url, payload))
            if "/_apis/identities" in url:
                raise RuntimeError("HTTP 401 Unauthorized on vssps.dev.azure.com")
            if url.endswith("/teams?api-version=7.1"):
                return {"value": [{"id": "team-123"}]}
            if "/teams/team-123/members" in url:
                return {
                    "value": [
                        {
                            "identity": {
                                "id": "guid-nithin-001",
                                "uniqueName": "EXT-Naraya@sgb-trafo.de",
                                "displayName": "Nithin",
                            }
                        }
                    ]
                }
            return {"id": "guid-nithin-001"}

        with patch.object(self.client, "_request", side_effect=fake_request):
            ok = self.client.assign_required_human_reviewer("ext-naraya@sgb-trafo.de")
        self.assertTrue(ok)
        self.assertTrue(any(m == "PUT" and "/reviewers/guid-nithin-001" in u for m, u, _ in calls))

    def test_skips_assigning_escalation_reviewer_on_draft_or_existing_human_reviewer(self) -> None:
        result = pra.PRReviewResult.model_validate(
            {
                "summary": "Protected path modified.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55921],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.99,
            }
        )

        # Case 1: Draft PR -> must NOT PUT /reviewers/<human>
        draft_calls: list[tuple[str, str, dict | None]] = []

        def fake_draft(method: str, url: str, payload: dict | None = None) -> dict:
            draft_calls.append((method, url, payload))
            if method == "GET" and "/threads" in url:
                return {"value": []}
            if method == "GET" and "/_apis/connectionData" in url:
                return {"authenticatedUser": {"id": "guid-build-service-001"}}
            if method == "GET" and url.endswith("/pullRequests/42?api-version=7.1"):
                return {"id": 42, "isDraft": True, "reviewers": []}
            return {"id": 42}

        with patch.object(self.client, "_request", side_effect=fake_draft):
            self.client.apply_verdict_actions(
                pra.AMBIGUOUS_ESCALATE_HUMAN,
                result,
                escalation_reviewer="EXT-Naraya@sgb-trafo.de",
                changed_files=[".azuredevops/azure-pipelines.yml"],
            )
        self.assertFalse(any(m == "PUT" and "/reviewers/a547c1d2" in u for m, u, _ in draft_calls))
        self.assertFalse(any("/_apis/identities" in u for _, u, _ in draft_calls))

        # Case 2: Active PR that already has a human reviewer (e.g. Oliver) -> must NOT overwrite/add Nithin
        existing_rev_calls: list[tuple[str, str, dict | None]] = []

        def fake_existing_rev(method: str, url: str, payload: dict | None = None) -> dict:
            existing_rev_calls.append((method, url, payload))
            if method == "GET" and "/threads" in url:
                return {"value": []}
            if method == "GET" and "/_apis/connectionData" in url:
                return {"authenticatedUser": {"id": "guid-build-service-001"}}
            if method == "GET" and url.endswith("/pullRequests/42?api-version=7.1"):
                return {
                    "id": 42,
                    "isDraft": False,
                    "createdBy": {"id": "guid-author"},
                    "reviewers": [
                        {"id": "guid-build-service-001", "uniqueName": "Build\\proj"},
                        {"id": "1f3d9133-adf5-6d3e-871c-6ccd1c94e4f0", "uniqueName": "EXT-Annau@sgb-trafo.de"},
                    ],
                }
            return {"id": 42}

        with patch.object(self.client, "_request", side_effect=fake_existing_rev):
            self.client.apply_verdict_actions(
                pra.AMBIGUOUS_ESCALATE_HUMAN,
                result,
                escalation_reviewer="EXT-Naraya@sgb-trafo.de",
                changed_files=[".azuredevops/azure-pipelines.yml"],
            )
        self.assertFalse(any("/_apis/identities" in u for _, u, _ in existing_rev_calls))

    def test_clear_pass_closes_agent_inline_violation_threads_without_touching_human_threads(self) -> None:
        result = pra.PRReviewResult.model_validate(
            {
                "summary": "All previous violations fixed.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [55921],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.98,
            }
        )
        calls: list[tuple[str, str, dict | None]] = []

        def fake_request(method: str, url: str, payload: dict | None = None) -> dict:
            calls.append((method, url, payload))
            if method == "GET" and "/threads" in url:
                return {
                    "value": [
                        {
                            "id": 101,
                            "status": "active",
                            "threadContext": {"filePath": "/infra/main.tf", "rightFileStart": {"line": 12}},
                            "comments": [{"id": 1, "content": "**[Hard Violation — `EU-RESIDENCY`]** (confidence `0.98`)\n\nFixed now."}],
                        },
                        {
                            "id": 102,
                            "status": "active",
                            "threadContext": {"filePath": "/infra/main.tf", "rightFileStart": {"line": 20}},
                            "comments": [{"id": 1, "content": "Human question: should we rename this variable?"}],
                        },
                    ]
                }
            if method == "GET" and "/_apis/connectionData" in url:
                return {"authenticatedUser": {"id": "guid-build-service-001"}}
            return {"id": 100}

        with patch.object(self.client, "_request", side_effect=fake_request):
            self.client.apply_verdict_actions(pra.CLEAR_PASS, result)

        self.assertTrue(any(m == "PATCH" and u.endswith("/threads/101?api-version=7.1") and p == {"status": "closed"} for m, u, p in calls))
        self.assertFalse(any(m == "PATCH" and u.endswith("/threads/102?api-version=7.1") for m, u, _ in calls))


class TestPipelineStepTemplateAndRepoSkills(_IsolatedPrEnvTestCase):
    """Verify pipeline YAML wiring and repo-scoped code-review skill structure."""

    def setUp(self) -> None:
        super().setUp()
        self.templates_root = Path(__file__).resolve().parent.parent.parent
        self.workspace_root = self.templates_root.parent

    def test_step_template_uses_keyless_wif_fail_fast_install_and_pr_reviewer_sa(self) -> None:
        step_yml = (self.templates_root / "pipelines" / "steps" / "antigravity-pr-review.yml").read_text(encoding="utf-8")
        self.assertIn("UsePythonVersion@0", step_yml)
        self.assertIn("versionSpec: '3.12'", step_yml)
        self.assertIn("default: 'eu'", step_yml)
        self.assertIn("name: model\n    type: string\n    default: 'gemini-3.5-flash'", step_yml)
        self.assertIn('--model "${SGB_PR_REVIEW_MODEL}"', step_yml)
        self.assertIn("SGB_PR_REVIEW_MODEL: ${{ parameters.model }}", step_yml)
        self.assertIn("sa-ado-pr-reviewer@ssg-prj-agent-apps-prod.iam.gserviceaccount.com", step_yml)
        self.assertIn("template: ../../gcp/wif-auth.yml", step_yml)
        self.assertIn("eq(variables['Build.Reason'], 'PullRequest')", step_yml)
        self.assertIn('http.extraheader="AUTHORIZATION: bearer ${SYSTEM_ACCESSTOKEN}"', step_yml)
        self.assertIn("google-antigravity==0.1.23", step_yml)
        self.assertIn("pydantic==2.10.6", step_yml)
        self.assertIn('UV_EXTRA_INDEX_URL="${AR_INDEX_URL}" uv pip install --system', step_yml)
        self.assertIn('PIP_EXTRA_INDEX_URL="${AR_INDEX_URL}" python3 -m pip install', step_yml)
        self.assertNotIn("--extra-index-url", step_yml)
        self.assertIn("unset ACCESS_TOKEN AR_INDEX_URL", step_yml)
        self.assertIn("refresh_ado_oidc_token", step_yml)
        self.assertIn('chmod 0600 "${tmp_jwt}"', step_yml)
        self.assertIn("cleanup_oidc_refresher", step_yml)
        self.assertIn("rm -f /tmp/ado_oidc_token.$$.*.jwt", step_yml)
        self.assertIn("SYSTEM_OIDCREQUESTURI: $(System.OidcRequestUri)", step_yml)
        self.assertIn("SGB_PR_REVIEW_TIMEOUT_SECONDS: ${{ parameters.timeoutSeconds }}", step_yml)
        self.assertIn('--timeout-seconds "${SGB_PR_REVIEW_TIMEOUT_SECONDS}"', step_yml)
        self.assertNotIn("REVIEW_TIMEOUT_SECONDS", step_yml.replace("SGB_PR_REVIEW_TIMEOUT_SECONDS", ""))
        self.assertNotIn("|| true", step_yml)
        self.assertNotIn("pydantic>=2.0", step_yml)
        self.assertIn("RESOLVED_REVIEWER=", step_yml)
        self.assertIn("agents/scripts/pr_review_agent.py", step_yml)

        wif_yml = (self.templates_root / "gcp" / "wif-auth.yml").read_text(encoding="utf-8")
        self.assertIn("WIF_SERVICE_ACCOUNT: ${{ parameters.serviceAccount }}", wif_yml)
        self.assertIn('--service-account="$WIF_SERVICE_ACCOUNT"', wif_yml)
        self.assertIn("name: skipOnSkipDeploy", wif_yml)
        self.assertIn("${{ if eq(parameters.skipOnSkipDeploy, true) }}:", wif_yml)
        self.assertNotIn("skipOnSkipDeploy: true", step_yml)

    def test_agent_and_mcp_delivery_pipelines_gate_pr_deploy_and_run_pr_review_unit_tests(self) -> None:
        for rel in ("pipelines/agent-delivery.yml", "pipelines/mcp-delivery.yml"):
            text = (self.templates_root / rel).read_text(encoding="utf-8")
            self.assertIn("template: steps/antigravity-pr-review.yml", text)
            self.assertIn("dependencies.CheckAndTest.outputs['check_and_test.pr_review.ReviewVerdict'], 'CLEAR_PASS'", text)
            self.assertIn("test_pr_review_agent.py", text)
            self.assertLess(
                text.index("template: steps/antigravity-pr-review.yml"),
                text.index("name: detect_target"),
                f"{rel} must run steps/antigravity-pr-review.yml before detect_target so SKIP_DEPLOY=true never precedes PR review WIF auth",
            )

    def test_terraform_pipeline_includes_pr_code_review_job_in_pr_validation(self) -> None:
        tf_yml = (self.templates_root / "pipelines" / "terraform.yml").read_text(encoding="utf-8")
        self.assertIn("job: PR_Code_Review", tf_yml)
        self.assertIn("coalesce(parameters.devVariableGroup, parameters.prodVariableGroup)", tf_yml)
        self.assertIn("template: steps/antigravity-pr-review.yml", tf_yml)

    def test_central_and_domain_repo_skills_allow_europe_west3_and_custom_rules(self) -> None:
        fallback_skill = (self.templates_root / "agents" / "skills" / "code-review" / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(fallback_skill.startswith("---\nname: code-review\n"))
        self.assertIn("europe-west3", fallback_skill)
        self.assertIn(".agents/skills/code-review/custom/rules.md", fallback_skill)

        domain_repos = [
            "sgb-dp-platform",
            "sgb-dp-data-modelling",
            "sgb-dp-data-integrations",
            "sgb-dp-agents",
            "sgb-dp-mcp",
        ]
        for repo in domain_repos:
            repo_dir = self.workspace_root / repo
            if not (repo_dir / ".agents" / "skills" / "code-review").is_dir():
                continue
            skill_md = repo_dir / ".agents" / "skills" / "code-review" / "SKILL.md"
            rules_md = repo_dir / ".agents" / "skills" / "code-review" / "custom" / "rules.md"
            self.assertTrue(skill_md.is_file(), f"Missing {skill_md}")
            self.assertTrue(rules_md.is_file(), f"Missing {rules_md}")
            self.assertTrue(skill_md.read_text(encoding="utf-8").startswith("---\nname: code-review\n"))


class TestEscalationDiagnosticsAndReviewSummary(_IsolatedPrEnvTestCase):
    """Verify US1 diagnostics (`FR-001`–`FR-005`), all 6 escalation categories, `ReviewSummary` escaping, and parity."""

    def test_all_six_escalation_categories_classified_individually(self) -> None:
        base_clean = {
            "summary": "Clean baseline.",
            "spec_status": "found_clear",
            "linked_work_item_ids": [56256],
            "standards_findings": [],
            "spec_findings": [],
            "escalation_questions": [],
            "overall_confidence": 0.95,
        }

        # 1. PROTECTED_PATHS (POLICY_MANDATORY_HUMAN)
        r_clean = pra.PRReviewResult.model_validate(base_clean)
        d_prot = pra.build_diagnostic_summary(
            pra.AMBIGUOUS_ESCALATE_HUMAN,
            r_clean,
            changed_files=["pipelines/agent-delivery.yml", "agents/foo/agent.py"],
        )
        self.assertFalse(d_prot.can_reach_clear_pass_via_edits)
        self.assertEqual([t.code for t in d_prot.triggers], ["PROTECTED_PATHS"])
        self.assertEqual(d_prot.triggers[0].remediation_class, "POLICY_MANDATORY_HUMAN")
        self.assertEqual(d_prot.triggers[0].items, ["pipelines/agent-delivery.yml"])

        # 2a. MISSING_WORK_ITEM_SPEC (CONTRIBUTOR_REMEDIABLE)
        r_missing = pra.PRReviewResult.model_validate({**base_clean, "spec_status": "missing", "linked_work_item_ids": []})
        d_missing = pra.build_diagnostic_summary(pra.AMBIGUOUS_ESCALATE_HUMAN, r_missing, changed_files=["src/a.py"])
        self.assertTrue(d_missing.can_reach_clear_pass_via_edits)
        self.assertEqual([t.code for t in d_missing.triggers], ["MISSING_WORK_ITEM_SPEC"])
        self.assertEqual(d_missing.triggers[0].remediation_class, "CONTRIBUTOR_REMEDIABLE")

        # 2b. UNDERSPECIFIED_WORK_ITEM (CONTRIBUTOR_REMEDIABLE)
        r_under = pra.PRReviewResult.model_validate({**base_clean, "spec_status": "underspecified"})
        d_under = pra.build_diagnostic_summary(pra.AMBIGUOUS_ESCALATE_HUMAN, r_under, changed_files=["src/a.py"])
        self.assertTrue(d_under.can_reach_clear_pass_via_edits)
        self.assertEqual([t.code for t in d_under.triggers], ["UNDERSPECIFIED_WORK_ITEM"])

        # 3. LOW_CONFIDENCE (CONTRIBUTOR_REMEDIABLE)
        r_low = pra.PRReviewResult.model_validate({**base_clean, "overall_confidence": 0.78})
        d_low = pra.build_diagnostic_summary(pra.AMBIGUOUS_ESCALATE_HUMAN, r_low, changed_files=["src/a.py"])
        self.assertTrue(d_low.can_reach_clear_pass_via_edits)
        self.assertEqual([t.code for t in d_low.triggers], ["LOW_CONFIDENCE"])

        # 4. STANDARDS_JUDGEMENT_CALL + SPEC_AMBIGUITY (CONTRIBUTOR_REMEDIABLE)
        r_ambig = pra.PRReviewResult.model_validate(
            {
                **base_clean,
                "standards_findings": [
                    {
                        "category": "judgement_call",
                        "rule_id": "FOWLER-LONG-METHOD",
                        "file_path": "src/a.py",
                        "line_number": 42,
                        "message": "Extract helper method.",
                        "confidence": 0.88,
                    }
                ],
                "spec_findings": [
                    {
                        "category": "spec_ambiguity",
                        "work_item_id": 56256,
                        "file_path": "src/a.py",
                        "line_number": 19,
                        "message": "Timeout unit not specified in ticket.",
                        "confidence": 0.82,
                    }
                ],
            }
        )
        d_ambig = pra.build_diagnostic_summary(pra.AMBIGUOUS_ESCALATE_HUMAN, r_ambig, changed_files=["src/a.py"])
        self.assertTrue(d_ambig.can_reach_clear_pass_via_edits)
        self.assertEqual([t.code for t in d_ambig.triggers], ["STANDARDS_JUDGEMENT_CALL", "SPEC_AMBIGUITY"])

        # 5. OPEN_ESCALATION_QUESTIONS (CONTRIBUTOR_REMEDIABLE)
        r_q = pra.PRReviewResult.model_validate(
            {**base_clean, "escalation_questions": ["Should retry backoff cap at 30s?"]}
        )
        d_q = pra.build_diagnostic_summary(pra.AMBIGUOUS_ESCALATE_HUMAN, r_q, changed_files=["src/a.py"])
        self.assertTrue(d_q.can_reach_clear_pass_via_edits)
        self.assertEqual([t.code for t in d_q.triggers], ["OPEN_ESCALATION_QUESTIONS"])

        # 6. TECHNICAL_EXECUTION_ERROR (TECHNICAL_EXECUTION_FAILURE)
        d_tech = pra.build_diagnostic_summary(
            pra.AMBIGUOUS_ESCALATE_HUMAN,
            None,
            changed_files=["src/a.py"],
            git_diff_failed=True,
            execution_error="Merge-base git diff failed: bad revision",
        )
        self.assertTrue(d_tech.can_reach_clear_pass_via_edits)
        self.assertEqual([t.code for t in d_tech.triggers], ["TECHNICAL_EXECUTION_ERROR"])
        self.assertEqual(d_tech.triggers[0].remediation_class, "TECHNICAL_EXECUTION_FAILURE")

    def test_multi_trigger_combination_does_not_short_circuit_and_matches_pr_comment_parity(self) -> None:
        result = pra.PRReviewResult.model_validate(
            {
                "summary": "Multiple escalation factors present.",
                "spec_status": "underspecified",
                "linked_work_item_ids": [55203],
                "standards_findings": [
                    {
                        "category": "judgement_call",
                        "rule_id": "FOWLER-FEATURE-ENVY",
                        "file_path": "agents/foo/agent.py",
                        "line_number": 31,
                        "message": "Move formatting logic onto domain model.",
                        "confidence": 0.86,
                    }
                ],
                "spec_findings": [
                    {
                        "category": "spec_ambiguity",
                        "work_item_id": 55203,
                        "file_path": "agents/foo/tools.py",
                        "line_number": 14,
                        "message": "Clarify fallback behavior on empty BigQuery result.",
                        "confidence": 0.79,
                    }
                ],
                "escalation_questions": ["Confirm whether dev smoke query requires seed rows."],
                "overall_confidence": 0.78,
            }
        )
        changed = ["pipelines/agent-delivery.yml", "agents/foo/agent.py", "agents/foo/tools.py"]
        diag = pra.build_diagnostic_summary(pra.AMBIGUOUS_ESCALATE_HUMAN, result, changed_files=changed)

        self.assertFalse(diag.can_reach_clear_pass_via_edits)
        self.assertEqual(
            [t.code for t in diag.triggers],
            [
                "PROTECTED_PATHS",
                "UNDERSPECIFIED_WORK_ITEM",
                "LOW_CONFIDENCE",
                "STANDARDS_JUDGEMENT_CALL",
                "SPEC_AMBIGUITY",
                "OPEN_ESCALATION_QUESTIONS",
            ],
        )

        console_out = pra.format_console_diagnostics(diag, result=result)
        pr_md = pra.format_summary_markdown(pra.AMBIGUOUS_ESCALATE_HUMAN, result, changed_files=changed)

        self.assertIn("ANTIGRAVITY PR REVIEW DIAGNOSTICS", console_out)
        self.assertIn("Next Step          : Ask a teammate to review the protected files, and address the items below.", console_out)
        for trig in diag.triggers:
            self.assertIn(trig.headline, console_out)
            self.assertIn(trig.guidance, console_out)
            self.assertIn(f"#### {trig.headline}", pr_md)
            self.assertIn(trig.guidance, pr_md)
            for item in trig.items:
                self.assertIn(item, console_out)
                self.assertIn(item, pr_md)

    def test_review_summary_sanitizes_vso_metacharacters_newlines_brackets_semicolons_and_tokens(self) -> None:
        leaky_error = (
            "HTTP 401 from https://oauth2accesstoken:ya29.a0AfH6SMC_SECRET@europe-west1-python.pkg.dev/p/r;\n"
            "Authorization: Bearer super_secret_bearer_token_12345]\r\n"
            "jwt=eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.c2lnbmF0dXJlX3NlY3JldA "
            "##vso[task.setvariable variable=PWN;isOutput=true]1 " + ("x" * 500)
        )
        diag = pra.build_diagnostic_summary(
            pra.AMBIGUOUS_ESCALATE_HUMAN,
            None,
            changed_files=["pipelines/agent-delivery.yml"],
            execution_error=leaky_error,
        )
        summary = diag.concise_pipeline_summary
        self.assertLessEqual(len(summary), 350)
        self.assertNotIn("\n", summary)
        self.assertNotIn("\r", summary)
        self.assertNotIn(";", summary)
        self.assertNotIn("]", summary)
        self.assertNotIn("##vso", summary.lower())
        self.assertNotIn("ya29.", summary)
        self.assertNotIn("super_secret_bearer_token_12345", summary)
        self.assertNotIn("eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9", summary)

        console_out = pra.format_console_diagnostics(diag, result=None, execution_error=leaky_error)
        self.assertNotIn("ya29.a0AfH6SMC_SECRET", console_out)
        self.assertNotIn("super_secret_bearer_token_12345", console_out)
        self.assertIn("[REDACTED]", console_out)

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            pra._emit_ado_verdict(pra.AMBIGUOUS_ESCALATE_HUMAN, summary)
        emitted_lines = buf.getvalue().splitlines()
        self.assertTrue(
            any(line == f"##vso[task.setvariable variable=ReviewSummary;isOutput=true]{summary}" for line in emitted_lines)
        )

    def test_main_prints_clear_fail_diagnostics_to_stdout_and_populates_output_json_triggers(self) -> None:
        fail_payload = {
            "summary": "Region guardrail violated.",
            "spec_status": "found_clear",
            "linked_work_item_ids": [56256],
            "standards_findings": [
                {
                    "category": "hard_violation",
                    "rule_id": "EU-RESIDENCY",
                    "file_path": "agents/demo/agent.yaml",
                    "line_number": 12,
                    "message": "Disallowed region us-central1; must be europe-west1 or europe-west3.",
                    "confidence": 0.97,
                }
            ],
            "spec_findings": [
                {
                    "category": "spec_defect",
                    "work_item_id": 56256,
                    "file_path": "agents/demo/agent.py",
                    "line_number": 8,
                    "message": "Missing required To Do validation check.",
                    "confidence": 0.92,
                }
            ],
            "escalation_questions": [],
            "overall_confidence": 0.95,
        }

        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / ".agents" / "skills" / "code-review"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            out_json = repo_root / "report.json"
            stdout_buf = io.StringIO()

            with patch.object(
                pra,
                "execute_antigravity_review",
                AsyncMock(return_value=pra.PRReviewResult.model_validate(fail_payload)),
            ), patch.object(pra, "_git_changed_files", return_value=["agents/demo/agent.yaml", "agents/demo/agent.py"]), patch.object(
                pra, "_git_diff_patch", return_value="+region: us-central1\n"
            ), contextlib.redirect_stdout(stdout_buf):
                rc = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--dry-run",
                        "--output-json",
                        str(out_json),
                    ]
                )

            self.assertEqual(rc, 1)
            stdout_text = stdout_buf.getvalue()
            self.assertIn("ANTIGRAVITY PR REVIEW DIAGNOSTICS", stdout_text)
            self.assertIn("Result             : Changes Requested (CLEAR_FAIL)", stdout_text)
            self.assertIn("Blocking Rule Issues (1)", stdout_text)
            self.assertIn("Work Item Mismatches (1)", stdout_text)
            self.assertIn("EU-RESIDENCY", stdout_text)
            self.assertIn("##vso[task.setvariable variable=ReviewVerdict;isOutput=true]CLEAR_FAIL", stdout_text)
            self.assertIn("##vso[task.setvariable variable=ReviewSummary;isOutput=true]", stdout_text)

            report = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(report["verdict"], pra.CLEAR_FAIL)
            self.assertTrue(report["can_reach_clear_pass_via_edits"])
            self.assertEqual([t["code"] for t in report["triggers"]], ["HARD_VIOLATION", "SPEC_DEFECT"])
            self.assertTrue(report["review_summary"].startswith("Changes requested:"))

    def test_clear_pass_diagnostic_invariants(self) -> None:
        result = pra.PRReviewResult.model_validate(
            {
                "summary": "All checks satisfied.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [56256],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.96,
            }
        )
        diag = pra.build_diagnostic_summary(pra.CLEAR_PASS, result, changed_files=["agents/demo/agent.py"])
        self.assertEqual(diag.triggers, [])
        self.assertFalse(diag.can_reach_clear_pass_via_edits)
        console_out = pra.format_console_diagnostics(diag, result=result)
        self.assertIn("Result             : Approved (CLEAR_PASS)", console_out)
        self.assertIn("Next Step          : None — all automated checks passed.", console_out)
        with self.assertRaises(ValueError):
            pra.EscalationDiagnosticSummary(
                verdict=pra.CLEAR_PASS,
                overall_confidence=0.95,
                spec_status="found_clear",
                triggers=[
                    pra.EscalationTrigger(
                        code="LOW_CONFIDENCE",
                        remediation_class="CONTRIBUTOR_REMEDIABLE",
                        headline="Invalid non-empty trigger on CLEAR_PASS",
                        guidance="Should fail invariant",
                    )
                ],
            )


class TestSinglePassAndToolBudgetGuardrail(_IsolatedPrEnvTestCase):
    """Verify US1 single-pass consolidation, @hooks.pre_tool_call_decide <= 5 tool budget, 300s default timeout, and FR-011 parity."""

    def test_default_timeout_and_cli_clamping_contracts(self) -> None:
        with patch.dict("os.environ", {}, clear=False):
            parser = pra.build_arg_parser()
            args = parser.parse_args([])
            resolved_timeout = args._env_timeout if args.timeout_seconds is None else args.timeout_seconds
            self.assertEqual(resolved_timeout, 300.0)
            self.assertEqual(args.max_diff_chars, 32_000)
            self.assertEqual(args.max_file_diff_lines, 300)
            self.assertEqual(args.max_tool_calls, 5)
            self.assertEqual(args.model, "gemini-3.5-flash")
            self.assertEqual(args.mode, "auto")

        self.assertEqual(pra._clamp_timeout_seconds(-10.0), 15.0)
        self.assertEqual(pra._clamp_timeout_seconds(0.0), 15.0)
        self.assertEqual(pra._clamp_timeout_seconds(5.0), 15.0)
        self.assertEqual(pra._clamp_timeout_seconds(5.0, from_env_default=True), 15.0)
        self.assertEqual(pra._clamp_timeout_seconds(999.0), 600.0)
        self.assertEqual(pra._clamp_timeout_seconds(999.0, from_env_default=True), 600.0)
        with patch.dict("os.environ", {"SGB_PR_REVIEW_TIMEOUT_SECONDS": "0"}, clear=False):
            env_zero_parser = pra.build_arg_parser()
            env_zero_args = env_zero_parser.parse_args([])
            self.assertEqual(env_zero_args._env_timeout, 15.0)
        self.assertEqual(pra._clamp_max_diff_chars(500), 1_000)
        self.assertEqual(pra._clamp_max_diff_chars(80_000), 40_000)
        self.assertEqual(pra._clamp_max_file_diff_lines(5), 20)
        self.assertEqual(pra._clamp_max_tool_calls(0), 1)
        self.assertEqual(pra._clamp_max_tool_calls(50), 20)

    def test_pre_tool_hook_blocks_subagents_blocks_skill_md_and_enforces_max_tool_calls(self) -> None:
        fake_hooks = types.SimpleNamespace(
            pre_tool_call_decide=lambda fn: fn,
            allow=lambda: {"decision": "allow"},
            deny=lambda reason: {"decision": "deny", "reason": reason},
        )
        budget = pra.ToolExplorationBudget(max_tool_calls=3)
        with patch.object(pra, "ag_hooks", fake_hooks):
            hook_fn = pra.build_pre_tool_hook(budget)
            self.assertIsNotNone(hook_fn)
            assert hook_fn is not None
            self.assertTrue(budget.hook_attached)

            # 1. Subagent tools denied without consuming allowed read budget
            sub_dec = hook_fn({"toolCall": {"name": "invoke_subagent", "args": {"TypeName": "research"}}})
            self.assertEqual(sub_dec["decision"], "deny")
            self.assertIn("Subagent spawning is disabled", sub_dec["reason"])
            self.assertEqual(budget.tool_calls_count, 0)

            # 2. Reading legacy workspace .agents/skills/code-review/SKILL.md denied (FR-013)
            skill_dec = hook_fn(
                {
                    "toolCall": {
                        "name": "view_file",
                        "args": {"Path": "/workspace/sgb-dp-agents/.agents/skills/code-review/SKILL.md"},
                    }
                }
            )
            self.assertEqual(skill_dec["decision"], "deny")
            self.assertIn("SKILL.md is blocked", skill_dec["reason"])
            self.assertEqual(budget.tool_calls_count, 0)

            # 3. Reading custom/rules.md or source files allowed up to max_tool_calls (3)
            for idx in range(3):
                ok_dec = hook_fn({"toolCall": {"name": "view_file", "args": {"Path": f"src/file_{idx}.py"}}})
                self.assertEqual(ok_dec["decision"], "allow")
            self.assertEqual(budget.tool_calls_count, 3)

            # 4. Call #4 (> max_tool_calls) denied with immediate synthesis instruction
            over_dec = hook_fn({"toolCall": {"name": "grep_search", "args": {"Query": "foo"}}})
            self.assertEqual(over_dec["decision"], "deny")
            self.assertIn("Tool call budget (3) reached", over_dec["reason"])
            self.assertEqual(budget.tool_calls_count, 3)

    def test_execute_antigravity_review_attaches_hook_and_records_session_stats(self) -> None:
        fake_hooks = types.SimpleNamespace(
            pre_tool_call_decide=lambda fn: fn,
            allow=lambda: {"decision": "allow"},
            deny=lambda reason: {"decision": "deny", "reason": reason},
        )
        expected_payload = {
            "summary": "Single-pass review passed.",
            "spec_status": "found_clear",
            "linked_work_item_ids": [56256],
            "standards_findings": [],
            "spec_findings": [],
            "escalation_questions": [],
            "overall_confidence": 0.97,
        }

        class _FakeResponse:
            usage_metadata = {
                "prompt_token_count": 4800,
                "candidates_token_count": 320,
                "cached_content_token_count": 1200,
                "thoughts_token_count": 180,
                "total_token_count": 5300,
            }

            def __aiter__(self):
                return self

            async def __anext__(self):
                raise StopAsyncIteration

            def structured_output(self) -> dict[str, Any]:
                return expected_payload

        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "central_skill"
            skill_dir.mkdir(parents=True)
            stats: dict[str, Any] = {}

            async def _fake_chat(_prompt: str):
                cfg = mock_agent_cls.call_args.args[0]
                # Simulate 2 read-only tool calls intercepted by the attached pre-tool hook
                cfg.hooks[0]({"toolCall": {"name": "view_file", "args": {"Path": "src/a.py"}}})
                cfg.hooks[0]({"toolCall": {"name": "view_file", "args": {"Path": "src/b.py"}}})
                return _FakeResponse()

            mock_agent_ctx = AsyncMock()
            mock_agent_ctx.__aenter__.return_value.chat = _fake_chat

            with patch.object(pra, "ag_hooks", fake_hooks), patch.object(
                pra, "Agent", MagicMock(return_value=mock_agent_ctx)
            ) as mock_agent_cls:
                res = asyncio.run(
                    pra.execute_antigravity_review(
                        repo_root=repo_root,
                        skill_dir=skill_dir,
                        prompt="Single-pass prompt",
                        base_ref="origin/main",
                        head_ref="HEAD",
                        vertex_project="ssg-prj-agents-dev",
                        vertex_location="eu",
                        max_tool_calls=8,
                        session_stats=stats,
                    )
                )

            self.assertIsNotNone(res)
            cfg = mock_agent_cls.call_args.args[0]
            self.assertFalse(cfg.capabilities.enable_subagents)
            self.assertNotIn(pra.BuiltinTools.INVOKE_SUBAGENT, cfg.capabilities.enabled_tools)
            self.assertEqual(len(cfg.hooks), 1)
            self.assertEqual(stats["tool_calls_count"], 2)
            self.assertEqual(stats["subagents_spawned"], 0)
            self.assertEqual(
                stats["token_usage"],
                {
                    "prompt_tokens": 4800,
                    "output_tokens": 320,
                    "cached_tokens": 1200,
                    "thinking_tokens": 180,
                    "total_tokens": 5300,
                },
            )

    def test_central_skill_md_enforces_single_pass_and_ratified_eu_regions(self) -> None:
        templates_root = Path(__file__).resolve().parent.parent.parent
        skill_text = (templates_root / "agents" / "skills" / "code-review" / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill_text.startswith("---\nname: code-review\n"))
        self.assertIn("single consolidated pass", skill_text)
        self.assertIn("Do **not** call `invoke_subagent`", skill_text)
        self.assertNotIn("spawn `standards_reviewer`", skill_text)
        self.assertIn("europe-west1", skill_text)
        self.assertIn("europe-west3", skill_text)
        self.assertIn("europe-west4", skill_text)
        self.assertIn("ADR-019", skill_text)
        self.assertIn(".agents/skills/code-review/custom/rules.md", skill_text)

    def test_real_sdk_hook_result_contract_and_finish_tool_exemption(self) -> None:
        """Regression test for google-antigravity==0.1.23 HookResult(allow, message) and BuiltinTools.FINISH exemption."""

        class _SdkHookResult:
            def __init__(self, *, allow: bool = True, message: str = "", modified_args: Any = None) -> None:
                self.allow = allow
                self.message = message
                self.modified_args = modified_args

        class _SdkToolCall:
            def __init__(self, name: str, args: dict[str, Any]) -> None:
                self.name = name
                self.args = args

        # Real google.antigravity.hooks exposes pre_tool_call_decide WITHOUT .allow/.deny functions
        real_style_hooks = types.SimpleNamespace(pre_tool_call_decide=lambda fn: fn)
        budget = pra.ToolExplorationBudget(max_tool_calls=2)
        with patch.object(pra, "ag_hooks", real_style_hooks), patch.object(pra, "AgHookResult", _SdkHookResult):
            hook_fn = pra.build_pre_tool_hook(budget)
            self.assertIsNotNone(hook_fn)
            assert hook_fn is not None

            # 1. Subagent and skill_lookup on code-review return HookResult(allow=False, message=...)
            sub_res = hook_fn(_SdkToolCall("invoke_subagent", {"TypeName": "research"}))
            self.assertIsInstance(sub_res, _SdkHookResult)
            self.assertFalse(sub_res.allow)
            self.assertIn("Subagent spawning is disabled", sub_res.message)

            skill_res = hook_fn(_SdkToolCall("skill_lookup", {"name": "code-review"}))
            self.assertIsInstance(skill_res, _SdkHookResult)
            self.assertFalse(skill_res.allow)
            self.assertIn("SKILL.md", skill_res.message)
            self.assertEqual(budget.tool_calls_count, 0)

            # 2. Exhaust read-only tool budget (2 / 2)
            for idx in range(2):
                ok_res = hook_fn(_SdkToolCall("view_file", {"path": f"src/m{idx}.py"}))
                self.assertIsInstance(ok_res, _SdkHookResult)
                self.assertTrue(ok_res.allow)
            self.assertEqual(budget.tool_calls_count, 2)

            over_res = hook_fn(_SdkToolCall("view_file", {"path": "src/m3.py"}))
            self.assertFalse(over_res.allow)
            self.assertIn("Tool call budget (2) reached", over_res.message)

            # 3. BuiltinTools.FINISH ('finish') MUST still be allowed after budget exhaustion without incrementing count
            fin_res = hook_fn(_SdkToolCall("finish", {"output_string": "{}"}))
            self.assertIsInstance(fin_res, _SdkHookResult)
            self.assertTrue(fin_res.allow)
            self.assertEqual(budget.tool_calls_count, 2)

    def test_execute_antigravity_review_falls_back_to_async_text_and_ignores_finish_in_tool_calls_iter(self) -> None:
        """Verify structured_output() -> None falls back cleanly to async response.text() and AsyncIterator tool_calls excludes finish."""
        fenced_json = (
            "```json\n"
            + json.dumps(
                {
                    "summary": "Fallback JSON parsed cleanly.",
                    "spec_status": "found_clear",
                    "linked_work_item_ids": [56256],
                    "standards_findings": [],
                    "spec_findings": [],
                    "escalation_questions": [],
                    "overall_confidence": 0.96,
                }
            )
            + "\n```"
        )

        class _FakeAsyncTextResponse:
            usage_metadata = {"prompt_token_count": 1200, "candidates_token_count": 210, "total_token_count": 1410}

            async def __aiter__(self):
                if False:
                    yield ""

            @property
            def tool_calls(self):
                async def _gen():
                    yield types.SimpleNamespace(name="view_file")
                    yield types.SimpleNamespace(name="finish")

                return _gen()

            async def structured_output(self):
                return None

            async def text(self) -> str:
                return fenced_json

        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "central_skill"
            skill_dir.mkdir(parents=True)
            stats: dict[str, Any] = {}

            mock_agent_ctx = AsyncMock()
            mock_agent_ctx.__aenter__.return_value.chat = AsyncMock(return_value=_FakeAsyncTextResponse())

            with patch.object(pra, "ag_hooks", None), patch.object(
                pra, "Agent", MagicMock(return_value=mock_agent_ctx)
            ):
                res = asyncio.run(
                    pra.execute_antigravity_review(
                        repo_root=repo_root,
                        skill_dir=skill_dir,
                        prompt="Fallback test prompt",
                        base_ref="origin/main",
                        head_ref="HEAD",
                        vertex_project="ssg-prj-agents-dev",
                        vertex_location="eu",
                        session_stats=stats,
                    )
                )

            self.assertIsNotNone(res)
            assert res is not None
            self.assertEqual(res.summary, "Fallback JSON parsed cleanly.")
            self.assertEqual(stats["tool_calls_count"], 1)


class TestPreFlightShortCircuitsAndTwoPhasePipeline(_IsolatedPrEnvTestCase):
    """Verify US2 < 5s stdlib pre-flight short-circuits (Draft, Superseded, Missing/Blank AB#<id>), SIGTERM cleanup, and YAML contracts."""

    def test_step_template_and_wif_auth_two_phase_contracts(self) -> None:
        templates_root = Path(__file__).resolve().parent.parent.parent
        step_yml = (templates_root / "pipelines" / "steps" / "antigravity-pr-review.yml").read_text(encoding="utf-8")
        wif_yml = (templates_root / "gcp" / "wif-auth.yml").read_text(encoding="utf-8")

        # Parameter defaults (gemini-3.5-flash, 300s, 32000 chars, 300 lines, 5 tool calls)
        self.assertIn("name: model\n    type: string\n    default: 'gemini-3.5-flash'", step_yml)
        self.assertIn("name: timeoutSeconds\n    type: number\n    default: 300", step_yml)
        self.assertIn("name: maxDiffChars\n    type: number\n    default: 32000", step_yml)
        self.assertIn("name: maxFileDiffLines\n    type: number\n    default: 300", step_yml)
        self.assertIn("name: maxToolCalls\n    type: number\n    default: 5", step_yml)

        # Two-phase ordering: pr_review_preflight -> gcp/wif-auth.yml (skipWhenVariableTrue) -> pr_review
        idx_preflight = step_yml.index("name: pr_review_preflight")
        idx_wif = step_yml.index("template: ../../gcp/wif-auth.yml")
        idx_review = step_yml.index("name: pr_review\n")
        self.assertLess(idx_preflight, idx_wif)
        self.assertLess(idx_wif, idx_review)
        self.assertIn("skipWhenVariableTrue: 'SKIP_PR_REVIEW_WIF'", step_yml)
        self.assertIn("--finalize-preflight", step_yml)
        self.assertIn("--preflight-cache", step_yml)
        self.assertIn("trap cleanup_oidc_refresher EXIT INT TERM", step_yml)

        # gcp/wif-auth.yml compile-time single condition key branches
        self.assertIn("name: skipWhenVariableTrue", wif_yml)
        self.assertIn("ne(variables['${{ parameters.skipWhenVariableTrue }}'], 'true')", wif_yml)
        self.assertIn("${{ elseif ne(parameters.skipWhenVariableTrue, '') }}:", wif_yml)

    def test_draft_pr_short_circuit_skips_wif_and_resets_stale_vote_only_when_positive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            cache_file = repo_root / "preflight.json"
            out_json = repo_root / "report.json"

            # Case A: Routine Draft push with no prior positive vote -> 0 PUT writes
            routine_calls: list[tuple[str, str, Any]] = []

            def fake_routine_req(method: str, url: str, payload: Any = None) -> dict[str, Any]:
                routine_calls.append((method, url, payload))
                if method == "GET" and "/pullRequests/77" in url:
                    return {
                        "id": 77,
                        "status": "active",
                        "isDraft": True,
                        "lastMergeSourceCommit": {"commitId": "abc12345"},
                        "reviewers": [{"id": "guid-build-svc", "uniqueName": "Build\\proj", "vote": 0}],
                    }
                return {}

            t0 = pra.time.monotonic()
            preflight_out = io.StringIO()
            finalize_out = io.StringIO()
            env_vars = {
                "SYSTEM_PULLREQUEST_PULLREQUESTID": "77",
                "SYSTEM_PULLREQUEST_SOURCECOMMITID": "abc12345",
                "BUILD_REPOSITORY_ID": "repo-1",
                "SGB_PR_REVIEW_TOKEN": "tok",
            }
            with patch.dict("os.environ", env_vars, clear=False), patch.object(
                pra.AdoPrClient, "_request", side_effect=fake_routine_req
            ), contextlib.redirect_stdout(preflight_out):
                rc1 = pra.main(
                    [
                        "--mode",
                        "preflight",
                        "--preflight-cache",
                        str(cache_file),
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                    ]
                )
            with patch.dict("os.environ", env_vars, clear=False), patch.object(
                pra.AdoPrClient, "_request", side_effect=fake_routine_req
            ), contextlib.redirect_stdout(finalize_out):
                rc2 = pra.main(
                    [
                        "--finalize-preflight",
                        str(cache_file),
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--output-json",
                        str(out_json),
                    ]
                )
            elapsed = pra.time.monotonic() - t0
            self.assertEqual(rc1, 0)
            self.assertEqual(rc2, 0)
            self.assertLess(elapsed, 5.0)
            self.assertIn("##vso[task.setvariable variable=SKIP_PR_REVIEW_WIF]true", preflight_out.getvalue())
            self.assertIn("##vso[task.setvariable variable=ReviewVerdict;isOutput=true]SKIPPED_DRAFT", finalize_out.getvalue())
            self.assertIn("ANTIGRAVITY PR REVIEW EFFICIENCY TELEMETRY", finalize_out.getvalue())
            self.assertFalse(any(m == "PUT" for m, _, _ in routine_calls))

            report = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(report["verdict"], pra.SKIPPED_DRAFT)
            self.assertEqual(report["triggers"], [])
            self.assertFalse(report["telemetry"]["ai_invoked"])
            self.assertEqual(report["telemetry"]["execution_mode"], pra.EXEC_MODE_DRAFT_PR)

            # Case B: PR converted back to Draft while holding prior automated vote=10 -> resets vote to 0
            stale_vote_calls: list[tuple[str, str, Any]] = []

            def fake_stale_req(method: str, url: str, payload: Any = None) -> dict[str, Any]:
                stale_vote_calls.append((method, url, payload))
                return {}

            cache_data = json.loads(cache_file.read_text(encoding="utf-8"))
            cache_data["pr_metadata"]["reviewers"] = [
                {"id": "guid-build-svc", "uniqueName": "Build\\proj", "displayName": "Project Build Service", "vote": 10}
            ]
            cache_file.write_text(json.dumps(cache_data), encoding="utf-8")

            with patch.dict("os.environ", env_vars, clear=False), patch.object(
                pra.AdoPrClient, "_request", side_effect=fake_stale_req
            ), contextlib.redirect_stdout(io.StringIO()):
                pra.main(
                    [
                        "--finalize-preflight",
                        str(cache_file),
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                    ]
                )
            self.assertTrue(
                any(m == "PUT" and "/reviewers/guid-build-svc" in u and p == {"vote": 0} for m, u, p in stale_vote_calls)
            )

    def test_superseded_commit_and_abandoned_pr_short_circuit_and_sigterm_cancellation(self) -> None:
        superseded_dec = pra.evaluate_preflight(
            pr_metadata={
                "status": "active",
                "isDraft": False,
                "lastMergeSourceCommit": {"commitId": "newsha999999"},
            },
            expected_source_commit="oldsha111111",
            env_is_draft=False,
            enforce_pr_gates=True,
            git_diff_failed=False,
            git_diff_error=None,
            filtered_context=pra.FilteredReviewContextPayload(
                changed_files=["src/app.py"],
                included_files=["src/app.py"],
                excluded_noise_files=[],
                truncated_files=[],
                filtered_diff="+x=1\n",
                raw_diff_chars=5,
                sent_diff_chars=5,
                source_diff_truncated=False,
            ),
            work_items=[{"id": 56256, "description": "Valid spec", "acceptance_criteria": ""}],
        )
        self.assertFalse(superseded_dec.should_run_ai)
        self.assertEqual(superseded_dec.execution_mode, pra.EXEC_MODE_SUPERSEDED_PR)
        self.assertEqual(superseded_dec.verdict, pra.SKIPPED_SUPERSEDED)

        abandoned_dec = pra.evaluate_preflight(
            pr_metadata={"status": "abandoned", "isDraft": True},
            expected_source_commit="oldsha111111",
            env_is_draft=True,
            enforce_pr_gates=True,
            git_diff_failed=False,
            git_diff_error=None,
            filtered_context=pra.FilteredReviewContextPayload(
                changed_files=[],
                included_files=[],
                excluded_noise_files=[],
                truncated_files=[],
                filtered_diff="",
                raw_diff_chars=0,
                sent_diff_chars=0,
                source_diff_truncated=False,
            ),
            work_items=[],
        )
        self.assertEqual(abandoned_dec.verdict, pra.SKIPPED_SUPERSEDED)

        # Active Draft PR whose head SHA also moved MUST prioritize SKIPPED_DRAFT over SKIPPED_SUPERSEDED (US2/AC2, T024)
        active_draft_new_sha_dec = pra.evaluate_preflight(
            pr_metadata={
                "status": "active",
                "isDraft": True,
                "lastMergeSourceCommit": {"commitId": "newsha999999"},
                "reviewers": [{"id": "guid-build-svc", "uniqueName": "Build\\proj", "vote": 10}],
            },
            expected_source_commit="oldsha111111",
            env_is_draft=False,
            enforce_pr_gates=True,
            git_diff_failed=False,
            git_diff_error=None,
            filtered_context=pra.FilteredReviewContextPayload(
                changed_files=[],
                included_files=[],
                excluded_noise_files=[],
                truncated_files=[],
                filtered_diff="",
                raw_diff_chars=0,
                sent_diff_chars=0,
                source_diff_truncated=False,
            ),
            work_items=[],
        )
        self.assertEqual(active_draft_new_sha_dec.execution_mode, pra.EXEC_MODE_DRAFT_PR)
        self.assertEqual(active_draft_new_sha_dec.verdict, pra.SKIPPED_DRAFT)

        # Draft & Superseded short-circuits populate real file & raw_diff_chars telemetry from local git while skipping WIT REST (FR-012, T023)
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            draft_tel_json = repo_root / "draft_tel.json"
            sup_tel_json = repo_root / "sup_tel.json"
            sample_diff = (
                "diff --git a/uv.lock b/uv.lock\n+pkg = 1\n"
                "diff --git a/src/app.py b/src/app.py\n+x = 1\n"
            )

            def fake_draft_superseded_sha_req(method: str, url: str, payload: Any = None) -> dict[str, Any]:
                if method == "GET" and "/pullRequests/79" in url:
                    return {
                        "id": 79,
                        "status": "active",
                        "isDraft": True,
                        "lastMergeSourceCommit": {"commitId": "newsha999999"},
                        "reviewers": [{"id": "guid-build-svc", "uniqueName": "Build\\proj", "vote": 10}],
                    }
                return {}

            draft_calls: list[tuple[str, str, Any]] = []

            def record_draft_req(method: str, url: str, payload: Any = None) -> dict[str, Any]:
                draft_calls.append((method, url, payload))
                return fake_draft_superseded_sha_req(method, url, payload)

            with patch.dict(
                "os.environ",
                {
                    "SYSTEM_PULLREQUEST_PULLREQUESTID": "79",
                    "SYSTEM_PULLREQUEST_SOURCECOMMITID": "oldsha111111",
                    "BUILD_REPOSITORY_ID": "repo-1",
                    "SGB_PR_REVIEW_TOKEN": "tok",
                },
                clear=False,
            ), patch.object(pra.AdoPrClient, "_request", side_effect=record_draft_req), patch.object(
                pra.AdoPrClient,
                "fetch_linked_work_items",
                side_effect=AssertionError("Draft/Superseded must not call fetch_linked_work_items"),
            ), patch.object(pra, "_git_changed_files", return_value=["uv.lock", "src/app.py"]), patch.object(
                pra, "_git_diff_patch", return_value=sample_diff
            ), contextlib.redirect_stdout(io.StringIO()):
                rc_draft = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--output-json",
                        str(draft_tel_json),
                    ]
                )
            self.assertEqual(rc_draft, 0)
            draft_rep = json.loads(draft_tel_json.read_text(encoding="utf-8"))
            self.assertEqual(draft_rep["verdict"], pra.SKIPPED_DRAFT)
            self.assertEqual(draft_rep["telemetry"]["changed_files_total"], 2)
            self.assertEqual(draft_rep["telemetry"]["diff_included_files"], 1)
            self.assertEqual(draft_rep["telemetry"]["excluded_noise_files"], 1)
            self.assertEqual(draft_rep["telemetry"]["raw_diff_chars"], len(sample_diff))
            self.assertEqual(draft_rep["telemetry"]["sent_diff_chars"], 0)
            self.assertTrue(
                any(m == "PUT" and "/reviewers/guid-build-svc" in u and p == {"vote": 0} for m, u, p in draft_calls)
            )

            with patch.dict(
                "os.environ",
                {
                    "SYSTEM_PULLREQUEST_PULLREQUESTID": "80",
                    "SYSTEM_PULLREQUEST_SOURCECOMMITID": "oldsha111111",
                    "BUILD_REPOSITORY_ID": "repo-1",
                    "SGB_PR_REVIEW_TOKEN": "tok",
                },
                clear=False,
            ), patch.object(
                pra.AdoPrClient,
                "fetch_pull_request",
                return_value={
                    "id": 80,
                    "status": "active",
                    "isDraft": False,
                    "lastMergeSourceCommit": {"commitId": "newsha999999"},
                },
            ), patch.object(
                pra.AdoPrClient,
                "fetch_linked_work_items",
                side_effect=AssertionError("Superseded must not call fetch_linked_work_items"),
            ), patch.object(pra, "_git_changed_files", return_value=["uv.lock", "src/app.py"]), patch.object(
                pra, "_git_diff_patch", return_value=sample_diff
            ), contextlib.redirect_stdout(io.StringIO()):
                rc_sup = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--dry-run",
                        "--output-json",
                        str(sup_tel_json),
                    ]
                )
            self.assertEqual(rc_sup, 0)
            sup_rep = json.loads(sup_tel_json.read_text(encoding="utf-8"))
            self.assertEqual(sup_rep["verdict"], pra.SKIPPED_SUPERSEDED)
            self.assertEqual(sup_rep["telemetry"]["changed_files_total"], 2)
            self.assertEqual(sup_rep["telemetry"]["raw_diff_chars"], len(sample_diff))
            self.assertEqual(sup_rep["telemetry"]["sent_diff_chars"], 0)

        # SIGTERM cancellation test: ensures async context manager __aexit__ runs immediately on SIGTERM
        import os as _os
        import signal as _signal

        exited_context = False

        class _CancellableAgentCtx:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                nonlocal exited_context
                exited_context = True
                return False

            async def chat(self, _prompt: str):
                asyncio.get_running_loop().call_later(0.02, lambda: _os.kill(_os.getpid(), _signal.SIGTERM))
                await asyncio.sleep(10.0)

        with self.assertRaises(InterruptedError):
            pra._run_coroutine_with_termination_signals(self._drive_cancellable_ctx(_CancellableAgentCtx()))
        self.assertTrue(exited_context, "SIGTERM must exit async with Agent(config) immediately to terminate agy sidecar")

    @staticmethod
    async def _drive_cancellable_ctx(ctx: Any) -> None:
        async with ctx as agent:
            await agent.chat("prompt")

    def test_missing_and_blank_work_item_short_circuits_preserve_protected_paths_and_comment_parity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            out_missing = repo_root / "missing.json"
            out_blank = repo_root / "blank.json"

            # 1. Missing AB#<id> + protected path modified (Edge Case 1 & 5)
            buf_missing = io.StringIO()
            with patch.object(pra, "_git_changed_files", return_value=["pipelines/agent-delivery.yml", "src/app.py"]), patch.object(
                pra,
                "_git_diff_patch",
                return_value="diff --git a/src/app.py b/src/app.py\n+x = 1\n",
            ), patch.object(pra, "_git_commit_messages", return_value="chore: update without ticket"), patch.object(
                pra, "execute_antigravity_review", AsyncMock(side_effect=AssertionError("AI must not run on missing ticket"))
            ), contextlib.redirect_stdout(buf_missing):
                rc = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--enforce-preflight",
                        "--dry-run",
                        "--output-json",
                        str(out_missing),
                    ]
                )
            self.assertEqual(rc, 0)
            rep_missing = json.loads(out_missing.read_text(encoding="utf-8"))
            self.assertEqual(rep_missing["verdict"], pra.AMBIGUOUS_ESCALATE_HUMAN)
            self.assertFalse(rep_missing["can_reach_clear_pass_via_edits"])
            self.assertEqual([t["code"] for t in rep_missing["triggers"]], ["PROTECTED_PATHS", "MISSING_WORK_ITEM_SPEC"])
            self.assertEqual(rep_missing["telemetry"]["execution_mode"], pra.EXEC_MODE_MISSING_WORK_ITEM)
            self.assertFalse(rep_missing["telemetry"]["ai_invoked"])

            # Verify console & PR Markdown parity on short-circuited missing work item
            md_missing = pra.format_summary_markdown(
                pra.AMBIGUOUS_ESCALATE_HUMAN,
                None,
                changed_files=["pipelines/agent-delivery.yml", "src/app.py"],
                short_circuit_spec_status="missing",
                short_circuit_reason="No linked Azure DevOps AB#<id> work item found.",
            )
            self.assertIn("PROTECTED_PATHS", str([t["code"] for t in rep_missing["triggers"]]))
            self.assertIn("No Linked Work Item", buf_missing.getvalue())
            self.assertIn("No Linked Work Item", md_missing)

            # 2. Linked AB#56256 with blank HTML description & blank acceptance_criteria (FR-003, Q8)
            def fake_blank_wi_req(method: str, url: str, payload: Any = None) -> dict[str, Any]:
                if method == "GET" and url.endswith("/pullRequests/88?api-version=7.1"):
                    return {"id": 88, "status": "active", "isDraft": False, "title": "AB#56256 empty body", "description": ""}
                if method == "GET" and "/workitems?api-version=7.1" in url:
                    return {"value": [{"id": 56256}]}
                if method == "GET" and "/_apis/wit/workitems/56256" in url:
                    return {
                        "id": 56256,
                        "fields": {
                            "System.WorkItemType": "Task",
                            "System.Title": "[SGB-DP][Agents] Placeholder",
                            "System.State": "Active",
                            "System.Description": "<div><br/>  </div>",
                            "Microsoft.VSTS.Common.AcceptanceCriteria": "   ",
                        },
                    }
                return {}

            with patch.dict(
                "os.environ",
                {
                    "SYSTEM_PULLREQUEST_PULLREQUESTID": "88",
                    "BUILD_REPOSITORY_ID": "repo-1",
                    "SGB_PR_REVIEW_TOKEN": "tok",
                },
                clear=False,
            ), patch.object(pra.AdoPrClient, "_request", side_effect=fake_blank_wi_req), patch.object(
                pra, "_git_changed_files", return_value=["src/app.py"]
            ), patch.object(
                pra, "_git_diff_patch", return_value="diff --git a/src/app.py b/src/app.py\n+x = 1\n"
            ), patch.object(
                pra, "_git_commit_messages", return_value="feat: test AB#56256"
            ), patch.object(
                pra, "execute_antigravity_review", AsyncMock(side_effect=AssertionError("AI must not run on blank ticket"))
            ), contextlib.redirect_stdout(io.StringIO()):
                rc_blank = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--dry-run",
                        "--output-json",
                        str(out_blank),
                    ]
                )
            self.assertEqual(rc_blank, 0)
            rep_blank = json.loads(out_blank.read_text(encoding="utf-8"))
            self.assertEqual(rep_blank["verdict"], pra.AMBIGUOUS_ESCALATE_HUMAN)
            self.assertEqual([t["code"] for t in rep_blank["triggers"]], ["UNDERSPECIFIED_WORK_ITEM"])
            self.assertEqual(rep_blank["telemetry"]["execution_mode"], pra.EXEC_MODE_BLANK_WORK_ITEM)
            self.assertFalse(rep_blank["telemetry"]["ai_invoked"])

    def test_ready_for_review_pr_with_populated_work_item_proceeds_to_single_pass_ai(self) -> None:
        dec = pra.evaluate_preflight(
            pr_metadata={
                "status": "active",
                "isDraft": False,
                "lastMergeSourceCommit": {"commitId": "abc12345"},
            },
            expected_source_commit="abc12345",
            env_is_draft=False,
            enforce_pr_gates=True,
            git_diff_failed=False,
            git_diff_error=None,
            filtered_context=pra.FilteredReviewContextPayload(
                changed_files=["src/app.py"],
                included_files=["src/app.py"],
                excluded_noise_files=[],
                truncated_files=[],
                filtered_diff="diff --git a/src/app.py b/src/app.py\n+x = 1\n",
                raw_diff_chars=42,
                sent_diff_chars=42,
                source_diff_truncated=False,
            ),
            work_items=[
                {
                    "id": 56256,
                    "description": "Business Need: Optimize review cost. To Do: Single pass. Definition of Done: Tests pass.",
                    "acceptance_criteria": "",
                }
            ],
        )
        self.assertTrue(dec.should_run_ai)
        self.assertEqual(dec.execution_mode, pra.EXEC_MODE_SINGLE_PASS_AI)
        self.assertIsNone(dec.verdict)

    def test_stdlib_import_and_preflight_execution_without_pydantic_or_antigravity_installed(self) -> None:
        script_path = Path(__file__).resolve().parent / "pr_review_agent.py"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            skill_dir = tmp_dir / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            cache_path = tmp_dir / "cache.json"
            out_json = tmp_dir / "out.json"
            inline_code = (
                "import sys, json\n"
                "sys.modules['pydantic'] = None\n"
                "sys.modules['google'] = None\n"
                "sys.modules['google.antigravity'] = None\n"
                f"sys.path.insert(0, {str(script_path.parent)!r})\n"
                "import pr_review_agent as pra\n"
                "assert pra._HAS_PYDANTIC is False\n"
                "r = pra.PRReviewResult.model_validate({'summary':'ok','spec_status':'found_clear','overall_confidence':0.9,'standards_findings':[],'spec_findings':[]})\n"
                "assert r.model_dump()['summary'] == 'ok'\n"
                f"rc1 = pra.main(['--mode','preflight','--preflight-cache',{str(cache_path)!r},'--repo-root',{str(tmp_dir)!r},'--fallback-skill-dir',{str(skill_dir)!r}])\n"
                f"rc2 = pra.main(['--finalize-preflight',{str(cache_path)!r},'--repo-root',{str(tmp_dir)!r},'--fallback-skill-dir',{str(skill_dir)!r},'--dry-run','--output-json',{str(out_json)!r}])\n"
                "assert rc1 == 0 and rc2 == 0\n"
            )
            clean_env = {k: v for k, v in os.environ.items() if k not in _AMBIENT_CI_ENV_VARS}
            proc = subprocess.run(
                [sys.executable, "-c", inline_code],
                env=clean_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"Stdlib fallback subprocess failed: {proc.stderr}\n{proc.stdout}")
            self.assertTrue(out_json.is_file())


class TestDiffNoiseFilteringAndTruncationGate(_IsolatedPrEnvTestCase):
    """Verify US3 DiffNoiseExclusionPolicy, 300-line/file & 32k-char budgets, noise-only $0 short-circuit, and FR-010 truncation gate."""

    def test_is_excluded_noise_file_covers_lockfiles_evalsets_snapshots_and_binaries(self) -> None:
        excluded_examples = [
            "uv.lock",
            "agents/demo/poetry.lock",
            "infra/.terraform.lock.hcl",
            "modules/vpc/deps.lock.hcl",
            "agents/sgb_contract_agent/eval/golden.evalset.json",
            "eval/golden.evalset.json",
            "suite.evalset.json",
            "tests/eval/case_01.json",
            "agents/demo/tests/eval/case_01.json",
            "agents/demo/tests/eval/sub/nested/case_01.json",
            "__snapshots__/header.snap",
            "ui/__snapshots__/header.snap",
            "fixtures/sap_payload.json",
            "tests/fixtures/sap_payload.json",
            "cassettes/vcr_01.yaml",
            "tests/cassettes/vcr_01.yaml",
            "static/bundle.min.js",
            "static/styles.min.css",
            "static/app.js.map",
            "docs/diagram.svg",
            "docs/handover.docx",
            "dist/pkg-0.1.0.whl",
            "data/sample.parquet",
        ]
        for path in excluded_examples:
            with self.subTest(path=path):
                self.assertTrue(pra.is_excluded_noise_file(path), f"Expected {path} to be excluded as noise")

        included_examples = [
            "agents/sgb_contract_agent/src/agent.py",
            "infra/main.tf",
            "infra/workload_identity.tf",
            "pipelines/agent-delivery.yml",
            "mcp/sgb-docx-templater-mcp/mcp.yaml",
            "README.md",
            ".agents/skills/code-review/custom/rules.md",
        ]
        for path in included_examples:
            with self.subTest(path=path):
                self.assertFalse(pra.is_excluded_noise_file(path), f"Expected {path} to remain included")

        custom_multi_glob = pra.DiffNoiseExclusionPolicy(excluded_globs=("**/tests/**/eval/**/*.json",))
        self.assertTrue(pra.is_excluded_noise_file("tests/eval/case_01.json", custom_multi_glob))
        self.assertTrue(pra.is_excluded_noise_file("agents/demo/tests/unit/eval/sub/case_01.json", custom_multi_glob))
        self.assertFalse(pra.is_excluded_noise_file("agents/demo/src/eval_runner.py", custom_multi_glob))

    def test_mixed_source_and_massive_lockfile_strips_noise_without_setting_source_diff_truncated(self) -> None:
        massive_lock_diff = "diff --git a/uv.lock b/uv.lock\n--- a/uv.lock\n+++ b/uv.lock\n" + (
            "+version = '1.2.3'\n" * 4000
        )
        evalset_diff = (
            "diff --git a/agents/a/eval/smoke.evalset.json b/agents/a/eval/smoke.evalset.json\n"
            "+{\"conversation\": []}\n"
        )
        src_diff = "diff --git a/agents/a/src/tools.py b/agents/a/src/tools.py\n@@ -1,2 +1,3 @@\n+REGION = 'europe-west1'\n"
        raw_diff = massive_lock_diff + evalset_diff + src_diff
        changed = ["uv.lock", "agents/a/eval/smoke.evalset.json", "agents/a/src/tools.py", "pipelines/agent-delivery.yml"]

        filtered = pra.build_filtered_diff_payload(changed_files=changed, raw_diff=raw_diff)
        self.assertEqual(filtered.changed_files, changed)
        self.assertEqual(filtered.included_files, ["agents/a/src/tools.py", "pipelines/agent-delivery.yml"])
        self.assertEqual(filtered.excluded_noise_files, ["uv.lock", "agents/a/eval/smoke.evalset.json"])
        self.assertFalse(filtered.source_diff_truncated, "Excluding noise files alone must NEVER set source_diff_truncated")
        self.assertEqual(filtered.truncated_files, [])
        self.assertIn("REGION = 'europe-west1'", filtered.filtered_diff)
        self.assertNotIn("version = '1.2.3'", filtered.filtered_diff)
        self.assertLess(filtered.sent_diff_chars, 500)
        self.assertGreater(filtered.raw_diff_chars, 60_000)
        # Edge Case 1: Protected path detection still sees 100% of unfiltered changed_files
        self.assertEqual(pra.matched_protected_paths(filtered.changed_files), ["pipelines/agent-delivery.yml"])

    def test_noise_only_diff_short_circuits_at_zero_ai_cost_and_co_reports_protected_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            out_json = repo_root / "noise.json"

            # Noise-only PR touching uv.lock + protected binary/asset under .azuredevops/diagram.svg (Edge Case 1 + 2)
            changed = ["uv.lock", ".azuredevops/diagram.svg"]
            raw_diff = "diff --git a/uv.lock b/uv.lock\n+pkg = 1\n"

            with patch.object(pra, "_git_changed_files", return_value=changed), patch.object(
                pra, "_git_diff_patch", return_value=raw_diff
            ), patch.object(pra, "_git_commit_messages", return_value="chore: lock bump AB#56256"), patch.object(
                pra, "execute_antigravity_review", AsyncMock(side_effect=AssertionError("AI must not run on noise-only diff"))
            ), contextlib.redirect_stdout(io.StringIO()):
                rc = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--dry-run",
                        "--output-json",
                        str(out_json),
                    ]
                )
            self.assertEqual(rc, 0)
            rep = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(rep["verdict"], pra.AMBIGUOUS_ESCALATE_HUMAN)
            self.assertFalse(rep["can_reach_clear_pass_via_edits"])
            self.assertEqual([t["code"] for t in rep["triggers"]], ["PROTECTED_PATHS", "NOISE_ONLY_DIFF"])
            self.assertEqual(rep["telemetry"]["execution_mode"], pra.EXEC_MODE_NOISE_ONLY_DIFF)
            self.assertFalse(rep["telemetry"]["ai_invoked"])
            self.assertEqual(rep["telemetry"]["sent_diff_chars"], 0)

            # Unlisted binary file ('Binary files ... differ') and empty-hunk diff short-circuit at $0 (T022)
            out_bin_json = repo_root / "binary_only.json"
            bin_diff = (
                "diff --git a/assets/logo.bin b/assets/logo.bin\n"
                "index 1111111..2222222 100644\n"
                "Binary files a/assets/logo.bin and b/assets/logo.bin differ\n"
            )
            with patch.object(pra, "_git_changed_files", return_value=["assets/logo.bin"]), patch.object(
                pra, "_git_diff_patch", return_value=bin_diff
            ), patch.object(pra, "_git_commit_messages", return_value="chore: binary asset AB#56256"), patch.object(
                pra, "execute_antigravity_review", AsyncMock(side_effect=AssertionError("AI must not run on binary-only diff"))
            ), contextlib.redirect_stdout(io.StringIO()):
                rc_bin = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--dry-run",
                        "--output-json",
                        str(out_bin_json),
                    ]
                )
            self.assertEqual(rc_bin, 0)
            rep_bin = json.loads(out_bin_json.read_text(encoding="utf-8"))
            self.assertEqual(rep_bin["verdict"], pra.AMBIGUOUS_ESCALATE_HUMAN)
            self.assertFalse(rep_bin["can_reach_clear_pass_via_edits"])
            self.assertEqual([t["code"] for t in rep_bin["triggers"]], ["NOISE_ONLY_DIFF"])
            self.assertEqual(rep_bin["excluded_noise_files"], ["assets/logo.bin"])
            self.assertEqual(rep_bin["included_files"], [])
            self.assertEqual(rep_bin["telemetry"]["execution_mode"], pra.EXEC_MODE_NOISE_ONLY_DIFF)

            empty_hunk_ctx = pra.build_filtered_diff_payload(changed_files=["scripts/run.sh"], raw_diff="")
            empty_hunk_dec = pra.evaluate_preflight(
                pr_metadata={"status": "active", "isDraft": False},
                expected_source_commit="",
                env_is_draft=False,
                enforce_pr_gates=True,
                git_diff_failed=False,
                git_diff_error=None,
                filtered_context=empty_hunk_ctx,
                work_items=[{"id": 56256, "description": "Mode change", "acceptance_criteria": ""}],
            )
            self.assertFalse(empty_hunk_dec.should_run_ai)
            self.assertEqual(empty_hunk_dec.execution_mode, pra.EXEC_MODE_NOISE_ONLY_DIFF)

            # Noise-only PR WITHOUT linked AB#<id> co-reports NOISE_ONLY_DIFF + MISSING_WORK_ITEM_SPEC with policy lock (T022)
            out_noise_missing = repo_root / "noise_missing_wi.json"
            with patch.object(pra, "_git_changed_files", return_value=["uv.lock"]), patch.object(
                pra, "_git_diff_patch", return_value=raw_diff
            ), patch.object(pra, "_git_commit_messages", return_value="chore: bump lockfile without ticket"), patch.object(
                pra, "execute_antigravity_review", AsyncMock(side_effect=AssertionError("AI must not run"))
            ), contextlib.redirect_stdout(io.StringIO()):
                rc_nm = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--enforce-preflight",
                        "--dry-run",
                        "--output-json",
                        str(out_noise_missing),
                    ]
                )
            self.assertEqual(rc_nm, 0)
            rep_nm = json.loads(out_noise_missing.read_text(encoding="utf-8"))
            self.assertEqual(rep_nm["verdict"], pra.AMBIGUOUS_ESCALATE_HUMAN)
            self.assertFalse(rep_nm["can_reach_clear_pass_via_edits"])
            self.assertEqual([t["code"] for t in rep_nm["triggers"]], ["NOISE_ONLY_DIFF", "MISSING_WORK_ITEM_SPEC"])

            # Noise-only PR WITH blank linked AB#56256 co-reports NOISE_ONLY_DIFF + UNDERSPECIFIED_WORK_ITEM (T022)
            out_noise_blank = repo_root / "noise_blank_wi.json"
            with patch.dict(
                "os.environ",
                {
                    "SYSTEM_PULLREQUEST_PULLREQUESTID": "99",
                    "BUILD_REPOSITORY_ID": "repo-1",
                    "SGB_PR_REVIEW_TOKEN": "tok",
                },
                clear=False,
            ), patch.object(
                pra.AdoPrClient,
                "fetch_pull_request",
                return_value={"id": 99, "status": "active", "isDraft": False, "title": "AB#56256", "description": ""},
            ), patch.object(
                pra.AdoPrClient,
                "fetch_linked_work_items",
                return_value=[{"id": 56256, "title": "Placeholder", "description": "<div> </div>", "acceptance_criteria": ""}],
            ), patch.object(pra, "_git_changed_files", return_value=["uv.lock"]), patch.object(
                pra, "_git_diff_patch", return_value=raw_diff
            ), patch.object(pra, "_git_commit_messages", return_value="chore: bump lockfile AB#56256"), contextlib.redirect_stdout(
                io.StringIO()
            ):
                rc_nb = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--dry-run",
                        "--output-json",
                        str(out_noise_blank),
                    ]
                )
            self.assertEqual(rc_nb, 0)
            rep_nb = json.loads(out_noise_blank.read_text(encoding="utf-8"))
            self.assertEqual(rep_nb["verdict"], pra.AMBIGUOUS_ESCALATE_HUMAN)
            self.assertFalse(rep_nb["can_reach_clear_pass_via_edits"])
            self.assertEqual([t["code"] for t in rep_nb["triggers"]], ["NOISE_ONLY_DIFF", "UNDERSPECIFIED_WORK_ITEM"])

    def test_per_file_300_line_and_total_32k_char_truncation_and_git_diff_tool_cap(self) -> None:
        # 1. Per-file > 300 lines truncation
        long_file_diff = "diff --git a/src/big.py b/src/big.py\n--- a/src/big.py\n+++ b/src/big.py\n" + (
            "+x = 1\n" * 350
        )
        f_per_file = pra.build_filtered_diff_payload(changed_files=["src/big.py"], raw_diff=long_file_diff)
        self.assertTrue(f_per_file.source_diff_truncated)
        self.assertEqual(f_per_file.truncated_files, ["src/big.py"])
        self.assertIn("file diff truncated after 300 lines", f_per_file.filtered_diff)

        # 2. Total > 32,000 chars truncation across multiple files
        chunks = []
        files = []
        for idx in range(10):
            fname = f"src/mod_{idx}.py"
            files.append(fname)
            chunks.append(
                f"diff --git a/{fname} b/{fname}\n--- a/{fname}\n+++ b/{fname}\n" + (f"+val_{idx} = '{'a' * 40}'\n" * 120)
            )
        f_total = pra.build_filtered_diff_payload(changed_files=files, raw_diff="".join(chunks))
        self.assertTrue(f_total.source_diff_truncated)
        self.assertLessEqual(len(f_total.filtered_diff), 32_000 + 256)
        self.assertIn("total diff budget (32000 chars) reached", f_total.filtered_diff)
        self.assertGreaterEqual(len(f_total.truncated_files), 1)

        # 3. make_git_tools git_diff omits noise files and caps output <= 12,000 chars
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            (repo_root / "uv.lock").write_text("", encoding="utf-8")
            (repo_root / "big.py").write_text("", encoding="utf-8")
            git_diff_fn, _ = pra.make_git_tools(repo_root, "origin/main", "HEAD")
            noise_resp = git_diff_fn("uv.lock")
            self.assertIn("diff omitted", noise_resp)
            with patch("subprocess.run") as mock_run:
                mock_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="+" * 20_000, stderr="")
                capped_resp = git_diff_fn("big.py")
                self.assertIn("truncated at 12000 chars", capped_resp)
                self.assertLess(len(capped_resp), 12_200)

    def test_sc004_truncation_gate_blocks_clear_pass_and_preserves_clear_fail_and_protected_precedence(self) -> None:
        clean_high_conf = pra.PRReviewResult.model_validate(
            {
                "summary": "Inspected hunks look clean.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [56256],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.99,
            }
        )
        # Clean truncated PR -> MUST NOT auto-pass even at 0.99 confidence (FR-010)
        v_trunc_clean = pra.compute_deterministic_verdict(
            clean_high_conf,
            changed_files=["src/large.py"],
            source_diff_truncated=True,
        )
        self.assertEqual(v_trunc_clean, pra.AMBIGUOUS_ESCALATE_HUMAN)
        diag_trunc = pra.build_diagnostic_summary(
            v_trunc_clean,
            clean_high_conf,
            changed_files=["src/large.py"],
            source_diff_truncated=True,
            truncated_files=["src/large.py"],
        )
        self.assertTrue(diag_trunc.can_reach_clear_pass_via_edits)
        self.assertEqual([t.code for t in diag_trunc.triggers], ["DIFF_TRUNCATED"])
        self.assertEqual(diag_trunc.triggers[0].remediation_class, "CONTRIBUTOR_REMEDIABLE")

        # Truncated PR with high-confidence hard_violation (and no protected paths) -> CLEAR_FAIL (Edge Case 3)
        defective_trunc = pra.PRReviewResult.model_validate(
            {
                "summary": "Found US region in visible diff hunk.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [56256],
                "standards_findings": [
                    {
                        "category": "hard_violation",
                        "rule_id": "EU-RESIDENCY",
                        "file_path": "src/large.py",
                        "line_number": 10,
                        "message": "Disallowed us-central1 region.",
                        "confidence": 0.95,
                    }
                ],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.60,
            }
        )
        self.assertEqual(
            pra.compute_deterministic_verdict(
                defective_trunc,
                changed_files=["src/large.py"],
                source_diff_truncated=True,
            ),
            pra.CLEAR_FAIL,
        )

        # Truncated PR with hard_violation AND protected path -> AMBIGUOUS_ESCALATE_HUMAN (protected path precedence)
        self.assertEqual(
            pra.compute_deterministic_verdict(
                defective_trunc,
                changed_files=["infra/workload_identity.tf", "src/large.py"],
                source_diff_truncated=True,
            ),
            pra.AMBIGUOUS_ESCALATE_HUMAN,
        )


class TestEfficiencyTelemetryAndReleasePackaging(_IsolatedPrEnvTestCase):
    """Verify US4 mandatory ANTIGRAVITY PR REVIEW EFFICIENCY TELEMETRY emission (SC-005), token extraction, and CHANGELOG v1.6.0."""

    def test_extract_token_usage_handles_sdk_variants_and_none(self) -> None:
        self.assertIsNone(pra.extract_token_usage(None))
        self.assertIsNone(pra.extract_token_usage(types.SimpleNamespace()))

        resp_obj = types.SimpleNamespace(
            usage_metadata=types.SimpleNamespace(
                prompt_token_count=6140,
                candidates_token_count=412,
                cached_content_token_count=0,
                thoughts_token_count=None,
                total_token_count=6552,
            )
        )
        self.assertEqual(
            pra.extract_token_usage(resp_obj),
            {
                "prompt_tokens": 6140,
                "output_tokens": 412,
                "cached_tokens": 0,
                "thinking_tokens": None,
                "total_tokens": 6552,
            },
        )

    def test_telemetry_emitted_to_stdout_and_output_json_across_ai_and_short_circuit_runs(self) -> None:
        clean_payload = {
            "summary": "All standards and work item requirements satisfied.",
            "spec_status": "found_clear",
            "linked_work_item_ids": [56256],
            "standards_findings": [],
            "spec_findings": [],
            "escalation_questions": [],
            "overall_confidence": 0.96,
        }

        async def _fake_review(**kwargs: Any) -> pra.PRReviewResult:
            if kwargs.get("session_stats") is not None:
                kwargs["session_stats"]["tool_calls_count"] = 1
                kwargs["session_stats"]["token_usage"] = {
                    "prompt_tokens": 5100,
                    "output_tokens": 290,
                    "cached_tokens": 0,
                    "thinking_tokens": 110,
                    "total_tokens": 5500,
                }
            return pra.PRReviewResult.model_validate(clean_payload)

        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            out_json = repo_root / "ai_run.json"
            stdout_buf = io.StringIO()

            raw_diff = (
                "diff --git a/docs/architecture.png b/docs/architecture.png\n"
                "Binary files a/docs/architecture.png and b/docs/architecture.png differ\n"
                "diff --git a/src/app.py b/src/app.py\n+x = 1\n"
            )
            with patch.object(pra, "_git_changed_files", return_value=["docs/architecture.png", "src/app.py"]), patch.object(
                pra, "_git_diff_patch", return_value=raw_diff
            ), patch.object(pra, "_git_commit_messages", return_value="feat: optimize AB#56256"), patch.object(
                pra, "execute_antigravity_review", side_effect=_fake_review
            ), contextlib.redirect_stdout(stdout_buf):
                rc = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--dry-run",
                        "--output-json",
                        str(out_json),
                    ]
                )

            self.assertEqual(rc, 0)
            stdout_text = stdout_buf.getvalue()
            self.assertIn("ANTIGRAVITY PR REVIEW DIAGNOSTICS", stdout_text)
            self.assertIn("ANTIGRAVITY PR REVIEW EFFICIENCY TELEMETRY", stdout_text)
            self.assertIn("Execution Mode     : CONSOLIDATED_SINGLE_PASS_AI", stdout_text)
            self.assertIn("AI Model Invoked   : true (subagents_spawned=0)", stdout_text)
            self.assertIn("Files (Changed)    : 2 total | 1 included in diff | 1 noise-excluded", stdout_text)
            self.assertIn("Exploration Bounds : 1 / 5 read-only tool calls", stdout_text)
            self.assertIn("prompt=5,100 | output=290 | cached=0 | thinking=110 | total=5,500", stdout_text)
            self.assertLess(
                stdout_text.index("ANTIGRAVITY PR REVIEW EFFICIENCY TELEMETRY"),
                stdout_text.index("##vso[task.setvariable variable=ReviewVerdict;isOutput=true]CLEAR_PASS"),
            )
            self.assertIn("##vso[task.setvariable variable=AllowAmbiguousDevDeploy;isOutput=true]false", stdout_text)

            report = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(report["verdict"], pra.CLEAR_PASS)
            self.assertFalse(report["allow_ambiguous_dev_deploy"])
            self.assertEqual(report["included_files"], ["src/app.py"])
            self.assertEqual(report["excluded_noise_files"], ["docs/architecture.png"])
            self.assertFalse(report["source_diff_truncated"])
            tel = report["telemetry"]
            self.assertEqual(tel["execution_mode"], pra.EXEC_MODE_SINGLE_PASS_AI)
            self.assertTrue(tel["ai_invoked"])
            self.assertEqual(tel["subagents_spawned"], 0)
            self.assertEqual(tel["changed_files_total"], 2)
            self.assertEqual(tel["diff_included_files"], 1)
            self.assertEqual(tel["excluded_noise_files"], 1)
            self.assertEqual(tel["tool_calls_count"], 1)
            self.assertEqual(tel["max_tool_calls"], 5)
            self.assertEqual(tel["token_usage"]["total_tokens"], 5500)

    def test_pr_review_hardening_no_renames_excluded_artifacts_and_allow_ambiguous_dev_deploy_matrix(self) -> None:
        clean_result = pra.PRReviewResult.model_validate(
            {
                "summary": "Clean code changes matching AB#56256.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [56256],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.96,
            }
        )
        judgement_result = pra.PRReviewResult.model_validate(
            {
                "summary": "Design judgement call flagged.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [56256],
                "standards_findings": [
                    {
                        "category": "judgement_call",
                        "rule_id": "FOWLER-LONG-FN",
                        "file_path": "agents/sgb_contract_agent/src/agent.py",
                        "line_number": 40,
                        "message": "Consider splitting helper.",
                        "confidence": 0.80,
                    }
                ],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.90,
            }
        )
        blocking_result = pra.PRReviewResult.model_validate(
            {
                "summary": "Hard violation detected.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [56256],
                "standards_findings": [
                    {
                        "category": "hard_violation",
                        "rule_id": "SEC-001",
                        "file_path": "agents/sgb_contract_agent/src/agent.py",
                        "line_number": 12,
                        "message": "Hardcoded secret.",
                        "confidence": 0.95,
                    }
                ],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.95,
            }
        )

        # 1. Real git repo: moving a file out of pipelines/ is caught via --no-renames
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "-C", str(repo), "init", "-b", "main"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test User"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@sgb-smit.group"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "commit.gpgsign", "false"], check=True)
            (repo / "pipelines").mkdir()
            (repo / "pipelines" / "gate.yml").write_text("steps:\n  - script: echo gate\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "init"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "checkout", "-b", "feat/move"], check=True, capture_output=True)
            (repo / "docs").mkdir()
            subprocess.run(["git", "-C", str(repo), "mv", "pipelines/gate.yml", "docs/gate.yml"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "move"], check=True, capture_output=True)

            changed = pra._git_changed_files(repo, "main", "HEAD")
            self.assertIn("pipelines/gate.yml", changed)
            self.assertIn("docs/gate.yml", changed)
            self.assertEqual(pra.matched_protected_paths(changed), ["pipelines/gate.yml"])
            self.assertEqual(pra.compute_deterministic_verdict(clean_result, changed_files=changed), pra.AMBIGUOUS_ESCALATE_HUMAN)

        # 2. Mixed PR excluded artifacts: lockfiles, evalsets, fixtures, and wheels block CLEAR_PASS, while static images/docs allow CLEAR_PASS
        for sensitive_noise in (
            "uv.lock",
            "agents/sgb_contract_agent/eval/core.evalset.json",
            "tests/fixtures/mock_response.json",
            "wheels/internal_pkg-0.1.0-py3-none-any.whl",
        ):
            with self.subTest(sensitive_noise=sensitive_noise):
                mixed_files = ["agents/sgb_contract_agent/src/agent.py", sensitive_noise]
                v = pra.compute_deterministic_verdict(clean_result, changed_files=mixed_files)
                self.assertEqual(v, pra.AMBIGUOUS_ESCALATE_HUMAN)
                d = pra.build_diagnostic_summary(
                    v,
                    clean_result,
                    changed_files=mixed_files,
                    excluded_noise_files=[sensitive_noise],
                )
                self.assertEqual([t.code for t in d.triggers], ["UNINSPECTED_EXCLUDED_FILES"])
                self.assertFalse(d.can_reach_clear_pass_via_edits)

        for static_asset in ("docs/arch.png", "docs/diagram.svg", "docs/report.docx", "docs/guide.pdf"):
            with self.subTest(static_asset=static_asset):
                mixed_static = ["agents/sgb_contract_agent/src/agent.py", static_asset]
                self.assertEqual(
                    pra.compute_deterministic_verdict(
                        clean_result,
                        changed_files=mixed_static,
                        excluded_noise_files=[static_asset],
                    ),
                    pra.CLEAR_PASS,
                )

        # High-confidence blocking defect next to uv.lock still blocks with CLEAR_FAIL
        self.assertEqual(
            pra.compute_deterministic_verdict(
                blocking_result,
                changed_files=["agents/sgb_contract_agent/src/agent.py", "uv.lock"],
                excluded_noise_files=["uv.lock"],
            ),
            pra.CLEAR_FAIL,
        )

        # 3. AllowAmbiguousDevDeploy gating matrix
        # 3a. Allowed: judgement call on workload code with clear spec
        d_judge = pra.build_diagnostic_summary(
            pra.AMBIGUOUS_ESCALATE_HUMAN,
            judgement_result,
            changed_files=["agents/sgb_contract_agent/src/agent.py"],
        )
        self.assertTrue(
            pra.can_allow_ambiguous_dev_deploy(
                d_judge,
                judgement_result,
                changed_files=["agents/sgb_contract_agent/src/agent.py"],
            )
        )

        # 3b. Allowed: clean reviewed code + text-based uv.lock / *.evalset.json
        d_lock = pra.build_diagnostic_summary(
            pra.AMBIGUOUS_ESCALATE_HUMAN,
            clean_result,
            changed_files=["agents/sgb_contract_agent/src/agent.py", "uv.lock"],
            excluded_noise_files=["uv.lock"],
        )
        self.assertTrue(
            pra.can_allow_ambiguous_dev_deploy(
                d_lock,
                clean_result,
                changed_files=["agents/sgb_contract_agent/src/agent.py", "uv.lock"],
                excluded_noise_files=["uv.lock"],
            )
        )

        # 3c. Blocked: unreviewed wheel (.whl) or binary package
        d_whl = pra.build_diagnostic_summary(
            pra.AMBIGUOUS_ESCALATE_HUMAN,
            clean_result,
            changed_files=["agents/sgb_contract_agent/src/agent.py", "wheels/pkg-0.1.0-py3-none-any.whl"],
            excluded_noise_files=["wheels/pkg-0.1.0-py3-none-any.whl"],
        )
        self.assertFalse(
            pra.can_allow_ambiguous_dev_deploy(
                d_whl,
                clean_result,
                changed_files=["agents/sgb_contract_agent/src/agent.py", "wheels/pkg-0.1.0-py3-none-any.whl"],
                excluded_noise_files=["wheels/pkg-0.1.0-py3-none-any.whl"],
            )
        )

        # 3d. Blocked: technical failure (timeout / SDK error / diff error), protected paths, missing spec, or low-conf violation
        d_err = pra.build_diagnostic_summary(
            pra.AMBIGUOUS_ESCALATE_HUMAN,
            None,
            changed_files=["agents/sgb_contract_agent/src/agent.py"],
            execution_error="TimeoutError: timed out after 180s",
        )
        self.assertFalse(
            pra.can_allow_ambiguous_dev_deploy(
                d_err,
                None,
                changed_files=["agents/sgb_contract_agent/src/agent.py"],
                execution_error="TimeoutError: timed out after 180s",
            )
        )

        d_prot = pra.build_diagnostic_summary(
            pra.AMBIGUOUS_ESCALATE_HUMAN,
            clean_result,
            changed_files=["pipelines/agent-delivery.yml"],
        )
        self.assertFalse(
            pra.can_allow_ambiguous_dev_deploy(
                d_prot,
                clean_result,
                changed_files=["pipelines/agent-delivery.yml"],
            )
        )

        low_conf_violation = pra.PRReviewResult.model_validate(
            {
                "summary": "Low confidence with hard violation.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [56256],
                "standards_findings": [
                    {
                        "category": "hard_violation",
                        "rule_id": "SEC-001",
                        "file_path": "agents/sgb_contract_agent/src/agent.py",
                        "line_number": 10,
                        "message": "Potential violation.",
                        "confidence": 0.90,
                    }
                ],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.70,
            }
        )
        d_low_viol = pra.build_diagnostic_summary(
            pra.AMBIGUOUS_ESCALATE_HUMAN,
            low_conf_violation,
            changed_files=["agents/sgb_contract_agent/src/agent.py"],
        )
        self.assertFalse(
            pra.can_allow_ambiguous_dev_deploy(
                d_low_viol,
                low_conf_violation,
                changed_files=["agents/sgb_contract_agent/src/agent.py"],
            )
        )

    def test_changelog_v1_6_0_documents_cost_optimization_features(self) -> None:
        templates_root = Path(__file__).resolve().parent.parent.parent
        changelog = (templates_root / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn("# v1.6.0 - 2026-11-18", changelog)
        self.assertIn("CONSOLIDATED_SINGLE_PASS_AI", changelog)
        self.assertIn("SKIPPED_DRAFT", changelog)
        self.assertIn("SKIPPED_SUPERSEDED", changelog)
        self.assertIn("ANTIGRAVITY PR REVIEW EFFICIENCY TELEMETRY", changelog)

    def test_unit_suite_isolated_from_ambient_azure_pipelines_pr_env(self) -> None:
        ambient_ci_env = {
            "SYSTEM_PULLREQUEST_PULLREQUESTID": "18549",
            "SYSTEM_PULLREQUEST_SOURCECOMMITID": "456295f662e98b4d24e5a32e206b413ffee10ae1",
            "SYSTEM_PULLREQUEST_ISDRAFT": "true",
            "SYSTEM_PULLREQUEST_TITLE": "[SGB-DP][Agents] Ambient CI PR Title",
            "SYSTEM_PULLREQUEST_DESCRIPTION": "Ambient CI PR Description",
            "BUILD_REPOSITORY_ID": "45628e9e-fd85-4e7b-a0fc-cf5642e71b9e",
            "BUILD_REPOSITORY_NAME": "sgb-dp-agents",
            "SYSTEM_TEAMFOUNDATIONCOLLECTIONURI": "https://dev.azure.com/SGBSMIT/",
            "SYSTEM_TEAMPROJECT": "SGBSMIT Agentic Data and AI Platform",
            "SYSTEM_ACCESSTOKEN": "fake-ambient-ci-token",
            "SGB_PR_REVIEW_TIMEOUT_SECONDS": "99",
        }
        with patch.dict(os.environ, ambient_ci_env, clear=False):
            suite = unittest.TestSuite(
                [
                    TestExecuteAntigravityReview(
                        "test_enforces_timeout_seconds_and_main_records_execution_error"
                    ),
                    TestEscalationDiagnosticsAndReviewSummary(
                        "test_main_prints_clear_fail_diagnostics_to_stdout_and_populates_output_json_triggers"
                    ),
                    TestSinglePassAndToolBudgetGuardrail(
                        "test_default_timeout_and_cli_clamping_contracts"
                    ),
                ]
            )
            result = unittest.TestResult()
            suite.run(result)
            self.assertEqual(result.failures, [], f"Ambient CI env leaked into unit suite: {result.failures}")
            self.assertEqual(result.errors, [], f"Ambient CI env caused errors in unit suite: {result.errors}")
            self.assertEqual(os.environ["SYSTEM_PULLREQUEST_PULLREQUESTID"], "18549")

    def test_plain_english_jargon_free_non_duplicative_output_and_inline_compat(self) -> None:
        sample = pra.PRReviewResult.model_validate(
            {
                "summary": "The helper function in src/service.py works as expected, with one small cleanup suggestion.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [56256],
                "standards_findings": [
                    {
                        "category": "judgement_call",
                        "rule_id": "CLEAN-CODE",
                        "file_path": "src/service.py",
                        "line_number": 42,
                        "message": "Consider splitting parse_and_save into two smaller functions so each step is easier to test.",
                        "confidence": 0.88,
                    }
                ],
                "spec_findings": [
                    {
                        "category": "spec_ambiguity",
                        "work_item_id": 56256,
                        "file_path": "src/service.py",
                        "line_number": 55,
                        "message": "AB#56256 does not state whether empty rows should be skipped or raise an error.",
                        "confidence": 0.81,
                    }
                ],
                "escalation_questions": ["Should empty rows be skipped silently or return an error to the caller?"],
                "overall_confidence": 0.84,
            }
        )
        md = pra.format_summary_markdown(
            pra.AMBIGUOUS_ESCALATE_HUMAN,
            sample,
            changed_files=[".azuredevops/azure-pipelines.yml", "src/service.py"],
        )
        self.assertIn("### PR Review: Needs Human Review", md)
        self.assertIn("- **Work item**: AB#56256 (clear)", md)
        self.assertIn("- **Confidence**: 84% (85% needed for auto-approval)", md)

        # Every finding, protected path, and question must appear ONCE (no duplicate sections)
        self.assertEqual(md.count(".azuredevops/azure-pipelines.yml"), 1)
        self.assertEqual(md.count("Consider splitting parse_and_save"), 1)
        self.assertEqual(md.count("whether empty rows should be skipped"), 1)
        self.assertEqual(md.count("Should empty rows be skipped silently"), 1)

        # Zero internal enum or bureaucratic jargon leaked into PR comment Markdown
        forbidden_tokens = (
            "AMBIGUOUS_ESCALATE_HUMAN",
            "CLEAR_PASS",
            "CLEAR_FAIL",
            "POLICY_MANDATORY_HUMAN",
            "CONTRIBUTOR_REMEDIABLE",
            "BLOCKING_DEFECT",
            "TECHNICAL_EXECUTION_FAILURE",
            "found_clear",
            "underspecified",
            "Two-Axis",
            "two-axis",
            "diff hunks",
            "$0",
            "(confidence=",
        )
        for token in forbidden_tokens:
            with self.subTest(token=token):
                self.assertNotIn(token, md)

        # Verify new plain-English inline prefixes AND legacy inline prefixes both extract keys cleanly
        new_std_thread = {
            "id": 201,
            "status": "active",
            "threadContext": {"filePath": "/src/a.py", "rightFileStart": {"line": 10}},
            "comments": [{"id": 1, "content": "**[Blocking Issue — `EU-RESIDENCY`]**\n\nUse europe-west1."}],
        }
        new_spec_thread = {
            "id": 202,
            "status": "active",
            "threadContext": {"filePath": "/src/a.py", "rightFileStart": {"line": 20}},
            "comments": [{"id": 1, "content": "**[Work Item Mismatch — `AB#56256`]**\n\nMissing check."}],
        }
        legacy_thread = {
            "id": 203,
            "status": "active",
            "threadContext": {"filePath": "/src/a.py", "rightFileStart": {"line": 30}},
            "comments": [{"id": 1, "content": "**[Hard Violation — `SEC-001`]** (confidence `0.95`)\n\nLegacy thread."}],
        }
        self.assertEqual(pra._extract_inline_violation_key(new_std_thread), ("src/a.py", 10, "EU-RESIDENCY"))
        self.assertEqual(pra._extract_inline_violation_key(new_spec_thread), ("src/a.py", 20, "AB#56256"))
        self.assertEqual(pra._extract_inline_violation_key(legacy_thread), ("src/a.py", 30, "SEC-001"))

        # Verify prompt and system instructions explicitly enforce plain English & forbid protected-path noise findings
        prompt = pra.build_review_prompt(
            pr_title="[SGB-DP][MCP] Update pipeline",
            pr_description="AB#56256",
            base_ref="origin/main",
            head_ref="HEAD",
            changed_files=[".azuredevops/azure-pipelines.yml"],
            diff_patch="+# comment\n",
            work_items=[{"id": 56256, "title": "Update"}],
        )
        self.assertIn("plain, everyday English", pra.SINGLE_PASS_SYSTEM_INSTRUCTIONS)
        self.assertIn("Protected files (pipelines, infra, review skills/scripts) are flagged automatically", pra.SINGLE_PASS_SYSTEM_INSTRUCTIONS)
        self.assertIn("plain, everyday English", prompt)
        self.assertIn("no jargon", prompt)


class TestReviewModesAndTargetBranchPolicy(_IsolatedPrEnvTestCase):
    """Verify AB#56503 / ADR-023 target-branch policy resolution, off/advisory/mandatory modes, and empty-diff handling."""

    def _make_clear_fail_result(self) -> pra.PRReviewResult:
        return pra.PRReviewResult.model_validate(
            {
                "summary": "Hard standards violation detected in non-EU region.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [56503],
                "standards_findings": [
                    {
                        "category": "hard_violation",
                        "rule_id": "EU-RESIDENCY",
                        "file_path": "infra/main.tf",
                        "line_number": 12,
                        "message": "Region us-central1 violates EU residency.",
                        "confidence": 0.96,
                    }
                ],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.96,
            }
        )

    def _make_clear_pass_result(self) -> pra.PRReviewResult:
        return pra.PRReviewResult.model_validate(
            {
                "summary": "All checks satisfied for AB#56503.",
                "spec_status": "found_clear",
                "linked_work_item_ids": [56503],
                "standards_findings": [],
                "spec_findings": [],
                "escalation_questions": [],
                "overall_confidence": 0.96,
            }
        )

    def test_resolve_review_policy_defaults_and_branch_mapping(self) -> None:
        dev_pol = pra.resolve_review_policy(target_branch="refs/heads/develop")
        self.assertEqual(dev_pol.target_branch, "develop")
        self.assertEqual(dev_pol.review_environment, "dev")
        self.assertEqual(dev_pol.review_mode, "advisory")
        self.assertTrue(dev_pol.human_override_permitted)

        prod_pol = pra.resolve_review_policy(target_branch="refs/heads/main")
        self.assertEqual(prod_pol.target_branch, "main")
        self.assertEqual(prod_pol.review_environment, "prod")
        self.assertEqual(prod_pol.review_mode, "mandatory")
        self.assertFalse(prod_pol.human_override_permitted)

        # Case-insensitive normalization and custom dev branch
        norm_pol = pra.resolve_review_policy(
            target_branch="refs/heads/integration",
            dev_branch="integration",
            dev_review_mode="  OFF  ",
            prod_review_mode="  MANDATORY ",
        )
        self.assertEqual(norm_pol.review_environment, "dev")
        self.assertEqual(norm_pol.review_mode, "off")
        self.assertFalse(norm_pol.human_override_permitted)

    def test_dev_advisory_clear_fail_exits_zero_posts_advisory_summary_inline_threads_and_succeeded_status(self) -> None:
        """T008 (US1): TargetBranch=develop + advisory CLEAR_FAIL -> exit 0, override hint, succeeded status, confirm=true."""
        fail_result = self._make_clear_fail_result()

        # Verify NeedsHumanDevDeployConfirm invariant (true on advisory CLEAR_FAIL in dev; false on errors/prod)
        self.assertTrue(
            pra.compute_needs_human_dev_deploy_confirm(
                verdict=pra.CLEAR_FAIL,
                review_environment="dev",
                review_mode="advisory",
                allow_ambiguous_dev_deploy=False,
            )
        )
        self.assertFalse(
            pra.compute_needs_human_dev_deploy_confirm(
                verdict=pra.CLEAR_FAIL,
                review_environment="dev",
                review_mode="advisory",
                allow_ambiguous_dev_deploy=False,
                git_diff_failed=True,
            )
        )
        self.assertFalse(
            pra.compute_needs_human_dev_deploy_confirm(
                verdict=pra.CLEAR_FAIL,
                review_environment="dev",
                review_mode="advisory",
                allow_ambiguous_dev_deploy=False,
                execution_error="RuntimeError: SDK boom",
            )
        )
        self.assertFalse(
            pra.compute_needs_human_dev_deploy_confirm(
                verdict=pra.CLEAR_FAIL,
                review_environment="prod",
                review_mode="advisory",
                allow_ambiguous_dev_deploy=False,
            )
        )

        # Verify ADO client mutations in advisory mode (active summary + inline thread + non-blocking succeeded status)
        client = pra.AdoPrClient("https://dev.azure.com/SGBSMIT", "Proj", "repo-1", 42, "tok")
        calls: list[tuple[str, str, object]] = []

        def fake_request(method: str, url: str, body: object = None) -> dict:
            calls.append((method, url, body))
            if url.endswith("/threads?api-version=7.1") and method == "GET":
                return {"value": []}
            if "connectionData" in url:
                return {"authenticatedUser": {"id": "bot-guid"}}
            return {}

        with patch.object(client, "_request", side_effect=fake_request):
            client.apply_verdict_actions(
                pra.CLEAR_FAIL,
                fail_result,
                changed_files=["agents/demo/agent.py"],
                review_environment="dev",
                review_mode="advisory",
            )

        thread_posts = [b for m, u, b in calls if m == "POST" and "/threads?" in u and isinstance(b, dict)]
        self.assertEqual(len(thread_posts), 2)
        summary_thread = thread_posts[0]
        summary_content = summary_thread["comments"][0]["content"]
        self.assertEqual(summary_thread["status"], "active")
        self.assertIn("### PR Review: Changes Requested (`dev` — Advisory Mode)", summary_content)
        self.assertIn("resolve this comment thread with a short one-line reason and approve the PR", summary_content)

        inline_thread = thread_posts[1]
        self.assertEqual(inline_thread["status"], "active")
        self.assertIn("EU-RESIDENCY", inline_thread["comments"][0]["content"])

        status_posts = [b for m, u, b in calls if m == "POST" and "/statuses?" in u and isinstance(b, dict)]
        self.assertEqual(len(status_posts), 1)
        self.assertEqual(status_posts[0]["state"], "succeeded")
        self.assertIn("Advisory (dev) — Changes Requested (human override permitted)", status_posts[0]["description"])

        # Verify full main() execution exits 0 and emits VSO + JSON fields
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            out_json = repo_root / "advisory_fail.json"
            stdout_buf = io.StringIO()
            with patch.object(pra, "_git_changed_files", return_value=["agents/demo/agent.py"]), patch.object(
                pra, "_git_diff_patch", return_value="diff --git a/agents/demo/agent.py b/agents/demo/agent.py\n+x = 1\n"
            ), patch.object(pra, "_git_commit_messages", return_value="feat: demo AB#56503"), patch.object(
                pra, "execute_antigravity_review", AsyncMock(return_value=fail_result)
            ), contextlib.redirect_stdout(stdout_buf):
                rc = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--target-branch",
                        "refs/heads/develop",
                        "--dev-review-mode",
                        "advisory",
                        "--prod-review-mode",
                        "mandatory",
                        "--dry-run",
                        "--output-json",
                        str(out_json),
                    ]
                )
            self.assertEqual(rc, 0)
            stdout_text = stdout_buf.getvalue()
            self.assertIn("##vso[task.setvariable variable=ReviewEnvironment;isOutput=true]dev", stdout_text)
            self.assertIn("##vso[task.setvariable variable=ReviewMode;isOutput=true]advisory", stdout_text)
            self.assertIn("##vso[task.setvariable variable=NeedsHumanDevDeployConfirm;isOutput=true]true", stdout_text)
            self.assertIn("Review Policy      : dev — Advisory Mode", stdout_text)
            rep = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(rep["review_environment"], "dev")
            self.assertEqual(rep["review_mode"], "advisory")
            self.assertTrue(rep["human_override_permitted"])
            self.assertTrue(rep["needs_human_dev_deploy_confirm"])
            self.assertEqual(rep["exit_code"], 0)

    def test_prod_mandatory_clear_fail_exits_one_posts_failed_status_and_blocks_dev_confirm(self) -> None:
        """T014 (US2): TargetBranch=main + mandatory CLEAR_FAIL -> exit 1, failed status, NeedsHumanDevDeployConfirm=false."""
        fail_result = self._make_clear_fail_result()
        client = pra.AdoPrClient("https://dev.azure.com/SGBSMIT", "Proj", "repo-1", 43, "tok")
        calls: list[tuple[str, str, object]] = []

        def fake_request(method: str, url: str, body: object = None) -> dict:
            calls.append((method, url, body))
            if url.endswith("/threads?api-version=7.1") and method == "GET":
                return {"value": []}
            if "connectionData" in url:
                return {"authenticatedUser": {"id": "bot-guid"}}
            return {}

        with patch.object(client, "_request", side_effect=fake_request):
            client.apply_verdict_actions(
                pra.CLEAR_FAIL,
                fail_result,
                changed_files=["agents/demo/agent.py"],
                review_environment="prod",
                review_mode="mandatory",
            )

        summary_content = [b for m, u, b in calls if m == "POST" and "/threads?" in u][0]["comments"][0]["content"]
        self.assertIn("### PR Review: Changes Requested (`prod` — Mandatory Mode)", summary_content)
        self.assertNotIn("Advisory mode", summary_content)

        status_posts = [b for m, u, b in calls if m == "POST" and "/statuses?" in u and isinstance(b, dict)]
        self.assertEqual(status_posts[0]["state"], "failed")
        self.assertIn("Changes Requested (prod, mandatory)", status_posts[0]["description"])

        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            out_json = repo_root / "prod_fail.json"
            stdout_buf = io.StringIO()
            with patch.object(pra, "_git_changed_files", return_value=["agents/demo/agent.py"]), patch.object(
                pra, "_git_diff_patch", return_value="diff --git a/agents/demo/agent.py b/agents/demo/agent.py\n+x = 1\n"
            ), patch.object(pra, "_git_commit_messages", return_value="hotfix: fix AB#56503"), patch.object(
                pra, "execute_antigravity_review", AsyncMock(return_value=fail_result)
            ), contextlib.redirect_stdout(stdout_buf):
                rc = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--target-branch",
                        "refs/heads/main",
                        "--dev-review-mode",
                        "advisory",
                        "--prod-review-mode",
                        "mandatory",
                        "--dry-run",
                        "--output-json",
                        str(out_json),
                    ]
                )
            self.assertEqual(rc, 1)
            stdout_text = stdout_buf.getvalue()
            self.assertIn("##vso[task.setvariable variable=ReviewEnvironment;isOutput=true]prod", stdout_text)
            self.assertIn("##vso[task.setvariable variable=ReviewMode;isOutput=true]mandatory", stdout_text)
            self.assertIn("##vso[task.setvariable variable=NeedsHumanDevDeployConfirm;isOutput=true]false", stdout_text)
            rep = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(rep["review_environment"], "prod")
            self.assertEqual(rep["review_mode"], "mandatory")
            self.assertFalse(rep["human_override_permitted"])
            self.assertFalse(rep["needs_human_dev_deploy_confirm"])
            self.assertEqual(rep["exit_code"], 1)

    def test_empty_diff_short_circuits_with_skipped_empty_diff_and_zero_mutations(self) -> None:
        """T014 (US2): Empty promotion PR (changed_files=[]) -> SKIPPED_EMPTY_DIFF at $0 with zero ADO mutations."""
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            cache_file = repo_root / "preflight.json"
            out_json = repo_root / "empty_diff.json"

            buf_pre = io.StringIO()
            with patch.object(pra, "_git_changed_files", return_value=[]), patch.object(
                pra, "_git_diff_patch", return_value=""
            ), patch.object(pra, "_git_commit_messages", return_value=""), contextlib.redirect_stdout(buf_pre):
                rc_pre = pra.main(
                    [
                        "--mode",
                        "preflight",
                        "--preflight-cache",
                        str(cache_file),
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--target-branch",
                        "refs/heads/main",
                        "--dry-run",
                    ]
                )
            self.assertEqual(rc_pre, 0)
            self.assertIn("##vso[task.setvariable variable=SKIP_PR_REVIEW_WIF]true", buf_pre.getvalue())
            cache = json.loads(cache_file.read_text(encoding="utf-8"))
            self.assertEqual(cache["decision"]["execution_mode"], pra.EXEC_MODE_EMPTY_DIFF)
            self.assertEqual(cache["decision"]["verdict"], pra.SKIPPED_EMPTY_DIFF)

            # Finalize with a live-token ADO client mock -> zero REST mutations permitted!
            buf_fin = io.StringIO()
            with patch.object(pra.AdoPrClient, "_request", side_effect=AssertionError("Zero ADO calls on empty diff")), patch.object(
                pra, "execute_antigravity_review", AsyncMock(side_effect=AssertionError("AI must not run"))
            ), contextlib.redirect_stdout(buf_fin):
                rc_fin = pra.main(
                    [
                        "--finalize-preflight",
                        str(cache_file),
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--ado-repo-id",
                        "repo-1",
                        "--ado-pr-id",
                        "99",
                        "--output-json",
                        str(out_json),
                    ]
                )
            self.assertEqual(rc_fin, 0)
            rep = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(rep["verdict"], pra.SKIPPED_EMPTY_DIFF)
            self.assertEqual(rep["telemetry"]["execution_mode"], pra.EXEC_MODE_EMPTY_DIFF)
            self.assertFalse(rep["telemetry"]["ai_invoked"])
            self.assertEqual(rep["exit_code"], 0)

    def test_multi_commit_promotion_range_extracts_all_unique_work_item_ids(self) -> None:
        """T014 (US2): Multi-commit develop -> main promotion range extracts every unique AB#<id>."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "test@sgb-smit.group"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
            (repo / "app.py").write_text("v = 0\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "--no-gpg-sign", "-q", "-m", "chore: initial main"], cwd=repo, check=True)

            subprocess.run(["git", "checkout", "-q", "-b", "develop"], cwd=repo, check=True)
            for idx, msg in enumerate(
                [
                    "feat: first change (AB#56501)",
                    "fix: second change AB#56502 and AB#56501",
                    "docs: third change\n\nImplements AB#56503",
                ],
                start=1,
            ):
                (repo / "app.py").write_text(f"v = {idx}\n", encoding="utf-8")
                subprocess.run(["git", "add", "."], cwd=repo, check=True)
                subprocess.run(["git", "commit", "--no-gpg-sign", "-q", "-m", msg], cwd=repo, check=True)

            msgs = pra._git_commit_messages(repo, "main", "develop")
            self.assertEqual(pra.extract_work_item_ids_from_text(msgs), [56503, 56502, 56501])

    def test_off_mode_short_circuits_before_git_ado_wif_and_keeps_main_mandatory(self) -> None:
        """T019 (US3): devReviewMode=off short-circuits at $0 before git/ADO/WIF, while main stays mandatory."""
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            cache_file = repo_root / "off_preflight.json"
            out_json = repo_root / "off_out.json"

            buf_pre = io.StringIO()
            with patch.dict(os.environ, {"SYSTEM_ACCESSTOKEN": "fake-tok"}, clear=False), patch.object(
                pra, "_git_changed_files", side_effect=AssertionError("git must not run in off mode")
            ), patch.object(
                pra, "_git_diff_patch", side_effect=AssertionError("git diff must not run in off mode")
            ), patch.object(
                pra.AdoPrClient, "_request", side_effect=AssertionError("ADO REST must not run in off mode")
            ), contextlib.redirect_stdout(buf_pre):
                rc_pre = pra.main(
                    [
                        "--mode",
                        "preflight",
                        "--preflight-cache",
                        str(cache_file),
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--target-branch",
                        "refs/heads/develop",
                        "--dev-review-mode",
                        "off",
                        "--prod-review-mode",
                        "mandatory",
                        "--ado-repo-id",
                        "repo-1",
                        "--ado-pr-id",
                        "55",
                    ]
                )
            self.assertEqual(rc_pre, 0)
            self.assertIn("##vso[task.setvariable variable=SKIP_PR_REVIEW_WIF]true", buf_pre.getvalue())
            cache = json.loads(cache_file.read_text(encoding="utf-8"))
            self.assertEqual(cache["decision"]["execution_mode"], pra.EXEC_MODE_POLICY_OFF)
            self.assertEqual(cache["decision"]["verdict"], pra.SKIPPED_OFF)
            self.assertEqual(cache["review_environment"], "dev")
            self.assertEqual(cache["review_mode"], "off")

            buf_fin = io.StringIO()
            with patch.dict(os.environ, {"SYSTEM_ACCESSTOKEN": "fake-tok"}, clear=False), patch.object(
                pra.AdoPrClient, "_request", side_effect=AssertionError("Zero ADO mutations in off mode")
            ), patch.object(
                pra, "execute_antigravity_review", AsyncMock(side_effect=AssertionError("AI must not run in off mode"))
            ), contextlib.redirect_stdout(buf_fin):
                rc_fin = pra.main(
                    [
                        "--finalize-preflight",
                        str(cache_file),
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--target-branch",
                        "refs/heads/develop",
                        "--dev-review-mode",
                        "off",
                        "--prod-review-mode",
                        "mandatory",
                        "--ado-repo-id",
                        "repo-1",
                        "--ado-pr-id",
                        "55",
                        "--output-json",
                        str(out_json),
                    ]
                )
            self.assertEqual(rc_fin, 0)
            fin_out = buf_fin.getvalue()
            self.assertIn("##vso[task.setvariable variable=ReviewVerdict;isOutput=true]SKIPPED_OFF", fin_out)
            self.assertIn("##vso[task.setvariable variable=ReviewEnvironment;isOutput=true]dev", fin_out)
            self.assertIn("##vso[task.setvariable variable=ReviewMode;isOutput=true]off", fin_out)
            rep = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(rep["verdict"], pra.SKIPPED_OFF)
            self.assertEqual(rep["review_environment"], "dev")
            self.assertEqual(rep["review_mode"], "off")
            self.assertFalse(rep["human_override_permitted"])
            self.assertFalse(rep["telemetry"]["ai_invoked"])
            self.assertEqual(rep["telemetry"]["execution_mode"], pra.EXEC_MODE_POLICY_OFF)

            # Same devReviewMode=off flags targeting main STILL run mandatory AI review
            main_cache = repo_root / "main_preflight.json"
            buf_main = io.StringIO()
            with patch.object(pra, "_git_changed_files", return_value=["agents/demo/agent.py"]), patch.object(
                pra, "_git_diff_patch", return_value="diff --git a/agents/demo/agent.py b/agents/demo/agent.py\n+x = 1\n"
            ), patch.object(pra, "_git_commit_messages", return_value="feat: demo AB#56503"), contextlib.redirect_stdout(buf_main):
                rc_main = pra.main(
                    [
                        "--mode",
                        "preflight",
                        "--preflight-cache",
                        str(main_cache),
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--target-branch",
                        "refs/heads/main",
                        "--dev-review-mode",
                        "off",
                        "--prod-review-mode",
                        "mandatory",
                        "--dry-run",
                    ]
                )
            self.assertEqual(rc_main, 0)
            self.assertIn("##vso[task.setvariable variable=SKIP_PR_REVIEW_WIF]false", buf_main.getvalue())
            main_data = json.loads(main_cache.read_text(encoding="utf-8"))
            self.assertEqual(main_data["review_environment"], "prod")
            self.assertEqual(main_data["review_mode"], "mandatory")
            self.assertTrue(main_data["decision"]["should_run_ai"])

    def test_invalid_review_modes_and_environments_exit_two_before_side_effects(self) -> None:
        """T023 (US4): Invalid review policy flags fail fast with exit code 2 before any git/ADO calls."""
        invalid_cases = [
            (["--dev-review-mode", "invalid-mode", "--dry-run"], "dev_review_mode", "off"),
            (["--prod-review-mode", "strict", "--dry-run"], "prod_review_mode", "off"),
            (["--review-mode", "warn-only", "--dry-run"], "review_mode", "off"),
            (["--review-environment", "staging", "--dry-run"], "review_environment", "dev"),
        ]
        for cli_args, expected_field, expected_option in invalid_cases:
            with self.subTest(cli_args=cli_args):
                err_buf = io.StringIO()
                with patch.object(
                    pra, "_git_changed_files", side_effect=AssertionError("git must not run on invalid config")
                ), patch.object(
                    pra.AdoPrClient, "_request", side_effect=AssertionError("ADO must not run on invalid config")
                ), contextlib.redirect_stderr(err_buf):
                    rc = pra.main(cli_args)
                self.assertEqual(rc, 2)
                self.assertIn(expected_field, err_buf.getvalue())
                self.assertIn(expected_option, err_buf.getvalue())

    def test_clear_pass_casts_vote_10_in_both_advisory_and_mandatory_and_defensive_status_label(self) -> None:
        """T023 & T024 (US4): CLEAR_PASS casts vote 10 in both modes; non-standard verdict falls back safely."""
        pass_result = self._make_clear_pass_result()
        for env_name, mode_name in (("dev", "advisory"), ("prod", "mandatory")):
            with self.subTest(env=env_name, mode=mode_name):
                client = pra.AdoPrClient("https://dev.azure.com/SGBSMIT", "Proj", "repo-1", 77, "tok")
                calls: list[tuple[str, str, object]] = []

                def fake_request(method: str, url: str, body: object = None) -> dict:
                    calls.append((method, url, body))
                    if url.endswith("/threads?api-version=7.1") and method == "GET":
                        return {"value": []}
                    if "connectionData" in url:
                        return {"authenticatedUser": {"id": "bot-guid"}}
                    return {}

                with patch.object(client, "_request", side_effect=fake_request):
                    client.apply_verdict_actions(
                        pra.CLEAR_PASS,
                        pass_result,
                        changed_files=["agents/demo/agent.py"],
                        review_environment=env_name,
                        review_mode=mode_name,
                    )
                vote_puts = [b for m, u, b in calls if m == "PUT" and "/reviewers/bot-guid" in u]
                self.assertEqual(vote_puts, [{"vote": 10}])

        # Defensive status_label.get(verdict, verdict) (PR #18587 review suggestion)
        client = pra.AdoPrClient("https://dev.azure.com/SGBSMIT", "Proj", "repo-1", 78, "tok")
        status_payloads: list[dict] = []

        def fake_req_unknown(method: str, url: str, body: object = None) -> dict:
            if method == "POST" and "/statuses?" in url and isinstance(body, dict):
                status_payloads.append(body)
            if url.endswith("/threads?api-version=7.1") and method == "GET":
                return {"value": []}
            if "connectionData" in url:
                return {"authenticatedUser": {"id": "bot-guid"}}
            return {}

        with patch.object(client, "_request", side_effect=fake_req_unknown):
            client.apply_verdict_actions(
                pra.SKIPPED_OFF,  # type: ignore[arg-type]
                None,
                changed_files=["agents/demo/agent.py"],
                short_circuit_reason="Review turned off",
                review_environment="dev",
                review_mode="off",
            )
        self.assertEqual(len(status_payloads), 1)
        self.assertIn("SKIPPED_OFF", status_payloads[0]["description"])


class TestDevelopMainPipelineYamlContracts(_IsolatedPrEnvTestCase):
    """T009, T015, T020: Verify central pipeline YAML templates implement the develop->main & review-mode contracts."""

    def setUp(self) -> None:
        super().setUp()
        self.templates_root = Path(__file__).resolve().parent.parent.parent

    def test_step_template_plumbs_dev_prod_review_modes_and_dev_branch(self) -> None:
        step_yml = (self.templates_root / "pipelines" / "steps" / "antigravity-pr-review.yml").read_text(encoding="utf-8")
        for needle in (
            "name: devReviewMode",
            "default: 'advisory'",
            "name: prodReviewMode",
            "default: 'mandatory'",
            "name: devBranch",
            "default: 'develop'",
            '--dev-review-mode "${DEV_REVIEW_MODE}"',
            '--prod-review-mode "${PROD_REVIEW_MODE}"',
            '--dev-branch "${DEV_BRANCH}"',
            '--target-branch "${TARGET_BRANCH}"',
            'DEV_REVIEW_MODE: ${{ parameters.devReviewMode }}',
            'PROD_REVIEW_MODE: ${{ parameters.prodReviewMode }}',
            'DEV_BRANCH: ${{ parameters.devBranch }}',
        ):
            self.assertIn(needle, step_yml)

    def test_terraform_pipeline_develop_main_gating_and_review_modes(self) -> None:
        tf_yml = (self.templates_root / "pipelines" / "terraform.yml").read_text(encoding="utf-8")
        for needle in (
            "name: useDevelopBranch",
            "name: devBranch",
            "name: devReviewMode",
            "name: prodReviewMode",
            "devReviewMode: ${{ parameters.devReviewMode }}",
            "prodReviewMode: ${{ parameters.prodReviewMode }}",
            "devBranch: ${{ parameters.devBranch }}",
            "eq(variables['System.PullRequest.TargetBranch'], 'refs/heads/${{ parameters.devBranch }}')",
            "eq(variables['System.PullRequest.TargetBranch'], 'refs/heads/main')",
            "eq(variables['Build.SourceBranch'], 'refs/heads/${{ parameters.devBranch }}')",
            "eq(variables['Build.SourceBranch'], 'refs/heads/main')",
            "${{ if and(eq(parameters.enableDev, true), eq(parameters.useDevelopBranch, false)) }}:",
        ):
            self.assertIn(needle, tf_yml)

        plan_yml = (self.templates_root / "terraform" / "plan.yml").read_text(encoding="utf-8")
        preflight_yml = (self.templates_root / "gcp" / "pre-flight.yml").read_text(encoding="utf-8")
        self.assertIn("name: jobCondition", plan_yml)
        self.assertIn("condition: ${{ coalesce(parameters.jobCondition, 'succeeded()') }}", plan_yml)
        self.assertIn("name: jobCondition", preflight_yml)
        self.assertIn("condition: ${{ coalesce(parameters.jobCondition, 'succeeded()') }}", preflight_yml)

    def test_agent_and_mcp_delivery_pipelines_support_develop_main_advisory_confirm_and_skipped_off(self) -> None:
        common_needles = (
            "name: useDevelopBranch",
            "name: devBranch",
            "name: devReviewMode",
            "name: prodReviewMode",
            "devReviewMode: ${{ parameters.devReviewMode }}",
            "prodReviewMode: ${{ parameters.prodReviewMode }}",
            "devBranch: ${{ parameters.devBranch }}",
            "eq(variables['Build.SourceBranch'], 'refs/heads/${{ parameters.devBranch }}')",
            "eq(variables['System.PullRequest.TargetBranch'], 'refs/heads/${{ parameters.devBranch }}')",
            "eq(variables['Build.SourceBranch'], 'refs/heads/main')",
            "environmentName: 'prod'",
            "agentic-apps-prod",
            "eq(dependencies.CheckAndTest.outputs['check_and_test.detect_target.HasDeployableChange'], 'true')",
        )
        for rel in ("pipelines/agent-delivery.yml", "pipelines/mcp-delivery.yml"):
            text = (self.templates_root / rel).read_text(encoding="utf-8")
            for needle in common_needles:
                self.assertIn(needle, text, f"Missing {needle!r} in {rel}")

        agent_yml = (self.templates_root / "pipelines" / "agent-delivery.yml").read_text(encoding="utf-8")
        self.assertIn("ne('${{ parameters.devReviewMode }}', 'mandatory')", agent_yml)
        self.assertIn("eq(dependencies.CheckAndTest.outputs['check_and_test.pr_review.ReviewVerdict'], 'CLEAR_PASS')", agent_yml)
        self.assertNotIn("task: ManualValidation@1", agent_yml)

        mcp_yml = (self.templates_root / "pipelines" / "mcp-delivery.yml").read_text(encoding="utf-8")
        for needle in (
            "eq(dependencies.CheckAndTest.outputs['check_and_test.pr_review.ReviewVerdict'], 'SKIPPED_OFF')",
            "eq(dependencies.CheckAndTest.outputs['check_and_test.pr_review.NeedsHumanDevDeployConfirm'], 'true')",
            "eq(stageDependencies.CheckAndTest.check_and_test.outputs['pr_review.ReviewVerdict'], 'SKIPPED_OFF')",
            "eq(stageDependencies.CheckAndTest.check_and_test.outputs['pr_review.NeedsHumanDevDeployConfirm'], 'true')",
            "continueOnError: true",
        ):
            self.assertIn(needle, mcp_yml, f"Missing {needle!r} in pipelines/mcp-delivery.yml")
        self.assertIn('TARGET_SHORT="${TARGET_BRANCH#refs/heads/}"', mcp_yml)
        self.assertIn('--base "origin/${TARGET_SHORT}"', mcp_yml)
        self.assertIn("TARGET_BRANCH: $(System.PullRequest.TargetBranch)", mcp_yml)

    def test_execute_antigravity_review_defaults_model_retry_config_and_timeout_diagnostics(self) -> None:
        """AB#56912: Default to gemini-3.5-flash, bound API retries, and enrich TimeoutError with progress + SDK warning."""

        class _FakeRetryConfig:
            def __init__(self, *, api_retry: Any = None) -> None:
                self.api_retry = api_retry

        class _FakeModelAPIRetryConfig:
            def __init__(self, **kwargs: Any) -> None:
                self.__dict__.update(kwargs)

        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "central_skill"
            skill_dir.mkdir(parents=True)

            async def _hanging_chat(_prompt: str):
                logging.getLogger("google.antigravity").warning("HTTP 429 rate limited Bearer secret_tok_123")
                await asyncio.sleep(0.5)

            mock_agent_ctx = AsyncMock()
            mock_agent_ctx.__aenter__.return_value.chat = _hanging_chat
            stats: dict[str, Any] = {}

            with (
                patch.object(pra, "ag_hooks", None),
                patch.object(pra, "RetryConfig", _FakeRetryConfig),
                patch.object(pra, "ModelAPIRetryConfig", _FakeModelAPIRetryConfig),
                patch.object(pra, "Agent", MagicMock(return_value=mock_agent_ctx)) as mock_agent_cls,
            ):
                with self.assertRaises(TimeoutError) as ctx:
                    asyncio.run(
                        pra.execute_antigravity_review(
                            repo_root=repo_root,
                            skill_dir=skill_dir,
                            prompt="Test prompt",
                            base_ref="origin/main",
                            head_ref="HEAD",
                            vertex_project="ssg-prj-agents-dev",
                            vertex_location="eu",
                            timeout_seconds=0.02,
                            max_tool_calls=5,
                            session_stats=stats,
                        )
                    )

            cfg = mock_agent_cls.call_args.args[0]
            self.assertEqual(cfg.model, "gemini-3.5-flash")
            self.assertEqual(cfg.retry_config.api_retry.max_retries, 2)
            msg = str(ctx.exception)
            self.assertIn("Review timed out after", msg)
            self.assertIn("0/5 tool calls completed", msg)
            self.assertIn("HTTP 429 rate limited Bearer [REDACTED]", msg)
            self.assertNotIn("secret_tok_123", msg)

    def test_execute_antigravity_review_logs_warning_when_retry_config_unsupported(self) -> None:
        """AB#56912: Emit a stderr warning when retry_config cannot be configured on the SDK."""
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "central_skill"
            skill_dir.mkdir(parents=True)

            async def _ok_chat(_prompt: str):
                return MagicMock(
                    text=json.dumps(
                        {
                            "pr_id": 1,
                            "work_item_ids": [56912],
                            "work_item_status": "clear",
                            "summary": "All good",
                            "findings": [],
                            "protected_files_touched": [],
                            "adr_violations": [],
                            "confidence": 1.0,
                        }
                    )
                )

            mock_agent_ctx = AsyncMock()
            mock_agent_ctx.__aenter__.return_value.chat = _ok_chat
            stderr_buf = io.StringIO()

            with (
                patch.object(pra, "ag_hooks", None),
                patch.object(pra, "RetryConfig", None),
                patch.object(pra, "Agent", MagicMock(return_value=mock_agent_ctx)),
                contextlib.redirect_stderr(stderr_buf),
            ):
                asyncio.run(
                    pra.execute_antigravity_review(
                        repo_root=repo_root,
                        skill_dir=skill_dir,
                        prompt="Test prompt",
                        base_ref="origin/main",
                        head_ref="HEAD",
                        vertex_project="ssg-prj-agents-dev",
                        vertex_location="eu",
                        timeout_seconds=10.0,
                        max_tool_calls=5,
                    )
                )

            self.assertIn("does not support retry_config", stderr_buf.getvalue())

    def test_main_preserves_linked_work_items_when_ai_review_times_out(self) -> None:
        """AB#56912: TimeoutError or SDK failure must not falsely report 'Work Item: None linked' when AB#<id> is linked."""
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            skill_dir = repo_root / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            out_json = repo_root / "report.json"

            posted_bodies: list[str] = []

            def fake_req(method: str, url: str, payload: Any = None) -> dict[str, Any]:
                if method == "GET" and url.endswith("/pullRequests/18809?api-version=7.1"):
                    return {
                        "id": 18809,
                        "status": "active",
                        "isDraft": False,
                        "title": "feat: update deal desk (AB#56642)",
                        "description": "",
                        "lastMergeSourceCommit": {"commitId": "abc123"},
                        "reviewers": [],
                    }
                if method == "GET" and "/pullRequests/18809/workitems" in url:
                    return {"value": [{"id": 56642}]}
                if method == "GET" and "/wit/workitems/56642" in url:
                    return {
                        "id": 56642,
                        "fields": {
                            "System.WorkItemType": "Product Backlog Item",
                            "System.Title": "Deal Desk v2",
                            "System.State": "Active",
                            "System.Description": "Business need details",
                            "Microsoft.VSTS.Common.AcceptanceCriteria": "AC details",
                        },
                    }
                if method == "GET" and "/threads" in url:
                    return {"value": []}
                if method == "POST" and "/threads" in url:
                    posted_bodies.append(str((payload.get("comments") or [{}])[0].get("content") or ""))
                    return {"id": 1}
                if method == "GET" and "/connectionData" in url:
                    return {"authenticatedUser": {"id": "bot-guid"}}
                return {}

            fake_diff = "diff --git a/src/app.py b/src/app.py\n--- a/src/app.py\n+++ b/src/app.py\n@@ -1 +1 @@\n-a\n+b\n"
            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            with (
                patch.dict(
                    os.environ,
                    {
                        "SYSTEM_ACCESSTOKEN": "tok",
                        "SYSTEM_TEAMFOUNDATIONCOLLECTIONURI": "https://dev.azure.com/SGBSMIT",
                        "SYSTEM_TEAMPROJECT": "SGBSMIT Agentic Data and AI Platform",
                        "BUILD_REPOSITORY_ID": "sgb-dp-agents",
                        "SYSTEM_PULLREQUEST_PULLREQUESTID": "18809",
                        "SYSTEM_PULLREQUEST_TARGETBRANCH": "refs/heads/main",
                        "SYSTEM_PULLREQUEST_SOURCECOMMITID": "abc123",
                    },
                    clear=False,
                ),
                patch.object(pra, "_git_changed_files", return_value=["src/app.py"]),
                patch.object(pra, "_git_diff_patch", return_value=fake_diff),
                patch.object(pra, "_git_commit_messages", return_value="feat: AB#56642"),
                patch.object(
                    pra,
                    "execute_antigravity_review",
                    side_effect=TimeoutError("Review timed out after 300s (1/5 tool calls completed)"),
                ),
                patch.object(pra.AdoPrClient, "_request", side_effect=fake_req),
                contextlib.redirect_stdout(stdout_buf),
                contextlib.redirect_stderr(stderr_buf),
            ):
                rc = pra.main(
                    [
                        "--repo-root",
                        str(repo_root),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--output-json",
                        str(out_json),
                    ]
                )

            self.assertEqual(rc, 0)
            stdout_text = stdout_buf.getvalue()
            self.assertIn("Work Item          : AB#56642 (clear)", stdout_text)
            self.assertNotIn("Work Item          : None linked", stdout_text)
            self.assertIn("Review timed out after 300s (1/5 tool calls completed)", stdout_text)
            report = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(report["verdict"], pra.AMBIGUOUS_ESCALATE_HUMAN)
            self.assertIn("Review timed out after 300s (1/5 tool calls completed)", str(report.get("execution_error") or ""))
            self.assertIsNone(report.get("result"))
            self.assertEqual(len(posted_bodies), 1)
            self.assertIn("AB#56642 (clear)", posted_bodies[0])
            self.assertNotIn("None linked", posted_bodies[0])
            self.assertIn("Review timed out after 300s (1/5 tool calls completed)", posted_bodies[0])


if __name__ == "__main__":
    unittest.main()
