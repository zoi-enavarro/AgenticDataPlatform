#!/usr/bin/env python3
"""Scheduled check of the deployed agents and MCP servers of one environment, with a Google Chat summary (AB#55099).

Runs in the `sgb-dp-agents-probe` pipeline as a read-only service account, never as a person:

* Agents: every agent with an `environments.<env>.live` slot in `agent.yaml`. The engine ID comes from the pipeline's
  engine state (`gs://ssg-tf-state-agents-<env>/agent-engines/<name>/live.json`). One message is sent without a user
  token. Every agent blocks model calls without the user's own OAuth token (ADR-016) and answers a fixed
  "Authorization required" text, so that text is the expected answer: it proves the engine is up and the sign-in gate
  holds, with no user data and no model call. Any other answer is a failure. The session is deleted again.
* MCP servers: every service in the MCP repo's `infra/environments/<env>.tfvars`. Cloud Run must report Ready (its
  startup and liveness probes call `/healthz` inside the container; from outside, Cloud Run reserves paths ending in
  "z"), the kill switch must be off, and `tools/list` must contain every tool declared in `mcp.yaml`. No tool is ever
  called: tools do real work and need a user token.

Answer text is never printed, stored or sent. Exit code 1 when a check failed.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

import yaml

PROJECTS = {"dev": "ssg-prj-agents-dev", "prod": "ssg-prj-agents-prod"}
GE_APPS = {
    "dev": {"project": "ssg-prj-agent-apps-prod", "project_number": "111908506219", "location": "eu",
            "app": "gemini-enterprise-app-dev_1789459096736"},
    "prod": {"project": "ssg-prj-agent-apps-prod", "project_number": "111908506219", "location": "eu",
             "app": "gemini-enterprise-app-prod"},
}
DEFAULT_REGION = "europe-west1"
SLOT = "live"
PROBE_USER = "platform-probe"
PROBE_MESSAGE = "Hello"
# The fixed reply of require_user_oauth_before_model_callback (sgb_agent_auth) when no user token is present.
AUTH_REQUIRED_PREFIX = "Authorization required"

AGENT_SLOW_SECONDS = 30
AGENT_TIMEOUT_SECONDS = 120
MCP_SLOW_SECONDS = 30  # a cold start (min_instances 0) takes about 15 s and is normal
MCP_TIMEOUT_SECONDS = 60
CHUNK_BYTES = 8192

CHAT_WEBHOOK_PREFIX = "https://chat.googleapis.com/"
DAILY_SUMMARY_HOUR = 8  # Europe/Berlin
LOCAL_TZ = "Europe/Berlin"

PASS, REMARK, FAIL = "pass", "remark", "fail"


@dataclass
class Result:
    kind: str  # "agent" | "mcp"
    name: str
    status: str  # pass | remark | fail
    reason: str = ""
    latency_ms: int | None = None
    remarks: list[str] = field(default_factory=list)


# --- plumbing (replaced in tests) ------------------------------------------------------------------------------


def _gcloud(*args: str) -> tuple[bool, str]:
    exe = shutil.which("gcloud")
    if not exe:
        return False, ""
    result = subprocess.run([exe, *args], capture_output=True, text=True)
    return result.returncode == 0, str(result.stdout or "").strip()


def _http(method: str, url: str, headers: dict[str, str] | None = None, body: bytes | None = None,
          timeout: float = 60) -> tuple[int, str]:
    """Return (HTTP status, body). Raises TimeoutError when the whole answer takes longer than `timeout`."""
    request = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    deadline = time.monotonic() + timeout
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            chunks: list[bytes] = []
            while True:
                chunk = response.read(CHUNK_BYTES)
                if not chunk:
                    break
                chunks.append(chunk)
                if time.monotonic() > deadline:  # the per-read timeout alone would let a trickle run on
                    raise TimeoutError("total deadline exceeded")
            return response.status, b"".join(chunks).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")[:500]
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise TimeoutError(str(exc.reason)) from exc
        raise OSError(str(exc.reason)) from exc


class Probe:
    """Holds the environment and the two side-effect functions so tests can replace them."""

    def __init__(self, env: str, gcloud: Callable[..., tuple[bool, str]] = _gcloud, http: Callable = _http,
                 clock: Callable[[], float] = time.monotonic):
        self.env = env
        self.project = PROJECTS[env]
        self.gcloud = gcloud
        self.http = http
        self.clock = clock
        self._access_token = ""

    # --- tokens ---------------------------------------------------------------------------------------------------

    def access_token(self) -> str:
        if not self._access_token:
            ok, token = self.gcloud("auth", "print-access-token")
            if not ok or not token:
                raise RuntimeError("no Google Cloud access token (WIF login missing?)")
            self._access_token = token
        return self._access_token

    def id_token(self, audience: str) -> str:
        """OIDC ID token for Cloud Run. Under WIF, `print-identity-token` fails, so ask IAM Credentials for one."""
        ok, token = self.gcloud("auth", "print-identity-token", f"--audiences={audience}")
        if ok and token:
            return token
        sa = os.environ.get("GCP_SERVICE_ACCOUNT", "").strip()
        if not sa:
            ok, token = self.gcloud("auth", "print-identity-token")  # a person's login on a laptop (dry run)
            if ok and token:
                return token
            raise RuntimeError("no ID token: GCP_SERVICE_ACCOUNT is not set")
        try:
            status, body = self.http(
                "POST",
                f"https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/{urllib.parse.quote(sa, safe='')}"
                ":generateIdToken",
                {"Authorization": f"Bearer {self.access_token()}", "Content-Type": "application/json"},
                json.dumps({"audience": audience, "includeEmail": True}).encode(),
                30,
            )
        except TimeoutError as exc:
            raise RuntimeError("no ID token from IAM Credentials (timed out)") from exc
        except OSError as exc:
            raise RuntimeError(f"no ID token from IAM Credentials ({type(exc).__name__})") from exc
        token = _json(body).get("token") if status == 200 else ""
        if not token:
            raise RuntimeError(f"no ID token from IAM Credentials (HTTP {status})")
        return token

    # --- agents ---------------------------------------------------------------------------------------------------

    def engine_id(self, name: str, manifest_engine: str) -> str:
        ok, out = self.gcloud("storage", "cat", f"gs://ssg-tf-state-agents-{self.env}/agent-engines/{name}/{SLOT}.json")
        if ok:
            engine = str(_json(out).get("engine") or "")
            if engine:
                return engine
        return manifest_engine

    def _engine_call(self, base: str, method: str, payload: dict, timeout: float) -> tuple[int, str]:
        return self.http(
            "POST", f"{base}:{method}",
            {"Authorization": f"Bearer {self.access_token()}", "Content-Type": "application/json"},
            json.dumps(payload).encode(), timeout,
        )

    def check_agent(self, name: str, region: str, engine: str, a2a: bool = False) -> Result:
        if a2a:
            return self._check_a2a_agent(name, region, engine)
        base = (f"https://{region}-aiplatform.googleapis.com/v1/projects/{self.project}/locations/{region}"
                f"/reasoningEngines/{engine}")
        session_id = ""
        try:
            status, body = self._engine_call(base, "query", {"class_method": "create_session",
                                                             "input": {"user_id": PROBE_USER}}, 60)
        except TimeoutError:
            return Result("agent", name, FAIL, "create_session: timed out")
        except OSError as exc:
            return Result("agent", name, FAIL, f"create_session: connection error ({type(exc).__name__})")
        if status == 200:
            session_id = str((_json(body).get("output") or {}).get("id") or "")
        elif status in (401, 403, 404):
            return Result("agent", name, FAIL, f"engine {engine}: HTTP {status}")
        remarks = [] if session_id else [f"session could not be created (HTTP {status}), probed without one"]

        query_input = {"message": PROBE_MESSAGE, "user_id": PROBE_USER}
        if session_id:
            query_input["session_id"] = session_id
        start = self.clock()
        try:
            status, raw = self._engine_call(f"{base}", "streamQuery?alt=sse",
                                            {"class_method": "async_stream_query", "input": query_input},
                                            AGENT_TIMEOUT_SECONDS)
            latency_ms = int((self.clock() - start) * 1000)
        except TimeoutError:
            self._delete_session(base, session_id)
            return Result("agent", name, FAIL, f"no answer within {AGENT_TIMEOUT_SECONDS} s", None, remarks)
        except OSError as exc:
            self._delete_session(base, session_id)
            return Result("agent", name, FAIL, f"connection error ({type(exc).__name__})", None, remarks)

        if session_id and not self._delete_session(base, session_id):
            remarks.append("probe session could not be deleted")
        return self.classify_agent(name, status, raw, latency_ms, remarks)

    def _check_a2a_agent(self, name: str, region: str, engine: str) -> Result:
        card_url = (f"https://{region}-aiplatform.googleapis.com/reasoningEngines/v1/projects/{self.project}"
                    f"/locations/{region}/reasoningEngines/{engine}/api/a2a/{name}/.well-known/agent-card.json")
        headers = {"Authorization": f"Bearer {self.access_token()}", "X-Goog-User-Project": self.project}
        try:
            status, body = self.http("GET", card_url, headers, None, 60)
        except TimeoutError:
            return Result("agent", name, FAIL, "agent card: timed out")
        except OSError as exc:
            return Result("agent", name, FAIL, f"agent card: connection error ({type(exc).__name__})")
        if status != 200:
            return Result("agent", name, FAIL, f"agent card: HTTP {status}")
        card = _json(body)
        endpoint = str(card.get("url") or "")
        expected_prefix = f"https://{region}-aiplatform.googleapis.com/"
        if not endpoint.startswith(expected_prefix) or f"/reasoningEngines/{engine}/" not in endpoint:
            return Result("agent", name, FAIL, "agent card URL does not point at this engine")

        payload = {
            "jsonrpc": "2.0",
            "id": str(uuid.uuid4()),
            "method": "message/send",
            "params": {
                "message": {
                    "kind": "message",
                    "role": "user",
                    "messageId": str(uuid.uuid4()),
                    "parts": [{"kind": "text", "text": PROBE_MESSAGE}],
                }
            },
        }
        start = self.clock()
        try:
            status, raw = self.http("POST", endpoint, {**headers, "Content-Type": "application/json"},
                                    json.dumps(payload).encode(), AGENT_TIMEOUT_SECONDS)
            latency_ms = int((self.clock() - start) * 1000)
        except TimeoutError:
            return Result("agent", name, FAIL, f"no answer within {AGENT_TIMEOUT_SECONDS} s")
        except OSError as exc:
            return Result("agent", name, FAIL, f"connection error ({type(exc).__name__})")
        return self.classify_a2a_agent(name, status, raw, latency_ms, [])

    @staticmethod
    def _classify_auth_answer(name: str, text: str, latency_ms: int, remarks: list[str]) -> Result:
        if not text.strip():
            return Result("agent", name, FAIL, "empty answer", latency_ms, remarks)
        if not text.strip().startswith(AUTH_REQUIRED_PREFIX):
            # The answer text itself is never shown: it could contain data.
            return Result("agent", name, FAIL, "answered without a user sign-in (sign-in gate not enforced)",
                          latency_ms, remarks)
        if latency_ms > AGENT_SLOW_SECONDS * 1000:
            remarks = [*remarks, f"slow: {latency_ms // 1000} s"]
        return Result("agent", name, REMARK if remarks else PASS, "", latency_ms, remarks)

    @classmethod
    def classify_a2a_agent(cls, name: str, status: int, raw: str, latency_ms: int, remarks: list[str]) -> Result:
        if not 200 <= status < 300:
            return Result("agent", name, FAIL, f"HTTP {status}", latency_ms, remarks)
        reply = parse_jsonrpc(raw)
        if reply.get("error"):
            return Result("agent", name, FAIL, "A2A JSON-RPC error", latency_ms, remarks)
        result = reply.get("result")
        if not isinstance(result, dict):
            return Result("agent", name, FAIL, "A2A reply missing result", latency_ms, remarks)
        state = str(((result.get("status") or {}).get("state")) or "")
        if state in ("failed", "rejected", "canceled"):
            return Result("agent", name, FAIL, f"A2A task {state}", latency_ms, remarks)
        return cls._classify_auth_answer(name, _a2a_result_text(result), latency_ms, remarks)

    def _delete_session(self, base: str, session_id: str) -> bool:
        if not session_id:
            return True
        try:
            status, _ = self._engine_call(base, "query", {"class_method": "delete_session",
                                                          "input": {"user_id": PROBE_USER, "session_id": session_id}}, 60)
        except (TimeoutError, OSError):
            return False
        return status == 200

    @classmethod
    def classify_agent(cls, name: str, status: int, raw: str, latency_ms: int, remarks: list[str]) -> Result:
        if not 200 <= status < 300:
            return Result("agent", name, FAIL, f"HTTP {status}", latency_ms, remarks)
        text, stream_error = parse_stream(raw)
        if stream_error:
            return Result("agent", name, FAIL, f"error in the answer stream ({stream_error[:80]})", latency_ms, remarks)
        return cls._classify_auth_answer(name, text, latency_ms, remarks)

    def ge_listings(self) -> dict[str, dict] | None:
        """Engine ID -> listing of the environment's Gemini Enterprise app. None when the app cannot be read."""
        app = GE_APPS[self.env]
        base = (f"https://{app['location']}-discoveryengine.googleapis.com/v1alpha/projects/{app['project_number']}"
                f"/locations/{app['location']}/collections/default_collection/engines/{app['app']}"
                "/assistants/default_assistant/agents")
        listings: dict[str, dict] = {}
        page = ""
        for _ in range(20):
            try:
                status, body = self.http(
                    "GET", f"{base}?pageSize=100" + (f"&pageToken={page}" if page else ""),
                    {"Authorization": f"Bearer {self.access_token()}", "X-Goog-User-Project": app["project"]}, None, 60)
            except (TimeoutError, OSError, RuntimeError):
                return None
            if status != 200:
                return None
            data = _json(body)
            for agent in data.get("agents", []):
                for eid in _listing_engine_ids(agent):
                    listings[eid] = agent
            page = data.get("nextPageToken", "")
            if not page:
                break
        return listings

    # --- MCP servers ----------------------------------------------------------------------------------------------

    def check_mcp(self, service: str, region: str, expected_tools: list[str]) -> Result:
        ok, out = self.gcloud("run", "services", "describe", service, f"--project={self.project}",
                              f"--region={region}", "--format=json")
        if not ok:
            return Result("mcp", service, FAIL, "Cloud Run service not found")
        desc = _json(out)
        ready = next((c for c in (desc.get("status") or {}).get("conditions", []) if c.get("type") == "Ready"), {})
        if ready.get("status") != "True":
            return Result("mcp", service, FAIL, f"Cloud Run not ready ({ready.get('reason') or 'unknown'})")
        # /healthz cannot be called from outside: Cloud Run reserves paths ending in "z" and answers 404 itself.
        # Ready already covers it (the startup and liveness probes call /healthz inside the container).
        if _kill_switch_on(desc, service):
            return Result("mcp", service, FAIL, "kill switch is on (SGB_MCP_ENABLED=false)")
        url = str((desc.get("status") or {}).get("url") or "").rstrip("/")
        if not url.startswith("https://"):
            return Result("mcp", service, FAIL, "Cloud Run service has no URL")

        try:
            token = self.id_token(url)
        except RuntimeError as exc:
            return Result("mcp", service, FAIL, str(exc))

        start = self.clock()
        try:
            status, body = self.http(
                "POST", f"{url}/mcp",
                {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                 "Accept": "application/json, text/event-stream"},
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}).encode(),
                MCP_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            return Result("mcp", service, FAIL, f"tools/list: no answer within {MCP_TIMEOUT_SECONDS} s")
        except OSError as exc:
            return Result("mcp", service, FAIL, f"tools/list: connection error ({type(exc).__name__})")
        return self.classify_mcp(service, status, body, expected_tools, int((self.clock() - start) * 1000))

    @staticmethod
    def classify_mcp(service: str, status: int, body: str, expected_tools: list[str], latency_ms: int) -> Result:
        if status != 200:
            return Result("mcp", service, FAIL, f"tools/list: HTTP {status}", latency_ms)
        message = parse_jsonrpc(body)
        if message.get("error"):
            return Result("mcp", service, FAIL, "tools/list: JSON-RPC error", latency_ms)
        tools = (message.get("result") or {}).get("tools")
        if not isinstance(tools, list):
            return Result("mcp", service, FAIL, "tools/list: no tool list in the answer", latency_ms)
        served = {str(t.get("name")) for t in tools if isinstance(t, dict)}
        missing = sorted(set(expected_tools) - served)
        if missing:
            return Result("mcp", service, FAIL, f"tools missing: {', '.join(missing)}", latency_ms)
        remarks = []
        extra = sorted(served - set(expected_tools))
        if extra:
            remarks.append(f"tools not in mcp.yaml: {', '.join(extra)}")
        if latency_ms > MCP_SLOW_SECONDS * 1000:
            remarks.append(f"slow tools/list: {latency_ms // 1000} s (cold start?)")
        return Result("mcp", service, REMARK if remarks else PASS, "", latency_ms, remarks)


