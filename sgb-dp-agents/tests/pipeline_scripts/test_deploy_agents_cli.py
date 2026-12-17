"""Unit tests for tasks.py deploy with agents-cli: staging, guard, command and dispatch."""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import agent_deploy

PYPROJECT = """\
[project]
name = "sgb-example-agent"
dependencies = ["google-adk[gcp]>=2.10,<3", "sgb-agent-monitoring", "sgb-agent-auth"]

[tool.uv.sources]
sgb-agent-monitoring = { path = "../../libs/sgb_agent_monitoring", editable = true }
sgb-agent-auth = { path = '../../libs/sgb_agent_auth', editable = true }
"""

MANIFEST = {
    "name": "sgb_example_agent",
    "display_name": "sgb-example-agent",
    "description": "Example.",
    "tools": {"mcp": []},
}


def _cfg(engine: str = "", protected: bool = False, gateway: bool = False) -> dict:
    return {"engine": engine, "region": "europe-west1", "protected": protected,
            "gateway_attached": gateway, "listings": ["dev"]}


class _RepoFixture(unittest.TestCase):
    """A fake repo: agents/sgb_example_agent and libs/sgb_agent_monitoring, sgb_agent_auth."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.agent_dir = root / "agents" / "sgb_example_agent"
        pkg = self.agent_dir / "sgb_example_agent"
        (pkg / "app_utils").mkdir(parents=True)
        (pkg / "fast_api_app.py").write_text("app = None\n", encoding="utf-8")
        (pkg / ".env").write_text("SECRET=1\n", encoding="utf-8")
        (pkg / "__pycache__").mkdir()
        (pkg / "__pycache__" / "x.pyc").write_text("", encoding="utf-8")
        (self.agent_dir / "tests").mkdir()
        (self.agent_dir / "tests" / "test_x.py").write_text("", encoding="utf-8")
        (self.agent_dir / ".okf").mkdir()
        (self.agent_dir / "docs").mkdir()
        (self.agent_dir / ".venv").mkdir()
        (self.agent_dir / "uv.lock").write_text("old lock", encoding="utf-8")
        (self.agent_dir / "deployment_metadata.json").write_text("{}", encoding="utf-8")
        (self.agent_dir / "Dockerfile").write_text("FROM python\n", encoding="utf-8")
        (self.agent_dir / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
        self.env_file = pkg / ".env"
        for lib in ("sgb_agent_monitoring", "sgb_agent_auth"):
            (root / "libs" / lib / "src" / lib).mkdir(parents=True)
            (root / "libs" / lib / "src" / lib / "__init__.py").write_text("", encoding="utf-8")
            (root / "libs" / lib / "tests").mkdir()
            (root / "libs" / lib / ".venv").mkdir()
        self.staging = root / "staging"
        self.patches = [patch.object(agent_deploy, "ROOT", root), patch.object(agent_deploy, "AGENTS_DIR", root / "agents")]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()
        self.temp.cleanup()


class TestStaging(_RepoFixture):
    def _stage(self, engine: str = "") -> None:
        agent_deploy._stage_for_agents_cli(self.agent_dir, MANIFEST, "ssg-prj-agents-dev", _cfg(engine), self.env_file, self.staging)

    def test_copies_agent_without_dev_files_or_secrets(self) -> None:
        self._stage()
        self.assertTrue((self.staging / "Dockerfile").is_file())
        self.assertTrue((self.staging / "sgb_example_agent" / "fast_api_app.py").is_file())
        for skipped in ("tests", ".okf", "docs", ".venv", "sgb_example_agent/.env", "sgb_example_agent/__pycache__"):
            self.assertFalse((self.staging / skipped).exists(), skipped)
        # Kept so `uv lock` in the staged folder keeps the tested versions pinned.
        self.assertEqual((self.staging / "uv.lock").read_text(encoding="utf-8"), "old lock")

    def test_copies_used_libs_and_rewrites_paths(self) -> None:
        self._stage()
        text = (self.staging / "pyproject.toml").read_text(encoding="utf-8")
        self.assertNotIn("../../libs", text)
        self.assertIn('path = "./libs/sgb_agent_monitoring"', text)
        self.assertIn("path = './libs/sgb_agent_auth'", text)
        for lib in ("sgb_agent_monitoring", "sgb_agent_auth"):
            self.assertTrue((self.staging / "libs" / lib / "src" / lib / "__init__.py").is_file())
            self.assertFalse((self.staging / "libs" / lib / "tests").exists())
            self.assertFalse((self.staging / "libs" / lib / ".venv").exists())

    def test_writes_manifest_and_env(self) -> None:
        self._stage()
        manifest = (self.staging / "agents-cli-manifest.yaml").read_text(encoding="utf-8")
        self.assertIn("name: 'sgb-example-agent'", manifest)
        self.assertIn(f"acli_version: '{agent_deploy.AGENTS_CLI_VERSION}'", manifest)
        self.assertIn("agent_directory: 'sgb_example_agent'", manifest)
        self.assertIn("deployment_target: 'agent_runtime'", manifest)
        self.assertIn("agent_gateway: true", manifest)
        self.assertEqual((self.staging / ".env").read_text(encoding="utf-8"), "SECRET=1\n")

    def test_env_drops_empty_values(self) -> None:
        # Agent Runtime rejects env vars with empty values (400 "Required field is not set").
        self.env_file.write_text(
            "# comment\nGOOGLE_CLOUD_LOCATION=eu\nAGENT_ENGINE_ID=\nSGB_FEEDBACK_SALT=   \nSGB_FEEDBACK_DISABLED=true\n",
            encoding="utf-8",
        )
        self._stage()
        staged = (self.staging / ".env").read_text(encoding="utf-8")
        self.assertIn("GOOGLE_CLOUD_LOCATION=eu", staged)
        self.assertIn("SGB_FEEDBACK_DISABLED=true", staged)
        self.assertNotIn("AGENT_ENGINE_ID", staged)
        self.assertNotIn("SGB_FEEDBACK_SALT", staged)

    def test_pins_existing_engine_in_metadata(self) -> None:
        self._stage(engine="123")
        data = json.loads((self.staging / "deployment_metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(data["remote_agent_runtime_id"],
                         "projects/ssg-prj-agents-dev/locations/europe-west1/reasoningEngines/123")

    def test_no_metadata_for_new_engine(self) -> None:
        self._stage()
        self.assertFalse((self.staging / "deployment_metadata.json").exists())

    def test_missing_lib_fails(self) -> None:
        (self.agent_dir / "pyproject.toml").write_text(PYPROJECT.replace("sgb_agent_auth", "sgb_missing"), encoding="utf-8")
        with self.assertRaises(FileNotFoundError):
            self._stage()


class TestGuard(_RepoFixture):
    def _protect(self, engine: str) -> None:
        other = agent_deploy.AGENTS_DIR / "sgb_live_agent"
        other.mkdir()
        (other / "agent.yaml").write_text(
            "environments:\n  dev:\n    live:\n"
            f"      engine: \"{engine}\"\n      region: europe-west1\n      protected: true\n"
            "      gateway_attached: false\n      listings: [dev]\n  prod: {}\n",
            encoding="utf-8",
        )

    def test_new_engine_with_free_display_name_is_allowed(self) -> None:
        self.assertEqual(agent_deploy._deploy_guard(MANIFEST, "p", _cfg(), "dev", "live", existing=[]), [])

    def test_new_engine_refused_when_display_name_taken(self) -> None:
        problems = agent_deploy._deploy_guard(MANIFEST, "p", _cfg(), "dev", "live", existing=["999"])
        self.assertEqual(len(problems), 1)
        self.assertIn("999", problems[0])

    def test_new_engine_refused_when_engines_cannot_be_listed(self) -> None:
        self.assertEqual(len(agent_deploy._deploy_guard(MANIFEST, "p", _cfg(), "dev", "live", existing=None)), 1)

    def test_pinned_engine_protected_by_another_agent_is_refused(self) -> None:
        self._protect("555")
        problems = agent_deploy._deploy_guard(MANIFEST, "p", _cfg(engine="555"), "dev", "live", existing=None)
        self.assertEqual(len(problems), 1)
        self.assertIn("sgb_live_agent", problems[0])

    def test_pinned_unprotected_engine_is_allowed(self) -> None:
        self._protect("555")
        self.assertEqual(agent_deploy._deploy_guard(MANIFEST, "p", _cfg(engine="777"), "dev", "live", existing=None), [])


class TestDeployCommand(_RepoFixture):
    def _dry_run(self, cfg: dict, existing: list[str] | None = None) -> tuple[int, str]:
        with patch.object(agent_deploy, "_engines_with_display_name", return_value=existing or []) as listing, \
                patch("sys.stdout", new_callable=io.StringIO) as printed:
            result = agent_deploy._deploy_with_agents_cli("sgb_example_agent", "dev", "live", False, MANIFEST, cfg, self.env_file)
        self.listing = listing
        return result, printed.getvalue()

    def test_dry_run_prints_pinned_agents_cli_command(self) -> None:
        result, printed = self._dry_run(_cfg())
        self.assertEqual(result, 0)
        self.assertIn(f"google-agents-cli=={agent_deploy.AGENTS_CLI_VERSION}", printed)
        self.assertIn("deploy --deployment-target agent_runtime --project ssg-prj-agents-dev --region europe-west1", printed)
        self.assertIn("--service-name sgb-example-agent", printed)
        # gateway_attached: false unbinds explicitly; omitting the flag would keep an existing gateway binding.
        # Agent identity is always on; users reach the agent through their delegated OAuth identity. Off the gateway
        # there is only no egress flag. A leftover gateway binding is removed by _detach_agent_gateway before the
        # deploy, not by an empty --agent-gateway-egress.
        self.assertIn("--agent-identity", printed)
        self.assertNotIn("--no-agent-identity", printed)
        self.assertNotIn("--agent-gateway-egress", printed)
        self.assertIn("Dry run. Nothing was deployed.", printed)

    def test_gateway_attached_adds_identity_and_egress(self) -> None:
        _, printed = self._dry_run(_cfg(engine="1", gateway=True))
        self.assertIn(f"--agent-identity --agent-gateway-egress {agent_deploy.AGENT_GATEWAYS['dev']}", printed)
        self.listing.assert_not_called()  # pinned engine: no display-name lookup needed

    def test_refused_deploy_returns_1(self) -> None:
        result, printed = self._dry_run(_cfg(), existing=["999"])
        self.assertEqual(result, 1)
        self.assertIn("Deploy refused", printed)


class TestDispatch(_RepoFixture):
    def _deploy(self, switch: bool = False) -> tuple[int, str]:
        (self.agent_dir / ".env.example").write_text("SECRET=\n", encoding="utf-8")
        (self.agent_dir / "agent.yaml").write_text(
            "name: sgb_example_agent\ndisplay_name: sgb-example-agent\ndescription: \"Example.\"\n"
            "tools:\n  mcp: []\nenvironments:\n  dev:\n    live:\n      engine: \"1\"\n"
            "      region: europe-west1\n      protected: false\n      gateway_attached: false\n"
            "      listings: [dev]\n" + ("      user_authorization: true\n" if switch else "") + "  prod: {}\n",
            encoding="utf-8",
        )
        with patch.object(agent_deploy, "read_manifest", wraps=agent_deploy.read_manifest), \
                patch.object(agent_deploy, "_deploy_with_agents_cli", return_value=0) as new_path, \
                patch("sys.stdout", new_callable=io.StringIO) as printed:
            result = agent_deploy.deploy_agent("sgb_example_agent", "dev", "live", False)
        self.new_path = new_path
        return result, printed.getvalue()

    def test_container_agent_uses_agents_cli(self) -> None:
        result, _ = self._deploy()
        self.assertEqual(result, 0)
        self.new_path.assert_called_once()

    def test_legacy_agent_keeps_adk_deploy(self) -> None:
        (self.agent_dir / "sgb_example_agent" / "fast_api_app.py").unlink()
        result, printed = self._deploy()
        self.assertEqual(result, 0)
        self.new_path.assert_not_called()
        self.assertIn("adk deploy agent_engine", printed)

    def test_legacy_agent_with_the_switch_on_gets_a_note(self) -> None:
        (self.agent_dir / "sgb_example_agent" / "fast_api_app.py").unlink()
        result, printed = self._deploy(switch=True)
        self.assertEqual(result, 0)
        self.assertIn("user_authorization is ignored", printed)
        self.assertIn("template 1.3.0", printed)

    def test_legacy_agent_with_the_switch_off_gets_no_note(self) -> None:
        (self.agent_dir / "sgb_example_agent" / "fast_api_app.py").unlink()
        _, printed = self._deploy()
        self.assertNotIn("user_authorization", printed)


class TestUserAuthorization(_RepoFixture):
    def _stage(self, **cfg_extra) -> str:
        cfg = {**_cfg(), **cfg_extra}
        agent_deploy._stage_for_agents_cli(self.agent_dir, MANIFEST, "ssg-prj-agents-dev", cfg, self.env_file, self.staging)
        return (self.staging / ".env").read_text(encoding="utf-8")

    def _dry_run(self, **cfg_extra) -> str:
        cfg = {**_cfg(), **cfg_extra}
        with patch.object(agent_deploy, "_engines_with_display_name", return_value=[]), \
                patch("sys.stdout", new_callable=io.StringIO) as printed:
            agent_deploy._deploy_with_agents_cli("sgb_example_agent", "dev", "live", False, MANIFEST, cfg, self.env_file)
        return printed.getvalue()

    def test_auth_id_is_the_agents_own_when_the_switch_is_on(self) -> None:
        staged = self._stage(user_authorization=True)
        self.assertIn("AUTH_ID=sgb-ge-user-auth-sgb-example-agent", staged)
        self.assertIn("SECRET=1", staged)
        # Only the staged copy changes, never the agent's own .env.
        self.assertEqual(self.env_file.read_text(encoding="utf-8"), "SECRET=1\n")

    def test_no_auth_id_when_the_switch_is_off(self) -> None:
        self.assertNotIn("AUTH_ID", self._stage(user_authorization=False))

    def test_no_auth_id_when_the_switch_is_absent(self) -> None:
        self.assertNotIn("AUTH_ID", self._stage())

    def test_a_stale_auth_id_in_the_env_file_is_replaced_not_duplicated(self) -> None:
        self.env_file.write_text("AUTH_ID=old\nSECRET=1\n", encoding="utf-8")
        staged = self._stage(user_authorization=True)
        self.assertEqual(staged.count("AUTH_ID="), 1)
        self.assertIn("AUTH_ID=sgb-ge-user-auth-sgb-example-agent", staged)
        self.assertNotIn("AUTH_ID=old", staged)

    def test_env_file_value_is_untouched_when_the_switch_is_off(self) -> None:
        self.env_file.write_text("AUTH_ID=mine\nSECRET=1\n", encoding="utf-8")
        self.assertIn("AUTH_ID=mine", self._stage(user_authorization=False))

    def test_dry_run_says_which_authorization_the_engine_gets(self) -> None:
        self.assertIn("AUTH_ID=sgb-ge-user-auth-sgb-example-agent", self._dry_run(user_authorization=True))

    def test_dry_run_is_silent_when_the_switch_is_off(self) -> None:
        self.assertNotIn("authorization", self._dry_run().lower())


class TestEngineIdentityAndIamGrants(unittest.TestCase):
    """T006 (#55648): Canonical EngineIdentity URI builder and automated IAM bindings."""

    def test_build_engine_principal_constructs_canonical_uri(self) -> None:
        uri = agent_deploy._build_engine_principal("203848094741", "europe-west1", "6302809668737564672")
        self.assertEqual(
            uri,
            "principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/203848094741/locations/europe-west1/reasoningEngines/6302809668737564672",
        )

    def test_build_engine_principal_rejects_non_numeric_ids(self) -> None:
        with self.assertRaises(ValueError):
            agent_deploy._build_engine_principal("ssg-prj-agents-dev", "europe-west1", "123")
        with self.assertRaises(ValueError):
            agent_deploy._build_engine_principal("203848094741", "europe-west1", "not-an-id")

    def test_grant_agent_runtime_iam_binds_all_six_runtime_roles(self) -> None:
        calls: list[tuple[str, ...]] = []

        def fake_gcloud(*args: str) -> tuple[bool, str]:
            calls.append(args)
            return True, ""

        with patch.object(agent_deploy, "_gcloud", side_effect=fake_gcloud), \
                patch("sys.stdout", new_callable=io.StringIO):
            ok = agent_deploy._grant_agent_runtime_iam(
                "ssg-prj-agents-dev", "203848094741", "europe-west1", "6302809668737564672"
            )
        self.assertTrue(ok)
        self.assertEqual(len(calls), len(agent_deploy.AGENT_RUNTIME_ROLES))
        expected_member = (
            "--member=principal://agents.global.org-800773337081.system.id.goog/"
            "resources/aiplatform/projects/203848094741/locations/europe-west1/reasoningEngines/6302809668737564672"
        )
        for call, role in zip(calls, agent_deploy.AGENT_RUNTIME_ROLES):
            self.assertEqual(call[:3], ("projects", "add-iam-policy-binding", "ssg-prj-agents-dev"))
            self.assertIn(expected_member, call)
            self.assertIn(f"--role={role}", call)

    def test_grant_mcp_egress_binds_iap_egressor_on_host_and_run_invoker_on_mcp(self) -> None:
        calls: list[tuple[str, ...]] = []

        def fake_gcloud(*args: str) -> tuple[bool, str]:
            calls.append(args)
            if args[:2] == ("projects", "describe"):
                return True, "203848094741"
            return True, ""

        manifest = {"tools": {"mcp": [{"name": "sgb-docx-templater-mcp", "env_var": "DOCX_MCP_URL"}]}}
        cfg = {"region": "europe-west1", "gateway_attached": True}
        with patch.object(agent_deploy, "_gcloud", side_effect=fake_gcloud), \
                patch("sys.stdout", new_callable=io.StringIO):
            ok = agent_deploy._grant_mcp_egress(
                manifest, cfg, "dev", "projects/203848094741/locations/europe-west1/reasoningEngines/6302809668737564672"
            )
        self.assertTrue(ok)
        expected_member = (
            "--member=principal://agents.global.org-800773337081.system.id.goog/"
            "resources/aiplatform/projects/203848094741/locations/europe-west1/reasoningEngines/6302809668737564672"
        )
        iap_calls = [c for c in calls if "ssg-prj-agent-apps-prod" in c]
        self.assertEqual(len(iap_calls), 1)
        self.assertIn(expected_member, iap_calls[0])
        self.assertIn("--role=roles/iap.egressor", iap_calls[0])

        run_calls = [c for c in calls if c[:2] == ("run", "services")]
        self.assertEqual(len(run_calls), 1)
        self.assertIn("sgb-docx-templater-mcp", run_calls[0])
        self.assertIn("--project=ssg-prj-agents-dev", run_calls[0])
        self.assertIn(expected_member, run_calls[0])
        self.assertIn("--role=roles/run.invoker", run_calls[0])

    def test_grant_mcp_egress_fails_closed_when_iap_egressor_grant_fails(self) -> None:
        def fake_gcloud(*args: str) -> tuple[bool, str]:
            if args[:2] == ("projects", "describe"):
                return True, "203848094741"
            if "ssg-prj-agent-apps-prod" in args:
                return False, "PERMISSION_DENIED"
            return True, ""

        manifest = {"tools": {"mcp": []}}
        cfg = {"region": "europe-west1", "gateway_attached": True}
        with patch.object(agent_deploy, "_gcloud", side_effect=fake_gcloud), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            ok = agent_deploy._grant_mcp_egress(manifest, cfg, "dev", "6302809668737564672")
        self.assertFalse(ok)
        self.assertIn("roles/iap.egressor", out.getvalue())


class TestGatewayAndMcpVerification(unittest.TestCase):
    """T010 (#55648): Gateway attachment verification and MCP JSON-RPC tools/list probe."""

    def test_verify_gateway_attachment_passes_when_matching_gateway_configured(self) -> None:
        engine_doc = {
            "spec": {
                "agentGatewayConfig": {
                    "agentToAnywhereConfig": {
                        "agentGateway": agent_deploy.AGENT_GATEWAYS["dev"],
                    }
                }
            }
        }
        with patch.object(agent_deploy, "_vertex_get", return_value=engine_doc), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertTrue(agent_deploy._verify_gateway_attachment("6302809668737564672", "dev", "europe-west1"))
        self.assertIn("OK   engine attached to Agent Gateway", out.getvalue())

    def test_verify_gateway_attachment_fails_closed_when_missing_or_mismatched(self) -> None:
        with patch.object(agent_deploy, "_vertex_get", return_value={"spec": {}}), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertFalse(agent_deploy._verify_gateway_attachment("6302809668737564672", "dev", "europe-west1"))
        self.assertIn("FAIL engine gateway attachment mismatch", out.getvalue())

    def test_probe_mcp_tools_list_rejects_placeholder_invalid(self) -> None:
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            ok = agent_deploy._probe_mcp_tools_list("https://sgb-docx-templater-mcp.placeholder.invalid/mcp")
        self.assertFalse(ok)
        self.assertIn("placeholder", out.getvalue())

    def test_probe_mcp_tools_list_retries_transient_403_and_passes_on_valid_tools(self) -> None:
        import urllib.error

        attempts = {"count": 0}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self) -> bytes:
                return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"tools": [{"name": "render_docx"}]}}).encode()

        def fake_urlopen(req, timeout=15):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", hdrs=None, fp=io.BytesIO(b"denied"))
            return FakeResponse()

        with patch.object(agent_deploy, "_gcloud", return_value=(True, "fake-id-token")), \
                patch.object(agent_deploy.urllib.request, "urlopen", side_effect=fake_urlopen), \
                patch.object(agent_deploy.time, "sleep"), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            ok = agent_deploy._probe_mcp_tools_list(
                "https://sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app/mcp", max_attempts=3, delay_seconds=0
            )
        self.assertTrue(ok)
        self.assertEqual(attempts["count"], 2)
        self.assertIn("(1 tools)", out.getvalue())

    def test_probe_mcp_tools_list_fails_closed_on_empty_tools(self) -> None:
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self) -> bytes:
                return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"tools": []}}).encode()

        with patch.object(agent_deploy, "_gcloud", return_value=(True, "fake-id-token")), \
                patch.object(agent_deploy.urllib.request, "urlopen", return_value=FakeResponse()), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            ok = agent_deploy._probe_mcp_tools_list(
                "https://sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app/mcp", max_attempts=1, delay_seconds=0
            )
        self.assertFalse(ok)
        self.assertIn("empty or missing result.tools", out.getvalue())

    def test_probe_mcp_tools_list_mints_id_token_via_iam_credentials_in_wif(self) -> None:
        class FakeResponse:
            def __init__(self, body: dict):
                self._body = body

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self) -> bytes:
                return json.dumps(self._body).encode()

        def fake_urlopen(req, timeout=15):
            if "iamcredentials.googleapis.com" in req.full_url:
                return FakeResponse({"token": "eyJ-wif-id-token"})
            self.assertEqual(req.headers.get("Authorization"), "Bearer eyJ-wif-id-token")
            return FakeResponse({"jsonrpc": "2.0", "id": 1, "result": {"tools": [{"name": "fill_docx_json"}]}})

        with patch.object(agent_deploy, "_gcloud", return_value=(False, "")), \
                patch.object(agent_deploy, "_access_token", return_value=(True, "ya29.wif-access-token")), \
                patch.dict("os.environ", {"GCP_SERVICE_ACCOUNT": "sa-ado-agents-dev@ssg-prj-agents-dev.iam.gserviceaccount.com"}), \
                patch.object(agent_deploy.urllib.request, "urlopen", side_effect=fake_urlopen), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            ok = agent_deploy._probe_mcp_tools_list(
                "https://sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app/mcp", max_attempts=1, delay_seconds=0
            )
        self.assertTrue(ok)
        self.assertIn("(1 tools)", out.getvalue())


