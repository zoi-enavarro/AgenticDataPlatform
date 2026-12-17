"""Unit tests for monitor/scripts/platform_probe.py (scheduled agent and MCP check, AB#55099)."""

from __future__ import annotations

import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "monitor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import platform_probe as pp  # noqa: E402

AUTH_TEXT = ("Authorization required: Please click **Authorize** (or **Autorisieren**) in Gemini Enterprise "
             "to grant OAuth access before using this agent.")


def sse(*events: dict) -> str:
    return "\n".join(f"data: {json.dumps(e)}" for e in events)


def answer(text: str) -> str:
    return sse({"content": {"role": "model", "parts": [{"text": text}]}})


class FakeClock:
    def __init__(self, step: float = 1.0):
        self.t = 0.0
        self.step = step

    def __call__(self) -> float:
        self.t += self.step
        return self.t


class FakeHttp:
    """Answers by URL substring; records every call."""

    def __init__(self, routes: dict[str, object]):
        self.routes = routes
        self.calls: list[tuple[str, str, dict, bytes | None]] = []

    def __call__(self, method, url, headers=None, body=None, timeout=60):
        self.calls.append((method, url, headers or {}, body))
        for key, value in self.routes.items():
            if key in url:
                if isinstance(value, Exception):
                    raise value
                if callable(value):
                    return value(method, url, body)
                return value
        return 404, ""


def gcloud_ok(state: dict[str, str] | None = None, services: dict[str, dict] | None = None):
    state = state or {}
    services = services or {}

    def run(*args):
        if args[:2] == ("auth", "print-access-token"):
            return True, "access-token"
        if args[:2] == ("auth", "print-identity-token"):
            return True, "id-token"
        if args[:2] == ("storage", "cat"):
            name = args[2].split("/agent-engines/")[1].split("/")[0]
            return (True, json.dumps({"engine": state[name]})) if name in state else (False, "")
        if args[:3] == ("run", "services", "describe"):
            return (True, json.dumps(services[args[3]])) if args[3] in services else (False, "")
        return False, ""

    return run


def engine_routes(stream: object, create=(200, json.dumps({"output": {"id": "s1"}})), delete=(200, "{}")):
    def query(method, url, body):
        payload = json.loads(body)
        return create if payload["class_method"] == "create_session" else delete

    return {":streamQuery": stream, ":query": query}


class ClassifyAgentTest(unittest.TestCase):
    def test_auth_required_answer_passes(self):
        r = pp.Probe.classify_agent("a", 200, answer(AUTH_TEXT), 2000, [])
        self.assertEqual(r.status, pp.PASS)

    def test_other_answer_fails_without_showing_the_text(self):
        r = pp.Probe.classify_agent("a", 200, answer("Here are the open orders: 4711"), 2000, [])
        self.assertEqual(r.status, pp.FAIL)
        self.assertIn("sign-in gate", r.reason)
        self.assertNotIn("4711", r.reason)

    def test_http_error_empty_and_stream_error_fail(self):
        self.assertEqual(pp.Probe.classify_agent("a", 500, "", 10, []).reason, "HTTP 500")
        self.assertEqual(pp.Probe.classify_agent("a", 200, "", 10, []).reason, "empty answer")
        r = pp.Probe.classify_agent("a", 200, sse({"error_code": "INTERNAL"}), 10, [])
        self.assertEqual(r.status, pp.FAIL)
        self.assertIn("INTERNAL", r.reason)

    def test_slow_is_a_remark(self):
        r = pp.Probe.classify_agent("a", 200, answer(AUTH_TEXT), 45_000, [])
        self.assertEqual(r.status, pp.REMARK)
        self.assertEqual(r.remarks, ["slow: 45 s"])

    def test_partial_and_thought_parts_are_ignored(self):
        raw = sse({"partial": True, "content": {"parts": [{"text": "x"}]}},
                  {"content": {"parts": [{"text": "thinking", "thought": True}, {"text": AUTH_TEXT}]}})
        self.assertEqual(pp.parse_stream(raw), (AUTH_TEXT, ""))


