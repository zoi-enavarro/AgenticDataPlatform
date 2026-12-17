"""Unit tests for A2A agents (environments.<env>.<slot>.a2a: true) in agents/scripts/agent_deploy.py and agent_check.py."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "agents" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import agent_check  # noqa: E402
import agent_deploy  # noqa: E402

NAME = "demo_agent"
ENGINE = "1234567890"
RPC_URL = (
    "https://europe-west1-aiplatform.googleapis.com/reasoningEngines/v1/"
    f"projects/203848094741/locations/europe-west1/reasoningEngines/{ENGINE}/api/a2a/{NAME}"
)
CARD_URL = f"{RPC_URL}/.well-known/agent-card.json"
A2UI = "https://a2ui.org/a2a-extension/a2ui/v0.9"
CARD = {
    "name": "Demo Agent",
    "description": "Demo.",
    "url": RPC_URL,
    "protocolVersion": "0.3.0",
    "version": "1.0.0",
    "capabilities": {"streaming": True, "extensions": [{"uri": A2UI}]},
    "defaultInputModes": ["text/plain"],
    "defaultOutputModes": ["text/plain", "application/json+a2ui"],
    "skills": [{"id": "demo", "name": "Demo", "description": "Demo.", "tags": []}],
}


def _slot(**extra) -> dict:
    return {
        "engine": ENGINE,
        "region": "europe-west1",
        "protected": False,
        "gateway_attached": False,
        "listings": ["dev"],
        "listing_users": ["a.user@sgb-smit.group"],
        "user_authorization": True,
        **extra,
    }


class A2aUrlTests(unittest.TestCase):
    def test_card_url_is_the_engine_passthrough_under_a2a_name(self):
        self.assertEqual(agent_deploy._a2a_card_url(NAME, "ssg-prj-agents-dev", "europe-west1", ENGINE), CARD_URL)

    def test_rpc_url_accepts_a_full_engine_resource(self):
        full = f"projects/ssg-prj-agents-dev/locations/europe-west1/reasoningEngines/{ENGINE}"
        self.assertEqual(agent_deploy._a2a_rpc_url(NAME, "ssg-prj-agents-dev", "europe-west1", full), RPC_URL)

    def test_is_a2a_defaults_to_false(self):
        self.assertFalse(agent_deploy._is_a2a(_slot()))
        self.assertFalse(agent_deploy._is_a2a(None))
        self.assertFalse(agent_deploy._is_a2a(_slot(a2a="true")))
        self.assertTrue(agent_deploy._is_a2a(_slot(a2a=True)))


class AuthorizationIdTests(unittest.TestCase):
    def test_a2a_gets_its_own_id_per_environment(self):
        self.assertEqual(agent_deploy.ge_authorization_id(NAME, env="dev", a2a=True), "sgb-ge-user-auth-demo-agent-a2a")
        self.assertEqual(agent_deploy.ge_authorization_id(NAME, env="prod", a2a=True), "sgb-ge-user-auth-demo-agent-a2a-prod")
        self.assertEqual(agent_deploy.ge_authorization_id(NAME, env="dev"), "sgb-ge-user-auth-demo-agent")

    def test_legacy_id_is_never_used_for_a2a(self):
        self.assertEqual(agent_deploy.ge_authorization_id("sgb_contract_agent"), "sgb-ge-user-auth")
        self.assertEqual(agent_deploy.ge_authorization_id("sgb_contract_agent", a2a=True), "sgb-ge-user-auth-sgb-contract-agent-a2a")

    def test_long_a2a_ids_stay_within_the_limit(self):
        auth_id = agent_deploy.ge_authorization_id("sgb_" + "a" * 80, env="prod", a2a=True)
        self.assertLessEqual(len(auth_id), 63)
        self.assertTrue(auth_id.endswith("-a2a-prod"))


class AgentsCliManifestTests(unittest.TestCase):
    MANIFEST = {"name": NAME, "display_name": "Demo Agent"}

    def _manifest_text(self, **kwargs) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "agents-cli-manifest.yaml"
            agent_deploy._write_agents_cli_manifest(path, self.MANIFEST, "europe-west1", **kwargs)
            return path.read_text(encoding="utf-8")

    def test_adk_agents_keep_is_a2a_false(self):
        self.assertIn("  is_a2a: false\n", self._manifest_text())

    def test_a2a_agents_set_is_a2a_true(self):
        self.assertIn("  is_a2a: true\n", self._manifest_text(a2a=True))


class AgentCardTests(unittest.TestCase):
    def test_a_card_for_this_engine_passes(self):
        self.assertEqual(agent_deploy._a2a_card_problems(CARD, ENGINE), [])

    def test_a_localhost_card_is_refused(self):
        problems = agent_deploy._a2a_card_problems({**CARD, "url": "http://0.0.0.0:8000/a2a/demo_agent"}, ENGINE)
        self.assertEqual(len(problems), 1)
        self.assertIn("does not point at engine", problems[0])

    def test_a_card_for_another_engine_is_refused(self):
        problems = agent_deploy._a2a_card_problems({**CARD, "url": RPC_URL.replace(ENGINE, "999")}, ENGINE)
        self.assertTrue(any("does not point at engine" in p for p in problems), problems)

    def test_missing_a2a_0_3_fields_are_reported(self):
        problems = agent_deploy._a2a_card_problems({"name": "x"}, ENGINE)
        for field in ("url", "protocolVersion", "skills"):
            self.assertTrue(any(f"'{field}'" in p for p in problems), problems)
        self.assertEqual(agent_deploy._a2a_card_problems({}, ENGINE), ["the agent card is empty"])

    def test_a_card_on_another_host_is_refused(self):
        # The smoke test posts to the card url with the pipeline's token, so only the engine's own host is accepted.
        for url in (RPC_URL.replace("europe-west1-aiplatform.googleapis.com", "evil.example"),
                    RPC_URL.replace("https://", "http://"),
                    "https://evil.example/x" + RPC_URL[len("https://europe-west1-aiplatform.googleapis.com"):]):
            problems = agent_deploy._a2a_card_problems({**CARD, "url": url}, ENGINE, "europe-west1")
            self.assertTrue(any("does not point at engine" in p for p in problems), url)

    def test_a_card_with_the_project_id_instead_of_the_number_passes(self):
        url = RPC_URL.replace("projects/203848094741", "projects/ssg-prj-agents-dev")
        self.assertEqual(agent_deploy._a2a_card_problems({**CARD, "url": url}, ENGINE, "europe-west1"), [])

    def test_extensions_are_listed(self):
        self.assertEqual(agent_deploy._a2a_extensions(CARD), [A2UI])


class FindListingTests(unittest.TestCase):
    APP = agent_deploy.GE_APPS["dev"]
    RESOURCE = f"projects/ssg-prj-agents-dev/locations/europe-west1/reasoningEngines/{ENGINE}"

    def _find(self, agents):
        with mock.patch.object(agent_deploy, "_ge_api", return_value={"agents": agents}):
            return agent_deploy._find_listing(self.APP, self.RESOURCE)

    def test_finds_an_a2a_listing_by_its_card_url(self):
        listing = {"name": "agents/a2a", "a2aAgentDefinition": {"jsonAgentCard": json.dumps(CARD)}}
        self.assertEqual(self._find([listing]), "agents/a2a")

    def test_finds_an_a2a_listing_by_a_supported_interface_url(self):
        card = {**CARD, "url": "", "supportedInterfaces": [{"protocolBinding": "JSONRPC", "url": RPC_URL}]}
        listing = {"name": "agents/a2a", "a2aAgentDefinition": {"jsonAgentCard": json.dumps(card)}}
        self.assertEqual(self._find([listing]), "agents/a2a")

    def test_still_finds_an_adk_listing(self):
        listing = {
            "name": "agents/adk",
            "adkAgentDefinition": {"provisionedReasoningEngine": {"reasoningEngine": self.RESOURCE}},
        }
        self.assertEqual(self._find([listing]), "agents/adk")

    def test_kind_limits_the_match(self):
        adk = {"name": "agents/adk", "adkAgentDefinition": {"provisionedReasoningEngine": {"reasoningEngine": self.RESOURCE}}}
        a2a = {"name": "agents/a2a", "a2aAgentDefinition": {"jsonAgentCard": json.dumps(CARD)}}
        with mock.patch.object(agent_deploy, "_ge_api", return_value={"agents": [adk, a2a]}):
            self.assertEqual(agent_deploy._find_listing(self.APP, self.RESOURCE, kind="a2a"), "agents/a2a")
            self.assertEqual(agent_deploy._find_listing(self.APP, self.RESOURCE, kind="adk"), "agents/adk")
            self.assertEqual(agent_deploy._find_listing(self.APP, self.RESOURCE), "agents/adk")

    def test_ignores_listings_of_other_engines_and_broken_cards(self):
        other = {"name": "agents/other", "a2aAgentDefinition": {"jsonAgentCard": json.dumps({**CARD, "url": RPC_URL.replace(ENGINE, "999")})}}
        broken = {"name": "agents/broken", "a2aAgentDefinition": {"jsonAgentCard": "{not json"}}
        self.assertIsNone(self._find([other, broken]))


class ListingAuthorizationTests(unittest.TestCase):
    def _body(self, **kwargs):
        with mock.patch.object(agent_deploy, "_ge_api") as api:
            agent_deploy._set_listing_agent_authorization({}, "agents/1", "auth/x", **kwargs)
        return api.call_args.args[3]

    def test_adk_listing_binds_agent_and_tool_authorization(self):
        self.assertEqual(
            self._body(),
            {"authorizationConfig": {"agentAuthorization": "auth/x", "toolAuthorizations": ["auth/x"]}},
        )

    def test_a2a_listing_binds_only_the_agent_authorization(self):
        self.assertEqual(self._body(a2a=True), {"authorizationConfig": {"agentAuthorization": "auth/x"}})


class PublishTests(unittest.TestCase):
    def _publish(self, cfg, card=CARD, card_error=None, listings=None):
        manifest = {"description": "Demo agent.", "environments": {"dev": {"live": cfg}}}
        listings = {"a2a": "agents/1", "adk": "agents/1"} if listings is None else listings
        self.ge_calls = []

        def ge_api(method, path, *_args):
            self.ge_calls.append((method, path))
            return {}
        with tempfile.TemporaryDirectory() as tmp:
            agents_dir = Path(tmp)
            (agents_dir / NAME).mkdir()
            (agents_dir / NAME / "agent.yaml").write_text(f"name: {NAME}\n")
            with mock.patch.object(agent_deploy, "AGENTS_DIR", agents_dir), \
                    mock.patch.object(agent_deploy, "ROOT", agents_dir), \
                    mock.patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    mock.patch.object(agent_deploy, "read_manifest", return_value=manifest), \
                    mock.patch.object(agent_deploy.shutil, "which", return_value="uvx"), \
                    mock.patch.object(agent_deploy.subprocess, "run", return_value=mock.Mock(returncode=0)) as run, \
                    mock.patch.object(agent_deploy, "_fetch_agent_card", return_value=card, side_effect=card_error) as fetch, \
                    mock.patch.object(agent_deploy, "_ge_api", side_effect=ge_api), \
                    mock.patch.object(agent_deploy, "_find_listing",
                                      side_effect=lambda _app, _engine, kind=None: listings.get(kind)), \
                    mock.patch.object(agent_deploy, "_set_listing_agent_authorization") as bind, \
                    mock.patch.object(agent_deploy, "_share_listing") as share, \
                    mock.patch.object(agent_deploy, "_set_listing_starter_prompts_and_placeholder"), \
                    mock.patch.object(agent_deploy, "_sync_agent_registry") as registry:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = agent_deploy.publish_agent(NAME, "dev", "live", run=True)
        return code, run, fetch, bind, share, registry, buf.getvalue()

    def test_a2a_slot_registers_from_the_agent_card(self):
        code, run, fetch, bind, share, registry, out = self._publish(_slot(a2a=True))
        self.assertEqual(code, 0, out)
        fetch.assert_called_once_with(CARD_URL, "ssg-prj-agents-dev")
        command = run.call_args.args[0]
        self.assertIn("a2a", command[command.index("--registration-type") + 1])
        self.assertEqual(command[command.index("--agent-card-url") + 1], CARD_URL)
        self.assertEqual(command[command.index("--deployment-target") + 1], "agent_runtime")
        self.assertNotIn("--agent-runtime-id", command)
        self.assertIn("--authorization-id", command)
        self.assertTrue(bind.call_args.kwargs["a2a"])
        share.assert_called_once()
        registry.assert_called_once()
        self.assertIn(A2UI, out)

    def test_switching_to_a2a_keeps_the_engines_adk_listing_and_reports_it(self):
        code, run, _, bind, _, _, out = self._publish(_slot(a2a=True), listings={"adk": "agents/old-adk", "a2a": "agents/new"})
        self.assertEqual(code, 0, out)
        self.assertFalse([c for c in self.ge_calls if c[0] == "DELETE"])
        self.assertIn("still has the ADK listing agents/old-adk", out)
        self.assertEqual(bind.call_args.args[1], "agents/new")

    def test_a2a_slot_uses_its_own_authorization(self):
        code, run, _, bind, _, _, out = self._publish(_slot(a2a=True))
        self.assertEqual(code, 0, out)
        command = run.call_args.args[0]
        auth = command[command.index("--authorization-id") + 1]
        self.assertTrue(auth.endswith("/authorizations/sgb-ge-user-auth-demo-agent-a2a"), auth)
        self.assertEqual(bind.call_args.args[2], auth)

    def test_adk_publish_never_deletes_a_listing(self):
        code, _, _, _, _, _, out = self._publish(_slot(), listings={"adk": "agents/adk", "a2a": "agents/a2a"})
        self.assertEqual(code, 0, out)
        self.assertFalse([c for c in self.ge_calls if c[0] == "DELETE"])

    def test_a2a_card_that_points_elsewhere_stops_before_registration(self):
        code, run, _, bind, share, _, out = self._publish(_slot(a2a=True), card={**CARD, "url": "http://0.0.0.0:8000/a2a/demo_agent"})
        self.assertEqual(code, 1)
        self.assertIn("Not published", out)
        self.assertFalse([c for c in run.call_args_list if "publish" in c.args[0]])
        bind.assert_not_called()
        share.assert_not_called()

    def test_unreadable_a2a_card_stops_before_registration(self):
        code, run, _, _, _, _, out = self._publish(_slot(a2a=True), card_error=RuntimeError("GET failed: 404"))
        self.assertEqual(code, 1)
        self.assertIn("could not read the agent card", out)
        self.assertFalse([c for c in run.call_args_list if "publish" in c.args[0]])

    def test_a2a_needs_user_authorization(self):
        code, run, fetch, _, _, _, out = self._publish(_slot(a2a=True, user_authorization=False))
        self.assertEqual(code, 1)
        self.assertIn("user_authorization: true", out)
        fetch.assert_not_called()

    def test_adk_slot_is_unchanged(self):
        code, run, fetch, bind, _, _, out = self._publish(_slot())
        self.assertEqual(code, 0, out)
        fetch.assert_not_called()
        command = run.call_args.args[0]
        self.assertTrue(command[command.index("--authorization-id") + 1].endswith("/authorizations/sgb-ge-user-auth-demo-agent"))
        self.assertEqual(
            command[command.index("publish"):command.index("--gemini-enterprise-app-id")],
            ["publish", "gemini-enterprise", "--registration-type", "adk", "--project-id", "ssg-prj-agents-dev",
             "--agent-runtime-id", f"projects/ssg-prj-agents-dev/locations/europe-west1/reasoningEngines/{ENGINE}"],
        )
        self.assertNotIn("--agent-card-url", command)
        self.assertFalse(bind.call_args.kwargs["a2a"])


class AgentRegistryTests(unittest.TestCase):
    def _entries(self, cfg):
        with mock.patch.object(agent_deploy, "_agent_env_vars", return_value={}):
            return agent_deploy._agent_registry_services_for_manifest(
                NAME, {"description": "Demo.", "version": "1.0.0"}, "dev", "live", cfg
            )

    def test_a2a_entries_point_at_the_a2a_endpoint(self):
        card_entry, catalog_entry = self._entries(_slot(a2a=True))
        content = card_entry["payload"]["agentSpec"]["content"]
        self.assertEqual(content["url"], RPC_URL)
        self.assertEqual(content["skills"][0]["tags"], ["a2a", "dev", "live"])
        self.assertEqual(catalog_entry["payload"]["interfaces"], [{"protocolBinding": "JSONRPC", "url": RPC_URL}])

    def test_adk_entries_keep_the_query_endpoint(self):
        card_entry, catalog_entry = self._entries(_slot())
        self.assertTrue(card_entry["payload"]["agentSpec"]["content"]["url"].endswith(f"/reasoningEngines/{ENGINE}:query"))
        self.assertEqual(catalog_entry["payload"]["interfaces"][0]["protocolBinding"], "HTTP_JSON")

    def test_registry_lookup_matches_an_a2a_service_url(self):
        services = {"services": [{"name": "services/demo", "interfaces": [{"url": RPC_URL}]}]}
        with mock.patch.object(agent_deploy, "_agent_registry_api", side_effect=[{"agents": []}, services]):
            self.assertEqual(agent_deploy._find_in_agent_registry("ssg-prj-agents-dev", "europe-west1", ENGINE), "services/demo")


class SmokeTests(unittest.TestCase):
    class _Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def _smoke(self, reply: dict, card=CARD):
        manifest = {"environments": {"dev": {"live": _slot(a2a=True)}}}
        with tempfile.TemporaryDirectory() as tmp:
            agents_dir = Path(tmp)
            (agents_dir / NAME).mkdir()
            (agents_dir / NAME / "agent.yaml").write_text(f"name: {NAME}\n")
            with mock.patch.object(agent_deploy, "AGENTS_DIR", agents_dir), \
                    mock.patch.object(agent_deploy, "read_manifest", return_value=manifest), \
                    mock.patch.object(agent_deploy, "_fetch_agent_card", return_value=card), \
                    mock.patch.object(agent_deploy, "_access_token", return_value=(True, "token")), \
                    mock.patch.object(agent_deploy.urllib.request, "urlopen",
                                      return_value=self._Response(json.dumps(reply).encode())) as urlopen:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = agent_deploy.smoke_agent(NAME, "dev", "live")
        return code, urlopen, buf.getvalue()

    def test_a2a_smoke_sends_message_send_to_the_card_url(self):
        code, urlopen, out = self._smoke({"jsonrpc": "2.0", "id": "1", "result": {"kind": "task"}})
        self.assertEqual(code, 0, out)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, RPC_URL)
        self.assertEqual(json.loads(request.data)["method"], "message/send")

    def test_a2a_smoke_fails_on_a_json_rpc_error(self):
        code, _, out = self._smoke({"jsonrpc": "2.0", "id": "1", "error": {"code": -32601, "message": "not found"}})
        self.assertEqual(code, 1)
        self.assertIn("no JSON-RPC result", out)

    def test_a2a_smoke_fails_on_a_failed_task(self):
        code, _, out = self._smoke({"jsonrpc": "2.0", "id": "1", "result": {"kind": "task", "status": {"state": "failed"}}})
        self.assertEqual(code, 1)
        self.assertIn("state 'failed'", out)

    def test_a2a_smoke_passes_on_a_completed_task(self):
        code, _, out = self._smoke({"jsonrpc": "2.0", "id": "1", "result": {"kind": "task", "status": {"state": "completed"}}})
        self.assertEqual(code, 0, out)

    def test_a2a_smoke_fails_when_the_card_points_elsewhere(self):
        code, urlopen, _ = self._smoke({"result": {}}, card={**CARD, "url": "http://0.0.0.0:8000/a2a/demo_agent"})
        self.assertEqual(code, 1)
        urlopen.assert_not_called()


class StageTests(unittest.TestCase):
    def test_a2a_slot_keeps_the_adk_auth_id_in_the_engine_env(self):
        # AUTH_ID is what the ADK path's tools read; the A2A path takes the user's token from the request header.
        # Keeping it means an ADK listing that still exists during a switch keeps working.
        manifest = {"name": NAME, "display_name": "Demo Agent"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent_dir = root / NAME
            (agent_dir / NAME).mkdir(parents=True)
            (agent_dir / "pyproject.toml").write_text("[project]\nname='x'\n")
            env_file = agent_dir / NAME / ".env.dev"
            env_file.write_text("AUTH_ID=stale\nFOO=bar\n")
            for a2a in (False, True):
                staging = root / f"stage-{a2a}"
                with mock.patch.object(agent_deploy, "ROOT", root):
                    agent_deploy._stage_for_agents_cli(agent_dir, manifest, "ssg-prj-agents-dev", _slot(a2a=a2a), env_file, staging)
                env = (staging / ".env").read_text()
                self.assertIn("AUTH_ID=sgb-ge-user-auth-demo-agent\n", env)
                self.assertNotIn("stale", env)
                self.assertIn(f"is_a2a: {'true' if a2a else 'false'}", (staging / "agents-cli-manifest.yaml").read_text())


class RetireTests(unittest.TestCase):
    def test_retire_deletes_both_listings_of_a_switched_engine(self):
        resource = f"projects/ssg-prj-agents-dev/locations/europe-west1/reasoningEngines/{ENGINE}"
        adk = {"name": "agents/adk", "adkAgentDefinition": {"provisionedReasoningEngine": {"reasoningEngine": resource}}}
        a2a = {"name": "agents/a2a", "a2aAgentDefinition": {"jsonAgentCard": json.dumps(CARD)}}
        other = {"name": "agents/other", "adkAgentDefinition": {"provisionedReasoningEngine": {"reasoningEngine": resource.replace(ENGINE, "999")}}}
        calls = []

        def ge_api(method, path, *_args):
            calls.append((method, path))
            return {"agents": [adk, a2a, other]} if method == "GET" else {}

        with tempfile.TemporaryDirectory() as tmp,                 mock.patch.object(agent_deploy, "AGENTS_DIR", Path(tmp)),                 mock.patch.object(agent_deploy, "_pipeline_only", return_value=True),                 mock.patch.object(agent_deploy, "_ge_api", side_effect=ge_api),                 mock.patch.object(agent_deploy, "_vertex_delete", return_value={}),                 mock.patch.object(agent_deploy, "_agent_registry_api", return_value={}),                 mock.patch.object(agent_deploy, "_agent_terraform", return_value=0),                 mock.patch.object(agent_deploy, "_gcloud", return_value=(True, "")):
            with contextlib.redirect_stdout(io.StringIO()):
                code = agent_deploy.retire_agent(NAME, "dev", "live", engine_id=ENGINE, run=True)
        self.assertEqual(code, 0)
        deleted = [p for m, p in calls if m == "DELETE"]
        self.assertEqual(deleted, ["agents/adk", "agents/a2a"])


class DeployTests(unittest.TestCase):
    def test_legacy_agents_cannot_be_a2a(self):
        manifest = {"name": NAME, "display_name": "Demo Agent", "description": "Demo.",
                    "environments": {"dev": {"live": _slot(a2a=True)}}}
        with tempfile.TemporaryDirectory() as tmp:
            agents_dir = Path(tmp)
            (agents_dir / NAME / NAME).mkdir(parents=True)
            (agents_dir / NAME / "agent.yaml").write_text(f"name: {NAME}\n")
            (agents_dir / NAME / NAME / ".env.dev").write_text("GOOGLE_CLOUD_PROJECT=ssg-prj-agents-dev\n")
            with mock.patch.object(agent_deploy, "AGENTS_DIR", agents_dir), \
                    mock.patch.object(agent_deploy, "_pipeline_only", return_value=True), \
                    mock.patch.object(agent_deploy, "_in_pipeline", return_value=False), \
                    mock.patch.object(agent_deploy, "read_manifest", return_value=manifest):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = agent_deploy.deploy_agent(NAME, "dev", "live", run=False)
        self.assertEqual(code, 1)
        self.assertIn("A2A agents need the container server", buf.getvalue())


class CheckEnvironmentsTests(unittest.TestCase):
    def _problems(self, **extra):
        return agent_check._check_environments({"dev": {"live": _slot(**extra)}, "prod": {}})

    def test_a2a_is_optional(self):
        self.assertIn("a2a", agent_check.OPTIONAL_SLOT_KEYS)
        self.assertEqual(self._problems(), [])

    def test_a2a_true_with_user_authorization_passes(self):
        self.assertEqual(self._problems(a2a=True), [])
        self.assertEqual(self._problems(a2a=False), [])

    def test_a2a_must_be_a_bool(self):
        self.assertEqual(self._problems(a2a="yes"), ["environments.dev.live.a2a must be true or false"])

    def test_a2a_needs_user_authorization(self):
        problems = self._problems(a2a=True, user_authorization=False)
        self.assertEqual(len(problems), 1)
        self.assertIn("a2a needs user_authorization: true", problems[0])


if __name__ == "__main__":
    unittest.main()
