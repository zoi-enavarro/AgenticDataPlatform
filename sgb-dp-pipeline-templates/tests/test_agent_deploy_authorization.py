"""Unit tests for the per-agent Gemini Enterprise authorization ID in agents/scripts/agent_deploy.py."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "agents" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import agent_check  # noqa: E402
import agent_deploy  # noqa: E402


class GeAuthorizationIdTests(unittest.TestCase):
    def test_new_agent_gets_its_own_id(self):
        self.assertEqual(
            agent_deploy.ge_authorization_id("sgb_deal_desk_agent"),
            "sgb-ge-user-auth-sgb-deal-desk-agent",
        )

    def test_two_agents_never_share_an_id(self):
        self.assertNotEqual(
            agent_deploy.ge_authorization_id("sgb_deal_desk_agent"),
            agent_deploy.ge_authorization_id("sgb_other_agent"),
        )

    def test_contract_agent_keeps_the_original_shared_id_on_dev(self):
        self.assertEqual(agent_deploy.ge_authorization_id("sgb_contract_agent"), "sgb-ge-user-auth")
        self.assertEqual(agent_deploy.ge_authorization_id("sgb_contract_agent", env="dev"), "sgb-ge-user-auth")

    def test_contract_agent_resolves_to_per_agent_prod_id_on_prod(self):
        self.assertEqual(
            agent_deploy.ge_authorization_id("sgb_contract_agent", env="prod"),
            "sgb-ge-user-auth-sgb-contract-agent-prod",
        )

    def test_future_agents_get_distinct_dev_and_prod_ids(self):
        self.assertEqual(
            agent_deploy.ge_authorization_id("sgb_deal_desk_agent", env="dev"),
            "sgb-ge-user-auth-sgb-deal-desk-agent",
        )
        self.assertEqual(
            agent_deploy.ge_authorization_id("sgb_deal_desk_agent", env="prod"),
            "sgb-ge-user-auth-sgb-deal-desk-agent-prod",
        )

    def test_long_names_stay_within_the_resource_id_limit_and_stay_distinct(self):
        a = agent_deploy.ge_authorization_id("sgb_" + "a" * 80 + "_one")
        b = agent_deploy.ge_authorization_id("sgb_" + "a" * 80 + "_two")
        a_prod = agent_deploy.ge_authorization_id("sgb_" + "a" * 80 + "_one", env="prod")
        self.assertLessEqual(len(a), 63)
        self.assertLessEqual(len(b), 63)
        self.assertLessEqual(len(a_prod), 63)
        self.assertNotEqual(a, b)
        self.assertNotEqual(a, a_prod)
        self.assertTrue(a_prod.endswith("-prod"))

    def test_id_is_a_valid_resource_id(self):
        auth_id = agent_deploy.ge_authorization_id("Sgb_Mixed.Case agent")
        self.assertRegex(auth_id, r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$")

    def test_resource_name_uses_the_apps_location(self):
        resource = agent_deploy._user_authorization_resource(
            {"location": "eu"}, "sgb_deal_desk_agent", env="dev"
        )
        self.assertEqual(
            resource,
            "projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth-sgb-deal-desk-agent",
        )

    def test_resource_name_scopes_by_app_and_env_for_contract_and_future_agents(self):
        dev_res = agent_deploy._user_authorization_resource(agent_deploy.GE_APPS["dev"], "sgb_contract_agent", env="dev")
        self.assertEqual(
            dev_res,
            "projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth",
        )
        prod_res = agent_deploy._user_authorization_resource(agent_deploy.GE_APPS["prod"], "sgb_contract_agent", env="prod")
        self.assertEqual(
            prod_res,
            "projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth-sgb-contract-agent-prod",
        )
        deal_desk_dev = agent_deploy._user_authorization_resource(agent_deploy.GE_APPS["dev"], "sgb_deal_desk_agent", env="dev")
        self.assertEqual(
            deal_desk_dev,
            "projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth-sgb-deal-desk-agent",
        )
        deal_desk_prod = agent_deploy._user_authorization_resource(agent_deploy.GE_APPS["prod"], "sgb_deal_desk_agent", env="prod")
        self.assertEqual(
            deal_desk_prod,
            "projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth-sgb-deal-desk-agent-prod",
        )
        explicit_prod = agent_deploy._user_authorization_resource(
            {"location": "eu"}, "sgb_contract_agent", env="prod"
        )
        self.assertEqual(
            explicit_prod,
            "projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth-sgb-contract-agent-prod",
        )


class PreflightAndRequiredSecretsTests(unittest.TestCase):
    """Tests for pre-flight Secret Manager checks and SGB_FEEDBACK_SALT injection (#55648)."""

    def test_verify_ge_oauth_client_secret_passes_for_valid_web_json(self):
        from unittest.mock import patch

        payload = '{"web": {"client_id": "111908506219-xyz.apps.googleusercontent.com", "client_secret": "s3cr3t"}}'
        with patch.object(agent_deploy, "_gcloud", return_value=(True, payload)) as mock_gcloud:
            problems = agent_deploy._verify_ge_oauth_client_secret()
        self.assertEqual(problems, [])
        mock_gcloud.assert_called_once_with(
            "secrets", "versions", "access", "latest",
            "--secret=ge-oauth-client",
            "--project=ssg-prj-agent-apps-prod",
        )

    def test_verify_ge_oauth_client_secret_fails_when_inaccessible_or_invalid(self):
        from unittest.mock import patch

        for result in (
            (False, ""),
            (True, ""),
            (True, "not-json"),
            (True, '{"web": {"client_id": "only-id"}}'),
        ):
            with self.subTest(result=result), patch.object(agent_deploy, "_gcloud", return_value=result):
                problems = agent_deploy._verify_ge_oauth_client_secret()
                self.assertEqual(len(problems), 1)
                self.assertIn("ge-oauth-client", problems[0])

    def test_verify_required_secrets_checks_both_feedback_salt_and_oauth_client(self):
        from unittest.mock import patch

        def fake_gcloud(*args: str):
            if "--secret=sgb-agent-feedback-salt" in args:
                return True, "prod-real-salt-value"
            if "--secret=ge-oauth-client" in args:
                return False, ""
            return False, ""

        with patch.object(agent_deploy, "_gcloud", side_effect=fake_gcloud):
            problems = agent_deploy._verify_required_secrets(
                "ssg-prj-agents-prod",
                "prod",
                cfg={"user_authorization": True},
                env_vars={"SGB_FEEDBACK_SALT": "prod-real-salt-value"},
            )
        self.assertEqual(len(problems), 1)
        self.assertIn("Secret ge-oauth-client in ssg-prj-agent-apps-prod is missing, empty, or inaccessible", problems[0])

    def test_verify_required_secrets_detects_salt_drift_between_env_and_secret_manager(self):
        from unittest.mock import patch

        with patch.object(agent_deploy, "_gcloud", return_value=(True, "secret-manager-salt")):
            problems = agent_deploy._verify_required_secrets(
                "ssg-prj-agents-prod",
                "prod",
                cfg={"user_authorization": False},
                env_vars={"SGB_FEEDBACK_SALT": "stale-variable-group-salt"},
            )
        self.assertEqual(len(problems), 1)
        self.assertIn("has drifted from Secret Manager secret sgb-agent-feedback-salt", problems[0])

    def test_preflight_injects_salt_from_secret_manager_and_checks_oauth(self):
        import io
        import os
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = root / "agents" / "sgb_deal_desk_agent"
            (agent_dir / "sgb_deal_desk_agent").mkdir(parents=True)
            (agent_dir / "agent.yaml").write_text(
                "name: sgb_deal_desk_agent\n"
                "display_name: sgb-deal-desk-agent\n"
                "description: Deal Desk Agent\n"
                "environments:\n"
                "  prod:\n"
                "    live:\n"
                '      engine: ""\n'
                "      region: europe-west1\n"
                "      protected: false\n"
                "      gateway_attached: true\n"
                "      user_authorization: true\n"
                "      listings: [prod]\n",
                encoding="utf-8",
            )
            env_file = agent_dir / "sgb_deal_desk_agent" / ".env.prod"
            env_file.write_text("GOOGLE_CLOUD_PROJECT=ssg-prj-agents-prod\nSGB_FEEDBACK_SALT=\n", encoding="utf-8")

            def fake_gcloud(*args: str):
                if "--secret=sgb-agent-feedback-salt" in args and "--project=ssg-prj-agents-prod" in args:
                    return True, "super-secret-prod-salt"
                if "--secret=ge-oauth-client" in args and "--project=ssg-prj-agent-apps-prod" in args:
                    return True, '{"web": {"client_id": "cid", "client_secret": "csec"}}'
                return False, ""

            buf = io.StringIO()
            with (
                patch.dict(os.environ, {"TF_BUILD": "True"}, clear=False),
                patch.object(agent_deploy, "ROOT", root),
                patch.object(agent_deploy, "AGENTS_DIR", root / "agents"),
                patch.object(agent_deploy, "_gcloud", side_effect=fake_gcloud),
                patch("sys.stdout", buf),
            ):
                rc = agent_deploy.main([
                    "--repo-root", str(root),
                    "preflight", "sgb_deal_desk_agent",
                    "--env", "prod",
                    "--slot", "live",
                    "--inject-env", str(env_file),
                    "--run",
                ])

            self.assertEqual(rc, 0, buf.getvalue())
            self.assertNotIn("super-secret-prod-salt", buf.getvalue())
            self.assertIn(
                "SGB_FEEDBACK_SALT=super-secret-prod-salt\n",
                env_file.read_text(encoding="utf-8"),
            )

    def test_deploy_agent_fails_before_engine_deploy_when_ge_oauth_client_is_inaccessible(self):
        import io
        import os
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = root / "agents" / "sgb_deal_desk_agent"
            pkg_dir = agent_dir / "sgb_deal_desk_agent"
            pkg_dir.mkdir(parents=True)
            (pkg_dir / "fast_api_app.py").write_text("app = None\n", encoding="utf-8")
            (agent_dir / ".env.example").write_text("GOOGLE_CLOUD_PROJECT=\nSGB_FEEDBACK_SALT=\n", encoding="utf-8")
            (pkg_dir / ".env.prod").write_text(
                "GOOGLE_CLOUD_PROJECT=ssg-prj-agents-prod\nSGB_FEEDBACK_SALT=real-prod-salt\n",
                encoding="utf-8",
            )
            (agent_dir / "agent.yaml").write_text(
                "name: sgb_deal_desk_agent\n"
                "display_name: sgb-deal-desk-agent\n"
                "description: Deal Desk Agent\n"
                "environments:\n"
                "  prod:\n"
                "    live:\n"
                '      engine: ""\n'
                "      region: europe-west1\n"
                "      protected: false\n"
                "      gateway_attached: true\n"
                "      user_authorization: true\n"
                "      listings: [prod]\n",
                encoding="utf-8",
            )

            def fake_gcloud(*args: str):
                if "--secret=sgb-agent-feedback-salt" in args:
                    return True, "real-prod-salt"
                if "--secret=ge-oauth-client" in args:
                    return False, ""
                return False, ""

            buf = io.StringIO()
            with (
                patch.dict(os.environ, {"TF_BUILD": "True"}, clear=False),
                patch.object(agent_deploy, "ROOT", root),
                patch.object(agent_deploy, "AGENTS_DIR", root / "agents"),
                patch.object(agent_deploy, "_load_engine_state", return_value=""),
                patch.object(agent_deploy, "_gcloud", side_effect=fake_gcloud),
                patch.object(agent_deploy, "_deploy_with_agents_cli", return_value=0) as mock_deploy_cli,
                patch("sys.stdout", buf),
            ):
                rc = agent_deploy.deploy_agent("sgb_deal_desk_agent", "prod", "live", True)

            self.assertEqual(rc, 1)
            mock_deploy_cli.assert_not_called()
            self.assertIn("Secret ge-oauth-client in ssg-prj-agent-apps-prod is missing, empty, or inaccessible", buf.getvalue())


class SetListingStarterPromptsAndPlaceholderTests(unittest.TestCase):
    def test_noop_when_both_none(self):
        with unittest.mock.patch.object(agent_deploy, "_ge_api") as mock_ge_api:
            agent_deploy._set_listing_starter_prompts_and_placeholder(
                {"location": "europe-west1", "project": "test-prj"},
                "projects/123/locations/global/collections/default_collection/engines/test/assistants/default_assistant/agents/456",
                None,
                None,
            )
            mock_ge_api.assert_not_called()

    def test_placeholder_only(self):
        app = {"location": "europe-west1", "project": "test-prj"}
        listing = "projects/123/locations/global/collections/default_collection/engines/test/assistants/default_assistant/agents/456"
        with unittest.mock.patch.object(agent_deploy, "_ge_api") as mock_ge_api:
            agent_deploy._set_listing_starter_prompts_and_placeholder(
                app,
                listing,
                "Ask a question...",
                None,
            )
            mock_ge_api.assert_called_once_with(
                "PATCH",
                f"{listing}?updateMask=customPlaceholderText",
                app,
                {"customPlaceholderText": "Ask a question..."},
            )

    def test_starter_prompts_only(self):
        app = {"location": "europe-west1", "project": "test-prj"}
        listing = "projects/123/locations/global/collections/default_collection/engines/test/assistants/default_assistant/agents/456"
        with unittest.mock.patch.object(agent_deploy, "_ge_api") as mock_ge_api:
            agent_deploy._set_listing_starter_prompts_and_placeholder(
                app,
                listing,
                None,
                ["Prompt 1", "Prompt 2"],
            )
            mock_ge_api.assert_called_once_with(
                "PATCH",
                f"{listing}?updateMask=starterPrompts",
                app,
                {"starterPrompts": [{"text": "Prompt 1"}, {"text": "Prompt 2"}]},
            )

    def test_both_placeholder_and_starter_prompts(self):
        app = {"location": "europe-west1", "project": "test-prj"}
        listing = "projects/123/locations/global/collections/default_collection/engines/test/assistants/default_assistant/agents/456"
        with unittest.mock.patch.object(agent_deploy, "_ge_api") as mock_ge_api:
            agent_deploy._set_listing_starter_prompts_and_placeholder(
                app,
                listing,
                "Ask a question...",
                ["Prompt 1"],
            )
            mock_ge_api.assert_called_once_with(
                "PATCH",
                f"{listing}?updateMask=customPlaceholderText,starterPrompts",
                app,
                {
                    "customPlaceholderText": "Ask a question...",
                    "starterPrompts": [{"text": "Prompt 1"}],
                },
            )


class AgentCheckStarterPromptsAndLayoutTests(unittest.TestCase):
    BASE_MANIFEST = {
        "schema_version": 2,
        "template_version": "1.0.0",
        "name": "my_agent",
        "display_name": "my-agent",
        "description": "My test agent",
        "owner": "Test Owner",
        "business_units": ["Test BU"],
        "tools": {"own": [], "mcp": [], "google": [], "apis": [], "agents": []},
        "egress_hostnames": [],
    }

    def test_required_paths_retires_okf_and_makes_fact_sheet_optional(self):
        paths = agent_check._required_paths("my_agent")
        self.assertNotIn("fact_sheet.yaml", paths)
        for p in paths:
            self.assertFalse(p.startswith(".okf"), f"Found retired .okf path: {p}")

    def test_check_layout_missing_fact_sheet_is_not_error(self):
        import io
        import tempfile
        from contextlib import redirect_stdout

        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "demo_agent"
            agent_dir.mkdir()
            for p in agent_check._required_paths("demo_agent"):
                target = agent_dir / p.rstrip("/")
                if p.endswith("/"):
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text("dummy")
            (agent_dir / "tests" / "test_dummy.py").write_text("def test_ok(): pass\n")
            (agent_dir / "tests" / "eval" / "test.evalset.json").write_text("{}")
            buf = io.StringIO()
            with redirect_stdout(buf):
                problems = agent_check._check_layout(agent_dir)
            self.assertEqual(problems, [])
            output = buf.getvalue()
            self.assertIn("missing fact_sheet.yaml (optional until per-agent PRs land)", output)

    def test_valid_starter_prompts_and_placeholder_text(self):
        manifest = {
            **self.BASE_MANIFEST,
            "placeholder_text": "Ask me anything...",
            "starter_prompts": ["What is the order status?", "Help me check contracts"],
        }
        with unittest.mock.patch.object(agent_check, "read_manifest", return_value=manifest):
            problems, _ = agent_check._check_manifest(Path("/tmp/my_agent"))
        self.assertFalse(any("starter_prompts" in p or "placeholder_text" in p for p in problems), problems)

    def test_invalid_placeholder_text_rejected(self):
        manifest = {**self.BASE_MANIFEST, "placeholder_text": ""}
        with unittest.mock.patch.object(agent_check, "read_manifest", return_value=manifest):
            problems, _ = agent_check._check_manifest(Path("/tmp/my_agent"))
        self.assertTrue(any("placeholder_text must be a non-empty string" in p for p in problems), problems)

    def test_empty_or_non_string_starter_prompts_rejected(self):
        for invalid_sp in [[], ["ok", ""], [123]]:
            manifest = {**self.BASE_MANIFEST, "starter_prompts": invalid_sp}
            with unittest.mock.patch.object(agent_check, "read_manifest", return_value=manifest):
                problems, _ = agent_check._check_manifest(Path("/tmp/my_agent"))
            self.assertTrue(
                any("starter_prompts must be a non-empty list of non-empty strings" in p for p in problems),
                f"Expected error for {invalid_sp}, got {problems}",
            )

    def test_starter_prompts_limit_enforced(self):
        manifest = {
            **self.BASE_MANIFEST,
            "starter_prompts": ["p1", "p2", "p3", "p4", "p5", "p6"],
        }
        with unittest.mock.patch.object(agent_check, "read_manifest", return_value=manifest):
            problems, _ = agent_check._check_manifest(Path("/tmp/my_agent"))
        self.assertTrue(
            any("starter_prompts has 6 prompts; Gemini Enterprise limit is at most 5" in p for p in problems),
            problems,
        )


class PublishListingTextOrderTests(unittest.TestCase):
    """The placeholder and starter prompts are cosmetic: they run after the listing is shared and never block access."""

    MANIFEST = {
        "description": "Demo agent.",
        "placeholder_text": "Ask me anything",
        "starter_prompts": ["One", "Two"],
        "environments": {
            "dev": {
                "primary": {
                    "engine": "123",
                    "region": "europe-west1",
                    "listings": ["dev"],
                    "listing_users": ["a.user@example.com"],
                }
            }
        },
    }

    def _publish(self, text_error=None, share_error=None):
        calls = []

        def share(*_args):
            calls.append("share")
            if share_error:
                raise share_error

        def text(*_args):
            calls.append("text")
            if text_error:
                raise text_error

        with tempfile.TemporaryDirectory() as tmp:
            agents_dir = Path(tmp)
            (agents_dir / "demo_agent").mkdir()
            (agents_dir / "demo_agent" / "agent.yaml").write_text("name: demo_agent\n")
            with mock.patch.object(agent_deploy, "AGENTS_DIR", agents_dir), \
                    mock.patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    mock.patch.object(agent_deploy, "read_manifest", return_value=self.MANIFEST), \
                    mock.patch.object(agent_deploy.shutil, "which", return_value="uvx"), \
                    mock.patch.object(agent_deploy.subprocess, "run", return_value=mock.Mock(returncode=0)), \
                    mock.patch.object(agent_deploy, "_find_listing", return_value="listing/1"), \
                    mock.patch.object(agent_deploy, "_share_listing", side_effect=share), \
                    mock.patch.object(agent_deploy, "_set_listing_starter_prompts_and_placeholder", side_effect=text), \
                    mock.patch.object(agent_deploy, "_sync_agent_registry"):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = agent_deploy.publish_agent("demo_agent", "dev", "primary", run=True)
        return code, calls, buf.getvalue()

    def test_listing_text_is_set_after_sharing(self):
        code, calls, _ = self._publish()
        self.assertEqual(code, 0)
        self.assertEqual(calls, ["share", "text"])

    def test_listing_text_failure_is_a_warning_and_access_is_already_granted(self):
        code, calls, out = self._publish(text_error=RuntimeError("PATCH failed: 400"))
        self.assertEqual(code, 0)
        self.assertEqual(calls, ["share", "text"])
        self.assertIn("Warning: could not set the listing placeholder or starter prompts", out)

    def test_share_failure_still_fails_the_publish_and_skips_listing_text(self):
        code, calls, _ = self._publish(share_error=RuntimeError("setIamPolicy failed"))
        self.assertEqual(code, 1)
        self.assertEqual(calls, ["share"])


if __name__ == "__main__":
    unittest.main()