class CheckAgentTest(unittest.TestCase):
    def test_session_is_created_used_and_deleted(self):
        http = FakeHttp(engine_routes((200, answer(AUTH_TEXT))))
        probe = pp.Probe("prod", gcloud=gcloud_ok(), http=http, clock=FakeClock())
        r = probe.check_agent("a", "europe-west1", "123")
        self.assertEqual(r.status, pp.PASS)
        methods = [json.loads(c[3])["class_method"] for c in http.calls]
        self.assertEqual(methods, ["create_session", "async_stream_query", "delete_session"])
        stream_input = json.loads(http.calls[1][3])["input"]
        self.assertEqual(stream_input["session_id"], "s1")
        self.assertIn("/projects/ssg-prj-agents-prod/", http.calls[1][1])
        self.assertTrue(all(c[2]["Authorization"] == "Bearer access-token" for c in http.calls))

    def test_timeout_fails_and_still_deletes_the_session(self):
        http = FakeHttp(engine_routes(TimeoutError()))
        probe = pp.Probe("prod", gcloud=gcloud_ok(), http=http, clock=FakeClock())
        r = probe.check_agent("a", "europe-west1", "123")
        self.assertEqual(r.status, pp.FAIL)
        self.assertIn("120 s", r.reason)
        self.assertEqual(json.loads(http.calls[-1][3])["class_method"], "delete_session")

    def test_permission_denied_on_session_create_fails(self):
        http = FakeHttp(engine_routes((200, answer(AUTH_TEXT)), create=(403, "denied")))
        r = pp.Probe("prod", gcloud=gcloud_ok(), http=http).check_agent("a", "europe-west1", "123")
        self.assertEqual((r.status, r.reason), (pp.FAIL, "engine 123: HTTP 403"))

    def test_session_create_error_probes_without_session_as_remark(self):
        http = FakeHttp(engine_routes((200, answer(AUTH_TEXT)), create=(500, "")))
        r = pp.Probe("prod", gcloud=gcloud_ok(), http=http, clock=FakeClock()).check_agent("a", "europe-west1", "1")
        self.assertEqual(r.status, pp.REMARK)
        self.assertNotIn("session_id", json.loads(http.calls[1][3])["input"])

    def test_session_create_timeout_and_oserror_fail_without_crashing(self):
        for exc, expected in ((TimeoutError(), "create_session: timed out"),
                              (OSError("reset"), "create_session: connection error (OSError)")):
            http = FakeHttp({":query": exc})
            r = pp.Probe("prod", gcloud=gcloud_ok(), http=http).check_agent("a", "europe-west1", "123")
            self.assertEqual((r.status, r.reason), (pp.FAIL, expected))

    def test_a2a_agent_fetches_card_and_checks_auth_gate(self):
        card_url = (
            "https://europe-west1-aiplatform.googleapis.com/reasoningEngines/v1/projects/ssg-prj-agents-prod"
            "/locations/europe-west1/reasoningEngines/456/api/a2a/deal_desk/.well-known/agent-card.json"
        )
        rpc_url = (
            "https://europe-west1-aiplatform.googleapis.com/reasoningEngines/v1/projects/ssg-prj-agents-prod"
            "/locations/europe-west1/reasoningEngines/456/api/a2a/deal_desk/"
        )
        reply = {"jsonrpc": "2.0", "id": "1", "result": {"status": {
            "state": "completed", "message": {"role": "agent", "parts": [{"kind": "text", "text": AUTH_TEXT}]}
        }}}
        http = FakeHttp({
            "agent-card.json": (200, json.dumps({"name": "Deal Desk", "url": rpc_url})),
            rpc_url: (200, json.dumps(reply)),
        })
        probe = pp.Probe("prod", gcloud=gcloud_ok(), http=http, clock=FakeClock())
        r = probe.check_agent("deal_desk", "europe-west1", "456", a2a=True)
        self.assertEqual(r.status, pp.PASS)
        self.assertEqual([c[1] for c in http.calls], [card_url, rpc_url])
        self.assertEqual(json.loads(http.calls[1][3])["method"], "message/send")

    def test_a2a_agent_rejects_leaked_answer_and_bad_card_url(self):
        bad_card = FakeHttp({"agent-card.json": (200, json.dumps({"url": "https://other.example/a2a"}))})
        r = pp.Probe("prod", gcloud=gcloud_ok(), http=bad_card).check_agent("d", "europe-west1", "456", a2a=True)
        self.assertEqual((r.status, r.reason), (pp.FAIL, "agent card URL does not point at this engine"))

        rpc_url = "https://europe-west1-aiplatform.googleapis.com/reasoningEngines/v1/projects/ssg-prj-agents-prod/locations/europe-west1/reasoningEngines/456/api/a2a/d/"
        leaked = {"jsonrpc": "2.0", "id": "1", "result": {"artifacts": [{"parts": [{"text": "Secret price 999"}]}]}}
        r2 = pp.Probe.classify_a2a_agent("d", 200, json.dumps(leaked), 500, [])
        self.assertEqual(r2.status, pp.FAIL)
        self.assertIn("sign-in gate", r2.reason)
        self.assertNotIn("999", r2.reason)


