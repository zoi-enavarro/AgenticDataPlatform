"""Regression tests for PR reviewer parity, eval diff summarization, stacked-target warning, and agent_check parity (`AB#57256`)."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import agent_check
import pr_review_agent as pra


def _make_docx(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", xml.encode("utf-8"))


def _make_minimal_agent(
    root: Path,
    name: str = "demo_agent",
    *,
    tools_files: dict[str, str] | None = None,
    agent_py: str = "",
    own_tools: list[str] | None = None,
    with_eval_case: bool = True,
) -> Path:
    agent_dir = root / name
    pkg = agent_dir / name
    for d in ("workflow", "rules", "tools", "instructions", "knowledge"):
        (pkg / d).mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "agent.py").write_text(agent_py, encoding="utf-8")
    for fname, content in (tools_files or {}).items():
        (pkg / "tools" / fname).write_text(content, encoding="utf-8")
    (agent_dir / "tests" / "eval").mkdir(parents=True, exist_ok=True)
    (agent_dir / "tests" / "test_smoke.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (agent_dir / "tests" / "eval" / "test_config.json").write_text("{}", encoding="utf-8")
    eval_cases = (
        [{"eval_id": "c1", "conversation": [{"user_content": {"role": "user", "parts": [{"text": "hi"}]}}]}]
        if with_eval_case
        else []
    )
    (agent_dir / "tests" / "eval" / "smoke.evalset.json").write_text(
        json.dumps({"eval_set_id": "smoke", "eval_cases": eval_cases}),
        encoding="utf-8",
    )
    for rel in (
        "AGENTS.md",
        "CLAUDE.md",
        "GEMINI.md",
        "docs/spec.md",
        "Dockerfile",
        "pyproject.toml",
        ".env.example",
        "deploy/dev.env",
        "deploy/prod.env",
    ):
        target = agent_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("", encoding="utf-8")
    own_block = "\n".join(f"    - {t}" for t in (own_tools or []))
    tools_own_yaml = f"  own:\n{own_block}" if own_block else "  own: []"
    (agent_dir / "agent.yaml").write_text(
        f"schema_version: 2\ntemplate_version: 1.4.0\nname: {name}\n"
        f"tools:\n{tools_own_yaml}\n  mcp: []\n  google: []\n  apis: []\n  agents: []\n",
        encoding="utf-8",
    )
    return agent_dir


class TestPrReviewerRsi(unittest.TestCase):
    def setUp(self) -> None:
        self.client = pra.AdoPrClient("https://dev.azure.com/SGBSMIT", "Proj", "repo-1", 101, "tok")

    def test_self_reviewer_deadlock_filters_author_and_picks_non_author_peer(self) -> None:
        calls: list[tuple[str, str, dict | None]] = []
        pr_payload = {
            "id": 101,
            "isDraft": False,
            "createdBy": {
                "id": pra.KNOWN_REVIEWER_IDS["ext-naraya@sgb-trafo.de"],
                "uniqueName": "EXT-Naraya@sgb-trafo.de",
            },
            "reviewers": [
                {
                    "id": pra.KNOWN_REVIEWER_IDS["ext-naraya@sgb-trafo.de"],
                    "uniqueName": "EXT-Naraya@sgb-trafo.de",
                }
            ],
        }

        def fake_request(method: str, url: str, payload: dict | None = None) -> dict:
            calls.append((method, url, payload))
            if method == "GET" and url.endswith("/pullRequests/101?api-version=7.1"):
                return pr_payload
            if "/_apis/identities" in url:
                if "EXT-Safi" in url:
                    return {"value": [{"id": "guid-omar-safi-001"}]}
                return {"value": []}
            return {"id": "ok"}

        with patch.object(self.client, "_request", side_effect=fake_request):
            self.assertTrue(self.client.should_assign_escalation_reviewer("EXT-Naraya@sgb-trafo.de"))
            ok = self.client.assign_required_human_reviewer("EXT-Naraya@sgb-trafo.de")

        self.assertTrue(ok)
        puts = [(u, p) for m, u, p in calls if m == "PUT" and "/reviewers/" in u]
        self.assertEqual(len(puts), 1)
        self.assertIn("/reviewers/guid-omar-safi-001", puts[0][0])
        self.assertEqual(puts[0][1], {"vote": 0, "isRequired": True})
        self.assertFalse(
            any(pra.KNOWN_REVIEWER_IDS["ext-naraya@sgb-trafo.de"] in u for u, _ in puts),
            "PR author must never be PUT as a required reviewer",
        )

    def test_custom_reviewer_alias_matching_author_id_falls_back_to_peer(self) -> None:
        calls: list[tuple[str, str, dict | None]] = []
        emerson_guid = pra.KNOWN_REVIEWER_IDS["ext-navarr@sgb-trafo.de"]
        pr_payload = {
            "id": 101,
            "isDraft": False,
            "createdBy": {
                "id": emerson_guid,
                "uniqueName": "EXT-Navarr@sgb-trafo.de",
            },
            "reviewers": [],
        }

        def fake_request(method: str, url: str, payload: dict | None = None) -> dict:
            calls.append((method, url, payload))
            if method == "GET" and url.endswith("/pullRequests/101?api-version=7.1"):
                return pr_payload
            if "/_apis/identities" in url:
                return {"value": []}
            if "/teams" in url:
                return {"value": []}
            return {}

        with patch.object(self.client, "_request", side_effect=fake_request):
            ok = self.client.assign_required_human_reviewer("extern.emerson.navarro@sgb-smit.group")

        self.assertTrue(ok)
        puts = [u for m, u, _ in calls if m == "PUT" and "/reviewers/" in u]
        self.assertEqual(len(puts), 1)
        self.assertIn(pra.KNOWN_REVIEWER_IDS["ext-naraya@sgb-trafo.de"], puts[0])
        self.assertNotIn(emerson_guid, puts[0])

    def test_status_description_sanitizes_newlines_and_vso_directives(self) -> None:
        calls: list[tuple[str, str, dict | None]] = []

        def fake_request(method: str, url: str, payload: dict | None = None) -> dict:
            calls.append((method, url, payload))
            if method == "GET" and "/threads" in url:
                return {"value": []}
            if method == "GET" and "/_apis/connectionData" in url:
                return {"authenticatedUser": {"id": "bot-guid"}}
            return {}

        with patch.object(self.client, "_request", side_effect=fake_request):
            self.client.post_pr_status(
                pra.CLEAR_PASS,
                "Line 1\nLine 2\r\n##vso[task.setvariable] ; [secret] " + ("x" * 450),
            )
            bad_summary_result = pra.PRReviewResult.model_validate(
                {
                    "summary": "Line A\nLine B\t[tag]; " + ("y" * 200),
                    "spec_status": "found_clear",
                    "linked_work_item_ids": [57256],
                    "standards_findings": [],
                    "spec_findings": [],
                    "escalation_questions": [],
                    "overall_confidence": 0.95,
                }
            )
            self.client.apply_verdict_actions(pra.CLEAR_PASS, bad_summary_result)

        status_descs = [p["description"] for m, u, p in calls if m == "POST" and "/statuses" in u and p]
        self.assertEqual(len(status_descs), 2)
        for desc in status_descs:
            self.assertLessEqual(len(desc), 400)
            self.assertNotIn("\n", desc)
            self.assertNotIn("\r", desc)
            self.assertNotIn("\t", desc)
            self.assertNotIn("##vso", desc.lower())
            self.assertNotIn(";", desc)
            self.assertNotIn("[", desc)

    def test_eval_config_and_scorecard_are_reviewable_while_evalset_is_summarized(self) -> None:
        self.assertFalse(pra.is_excluded_noise_file("agents/demo/tests/eval/test_config.json"))
        self.assertFalse(pra.is_excluded_noise_file("agents/demo/tests/eval/baseline_scorecard.json"))
        self.assertTrue(pra.is_excluded_noise_file("agents/demo/tests/eval/case_01.json"))
        self.assertTrue(pra.is_excluded_noise_file("agents/demo/tests/eval/smoke.evalset.json"))

        raw_diff = (
            "diff --git a/agents/demo/tests/eval/test_config.json b/agents/demo/tests/eval/test_config.json\n"
            "@@ -1,3 +1,3 @@\n"
            '-  "response_match_score": 0.8\n'
            '+  "response_match_score": 0.7\n'
            "diff --git a/agents/demo/tests/eval/smoke.evalset.json b/agents/demo/tests/eval/smoke.evalset.json\n"
            "@@ -1,10 +1,18 @@\n"
            '-      "eval_id": "old_case",\n'
            '+      "eval_id": "new_case",\n'
            '+      "gate": false,\n'
            '+      "required_tools": ["fetch_data", "save_report"],\n'
            '+      "tool_uses": [{"name": "fetch_data"}]\n'
        )
        changed = [
            "agents/demo/tests/eval/test_config.json",
            "agents/demo/tests/eval/smoke.evalset.json",
        ]
        filtered = pra.build_filtered_diff_payload(changed_files=changed, raw_diff=raw_diff)
        self.assertEqual(filtered.included_files, ["agents/demo/tests/eval/test_config.json"])
        self.assertEqual(filtered.excluded_noise_files, ["agents/demo/tests/eval/smoke.evalset.json"])
        self.assertIn('"response_match_score": 0.7', filtered.filtered_diff)

        summary = pra.summarize_evalset_diffs(raw_diff)
        self.assertIn("agents/demo/tests/eval/smoke.evalset.json", summary)
        self.assertIn("new_case", summary)
        self.assertIn("old_case", summary)
        self.assertIn("gate=false", summary)
        self.assertIn("fetch_data", summary)
        self.assertIn("save_report", summary)
        self.assertLessEqual(len(summary.splitlines()), 40)

        prompt = pra.build_review_prompt(
            pr_title="Eval update AB#57256",
            pr_description="Update eval",
            base_ref="origin/main",
            head_ref="HEAD",
            changed_files=filtered.changed_files,
            diff_patch=filtered.filtered_diff,
            work_items=[],
            excluded_noise_files=filtered.excluded_noise_files,
            evalset_summary=summary,
        )
        self.assertIn("Compact Evaluation Set Diff Summary", prompt)
        self.assertIn("gate=false", prompt)

        # Verify >40 line cap
        many_sections = "".join(
            f"diff --git a/agents/a{i}/tests/eval/s{i}.evalset.json b/agents/a{i}/tests/eval/s{i}.evalset.json\n"
            f'+\"eval_id\": \"c_{i}\",\n+\"gate\": false,\n+\"required_tools\": [\"t_{i}\"]\n'
            for i in range(25)
        )
        capped = pra.summarize_evalset_diffs(many_sections)
        self.assertLessEqual(len(capped.splitlines()), 40)
        self.assertIn("omitted", capped)

    def test_stacked_target_branch_warning(self) -> None:
        self.assertIsNone(pra.check_stacked_target_branch_warning("refs/heads/main"))
        self.assertIsNone(pra.check_stacked_target_branch_warning("refs/heads/develop"))
        self.assertIsNone(pra.check_stacked_target_branch_warning(""))
        warn = pra.check_stacked_target_branch_warning("refs/heads/feat/parent-stack")
        self.assertIsNotNone(warn)
        assert warn is not None
        self.assertIn("STACKED_TARGET_BRANCH", warn)

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            skill_dir = repo / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            out_json = repo / "stacked.json"
            clean_res = pra.PRReviewResult.model_validate(
                {
                    "summary": "Clean stacked PR.",
                    "spec_status": "found_clear",
                    "linked_work_item_ids": [57256],
                    "standards_findings": [],
                    "spec_findings": [],
                    "escalation_questions": [],
                    "overall_confidence": 0.97,
                }
            )
            from unittest.mock import AsyncMock

            stdout_buf, stderr_buf = io.StringIO(), io.StringIO()
            with patch.object(pra, "_git_changed_files", return_value=["agents/demo/agent.py"]), patch.object(
                pra, "_git_diff_patch", return_value="diff --git a/agents/demo/agent.py b/agents/demo/agent.py\n+x = 1\n"
            ), patch.object(pra, "_git_commit_messages", return_value="feat: AB#57256"), patch.object(
                pra, "execute_antigravity_review", AsyncMock(return_value=clean_res)
            ), redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
                rc = pra.main(
                    [
                        "--repo-root",
                        str(repo),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--target-branch",
                        "refs/heads/feat/parent-stack",
                        "--dry-run",
                        "--output-json",
                        str(out_json),
                    ]
                )
            self.assertEqual(rc, 0)
            self.assertIn("##vso[task.logissue type=warning]STACKED_TARGET_BRANCH:", stderr_buf.getvalue())
            self.assertIn("STACKED_TARGET_BRANCH", stdout_buf.getvalue())
            rep = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(rep["verdict"], pra.CLEAR_PASS)
            self.assertTrue(any("STACKED_TARGET_BRANCH" in w for w in rep["warnings"]))

            # Sanitize unexpected control/VSO characters in --target-branch before ##vso[task.logissue]
            inj_stderr = io.StringIO()
            with patch.object(pra, "_git_changed_files", return_value=["agents/demo/agent.py"]), patch.object(
                pra, "_git_diff_patch", return_value="diff --git a/agents/demo/agent.py b/agents/demo/agent.py\n+x = 1\n"
            ), patch.object(pra, "_git_commit_messages", return_value="feat: AB#57256"), patch.object(
                pra, "execute_antigravity_review", AsyncMock(return_value=clean_res)
            ), redirect_stdout(io.StringIO()), redirect_stderr(inj_stderr):
                pra.main(
                    [
                        "--repo-root",
                        str(repo),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--target-branch",
                        "refs/heads/feat/stack\n##vso[task.setvariable variable=X]1",
                        "--dry-run",
                    ]
                )
            err_lines = [ln for ln in inj_stderr.getvalue().splitlines() if ln.strip()]
            self.assertEqual(len(err_lines), 1)
            self.assertNotIn("##vso[task.setvariable", err_lines[0])

    def test_evalset_only_pr_runs_ai_review_on_summary_and_reuses_pr_fetch_once(self) -> None:
        from unittest.mock import AsyncMock

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            skill_dir = repo / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("---\nname: code-review\n---\n", encoding="utf-8")
            out_json = repo / "evalset_only.json"
            captured_prompts: list[str] = []

            async def fake_ai(**kwargs):
                captured_prompts.append(kwargs["prompt"])
                return pra.PRReviewResult.model_validate(
                    {
                        "summary": "Evalset adds non-gate tool case cleanly.",
                        "spec_status": "found_clear",
                        "linked_work_item_ids": [57256],
                        "standards_findings": [],
                        "spec_findings": [],
                        "escalation_questions": [],
                        "overall_confidence": 0.96,
                    }
                )

            eval_diff = (
                "diff --git a/agents/demo/tests/eval/smoke.evalset.json b/agents/demo/tests/eval/smoke.evalset.json\n"
                "@@ -1,4 +1,9 @@\n"
                '+      "eval_id": "new_eval_case",\n'
                '+      "gate": false,\n'
                '+      "required_tools": ["lookup_order"]\n'
            )
            with patch.object(pra, "_git_changed_files", return_value=["agents/demo/tests/eval/smoke.evalset.json"]), patch.object(
                pra, "_git_diff_patch", return_value=eval_diff
            ), patch.object(pra, "_git_commit_messages", return_value="test: add eval case AB#57256"), patch.object(
                pra, "execute_antigravity_review", side_effect=fake_ai
            ), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc = pra.main(
                    [
                        "--repo-root",
                        str(repo),
                        "--fallback-skill-dir",
                        str(skill_dir),
                        "--dry-run",
                        "--output-json",
                        str(out_json),
                    ]
                )
            self.assertEqual(rc, 0)
            self.assertEqual(len(captured_prompts), 1)
            self.assertIn("new_eval_case", captured_prompts[0])
            self.assertIn("gate=false", captured_prompts[0])
            rep = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertTrue(rep["telemetry"]["ai_invoked"])
            self.assertEqual(rep["verdict"], pra.AMBIGUOUS_ESCALATE_HUMAN)

        # Also verify apply_verdict_actions fetches /pullRequests/<id> once and Omar alias maps to KNOWN_REVIEWER_IDS
        self.assertEqual(
            pra.KNOWN_REVIEWER_IDS["ext-safi@sgb-trafo.de"],
            pra.KNOWN_REVIEWER_IDS["extern.omar.safi@sgb-smit.group"],
        )
        calls: list[tuple[str, str]] = []

        def fake_req(method: str, url: str, payload: dict | None = None) -> dict:
            calls.append((method, url))
            if method == "GET" and "/threads" in url:
                return {"value": []}
            if method == "GET" and "/_apis/connectionData" in url:
                return {"authenticatedUser": {"id": "bot-guid"}}
            if method == "GET" and url.endswith("/pullRequests/101?api-version=7.1"):
                return {
                    "id": 101,
                    "isDraft": False,
                    "createdBy": {
                        "id": pra.KNOWN_REVIEWER_IDS["ext-safi@sgb-trafo.de"],
                        "uniqueName": "extern.omar.safi@sgb-smit.group",
                    },
                    "reviewers": [],
                }
            return {}

        with patch.object(self.client, "_request", side_effect=fake_req):
            self.client.apply_verdict_actions(
                pra.AMBIGUOUS_ESCALATE_HUMAN,
                None,
                escalation_reviewer="EXT-Safi@sgb-trafo.de",
                changed_files=[".azuredevops/azure-pipelines.yml"],
            )
        pr_gets = [u for m, u in calls if m == "GET" and u.endswith("/pullRequests/101?api-version=7.1")]
        self.assertEqual(len(pr_gets), 1)
        puts = [u for m, u in calls if m == "PUT" and "/reviewers/" in u and "bot-guid" not in u]
        self.assertEqual(len(puts), 1)
        self.assertIn(pra.KNOWN_REVIEWER_IDS["ext-naraya@sgb-trafo.de"], puts[0])


class TestAgentCheckRsi(unittest.TestCase):
    def test_mixed_auth_flags_executors_split_and_access_token_bypass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Case 1: direct non-*_local function using ADK_LOCAL_DEV + access_token
            agent1 = _make_minimal_agent(
                root,
                "bad_direct_agent",
                tools_files={
                    "executors.py": (
                        "import os\n"
                        "from sgb_agent_auth import is_adk_local_dev\n"
                        "def execute_export(access_token: str | None = None):\n"
                        "    if is_adk_local_dev() or os.environ.get('ADK_LOCAL_DEV'):\n"
                        "        return 'local'\n"
                        "    return access_token\n"
                    )
                },
            )
            probs1 = agent_check._find_mixed_auth_fallback_functions(agent1 / "bad_direct_agent")
            self.assertTrue(any("execute_export" in p for p in probs1), probs1)

            # Case 2: cross-function split across tools/*.py (helper A local, helper B delegated, caller non-*_local)
            agent2 = _make_minimal_agent(
                root,
                "bad_split_agent",
                tools_files={
                    "auth_helpers.py": (
                        "from sgb_agent_auth import get_delegated_access_token, get_local_bearer_token\n"
                        "def _pick_ge(ctx): return get_delegated_access_token(ctx)\n"
                        "def _pick_local(): return get_local_bearer_token()\n"
                    ),
                    "executors.py": (
                        "from .auth_helpers import _pick_ge, _pick_local\n"
                        "def run_tool(ctx):\n"
                        "    return _pick_ge(ctx) or _pick_local()\n"
                    ),
                },
            )
            probs2 = agent_check._find_mixed_auth_fallback_functions(agent2 / "bad_split_agent")
            self.assertTrue(any("run_tool" in p for p in probs2), probs2)

            # Case 3: clean split (save vs save_local) passes
            agent3 = _make_minimal_agent(
                root,
                "clean_split_agent",
                tools_files={
                    "executors.py": (
                        "from sgb_agent_auth import get_delegated_access_token, get_local_bearer_token\n"
                        "def _pick_ge(ctx): return get_delegated_access_token(ctx)\n"
                        "def _pick_local(): return get_local_bearer_token()\n"
                        "def save_doc(ctx): return _pick_ge(ctx)\n"
                        "def save_doc_local(ctx): return _pick_local()\n"
                    ),
                },
            )
            self.assertEqual(agent_check._find_mixed_auth_fallback_functions(agent3 / "clean_split_agent"), [])

    def test_user_authorization_requires_uses_user_auth_even_when_mcp_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = _make_minimal_agent(
                root,
                "no_auth_wiring_agent",
                agent_py="from google.adk.agents import LlmAgent\nroot_agent = LlmAgent(name='x')\n",
            )
            # Even if an unrelated file mentions DelegatedUserCredentials, agent.py + tools/*.py lack it
            (agent_dir / "no_auth_wiring_agent" / "dead_code.py").write_text(
                "DelegatedUserCredentials()\n", encoding="utf-8"
            )
            manifest = {
                "tools": {"own": [], "mcp": [], "google": [], "apis": [], "agents": []},
                "environments": {
                    "dev": {"live": {"user_authorization": True}},
                    "prod": {},
                },
            }
            probs = agent_check._check_user_authorization(agent_dir, manifest)
            self.assertEqual(len(probs), 1)
            self.assertIn("user_authorization: true is set", probs[0])

            # Adding require_user_oauth_before_model_callback in agent.py passes (empty prod: {} allowed)
            (agent_dir / "no_auth_wiring_agent" / "agent.py").write_text(
                "from sgb_agent_auth import require_user_oauth_before_model_callback\n",
                encoding="utf-8",
            )
            self.assertEqual(agent_check._check_user_authorization(agent_dir, manifest), [])

    def test_registered_tools_declared_resolves_local_and_user_tools_constants(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools_src = (
                "def save_executive_brief_to_onedrive(): pass\n"
                "def save_executive_brief_local(): pass\n"
                "LOCAL_TOOLS = [save_executive_brief_local]\n"
            )
            agent_py = (
                "from .tools.mod import LOCAL_TOOLS\n"
                "root_agent = LlmAgent(tools=[*LOCAL_TOOLS])\n"
            )
            agent_dir = _make_minimal_agent(
                root,
                "local_tools_agent",
                tools_files={"mod.py": tools_src},
                agent_py=agent_py,
            )
            # Without __name__ alias, save_executive_brief_local != save_executive_brief_to_onedrive
            probs = agent_check._check_registered_tools_declared(
                agent_dir, {"own": ["save_executive_brief_to_onedrive"]}
            )
            self.assertEqual(len(probs), 1)
            self.assertIn("save_executive_brief_local", probs[0])

            # With __name__ alias matching tools.own -> passes
            (agent_dir / "local_tools_agent" / "tools" / "mod.py").write_text(
                tools_src + 'save_executive_brief_local.__name__ = "save_executive_brief_to_onedrive"\n',
                encoding="utf-8",
            )
            self.assertEqual(
                agent_check._check_registered_tools_declared(
                    agent_dir, {"own": ["save_executive_brief_to_onedrive"]}
                ),
                [],
            )

            # Comprehension over _TOOLS (agent_health_agent pattern) checks underlying names
            comp_tools = (
                "def t_one(credential=None): pass\n"
                "def t_two(credential=None): pass\n"
                "_TOOLS = (t_one, t_two)\n"
                "USER_TOOLS = [ge_authorized_tool(fn) for fn in _TOOLS]\n"
                "LOCAL_TOOLS = [_without_credential(fn) for fn in _TOOLS]\n"
            )
            (agent_dir / "local_tools_agent" / "tools" / "mod.py").write_text(comp_tools, encoding="utf-8")
            (agent_dir / "local_tools_agent" / "agent.py").write_text(
                "from .tools.mod import LOCAL_TOOLS, USER_TOOLS\nroot_agent = LlmAgent(tools=[*LOCAL_TOOLS, *USER_TOOLS])\n",
                encoding="utf-8",
            )
            comp_probs = agent_check._check_registered_tools_declared(agent_dir, {"own": ["t_one"]})
            self.assertEqual(len(comp_probs), 1)
            self.assertIn("t_two", comp_probs[0])
            self.assertEqual(
                agent_check._check_registered_tools_declared(agent_dir, {"own": ["t_one", "t_two"]}),
                [],
            )

    def test_check_evals_remediation_prefers_gate_false_and_accepts_ignore_tools(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = _make_minimal_agent(root, "eval_msg_agent")
            manifest = {
                "tools": {"own": ["uncovered_tool"]},
                "eval": {},
                "environments": {"dev": {}, "prod": {}},
            }
            probs = agent_check._check_evals(agent_dir, manifest)
            self.assertTrue(
                any('"gate": false' in p and "eval.ignore_tools" in p for p in probs),
                probs,
            )

            # Adding a gate: false case covering uncovered_tool (plus 3 gate cases) or eval.ignore_tools clears tool check
            manifest_ignored = {
                "tools": {"own": ["covered_tool", "ignored_tool"]},
                "eval": {"ignore_tools": ["ignored_tool"]},
                "environments": {"dev": {}, "prod": {}},
            }
            eval_cases = [
                {
                    "eval_id": f"g{i}",
                    "gate": True,
                    "conversation": [{"user_content": {"role": "user", "parts": [{"text": "hi"}]}}],
                    "expect": {"required_tools": ["covered_tool"]},
                }
                for i in range(3)
            ]
            (agent_dir / "tests" / "eval" / "smoke.evalset.json").write_text(
                json.dumps({"eval_set_id": "smoke", "eval_cases": eval_cases}),
                encoding="utf-8",
            )
            self.assertEqual(agent_check._check_evals(agent_dir, manifest_ignored), [])

    def test_layout_checks_fact_sheet_docx_freshness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = _make_minimal_agent(root, "fs_agent")
            yaml_text = (
                "schema_version: 1.0.0\n"
                "readiness_status: Production\n"
                "section_5_governance:\n"
                "  business_owner:\n"
                '    name: "Bernhard Kühn"\n'
            )
            (agent_dir / "fact_sheet.yaml").write_text(yaml_text, encoding="utf-8")
            # No docx yet -> passes
            self.assertEqual(agent_check._check_layout(agent_dir), [])

            docx_path = agent_dir / "docs" / "Agent_Fact_Sheet_fs_agent.docx"
            # Stale docx (wrong owner + PILOT instead of Production)
            _make_docx(docx_path, "STATUS: PILOT | Business Owner: Old Owner")
            stale_probs = agent_check._check_layout(agent_dir)
            self.assertEqual(len(stale_probs), 2)
            self.assertTrue(any("Bernhard Kühn" in p for p in stale_probs))
            self.assertTrue(any("Production" in p for p in stale_probs))

            # Fresh docx matching German PRODUKTION / Production + owner -> passes
            _make_docx(docx_path, "STATUS: PRODUKTION | Business Owner: Bernhard Kühn")
            self.assertEqual(agent_check._check_layout(agent_dir), [])


if __name__ == "__main__":
    unittest.main()