class TestProdSafetyAndSentinels(unittest.TestCase):
    """T013 (#55648): Production feedback salt guardrail and 'none' sentinel normalization."""

    def test_verify_prod_feedback_salt_passes_in_dev(self) -> None:
        self.assertEqual(agent_deploy._verify_prod_feedback_salt("ssg-prj-agents-dev", "dev"), [])

    def test_verify_prod_feedback_salt_fails_closed_on_dev_default_in_prod(self) -> None:
        with patch.object(agent_deploy, "_gcloud", return_value=(True, "sgb-dev-default-salt-change-me")):
            problems = agent_deploy._verify_prod_feedback_salt("ssg-prj-agents-prod", "prod")
        self.assertEqual(len(problems), 1)
        self.assertIn("sgb-dev-default-salt-change-me", problems[0])

    def test_verify_prod_feedback_salt_passes_on_distinct_prod_secret(self) -> None:
        with patch.object(agent_deploy, "_gcloud", return_value=(True, "prod-random-secret-998877")):
            self.assertEqual(agent_deploy._verify_prod_feedback_salt("ssg-prj-agents-prod", "prod"), [])

    def test_normalize_sentinel_converts_none_and_empty_to_none(self) -> None:
        for val in (None, "", "   ", "none", "NONE", " None "):
            self.assertIsNone(agent_deploy._normalize_sentinel(val))
        self.assertEqual(agent_deploy._normalize_sentinel("6302809668737564672"), "6302809668737564672")


if __name__ == "__main__":
    unittest.main()