class ClassifyMcpTest(unittest.TestCase):
    def tools(self, *names):
        return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"tools": [{"name": n} for n in names]}})

    def test_all_declared_tools_pass(self):
        r = pp.Probe.classify_mcp("m", 200, self.tools("a", "b"), ["a", "b"], 500)
        self.assertEqual(r.status, pp.PASS)

    def test_missing_tool_fails_and_extra_tool_is_a_remark(self):
        self.assertEqual(pp.Probe.classify_mcp("m", 200, self.tools("a"), ["a", "b"], 500).reason, "tools missing: b")
        r = pp.Probe.classify_mcp("m", 200, self.tools("a", "b", "c"), ["a", "b"], 500)
        self.assertEqual((r.status, r.remarks), (pp.REMARK, ["tools not in mcp.yaml: c"]))

    def test_sse_answer_is_parsed(self):
        body = "event: message\ndata: " + self.tools("a")
        self.assertEqual(pp.Probe.classify_mcp("m", 200, body, ["a"], 500).status, pp.PASS)

    def test_jsonrpc_error_fails(self):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": -32600}})
        self.assertEqual(pp.Probe.classify_mcp("m", 200, body, ["a"], 500).status, pp.FAIL)


READY = {"status": {"url": "https://svc-abc.a.run.app", "conditions": [{"type": "Ready", "status": "True"}]}}


class CheckMcpTest(unittest.TestCase):
    def test_healthy_service_never_calls_a_tool_or_healthz(self):
        http = FakeHttp({"/mcp": (200, json.dumps({"result": {"tools": [{"name": "t"}]}}))})
        probe = pp.Probe("prod", gcloud=gcloud_ok(services={"svc": READY}), http=http, clock=FakeClock(0.1))
        r = probe.check_mcp("svc", "europe-west1", ["t"])
        self.assertEqual(r.status, pp.PASS)
        self.assertEqual([c[1] for c in http.calls], ["https://svc-abc.a.run.app/mcp"])
        self.assertEqual(json.loads(http.calls[0][3])["method"], "tools/list")
        self.assertEqual(http.calls[0][2]["Authorization"], "Bearer id-token")

    def test_kill_switch_and_not_ready_fail(self):
        http = FakeHttp({"/mcp": (200, json.dumps({"result": {"tools": [{"name": "t"}]}}))})
        disabled = {**READY, "spec": {"template": {"spec": {"containers": [
            {"env": [{"name": "SGB_MCP_ENABLED_SVC", "value": "false"}]}]}}}}
        probe = pp.Probe("prod", gcloud=gcloud_ok(services={"svc": disabled}), http=http, clock=FakeClock(0.1))
        self.assertIn("kill switch", probe.check_mcp("svc", "europe-west1", ["t"]).reason)
        self.assertEqual(http.calls, [])
        not_ready = {"status": {"conditions": [{"type": "Ready", "status": "False", "reason": "RevisionFailed"}]}}
        probe = pp.Probe("prod", gcloud=gcloud_ok(services={"svc": not_ready}), http=http)
        self.assertEqual(probe.check_mcp("svc", "europe-west1", ["t"]).reason, "Cloud Run not ready (RevisionFailed)")

    def test_missing_service_fails(self):
        probe = pp.Probe("prod", gcloud=gcloud_ok(), http=FakeHttp({}))
        self.assertEqual(probe.check_mcp("svc", "europe-west1", ["t"]).reason, "Cloud Run service not found")

    def test_id_token_falls_back_to_iam_credentials_under_wif(self):
        def gcloud(*args):
            return (True, "access-token") if args[:2] == ("auth", "print-access-token") else (False, "")

        http = FakeHttp({"generateIdToken": (200, json.dumps({"token": "minted"}))})
        with patch.dict("os.environ", {"GCP_SERVICE_ACCOUNT": "sa-ado-probe-prod@p.iam.gserviceaccount.com"}):
            self.assertEqual(pp.Probe("prod", gcloud=gcloud, http=http).id_token("https://x"), "minted")
        self.assertIn("sa-ado-probe-prod%40p.iam.gserviceaccount.com:generateIdToken", http.calls[0][1])

    def test_id_token_timeout_raises_runtime_error_so_run_checks_continues(self):
        def gcloud(*args):
            if args[:2] == ("auth", "print-access-token"):
                return True, "access-token"
            if args[:3] == ("run", "services", "describe"):
                return True, json.dumps(READY)
            return False, ""

        http = FakeHttp({"generateIdToken": TimeoutError("deadline")})
        with patch.dict("os.environ", {"GCP_SERVICE_ACCOUNT": "sa-ado-probe-prod@p.iam.gserviceaccount.com"}):
            results = pp.run_checks(pp.Probe("prod", gcloud=gcloud, http=http), [], [pp.McpRef("svc", "europe-west1", ("t",))])
        self.assertEqual(len(results), 1)
        self.assertEqual((results[0].status, results[0].reason), (pp.FAIL, "no ID token from IAM Credentials (timed out)"))