# --- parsing -------------------------------------------------------------------------------------------------------


def _json(text: str) -> dict:
    try:
        value = json.loads(text or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _kill_switch_on(describe: dict, service: str) -> bool:
    """SGB_MCP_ENABLED (or SGB_MCP_ENABLED_<SERVICE>) set to false on the Cloud Run service (sgb_mcp_core)."""
    names = {"SGB_MCP_ENABLED", "SGB_MCP_ENABLED_" + service.upper().replace("-", "_").replace(".", "_")}
    containers = ((describe.get("spec") or {}).get("template") or {}).get("spec", {}).get("containers") or []
    for container in containers:
        for var in container.get("env") or []:
            if var.get("name") in names and str(var.get("value", "")).strip().lower() in ("false", "0", "no", "disabled"):
                return True
    return False


def parse_stream(raw: str) -> tuple[str, str]:
    """Return (final answer text, first error seen) from a streamQuery answer. Partial chunks and thoughts are ignored."""
    text_parts: list[str] = []
    error = ""
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            line = line[5:].strip()
        event = _json(line) if line.startswith("{") else {}
        if not event:
            continue
        if not error and (event.get("error_code") or event.get("error")):
            error = str(event.get("error_code") or event.get("error"))
        if event.get("partial"):
            continue
        for part in (event.get("content") or {}).get("parts") or []:
            if isinstance(part, dict) and isinstance(part.get("text"), str) and not part.get("thought"):
                text_parts.append(part["text"])
    return "".join(text_parts), error


_ENGINE_ID_RE = re.compile(r"/reasoningEngines/(\d+)")


def _listing_engine_ids(agent: dict) -> set[str]:
    """Engine IDs referenced by an ADK or A2A Gemini Enterprise listing."""
    found: set[str] = set()
    engine = ((agent.get("adkAgentDefinition") or {}).get("provisionedReasoningEngine") or {}).get("reasoningEngine", "")
    if engine:
        found.add(str(engine).split("/reasoningEngines/")[-1])
    raw_card = (agent.get("a2aAgentDefinition") or {}).get("jsonAgentCard") or ""
    if raw_card:
        card = _json(raw_card)
        urls = [str(card.get("url") or "")]
        for key in ("supportedInterfaces", "supported_interfaces", "additionalInterfaces", "additional_interfaces"):
            for iface in card.get(key) or []:
                if isinstance(iface, dict):
                    urls.append(str(iface.get("url") or ""))
        for url in urls:
            found.update(_ENGINE_ID_RE.findall(url))
    return found


def _a2a_result_text(result: dict) -> str:
    """Extract text parts from an A2A message/send Task or Message result."""
    texts: list[str] = []

    def _collect(parts: object) -> None:
        if not isinstance(parts, list):
            return
        for part in parts:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                texts.append(part["text"])

    status_msg = (result.get("status") or {}).get("message")
    if isinstance(status_msg, dict) and status_msg.get("role") != "user":
        _collect(status_msg.get("parts"))
    for artifact in result.get("artifacts") or []:
        if isinstance(artifact, dict):
            _collect(artifact.get("parts"))
    if result.get("role") != "user":
        _collect(result.get("parts"))
    return "".join(texts)


def parse_jsonrpc(body: str) -> dict:
    """The first JSON-RPC message of a plain JSON or server-sent-events answer."""
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            line = line[5:].strip()
        if line.startswith("{"):
            message = _json(line)
            if message:
                return message
    return _json(body)


# --- discovery -----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AgentRef:
    name: str
    region: str
    engine: str  # from agent.yaml; the engine state wins
    a2a: bool = False


def discover_agents(agents_root: Path, env: str) -> list[AgentRef]:
    refs = []
    for manifest_path in sorted((agents_root / "agents").glob("*/agent.yaml")):
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
        slot = ((manifest.get("environments") or {}).get(env) or {}).get(SLOT)
        if not isinstance(slot, dict):
            continue
        refs.append(AgentRef(manifest_path.parent.name, str(slot.get("region") or DEFAULT_REGION),
                             str(slot.get("engine") or ""), bool(slot.get("a2a"))))
    return refs


@dataclass(frozen=True)
class McpRef:
    service: str
    region: str
    tools: tuple[str, ...]


def discover_mcps(mcp_root: Path, env: str) -> list[McpRef]:
    tfvars = mcp_root / "infra" / "environments" / f"{env}.tfvars"
    if not tfvars.is_file():
        return []
    services = sorted(set(re.findall(r'^\s*service_name\s*=\s*"([^"]+)"', tfvars.read_text(encoding="utf-8"), re.M)))
    manifests: dict[str, dict] = {}
    for path in sorted((mcp_root / "mcp").glob("*/mcp.yaml")):
        manifest = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        service = str((manifest.get("runtime") or {}).get("service_name") or manifest.get("name") or "")
        if service:
            manifests[service] = manifest
    refs = []
    for service in services:
        manifest = manifests.get(service, {})
        region = str((manifest.get("runtime") or {}).get("region") or DEFAULT_REGION)
        tools = tuple(str(t["name"]) for t in manifest.get("tools") or [] if isinstance(t, dict) and t.get("name"))
        refs.append(McpRef(service, region, tools))
    return refs


# --- run -----------------------------------------------------------------------------------------------------------


def run_checks(probe: Probe, agents: list[AgentRef], mcps: list[McpRef]) -> list[Result]:
    results: list[Result] = []
    listings = probe.ge_listings() if agents else {}
    for ref in agents:
        engine = probe.engine_id(ref.name, ref.engine)
        if not engine:
            results.append(Result("agent", ref.name, REMARK, "", None, [f"no {probe.env} engine deployed yet"]))
            continue
        try:
            result = probe.check_agent(ref.name, ref.region, engine, a2a=ref.a2a)
        except RuntimeError as exc:
            result = Result("agent", ref.name, FAIL, str(exc))
        if result.status != FAIL:
            if listings is None:
                result.remarks.append("Gemini Enterprise app could not be read")
            elif engine not in listings:
                result.remarks.append(f"not listed in the {probe.env} Gemini Enterprise app")
            elif not (listings[engine].get("authorizationConfig") or {}).get("agentAuthorization"):
                result.remarks.append("listing has no user sign-in (agentAuthorization) set")
            if result.remarks:
                result.status = REMARK
        results.append(result)
    for ref in mcps:
        if not ref.tools:
            results.append(Result("mcp", ref.service, REMARK, "", None, ["no mcp.yaml with tools found"]))
            continue
        try:
            results.append(probe.check_mcp(ref.service, ref.region, list(ref.tools)))
        except RuntimeError as exc:
            results.append(Result("mcp", ref.service, FAIL, str(exc)))
    return results


# --- Google Chat ---------------------------------------------------------------------------------------------------


def decide_message(results: list[Result], previous_failed: bool, local_now: datetime.datetime, notify: str) -> str:
    """Which message this run sends: "failure", "recovery", "daily" or "" (none)."""
    if notify == "never":
        return ""
    failed = any(r.status == FAIL for r in results)
    if failed:
        return "failure"
    if previous_failed:
        return "recovery"
    if notify == "always" or local_now.hour == DAILY_SUMMARY_HOUR:
        return "daily"
    return ""


def format_message(kind: str, results: list[Result], env: str, local_now: datetime.datetime, run_url: str,
                   previous_failed: bool) -> str:
    stamp = local_now.strftime("%d.%m. %H:%M")
    total = len(results)
    failed = [r for r in results if r.status == FAIL]
    with_remarks = [r for r in results if r.remarks]
    lines: list[str] = []
    if kind == "failure":
        # Loud (mention) only when prod starts failing; repeats and dev failures stay quiet.
        mention = "" if (previous_failed or env != "prod") else "<users/all> "
        lines.append(f"{mention}*[{env.upper()}] check failed* ({stamp}): {len(failed)} of {total} failed")
        lines += [f"• {r.kind} `{r.name}`: {r.reason}" for r in failed]
    elif kind == "recovery":
        lines.append(f"*[{env.upper()}] check OK again* ({stamp}): all {total} checks pass")
    else:
        lines.append(f"*[{env.upper()}] check* ({stamp}): {total - len(failed)} of {total} pass")
    if with_remarks:
        lines.append("Remarks:")
        lines += [f"• {r.kind} `{r.name}`: {'; '.join(r.remarks)}" for r in with_remarks]
    if run_url:
        lines.append(f"<{run_url}|Pipeline run>")
    return "\n".join(lines)


def post_chat(webhook: str, text: str, http: Callable = _http) -> bool:
    if not webhook.startswith(CHAT_WEBHOOK_PREFIX):
        print("FAIL the Chat webhook is not a chat.googleapis.com URL; nothing sent")
        return False
    try:
        status, _ = http("POST", webhook, {"Content-Type": "application/json; charset=UTF-8"},
                         json.dumps({"text": text}).encode(), 30)
    except (TimeoutError, OSError) as exc:
        print(f"FAIL posting to Google Chat: {type(exc).__name__}")
        return False
    if status != 200:
        print(f"FAIL posting to Google Chat: HTTP {status}")
        return False
    return True


def previous_scheduled_run_failed(http: Callable = _http) -> bool:
    """Did the last completed scheduled run of this pipeline fail? Uses the build's own token; False outside ADO."""
    collection = os.environ.get("SYSTEM_COLLECTIONURI", "").rstrip("/")
    project = os.environ.get("SYSTEM_TEAMPROJECT", "")
    definition = os.environ.get("SYSTEM_DEFINITIONID", "")
    token = os.environ.get("SYSTEM_ACCESSTOKEN", "")
    current = os.environ.get("BUILD_BUILDID", "")
    if not (collection and project and definition and token):
        return False
    url = (f"{collection}/{urllib.parse.quote(project)}/_apis/build/builds?definitions={definition}"
           "&reasonFilter=schedule&statusFilter=completed&queryOrder=finishTimeDescending&$top=2&api-version=7.1")
    try:
        status, body = http("GET", url, {"Authorization": f"Bearer {token}"}, None, 30)
    except (TimeoutError, OSError):
        return False
    if status != 200:
        return False
    for build in _json(body).get("value", []):
        if str(build.get("id")) != current:
            return build.get("result") == "failed"
    return False


def run_url() -> str:
    collection = os.environ.get("SYSTEM_COLLECTIONURI", "").rstrip("/")
    project = os.environ.get("SYSTEM_TEAMPROJECT", "")
    build = os.environ.get("BUILD_BUILDID", "")
    if not (collection and project and build):
        return ""
    return f"{collection}/{urllib.parse.quote(project)}/_build/results?buildId={build}"


def print_results(results: list[Result]) -> None:
    for r in results:
        latency = f" ({r.latency_ms} ms)" if r.latency_ms is not None else ""
        reason = f": {r.reason}" if r.reason else ""
        print(f"{r.status.upper():6} {r.kind:5} {r.name}{reason}{latency}")
        for remark in r.remarks:
            print(f"       remark: {remark}")
            print(f"##vso[task.logissue type=warning]{r.kind} {r.name}: {remark}")
        if r.status == FAIL:
            print(f"##vso[task.logissue type=error]{r.kind} {r.name}: {r.reason}")


def _local_now() -> datetime.datetime:
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo(LOCAL_TZ))
    except Exception:  # no tz database: fall back to UTC
        return datetime.datetime.now(datetime.timezone.utc)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--env", choices=sorted(PROJECTS), default="prod")
    parser.add_argument("--agents-root", type=Path, required=True, help="checkout of sgb-dp-agents")
    parser.add_argument("--mcp-root", type=Path, required=True, help="checkout of sgb-dp-mcp")
    parser.add_argument("--notify", choices=["auto", "always", "never"], default="auto",
                        help="auto: failures, recoveries and the 08:00 summary; always: every run; never: no Chat")
    parser.add_argument("--report", type=Path, help="write the results as JSON here")
    args = parser.parse_args(argv)

    agents = discover_agents(args.agents_root, args.env)
    mcps = discover_mcps(args.mcp_root, args.env)
    print(f"Checking {len(agents)} agents and {len(mcps)} MCP servers in {PROJECTS[args.env]}")
    probe = Probe(args.env)
    results = run_checks(probe, agents, mcps)
    print_results(results)
    if args.report:
        args.report.write_text(json.dumps([asdict(r) for r in results], indent=2), encoding="utf-8")

    failed = any(r.status == FAIL for r in results)
    previous_failed = previous_scheduled_run_failed()
    now = _local_now()
    kind = decide_message(results, previous_failed, now, args.notify)
    if kind:
        webhook = os.environ.get("GCHAT_WEBHOOK_URL", "").strip()
        if webhook.startswith("$("):  # ADO leaves an undefined variable as the literal macro
            webhook = ""
        if not webhook:
            print("##vso[task.logissue type=warning]GCHAT_WEBHOOK_URL is not set; no Chat message sent")
        elif post_chat(webhook, format_message(kind, results, args.env, now, run_url(), previous_failed)):
            print(f"Chat message sent ({kind})")
    else:
        print("No Chat message this run")
    if not failed and any(r.remarks for r in results):
        print("##vso[task.complete result=SucceededWithIssues;]remarks")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