class DiscoveryTest(unittest.TestCase):
    def test_agents_with_a_prod_slot_and_mcps_from_tfvars(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, envs in {"a1": {"prod": {"live": {"engine": ""}}}, "a2": {"prod": {}},
                               "a3": {"prod": {"live": {"engine": "9", "region": "europe-west4", "a2a": True}}}}.items():
                (root / "agents" / name).mkdir(parents=True)
                (root / "agents" / name / "agent.yaml").write_text(json.dumps({"environments": envs}))
            (root / "infra" / "environments").mkdir(parents=True)
            (root / "infra" / "environments" / "prod.tfvars").write_text(
                'mcp_services = {\n  "x" = {\n    service_name = "svc-x"\n  }\n}\n')
            (root / "mcp" / "x").mkdir(parents=True)
            (root / "mcp" / "x" / "mcp.yaml").write_text(
                "runtime:\n  service_name: svc-x\n  region: europe-west1\ntools:\n  - name: t1\n  - name: t2\n")
            (root / "mcp" / "y").mkdir(parents=True)
            (root / "mcp" / "y" / "mcp.yaml").write_text("runtime:\n  service_name: svc-y\n")

            agents = pp.discover_agents(root, "prod")
            self.assertEqual([(a.name, a.region, a.engine, a.a2a) for a in agents],
                             [("a1", "europe-west1", "", False), ("a3", "europe-west4", "9", True)])
            self.assertEqual(pp.discover_mcps(root, "prod"), [pp.McpRef("svc-x", "europe-west1", ("t1", "t2"))])


class RunChecksTest(unittest.TestCase):
    def test_no_engine_is_a_remark_and_listing_is_checked(self):
        listing = {"agents": [{"adkAgentDefinition": {"provisionedReasoningEngine": {
            "reasoningEngine": "projects/1/locations/europe-west1/reasoningEngines/123"}}}]}
        http = FakeHttp({"discoveryengine": (200, json.dumps(listing)), **engine_routes((200, answer(AUTH_TEXT)))})
        probe = pp.Probe("prod", gcloud=gcloud_ok(state={"live_one": "123"}), http=http, clock=FakeClock())
        results = pp.run_checks(probe, [pp.AgentRef("live_one", "europe-west1", ""),
                                        pp.AgentRef("not_yet", "europe-west1", "")], [])
        self.assertEqual(results[0].status, pp.REMARK)
        self.assertEqual(results[0].remarks, ["listing has no user sign-in (agentAuthorization) set"])
        self.assertEqual((results[1].status, results[1].remarks), (pp.REMARK, ["no prod engine deployed yet"]))

    def test_a2a_listing_is_matched_and_probed_via_a2a(self):
        a2a_rpc = (
            "https://europe-west1-aiplatform.googleapis.com/reasoningEngines/v1/projects/ssg-prj-agents-prod"
            "/locations/europe-west1/reasoningEngines/456/api/a2a/dd/"
        )
        listing = {"agents": [{
            "a2aAgentDefinition": {"jsonAgentCard": json.dumps({"url": a2a_rpc})},
            "authorizationConfig": {"agentAuthorization": "projects/1/authorizations/a"},
        }]}
        reply = {"jsonrpc": "2.0", "id": "1", "result": {"status": {
            "state": "completed", "message": {"role": "agent", "parts": [{"kind": "text", "text": AUTH_TEXT}]}
        }}}
        http = FakeHttp({
            "discoveryengine": (200, json.dumps(listing)),
            "agent-card.json": (200, json.dumps({"name": "dd", "url": a2a_rpc})),
            a2a_rpc: (200, json.dumps(reply)),
        })
        probe = pp.Probe("prod", gcloud=gcloud_ok(state={"dd": "456"}), http=http, clock=FakeClock())
        results = pp.run_checks(probe, [pp.AgentRef("dd", "europe-west1", "", a2a=True)], [])
        self.assertEqual(len(results), 1)
        self.assertEqual((results[0].status, results[0].remarks), (pp.PASS, []))


NOON = datetime.datetime(2026, 11, 27, 12, 0)
EIGHT = datetime.datetime(2026, 11, 27, 8, 0)


class ChatTest(unittest.TestCase):
    ok = [pp.Result("agent", "a", pp.PASS)]
    bad = [pp.Result("agent", "a", pp.FAIL, "HTTP 500"), pp.Result("mcp", "m", pp.REMARK, "", 1, ["slow"])]

    def test_when_a_message_is_sent(self):
        self.assertEqual(pp.decide_message(self.ok, False, NOON, "auto"), "")
        self.assertEqual(pp.decide_message(self.ok, False, EIGHT, "auto"), "daily")
        self.assertEqual(pp.decide_message(self.ok, True, NOON, "auto"), "recovery")
        self.assertEqual(pp.decide_message(self.bad, True, NOON, "auto"), "failure")
        self.assertEqual(pp.decide_message(self.ok, False, NOON, "always"), "daily")
        self.assertEqual(pp.decide_message(self.bad, False, NOON, "never"), "")

    def test_failure_is_loud_only_when_it_starts(self):
        first = pp.format_message("failure", self.bad, "prod", NOON, "https://run", previous_failed=False)
        again = pp.format_message("failure", self.bad, "prod", NOON, "https://run", previous_failed=True)
        dev_first = pp.format_message("failure", self.bad, "dev", NOON, "https://run", previous_failed=False)
        recovery = pp.format_message("recovery", self.ok, "prod", NOON, "https://run", previous_failed=True)
        dev_daily = pp.format_message("daily", self.ok, "dev", NOON, "https://run", previous_failed=False)
        self.assertTrue(first.startswith("<users/all> *[PROD] check failed* (27.11. 12:00): 1 of 2 failed"))
        self.assertFalse(again.startswith("<users/all>"))
        self.assertTrue(again.startswith("*[PROD] check failed*"))
        self.assertFalse(dev_first.startswith("<users/all>"))
        self.assertTrue(dev_first.startswith("*[DEV] check failed* (27.11. 12:00): 1 of 2 failed"))
        self.assertTrue(recovery.startswith("*[PROD] check OK again* (27.11. 12:00): all 1 checks pass"))
        self.assertTrue(dev_daily.startswith("*[DEV] check* (27.11. 12:00): "))
        self.assertIn("• agent `a`: HTTP 500", first)
        self.assertIn("• mcp `m`: slow", first)
        self.assertTrue(first.endswith("<https://run|Pipeline run>"))

    def test_post_only_to_google_chat(self):
        http = FakeHttp({"chat.googleapis.com": (200, "{}")})
        self.assertFalse(pp.post_chat("https://example.com/hook", "x", http=http))
        self.assertEqual(http.calls, [])
        self.assertTrue(pp.post_chat("https://chat.googleapis.com/v1/spaces/S/messages?key=k", "hi", http=http))
        self.assertEqual(json.loads(http.calls[0][3]), {"text": "hi"})

    def test_previous_scheduled_run_skips_the_current_build(self):
        builds = {"value": [{"id": 7, "result": "succeeded"}, {"id": 6, "result": "failed"}]}
        http = FakeHttp({"_apis/build/builds": (200, json.dumps(builds))})
        env = {"SYSTEM_COLLECTIONURI": "https://dev.azure.com/o/", "SYSTEM_TEAMPROJECT": "P",
               "SYSTEM_DEFINITIONID": "1", "SYSTEM_ACCESSTOKEN": "t", "BUILD_BUILDID": "7"}
        with patch.dict("os.environ", env):
            self.assertTrue(pp.previous_scheduled_run_failed(http=http))
        with patch.dict("os.environ", {}, clear=True):
            self.assertFalse(pp.previous_scheduled_run_failed(http=http))


if __name__ == "__main__":
    unittest.main()
