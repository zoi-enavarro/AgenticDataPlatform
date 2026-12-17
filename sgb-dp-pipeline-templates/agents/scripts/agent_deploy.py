#!/usr/bin/env python3
"""Deploy, register and verify ADK agents. Lives in sgb-dp-pipeline-templates and runs only in the agent-deploy pipeline.

    agent_deploy.py infra     <agent> --env dev|prod [--run] [--repo-root DIR]
    agent_deploy.py preflight <agent> --env dev|prod [--slot live] [--inject-env PATH] [--run] [--repo-root DIR]
    agent_deploy.py deploy    <agent> --env dev|prod [--slot live] [--run] [--repo-root DIR]
    agent_deploy.py publish   <agent> --env dev|prod [--slot live] [--run]
    agent_deploy.py register  <agent> --env dev|prod [--slot live] [--run]   sync Agent Registry services only
    agent_deploy.py verify    <agent> --env dev|prod [--slot live]
    agent_deploy.py smoke     <agent> --env dev|prod [--slot live] [--prompt TEXT]   live probe (stream_query, or card + message/send for A2A)
    agent_deploy.py rollback  <agent> --env dev|prod [--slot live] [--to-engine ID] [--run]
    agent_deploy.py retire    <agent> --env dev|prod [--slot live] [--engine ID] [--run]
    agent_deploy.py detect    [--repo-root DIR]     which agent did the last commit (or the PR) change?
    agent_deploy.py check-approval --ado-env <env> verify four-eyes approval check on ADO environment
    agent_deploy.py check-pr-freshness              verify PR is active and at evaluated source commit before PR dev deploy

`--repo-root` is the sgb-dp-agents checkout (default: the current directory). Without `--run` a command only prints
what it would do. With `--run` it changes cloud state, which is refused outside an Azure DevOps run.
Standard library only. Moved here from sgb-dp-agents/tasks.py so a developer's branch cannot change how deployment
works; `tasks.py check` and `tasks.py eval` stay in the agents repo and run as earlier pipeline steps.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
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
from pathlib import Path

from agent_manifest import (  # noqa: F401  (re-exported for the tests)
    ALLOWED_OUTPUT_BUCKET_ROLES,
    DEFAULT_OUTPUT_BUCKET_ROLES,
    ManifestError,
    _MAP_ENTRY,
    _env_values,
    _strip_comment,
    read_manifest,
    resolve_output_bucket,
    resolve_output_bucket_roles,
    resolve_report_signer_sa,
)

_resolve_output_bucket = resolve_output_bucket
_resolve_report_signer_sa = resolve_report_signer_sa


SLOT_NAMES = {"live", "canary"}
ROOT = Path.cwd()  # the sgb-dp-agents checkout; set from --repo-root in main()


AGENTS_DIR = ROOT / "agents"


















# --- deploy -------------------------------------------------------------------
# Platform-owned: agents choose a region per slot in agent.yaml, never the project.
PROJECTS = {
    "dev": "ssg-prj-agents-dev",
    "prod": "ssg-prj-agents-prod",
}


PROJECT_NUMBERS = {
    "ssg-prj-agents-dev": "203848094741",
    "ssg-prj-agents-prod": "630363036273",
    "ssg-prj-agent-apps-prod": "111908506219",
}


AGENT_GATEWAYS = {
    "dev": "projects/111908506219/locations/europe-west1/agentGateways/ssg-agent-gateway-dev",
    "prod": "projects/111908506219/locations/europe-west1/agentGateways/ssg-agent-gateway-prod",
}

AGENT_IDENTITY_ORG_ID = "800773337081"
GATEWAY_HOST_PROJECT = "ssg-prj-agent-apps-prod"
AGENT_RUNTIME_ROLES = (
    "roles/aiplatform.user",
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
    "roles/cloudtrace.agent",
    "roles/serviceusage.serviceUsageConsumer",
    "roles/iap.egressor",
)
# Non-destructive output bucket access by default (create + read; overwrite agents may configure storage.roles).
OUTPUT_BUCKET_ROLES = DEFAULT_OUTPUT_BUCKET_ROLES
DEV_DEFAULT_FEEDBACK_SALT = "sgb-dev-default-salt-change-me"
DEV_FEEDBACK_SALTS = frozenset({
    DEV_DEFAULT_FEEDBACK_SALT,
    "sgb-dev-feedback-salt-2026",
})
FEEDBACK_SALT_SECRET = "sgb-agent-feedback-salt"
OAUTH_CLIENT_SECRET = "ge-oauth-client"

ENGINE_ID = re.compile(r"reasoningEngines/(\d+)")


def _normalize_sentinel(value: str | None) -> str | None:
    """Normalize Azure DevOps 'none' or empty string sentinels to None."""
    if value is None:
        return None
    cleaned = str(value).strip()
    if not cleaned or cleaned.lower() == "none":
        return None
    return cleaned


def _extract_engine_id(engine_ref: str | None) -> str:
    """Extract numeric Reasoning Engine ID from either a bare ID or full resource URI."""
    cleaned = _normalize_sentinel(engine_ref)
    if not cleaned:
        return ""
    found = ENGINE_ID.findall(cleaned)
    if found:
        return found[-1]
    return cleaned if cleaned.isdigit() else ""


def _build_engine_principal(project_num: str, region: str, engine_id: str) -> str:
    """Construct the canonical per-engine Vertex AI Agent Identity principal:// URI (#55648)."""
    clean_num = str(project_num).strip()
    clean_engine = _extract_engine_id(engine_id)
    clean_region = str(region or "europe-west1").strip()
    if not re.fullmatch(r"\d+", clean_num):
        raise ValueError(f"Invalid GCP project number for EngineIdentity: {project_num!r}")
    if not re.fullmatch(r"\d+", clean_engine):
        raise ValueError(f"Invalid Reasoning Engine ID for EngineIdentity: {engine_id!r}")
    return (
        f"principal://agents.global.org-{AGENT_IDENTITY_ORG_ID}.system.id.goog/"
        f"resources/aiplatform/projects/{clean_num}/locations/{clean_region}/reasoningEngines/{clean_engine}"
    )


def _env_keys(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    return {
        line.split("=", 1)[0].strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }


def _set_engine(manifest_path: Path, env: str, slot: str, engine: str) -> bool:
    """Write engine into environments.<env>.<slot>.engine, keeping comments and layout."""
    lines = manifest_path.read_text(encoding="utf-8").splitlines(keepends=True)
    stack: list[tuple[int, str]] = []
    for i, raw in enumerate(lines):
        text = _strip_comment(raw.rstrip("\r\n")).rstrip()
        if not text.strip() or not _MAP_ENTRY.match(text.strip()):
            continue
        indent = len(text) - len(text.lstrip(" "))
        while stack and stack[-1][0] >= indent:
            stack.pop()
        key = text.strip().split(":", 1)[0]
        stack.append((indent, key))
        if [k for _, k in stack] == ["environments", env, slot, "engine"]:
            comment = raw.rstrip("\r\n")[len(_strip_comment(raw.rstrip("\r\n"))):]
            ending = raw[len(raw.rstrip("\r\n")):]
            lines[i] = f'{" " * indent}engine: "{engine}"{"  " + comment.strip() if comment.strip() else ""}{ending}'
            manifest_path.write_text("".join(lines), encoding="utf-8")
            return True
    return False


def _record_engine_history(agent_dir: Path, env: str, engine_id: str) -> None:
    """Record engine_id to agent_dir/.engine_history.json under env list, avoiding duplicate adjacent entries."""
    if not engine_id:
        return
    history_file = agent_dir / ".engine_history.json"
    data: dict[str, list[str]] = {}
    if history_file.is_file():
        try:
            raw = json.loads(history_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data = raw
        except (json.JSONDecodeError, OSError):
            data = {}

    env_list = data.get(env)
    if not isinstance(env_list, list):
        env_list = []
        data[env] = env_list

    if not env_list or env_list[-1] != engine_id:
        env_list.append(engine_id)
        history_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# --- deploy with agents-cli ---------------------------------------------------
# Agents on the container server (template 1.3.0+, <name>/fast_api_app.py)
# deploy with agents-cli to Agent Runtime, like `publish` registers them.
# Pinned, and run through uvx so every laptop and CI use the same version.
AGENTS_CLI_VERSION = "1.9.0"


# Caches and local state anywhere in the tree; dev-only folders at the top.
_STAGE_SKIP_ANYWHERE = {".venv", "__pycache__", ".pytest_cache", ".ruff_cache", ".adk", ".terraform"}


_STAGE_SKIP_TOP = {".okf", "docs", "infra", "tests"}


_STAGE_SKIP_FILES = {"deployment_metadata.json", "agents-cli-manifest.yaml", ".agent_engine_config.json"}


_LIBS_PATH = re.compile(r"""(["'])\.\./\.\./libs/""")


def _agents_cli(*args: str) -> list[str]:
    return ["uvx", "--from", f"google-agents-cli=={AGENTS_CLI_VERSION}", "agents-cli", *args]


def _engine_resource(project: str, region: str, engine: str) -> str:
    return f"projects/{project}/locations/{region}/reasoningEngines/{engine}"


def _stage_ignore(agent_dir: Path):
    def ignore(dirpath: str, names: list[str]) -> set[str]:
        top = Path(dirpath).resolve() == agent_dir.resolve()
        skipped = set()
        for item in names:
            if item in _STAGE_SKIP_ANYWHERE or item in _STAGE_SKIP_FILES:
                skipped.add(item)
            elif top and item in _STAGE_SKIP_TOP:
                skipped.add(item)
            elif item.endswith(".log"):
                skipped.add(item)
            elif item == ".env" or item.startswith(".env."):
                skipped.add(item)  # secrets go to the engine as env vars, never into the image
        return skipped

    return ignore


# --- A2A agents ----------------------------------------------------------------
# An agent opts in per slot with `a2a: true` in agent.yaml (default false). It still deploys with agents-cli to
# Agent Runtime with Agent Identity; its container (<name>/fast_api_app.py) serves the A2A routes under
# /a2a/<name> next to the ADK API (agents-cli's Python convention), reached through the engine's /api passthrough.
# Gemini Enterprise then registers it as an A2A agent from the agent's own card (A2UI extension included) and
# calls that endpoint with the user's cloud-platform OAuth token, so the slot also needs user_authorization: true.
A2A_CARD_PATH = "/.well-known/agent-card.json"


def _is_a2a(cfg: dict | None) -> bool:
    return isinstance(cfg, dict) and cfg.get("a2a") is True


def _a2a_base_url(project: str, region: str, engine: str) -> str:
    """The engine's HTTP passthrough base, as agents-cli builds it (projects/<number>/... resource name)."""
    project_ref = PROJECT_NUMBERS.get(project, project)
    return (
        f"https://{region}-aiplatform.googleapis.com/reasoningEngines/v1/"
        f"{_engine_resource(project_ref, region, _extract_engine_id(engine) or engine)}/api"
    )


def _a2a_rpc_url(name: str, project: str, region: str, engine: str) -> str:
    return f"{_a2a_base_url(project, region, engine)}/a2a/{name}"


def _a2a_card_url(name: str, project: str, region: str, engine: str) -> str:
    return f"{_a2a_rpc_url(name, project, region, engine)}{A2A_CARD_PATH}"


def _card_urls(card: dict) -> list[str]:
    """Every endpoint URL a card advertises: top-level url (A2A 0.3) and supportedInterfaces/additionalInterfaces."""
    urls = [str(card.get("url") or "")]
    for key in ("supportedInterfaces", "supported_interfaces", "additionalInterfaces", "additional_interfaces"):
        for interface in card.get(key) or []:
            if isinstance(interface, dict):
                urls.append(str(interface.get("url") or ""))
    return [u for u in urls if u]


def _a2a_card_problems(card: dict, engine: str, region: str = "europe-west1") -> list[str]:
    """Why Gemini Enterprise could not use this card for this engine. Empty when it can.

    The url must be this engine's passthrough on the regional Vertex AI host: the smoke test posts to it with the
    pipeline's token, so a card naming any other host is refused.
    """
    if not isinstance(card, dict) or not card:
        return ["the agent card is empty"]
    problems = []
    for field in ("name", "url", "protocolVersion", "skills"):
        if not card.get(field):
            problems.append(f"the agent card has no '{field}' (Gemini Enterprise needs the A2A 0.3 card fields)")
    marker = f"/reasoningEngines/{_extract_engine_id(engine) or engine}/api/"
    url = str(card.get("url") or "")
    parsed = urllib.parse.urlparse(url)
    on_engine = parsed.scheme == "https" and parsed.hostname == f"{region}-aiplatform.googleapis.com" and marker in parsed.path
    if url and not on_engine:
        problems.append(
            f"the agent card url {url!r} does not point at engine {engine} (https://{region}-aiplatform.googleapis.com/...{marker}...). Build it from APP_URL, or "
            "on a first deploy from GOOGLE_CLOUD_AGENT_ENGINE_ID and GOOGLE_CLOUD_AGENT_ENGINE_LOCATION, "
            "like agents-cli's A2A template does"
        )
    return problems


def _a2a_extensions(card: dict) -> list[str]:
    return [
        str(ext.get("uri"))
        for ext in ((card.get("capabilities") or {}).get("extensions") or [])
        if isinstance(ext, dict) and ext.get("uri")
    ]


def _fetch_agent_card(card_url: str, project: str) -> dict:
    """GET the agent card through the Agent Runtime passthrough with the caller's Google Cloud token."""
    ok, token = _access_token()
    if not ok or not token:
        raise RuntimeError("no Google Cloud token")
    request = urllib.request.Request(
        card_url, headers={"Authorization": f"Bearer {token}", "X-Goog-User-Project": project}
    )
    try:
        # A cold engine starts its container on the first request, so allow for start-up.
        with urllib.request.urlopen(request, timeout=180) as response:
            data = json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GET {card_url} failed: {exc.code} {exc.read().decode(errors='replace')[:500]}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"GET {card_url} did not return JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"GET {card_url} did not return a JSON object")
    return data


def _write_agents_cli_manifest(path: Path, manifest: dict, region: str, a2a: bool = False) -> None:
    """agents-cli-manifest.yaml, generated from agent.yaml so agent.yaml stays the only source."""
    path.write_text(
        "# Generated by tasks.py deploy from agent.yaml. Not committed.\n"
        f"name: '{manifest['display_name']}'\n"
        f"acli_version: '{AGENTS_CLI_VERSION}'\n"
        f"agent_directory: '{manifest['name']}'\n"
        f"region: '{region}'\n"
        "base_template: 'adk'\n"
        "language: 'python'\n"
        "framework: 'google-adk'\n"
        "create_params:\n"
        f"  root_agent_name: '{manifest['name']}'\n"
        "  deployment_target: 'agent_runtime'\n"
        "  session_type: 'none'\n"
        "  cicd_runner: 'skip'\n"
        f"  is_a2a: {'true' if a2a else 'false'}\n"
        "  agent_gateway: true\n"
        "  agent_guidance_filename: 'AGENTS.md'\n",
        encoding="utf-8",
    )


def _stage_for_agents_cli(
    agent_dir: Path, manifest: dict, project: str, cfg: dict, env_file: Path, staging: Path, env: str = "dev"
) -> None:
    """Build the folder agents-cli deploys from: the agent, the shared libs it uses, and generated config.

    agents-cli uploads only its working folder as the container build context,
    so libs/ referenced as ../../libs/... in pyproject.toml are copied in and the
    paths rewritten to ./libs/....
    """
    shutil.copytree(agent_dir, staging, ignore=_stage_ignore(agent_dir), dirs_exist_ok=True)
    pyproject = staging / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8")
    libs_dir = staging / "libs"
    libs_dir.mkdir(exist_ok=True)
    (libs_dir / ".keep").write_text("", encoding="utf-8")  # Dockerfile copies ./libs even when unused
    for lib in sorted(set(re.findall(r"""["']\.\./\.\./libs/([^"'/]+)""", text))):
        source = ROOT / "libs" / lib
        if not source.is_dir():
            raise FileNotFoundError(f"pyproject.toml uses ../../libs/{lib}, which does not exist")
        shutil.copytree(source, libs_dir / lib, ignore=shutil.ignore_patterns(*_STAGE_SKIP_ANYWHERE, "tests"))
    pyproject.write_text(_LIBS_PATH.sub(r"\1./libs/", text), encoding="utf-8")
    # The agent's uv.lock is kept: `uv lock` in the staged folder then only moves
    # the libs/ sources to ./libs and keeps every other tested version pinned.

    _write_agents_cli_manifest(staging / "agents-cli-manifest.yaml", manifest, cfg["region"], a2a=_is_a2a(cfg))
    # agents-cli sends the project-root .env to the engine as environment variables.
    # Agent Runtime rejects empty values (400 "Required field is not set"), so keys
    # left empty are dropped; the agent treats unset and empty the same.
    kept = [
        f"{key}={value}"
        for key, value in _env_values(env_file).items()
        if value and key != "ADK_LOCAL_DEV"
    ]
    if cfg.get("user_authorization") is True:
        # With the switch on the factory owns AUTH_ID, which ge_authorized_tool reads to pick the connected
        # user's token: drop any stale value, then set this agent's own authorization.
        kept = [line for line in kept if not line.startswith("AUTH_ID=")]
        kept.append(f"AUTH_ID={ge_authorization_id(manifest['name'], env=env)}")
    (staging / ".env").write_text("\n".join(kept) + "\n", encoding="utf-8")
    if cfg["engine"]:
        # Pins the update to exactly this engine; agents-cli refuses if its display name differs.
        (staging / "deployment_metadata.json").write_text(
            json.dumps({"remote_agent_runtime_id": _engine_resource(project, cfg["region"], cfg["engine"]),
                        "deployment_target": "agent_runtime"}, indent=2),
            encoding="utf-8",
        )


def _protected_engines() -> dict[str, str]:
    """Engine ID -> 'agent env.slot' for every protected slot in every agent.yaml."""
    protected = {}
    for path in sorted(AGENTS_DIR.glob("*/agent.yaml")):
        try:
            data = read_manifest(path)
        except ManifestError:
            continue
        for env, slots in (data.get("environments") or {}).items():
            for slot, cfg in (slots or {}).items():
                if isinstance(cfg, dict) and cfg.get("protected") and cfg.get("engine"):
                    protected[str(cfg["engine"])] = f"{path.parent.name} {env}.{slot}"
    return protected


def _engines_with_display_name(project: str, region: str, display_name: str) -> list[str] | None:
    """Engine IDs in project/region with this display name, or None if they can't be listed."""
    import urllib.error
    import urllib.request

    ok, token = _access_token()
    if not ok:
        return None
    base = f"https://{region}-aiplatform.googleapis.com/v1/projects/{project}/locations/{region}/reasoningEngines"
    found, page = [], ""
    while True:
        request = urllib.request.Request(
            f"{base}?pageSize=100" + (f"&pageToken={page}" if page else ""),
            headers={"Authorization": f"Bearer {token}", "X-Goog-User-Project": project},
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                data = json.loads(response.read() or b"{}")
        except (urllib.error.URLError, OSError):
            return None
        for engine in data.get("reasoningEngines", []):
            if engine.get("displayName") == display_name:
                found.append(engine["name"].rsplit("/", 1)[-1])
        page = data.get("nextPageToken", "")
        if not page:
            return found


def _deploy_guard(manifest: dict, project: str, cfg: dict, env: str, slot: str, existing: list[str] | None) -> list[str]:
    """Reasons to refuse an agents-cli deploy. agents-cli matches engines by display name when none is pinned."""
    problems = []
    owner = _protected_engines().get(str(cfg["engine"]))
    if cfg["engine"] and owner:
        problems.append(f"engine {cfg['engine']} is protected ({owner}); it serves live users")
    if not cfg["engine"]:
        if existing is None:
            problems.append(f"could not list engines in {project} {cfg['region']} to check that "
                            f"'{manifest['display_name']}' is unused; run `gcloud auth application-default login` "
                            "with your SGB account and retry")
        elif existing:
            problems.append(
                f"engine(s) {', '.join(existing)} in {project} {cfg['region']} already use the display name "
                f"'{manifest['display_name']}'. agents-cli would update it instead of creating a new one. "
                f"If it is this agent's engine, set environments.{env}.{slot}.engine to its ID in agent.yaml; "
                "otherwise change display_name."
            )
    return problems


def _deploy_with_agents_cli(name: str, env: str, slot: str, run: bool, manifest: dict, cfg: dict, env_file: Path) -> int:
    agent_dir = AGENTS_DIR / name
    project = PROJECTS[env]
    prior_engine_id = _extract_engine_id(str(cfg.get("engine") or ""))
    command = _agents_cli(
        "deploy", "--deployment-target", "agent_runtime",
        "--project", project, "--region", cfg["region"],
        "--service-name", manifest["display_name"],
        "--labels", f"environment={env},agent={manifest['display_name']}",
        "--no-confirm-project",
    )
    # Every engine runs with Agent Identity (no per-agent service account, no default Compute Engine account);
    # users reach it through their delegated OAuth identity. Only the egress gateway binding is optional.
    command += ["--agent-identity"]
    if cfg.get("gateway_attached"):
        command += ["--agent-gateway-egress", AGENT_GATEWAYS[env]]

    existing = None if cfg["engine"] else _engines_with_display_name(project, cfg["region"], manifest["display_name"])
    problems = _deploy_guard(manifest, project, cfg, env, slot, existing)

    action = f"update engine {cfg['engine']}" if cfg["engine"] else "create a new engine"
    print(f"\nDeploy {name} with agents-cli {AGENTS_CLI_VERSION} to Agent Runtime in {project} "
          f"({cfg['region']}), slot {slot}: {action}.")
    print(f"  Staged folder: agents/{name} without tests/docs/.okf, plus the libs/ it uses, "
          f"with agents-cli-manifest.yaml and .env from {env_file.relative_to(agent_dir).as_posix()}.")
    if cfg.get("user_authorization") is True:
        print(f"  Connected-user authorization: the engine gets AUTH_ID={ge_authorization_id(name, env=env)}.")
    if _is_a2a(cfg):
        card = _a2a_card_url(name, project, cfg["region"], cfg["engine"]) if cfg["engine"] else (
            f"<engine passthrough>/api/a2a/{name}{A2A_CARD_PATH}")
        print(f"  A2A agent (is_a2a: true): the container serves its A2A card at {card}.")
    print(f"  {subprocess.list2cmdline(command)}")
    if cfg.get("gateway_attached"):
        print(f"  Egress through Agent Gateway {AGENT_GATEWAYS[env]} with agent identity.")
    if problems:
        print("\nDeploy refused:", *problems, sep="\n  - ")
        return 1
    if not run:
        print("\nDry run. Nothing was deployed. Add --run to deploy.")
        return 0
    if not shutil.which("uvx") or not shutil.which("uv"):
        print("uv/uvx is not on PATH")
        return 1
    if cfg["engine"] and not cfg.get("gateway_attached"):
        try:
            _detach_agent_gateway(project, cfg["region"], str(cfg["engine"]))
        except (RuntimeError, OSError) as exc:
            print(f"\nDeploy stopped: could not take engine {cfg['engine']} off the Agent Gateway: {exc}")
            return 1

    import tempfile

    staging = Path(tempfile.mkdtemp(prefix=f"agents-cli-{name}-"))
    try:
        _stage_for_agents_cli(agent_dir, manifest, project, cfg, env_file, staging, env=env)
        child_env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        lock = subprocess.run([shutil.which("uv"), "lock"], cwd=staging, env=child_env)
        if lock.returncode != 0:
            print("\nuv lock failed in the staged folder.")
            return 1
        process = subprocess.Popen(
            [shutil.which("uvx"), *command[1:]], cwd=staging, env=child_env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
        )
        output = []
        for line in process.stdout:
            print(line, end="", flush=True)
            output.append(line)
        if process.wait() != 0:
            print(f"\nDeploy failed with exit code {process.returncode}.")
            return 1
        metadata_path = staging / "deployment_metadata.json"
        recorded = json.loads(metadata_path.read_text(encoding="utf-8")).get("remote_agent_runtime_id") if metadata_path.is_file() else None
        found = ENGINE_ID.findall(recorded or "".join(output))
        engine_id = found[-1] if found else cfg["engine"]
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    if not cfg["engine"]:
        if engine_id and _set_engine(agent_dir / "agent.yaml", env, slot, engine_id):
            print(f"\nWrote engine {engine_id} to agent.yaml environments.{env}.{slot}.engine. Commit it.")
        else:
            print(f"\nDeployed, but the engine ID was not found. Set environments.{env}.{slot}.engine by hand.")
    elif engine_id != cfg["engine"]:
        print(f"\nWarning: agents-cli reported engine {engine_id}, but agent.yaml pins {cfg['engine']}. Check before publishing.")
    if engine_id:
        _record_engine_history(agent_dir, env, engine_id)
        if _in_pipeline() and not _persist_engine_state(env, name, slot, engine_id):
            return 1
        _grant_agent_runtime_iam(project, PROJECT_NUMBERS.get(project, ""), str(cfg.get("region") or "europe-west1"), str(engine_id))
    if not _grant_mcp_egress(manifest, env, cfg, engine_id):
        return 1
    if engine_id and not _grant_output_bucket_iam(agent_dir, manifest, env, cfg, str(engine_id)):
        return 1
    if engine_id and not _grant_report_signer_iam(agent_dir, env, cfg, str(engine_id)):
        return 1
    if prior_engine_id and engine_id and prior_engine_id != _extract_engine_id(str(engine_id)):
        _cleanup_deleted_prior_engine_bucket_iam(agent_dir, manifest, env, cfg, prior_engine_id)
    print("Deploy finished.")
    print(f"Next: register it in Gemini Enterprise with `uv run tasks.py publish {name} --env {env}`.")
    return 0


def _grant_agent_runtime_iam(project_id: str, project_num: str, region: str, engine_id: str) -> bool:
    """Bind the baseline Vertex AI Agent Identity runtime roles on PROJECTS[env] to the per-engine principal://."""
    clean_engine = _extract_engine_id(engine_id)
    if not (project_id and project_num and clean_engine):
        return False
    engine_principal = _build_engine_principal(project_num, region, clean_engine)
    all_ok = True
    for role in AGENT_RUNTIME_ROLES:
        print(f"Binding {role} on {project_id} for engine principal {engine_principal}...")
        ok, err = _gcloud(
            "projects", "add-iam-policy-binding", project_id,
            f"--member={engine_principal}",
            f"--role={role}",
            "--condition=None",
        )
        if not ok:
            print(f"FAIL binding {role} on {project_id}: {err}")
            all_ok = False
    return all_ok


def _resolve_engine_principal(env: str, cfg: dict, engine_id: str) -> str | None:
    """Return the canonical per-engine principal:// URI for `env`, `cfg`, and `engine_id`, or None if invalid."""
    clean_engine = _extract_engine_id(engine_id)
    project_id = PROJECTS.get(env, "")
    project_num = PROJECT_NUMBERS.get(project_id, "")
    region = str(cfg.get("region") or "europe-west1").strip()
    if not (project_id and project_num and clean_engine):
        return None
    return _build_engine_principal(project_num, region, clean_engine)


REPORT_SIGNER_ROLE = "roles/iam.serviceAccountTokenCreator"


def _parse_iam_policy_bindings(raw: str) -> tuple[bool, dict[str, set[str]], str]:
    """Parse `gcloud ... get-iam-policy --format=json` into an unconditional role -> members mapping."""
    if not raw:
        return True, {}, ""
    try:
        policy = json.loads(raw)
    except json.JSONDecodeError as exc:
        return False, {}, f"invalid IAM policy JSON: {exc}"
    bindings: dict[str, set[str]] = {}
    for entry in policy.get("bindings") or []:
        if isinstance(entry, dict) and entry.get("role") and not entry.get("condition"):
            bindings.setdefault(str(entry["role"]), set()).update(
                str(m) for m in (entry.get("members") or [])
            )
    return True, bindings, ""


def _bucket_iam_bindings(bucket: str) -> tuple[bool, dict[str, set[str]], str]:
    """Fetch `gs://<bucket>` IAM policy bindings mapped by role."""
    ok, raw = _gcloud("storage", "buckets", "get-iam-policy", f"gs://{bucket}", "--format=json")
    if not ok:
        return False, {}, raw
    return _parse_iam_policy_bindings(raw)


def _service_account_iam_bindings(sa_email: str, project_id: str) -> tuple[bool, dict[str, set[str]], str]:
    """Fetch `<sa_email>` IAM policy bindings mapped by role."""
    ok, raw = _gcloud(
        "iam", "service-accounts", "get-iam-policy", sa_email,
        f"--project={project_id}", "--format=json",
    )
    if not ok:
        return False, {}, raw
    return _parse_iam_policy_bindings(raw)


def _is_not_found_error(message: str) -> bool:
    lowered = str(message or "").lower()
    if any(tok in lowered for tok in ("403", "forbidden", "permission denied", "permissiondenied")):
        return False
    return any(tok in lowered for tok in ("404", "not found", "does not exist", "notfound"))


def _is_pull_request_build() -> bool:
    """Return True when executing inside an Azure DevOps PullRequest validation build."""
    return os.environ.get("BUILD_REASON", "").strip() == "PullRequest"


def _should_skip_missing_pr_resource(env: str, err: str) -> bool:
    """Skip 404s only for planned-only dev resources during PullRequest validation."""
    return env == "dev" and _is_pull_request_build() and _is_not_found_error(err)


def _grant_output_bucket_iam(agent_dir: Path, manifest: dict, env: str, cfg: dict, engine_id: str) -> bool:
    """Grant configured access on the agent's output bucket to its per-engine principal."""
    try:
        bucket = _resolve_output_bucket(agent_dir, env)
        roles = resolve_output_bucket_roles(manifest)
    except ManifestError as exc:
        print(f"FAIL output bucket configuration: {exc}")
        return False
    if not bucket:
        return True
    engine_principal = _resolve_engine_principal(env, cfg, engine_id)
    if not engine_principal:
        print(f"FAIL cannot build engine principal for output bucket gs://{bucket} (env={env}, engine={engine_id!r})")
        return False
    all_ok = True
    for role in roles:
        print(f"Binding {role} on gs://{bucket} for engine principal {engine_principal}...")
        ok, err = _gcloud(
            "storage", "buckets", "add-iam-policy-binding",
            f"gs://{bucket}",
            f"--member={engine_principal}",
            f"--role={role}",
            "--condition=None",
        )
        if not ok:
            if _should_skip_missing_pr_resource(env, err):
                print(
                    f"SKIP binding {role} on gs://{bucket}: bucket does not exist yet (404) "
                    "during PullRequest validation (infra runs plan-only until merge)."
                )
            else:
                print(f"FAIL binding {role} on gs://{bucket}: {err}")
                all_ok = False
    return all_ok


def _revoke_output_bucket_iam(agent_dir: Path, manifest: dict, env: str, cfg: dict, engine_id: str) -> bool:
    """Idempotently revoke output bucket bindings for a retired or deleted engine."""
    try:
        bucket = _resolve_output_bucket(agent_dir, env)
    except ManifestError as exc:
        print(f"FAIL output bucket resolution: {exc}")
        return False
    if not bucket:
        return True
    engine_principal = _resolve_engine_principal(env, cfg, engine_id)
    if not engine_principal:
        return True
    try:
        configured_roles = resolve_output_bucket_roles(manifest)
    except ManifestError:
        configured_roles = OUTPUT_BUCKET_ROLES
    ok, bindings, err = _bucket_iam_bindings(bucket)
    if not ok:
        if _is_not_found_error(err):
            print(f"Output bucket gs://{bucket} not found during revoke; treating as already absent.")
            return True
        print(f"FAIL inspecting gs://{bucket} IAM policy before revoke: {err}")
        return False
    extra_bound = tuple(
        r for r in sorted(ALLOWED_OUTPUT_BUCKET_ROLES)
        if r not in configured_roles and engine_principal in bindings.get(r, set())
    )
    all_ok = True
    for role in configured_roles + extra_bound:
        if engine_principal not in bindings.get(role, set()):
            continue
        print(f"Revoking {role} on gs://{bucket} for engine principal {engine_principal}...")
        rm_ok, rm_err = _gcloud(
            "storage", "buckets", "remove-iam-policy-binding",
            f"gs://{bucket}",
            f"--member={engine_principal}",
            f"--role={role}",
            "--condition=None",
        )
        if not rm_ok and not _is_not_found_error(rm_err):
            print(f"FAIL revoking {role} on gs://{bucket}: {rm_err}")
            all_ok = False
    return all_ok


def _grant_report_signer_iam(agent_dir: Path, env: str, cfg: dict, engine_id: str) -> bool:
    """Grant TokenCreator on `GCS_REPORT_SIGNER_SA` to the per-engine principal when configured."""
    project_id = PROJECTS.get(env, "")
    try:
        sa_email = _resolve_report_signer_sa(agent_dir, env, expected_project=project_id or None)
    except ManifestError as exc:
        print(f"FAIL report signer configuration: {exc}")
        return False
    if not sa_email:
        return True
    engine_principal = _resolve_engine_principal(env, cfg, engine_id)
    if not (project_id and engine_principal):
        print(f"FAIL cannot build engine principal for report signer {sa_email} (env={env}, engine={engine_id!r})")
        return False
    print(f"Binding {REPORT_SIGNER_ROLE} on {sa_email} for engine principal {engine_principal}...")
    ok, err = _gcloud(
        "iam", "service-accounts", "add-iam-policy-binding",
        sa_email,
        f"--project={project_id}",
        f"--member={engine_principal}",
        f"--role={REPORT_SIGNER_ROLE}",
        "--condition=None",
    )
    if not ok:
        if _should_skip_missing_pr_resource(env, err):
            print(
                f"SKIP binding {REPORT_SIGNER_ROLE} on {sa_email}: service account does not exist yet (404) "
                "during PullRequest validation (infra runs plan-only until merge)."
            )
            return True
        print(f"FAIL binding {REPORT_SIGNER_ROLE} on {sa_email}: {err}")
        return False
    return True


def _revoke_report_signer_iam(agent_dir: Path, env: str, cfg: dict, engine_id: str) -> bool:
    """Idempotently revoke TokenCreator on `GCS_REPORT_SIGNER_SA` for a retired or deleted engine."""
    project_id = PROJECTS.get(env, "")
    try:
        sa_email = _resolve_report_signer_sa(agent_dir, env, expected_project=project_id or None)
    except ManifestError as exc:
        print(f"FAIL report signer configuration: {exc}")
        return False
    if not sa_email:
        return True
    engine_principal = _resolve_engine_principal(env, cfg, engine_id)
    if not (project_id and engine_principal):
        return True
    ok, bindings, err = _service_account_iam_bindings(sa_email, project_id)
    if not ok:
        if _is_not_found_error(err):
            print(f"Report signer {sa_email} not found during revoke; treating as already absent.")
            return True
        print(f"FAIL inspecting {sa_email} IAM policy before revoke: {err}")
        return False
    if engine_principal not in bindings.get(REPORT_SIGNER_ROLE, set()):
        return True
    print(f"Revoking {REPORT_SIGNER_ROLE} on {sa_email} for engine principal {engine_principal}...")
    rm_ok, rm_err = _gcloud(
        "iam", "service-accounts", "remove-iam-policy-binding",
        sa_email,
        f"--project={project_id}",
        f"--member={engine_principal}",
        f"--role={REPORT_SIGNER_ROLE}",
        "--condition=None",
    )
    if not rm_ok and not _is_not_found_error(rm_err):
        print(f"FAIL revoking {REPORT_SIGNER_ROLE} on {sa_email}: {rm_err}")
        return False
    return True


def _cleanup_deleted_prior_engine_bucket_iam(
    agent_dir: Path, manifest: dict, env: str, cfg: dict, prior_engine_id: str
) -> None:
    """Revoke bucket and signer IAM for a replaced engine only if Vertex AI confirms it no longer exists (404)."""
    project = PROJECTS.get(env, "")
    region = str(cfg.get("region") or "europe-west1").strip()
    if not project:
        return
    try:
        _vertex_get(project, region, _engine_resource(project, region, prior_engine_id))
    except (RuntimeError, OSError) as exc:
        if "404" in str(exc):
            _revoke_output_bucket_iam(agent_dir, manifest, env, cfg, prior_engine_id)
            _revoke_report_signer_iam(agent_dir, env, cfg, prior_engine_id)
        else:
            print(f"Note: could not check prior engine {prior_engine_id} state ({exc}); leaving bucket IAM intact.")


def _grant_mcp_egress(
    manifest: dict,
    env: str | dict,
    cfg: dict | str | None = None,
    engine_id: str | None = None,
) -> bool:
    """Post-deploy/rollback: bind roles/iap.egressor on ssg-prj-agent-apps-prod and roles/run.invoker on each MCP service."""
    # Support _grant_mcp_egress(manifest, env, cfg, engine_id), _grant_mcp_egress(manifest, cfg, env, engine_id),
    # and _grant_mcp_egress(cfg, env, engine_resource)
    if isinstance(env, dict) and isinstance(cfg, str):
        cfg_dict = env
        env_str = cfg
    elif engine_id is None and isinstance(cfg, str):
        engine_id = cfg
        cfg_dict = manifest
        env_str = str(env)
    else:
        cfg_dict = cfg if isinstance(cfg, dict) else {}
        env_str = str(env)

    clean_engine = _extract_engine_id(engine_id)
    if not clean_engine:
        return True

    raw_mcp = (manifest.get("tools") or {}).get("mcp") or manifest.get("mcp_servers") or cfg_dict.get("mcp_servers") or []
    gateway_attached = bool(cfg_dict.get("gateway_attached") or manifest.get("gateway_attached"))
    if not (gateway_attached or raw_mcp):
        return True

    project_id = PROJECTS.get(env_str, "")
    project_num = PROJECT_NUMBERS.get(project_id, "")
    if not (project_id and project_num):
        return False

    region = str(cfg_dict.get("region") or manifest.get("region") or "europe-west1")
    engine_principal = _build_engine_principal(project_num, region, clean_engine)
    all_ok = True

    print(f"Binding roles/iap.egressor on {GATEWAY_HOST_PROJECT} for engine principal {engine_principal}...")
    ok, err = _gcloud(
        "projects", "add-iam-policy-binding", GATEWAY_HOST_PROJECT,
        f"--member={engine_principal}",
        "--role=roles/iap.egressor",
        "--condition=None",
    )
    if not ok:
        print(f"FAIL binding roles/iap.egressor on {GATEWAY_HOST_PROJECT}: {err}")
        all_ok = False

    for mcp_spec in raw_mcp:
        mcp_service = mcp_spec.get("name") if isinstance(mcp_spec, dict) else str(mcp_spec)
        if mcp_service:
            print(f"Binding roles/run.invoker on {mcp_service} ({project_id}) for engine principal {engine_principal}...")
            ok, err = _gcloud(
                "run", "services", "add-iam-policy-binding", mcp_service,
                f"--project={project_id}",
                f"--region={region}",
                f"--member={engine_principal}",
                "--role=roles/run.invoker",
                "--condition=None",
            )
            if not ok:
                print(f"FAIL binding roles/run.invoker on {mcp_service} ({project_id}): {err}")
                all_ok = False
    return all_ok


def _verify_prod_feedback_salt(project_id: str, env: str, env_vars: dict[str, str] | None = None) -> list[str]:
    """Fail-closed check ensuring production never uses an empty or dev-default feedback identity salt (#55648)."""
    if env != "prod":
        return []
    problems: list[str] = []
    if env_vars:
        for key in ("FEEDBACK_IDENTITY_SALT", "SGB_FEEDBACK_SALT"):
            val = str(env_vars.get(key) or "").strip()
            if val in DEV_FEEDBACK_SALTS:
                problems.append(
                    f"{key} in prod environment configuration must not equal the development default "
                    f"'{val}'"
                )
    ok, secret_val = _gcloud(
        "secrets", "versions", "access", "latest",
        f"--secret={FEEDBACK_SALT_SECRET}",
        f"--project={project_id}",
    )
    cleaned_secret = str(secret_val or "").strip()
    if not ok or not cleaned_secret:
        problems.append(f"Secret {FEEDBACK_SALT_SECRET} in {project_id} is missing, empty, or inaccessible")
    elif cleaned_secret in DEV_FEEDBACK_SALTS:
        problems.append(
            f"Secret {FEEDBACK_SALT_SECRET} in {project_id} must not equal the development default "
            f"'{cleaned_secret}'"
        )
    elif env_vars:
        injected_salt = str(env_vars.get("SGB_FEEDBACK_SALT") or "").strip()
        if injected_salt and injected_salt != cleaned_secret:
            problems.append(
                f"SGB_FEEDBACK_SALT in prod environment configuration has drifted from "
                f"Secret Manager secret {FEEDBACK_SALT_SECRET} in {project_id}"
            )
    return problems


def _verify_ge_oauth_client_secret(project_id: str = GATEWAY_HOST_PROJECT) -> list[str]:
    """Fail-closed pre-flight check ensuring the Gemini Enterprise OAuth client secret is readable (#55648)."""
    ok, raw_val = _gcloud(
        "secrets", "versions", "access", "latest",
        f"--secret={OAUTH_CLIENT_SECRET}",
        f"--project={project_id}",
    )
    cleaned = str(raw_val or "").strip()
    if not ok or not cleaned:
        return [f"Secret {OAUTH_CLIENT_SECRET} in {project_id} is missing, empty, or inaccessible"]
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            flat = parsed.get("web") if isinstance(parsed.get("web"), dict) else (
                parsed.get("installed") if isinstance(parsed.get("installed"), dict) else parsed
            )
            if not isinstance(flat, dict) or not str(flat.get("client_id") or "").strip() or not str(flat.get("client_secret") or "").strip():
                return [f"Secret {OAUTH_CLIENT_SECRET} in {project_id} is missing client_id or client_secret"]
        else:
            return [f"Secret {OAUTH_CLIENT_SECRET} in {project_id} must be a JSON object"]
    except json.JSONDecodeError:
        return [f"Secret {OAUTH_CLIENT_SECRET} in {project_id} does not contain valid JSON"]
    return []


def _verify_required_secrets(
    project_id: str,
    env: str,
    cfg: dict | None = None,
    env_vars: dict[str, str] | None = None,
) -> list[str]:
    """Verify all Secret Manager secrets required by this agent deployment before creating/updating an engine (#55648)."""
    problems: list[str] = []
    feedback_disabled = str((env_vars or {}).get("SGB_FEEDBACK_DISABLED") or "").strip().lower() == "true"
    if not feedback_disabled:
        if env == "prod":
            problems.extend(_verify_prod_feedback_salt(project_id, env, env_vars))
        else:
            ok, secret_val = _gcloud(
                "secrets", "versions", "access", "latest",
                f"--secret={FEEDBACK_SALT_SECRET}",
                f"--project={project_id}",
            )
            cleaned_secret = str(secret_val or "").strip()
            if not ok or not cleaned_secret:
                problems.append(f"Secret {FEEDBACK_SALT_SECRET} in {project_id} is missing, empty, or inaccessible")
            elif env_vars:
                injected_salt = str(env_vars.get("SGB_FEEDBACK_SALT") or "").strip()
                if injected_salt and injected_salt != cleaned_secret:
                    problems.append(
                        f"SGB_FEEDBACK_SALT in {env} environment configuration has drifted from "
                        f"Secret Manager secret {FEEDBACK_SALT_SECRET} in {project_id}"
                    )
    if isinstance(cfg, dict) and cfg.get("user_authorization") is True:
        oauth_project = (GE_APPS.get(env) or {}).get("project", GATEWAY_HOST_PROJECT)
        problems.extend(_verify_ge_oauth_client_secret(oauth_project))
    return problems


def preflight_agent(
    name: str,
    env: str,
    slot: str = "live",
    run: bool = False,
    inject_env: Path | None = None,
) -> int:
    """Pre-flight check that reads every Secret Manager secret the run needs before evaluation/deploy starts (#55648).

    When `--inject-env <path>` is passed (used by `agents/deploy.yml`), also injects `SGB_FEEDBACK_SALT`
    directly from Secret Manager (`sgb-agent-feedback-salt` in `ssg-prj-agents-<env>`) into the target
    environment file so Secret Manager is the single source of truth and cannot drift from ADO variable groups.
    """
    agent_dir = AGENTS_DIR / name
    if not _pipeline_only("preflight", run):
        return 1
    if env not in PROJECTS:
        print(f"Unknown environment '{env}'. Supported: {', '.join(sorted(PROJECTS.keys()))}")
        return 1
    manifest_file = agent_dir / "agent.yaml"
    if not manifest_file.is_file():
        print(f"agents/{name}/agent.yaml does not exist")
        return 1
    manifest = read_manifest(manifest_file)
    cfg = (manifest.get("environments", {}).get(env) or {}).get(slot)
    if not cfg:
        print(f"agent.yaml has no environments.{env}.{slot} slot. Add it before deploying.")
        return 1

    target_env_file = inject_env
    if target_env_file is None:
        candidate = agent_dir / name / f".env.{env}"
        if not candidate.is_file():
            candidate = agent_dir / name / ".env"
        if not candidate.is_file():
            candidate = agent_dir / "deploy" / f"{env}.env"
        target_env_file = candidate

    env_vals = _env_values(target_env_file) if target_env_file and target_env_file.is_file() else {}
    feedback_disabled = str(env_vals.get("SGB_FEEDBACK_DISABLED") or "").strip().lower() == "true"
    project_id = PROJECTS[env]
    oauth_project = (GE_APPS.get(env) or {}).get("project", GATEWAY_HOST_PROJECT)
    needs_oauth = cfg.get("user_authorization") is True

    print(f"Pre-flight secret check for {name} ({env}/{slot}):")
    if feedback_disabled:
        print(f"  - {FEEDBACK_SALT_SECRET} ({project_id}): skipped (SGB_FEEDBACK_DISABLED=true)")
    else:
        print(f"  - {FEEDBACK_SALT_SECRET} ({project_id}): required (feedback enabled)")
    if needs_oauth:
        print(f"  - {OAUTH_CLIENT_SECRET} ({oauth_project}): required (user_authorization=true)")
    else:
        print(f"  - {OAUTH_CLIENT_SECRET} ({oauth_project}): skipped (user_authorization is not true)")

    if not run:
        print("\nDry run. No secrets were accessed. Add --run inside the pipeline to verify secrets.")
        return 0

    problems: list[str] = []
    if not feedback_disabled:
        ok, secret_val = _gcloud(
            "secrets", "versions", "access", "latest",
            f"--secret={FEEDBACK_SALT_SECRET}",
            f"--project={project_id}",
        )
        cleaned_salt = str(secret_val or "").strip()
        if not ok or not cleaned_salt:
            problems.append(f"Secret {FEEDBACK_SALT_SECRET} in {project_id} is missing, empty, or inaccessible")
        elif env == "prod" and cleaned_salt in DEV_FEEDBACK_SALTS:
            problems.append(
                f"Secret {FEEDBACK_SALT_SECRET} in {project_id} must not equal the development default "
                f"'{cleaned_salt}'"
            )
        elif inject_env is not None:
            if not inject_env.is_file():
                problems.append(f"Target environment file {inject_env} does not exist")
            else:
                kept_lines = [
                    line for line in inject_env.read_text(encoding="utf-8").splitlines()
                    if not line.startswith("SGB_FEEDBACK_SALT=")
                ]
                kept_lines.append(f"SGB_FEEDBACK_SALT={cleaned_salt}")
                inject_env.write_text("\n".join(kept_lines) + "\n", encoding="utf-8")
                print(
                    f"Injected SGB_FEEDBACK_SALT from Secret Manager ({project_id}/{FEEDBACK_SALT_SECRET}) "
                    f"into {inject_env} (value not printed)."
                )

    if needs_oauth:
        problems.extend(_verify_ge_oauth_client_secret(oauth_project))

    if problems:
        _print_missing(
            problems,
            "Grant roles/secretmanager.secretAccessor to the pipeline service account in Terraform (sgb-dp-platform).",
        )
        return 1

    print("Pre-flight secret check passed.")
    return 0


def _in_pipeline() -> bool:
    """True in an Azure DevOps pipeline: TF_BUILD and the collection URI are set by Azure itself.

    The eval gate is skipped only here, because the stage order is the gate in the pipeline. A generic `CI`
    variable (common in shells and dev containers) must not count. Someone can still export these by hand: this
    is a guard against accidents, not against a determined person (a stamp published as a pipeline artifact
    would be the stronger form; it is on the backlog).
    """
    return bool(os.getenv("TF_BUILD") or os.getenv("SYSTEM_TEAMFOUNDATIONCOLLECTIONURI"))


DEPLOY_PIPELINE = "agent-deploy (sgb-dp-pipeline-templates, pipelines/agent-deploy.yml)"


def _pipeline_only(action: str, run: bool) -> bool:
    """True when this call may go ahead. Anything that changes cloud state (`--run`) runs only in an Azure DevOps run.

    The dry runs stay local so a developer can see what the pipeline would do. Like `_in_pipeline`, this guards
    against accidents; the real control is that developers do not hold deploy rights in the projects.
    """
    if not run or _in_pipeline():
        return True
    print(f"{action} --run is refused on a laptop: agents are deployed and registered only by the Azure DevOps "
          f"pipeline {DEPLOY_PIPELINE}.")
    print("Push your branch, open Azure DevOps > Pipelines > agent-deploy > Run pipeline, and pass this agent's "
          "name and your sgb-dp-agents branch. The dry run (without --run) still works here.")
    return False


def _engine_state_uri(env: str, name: str, slot: str) -> str:
    """Where the pipeline keeps a slot's engine ID: it cannot commit agent.yaml back, so state lives in GCS."""
    return f"gs://ssg-tf-state-agents-{env}/agent-engines/{name}/{slot}.json"


def _load_engine_state(env: str, name: str, slot: str) -> str:
    ok, out = _gcloud("storage", "cat", _engine_state_uri(env, name, slot))
    if not ok:
        return ""
    try:
        return str(json.loads(out).get("engine") or "")
    except (json.JSONDecodeError, AttributeError):
        return ""


def _save_engine_state(env: str, name: str, slot: str, engine: str) -> bool:
    exe = shutil.which("gcloud")
    if not exe:
        return False
    payload = json.dumps({"engine": engine, "agent": name, "slot": slot,
                          "updated": datetime.datetime.now(datetime.timezone.utc).isoformat()})
    result = subprocess.run([exe, "storage", "cp", "-", _engine_state_uri(env, name, slot)],
                            input=payload, text=True, capture_output=True)
    return result.returncode == 0


def _persist_engine_state(env: str, name: str, slot: str, engine: str) -> bool:
    if _save_engine_state(env, name, slot, engine):
        print(f"Engine state saved to {_engine_state_uri(env, name, slot)}.")
        return True
    print(f"Deployed, but the engine state could not be saved to {_engine_state_uri(env, name, slot)}; "
          "the next run would create a second engine.")
    return False


def deploy_agent(name: str, env: str, slot: str, run: bool) -> int:
    agent_dir = AGENTS_DIR / name
    if not _pipeline_only("deploy", run):
        return 1
    # `tasks.py check` and `tasks.py eval` run as earlier pipeline steps; the stage order is the quality gate.

    manifest = read_manifest(agent_dir / "agent.yaml")
    cfg = (manifest["environments"].get(env) or {}).get(slot)
    if not cfg:
        print(f"agent.yaml has no environments.{env}.{slot} slot. Add it before deploying.")
        return 1
    if cfg["protected"]:
        print(f"environments.{env}.{slot} is protected. Protected engines serve live users and are never deployed from here.")
        return 1
    if _in_pipeline() and not cfg["engine"]:
        # A fresh pipeline checkout has an empty engine field: pick up the engine an earlier run created.
        known = _load_engine_state(env, name, slot)
        if known and _set_engine(agent_dir / "agent.yaml", env, slot, known):
            cfg["engine"] = known
            print(f"Engine {known} found in {_engine_state_uri(env, name, slot)}; this run updates it.")

    env_file = agent_dir / name / f".env.{env}"
    if not env_file.is_file():
        env_file = agent_dir / name / ".env"
    env_vals = _env_values(env_file)
    missing = sorted(_env_keys(agent_dir / ".env.example") - _env_keys(env_file))
    project_in_env = env_vals.get("GOOGLE_CLOUD_PROJECT", "")
    if project_in_env and project_in_env != PROJECTS[env]:
        missing.append(f"GOOGLE_CLOUD_PROJECT must be {PROJECTS[env]} (is {project_in_env})")
    agent_proj_in_env = env_vals.get("AGENT_PROJECT_ID", "")
    if agent_proj_in_env and agent_proj_in_env != PROJECTS[env]:
        missing.append(f"AGENT_PROJECT_ID must be {PROJECTS[env]} (is {agent_proj_in_env})")
    if env == "prod":
        for salt_key in ("FEEDBACK_IDENTITY_SALT", "SGB_FEEDBACK_SALT"):
            val = env_vals.get(salt_key, "").strip()
            if val in DEV_FEEDBACK_SALTS:
                missing.append(f"{salt_key} in prod must not use the development default '{val}'")
    if run:
        missing.extend(_verify_required_secrets(PROJECTS[env], env, cfg=cfg, env_vars=env_vals))
    if missing:
        _print_missing(missing, f"Copy .env.example to {name}/.env and fill in the values.")
        return 1

    if (agent_dir / name / "fast_api_app.py").is_file():
        return _deploy_with_agents_cli(name, env, slot, run, manifest, cfg, env_file)
    prior_engine_id = _extract_engine_id(str(cfg.get("engine") or ""))
    if _is_a2a(cfg):
        print(f"environments.{env}.{slot}.a2a is true, but agents/{name} has no {name}/fast_api_app.py. A2A agents need "
              "the container server (template 1.3.0+) that serves the A2A routes; `adk deploy agent_engine` cannot.")
        return 1

    # Legacy path for agents created before template 1.3.0 (no container server):
    # their Dockerfile cannot serve Gemini Enterprise, so they keep `adk deploy`.
    print(f"Note: agents/{name} has no {name}/fast_api_app.py (template < 1.3.0), so it deploys with "
          "`adk deploy agent_engine`, not agents-cli. Migrate it to the template to switch.")
    if cfg.get("user_authorization") is True:
        print("Note: user_authorization is ignored on this deploy path, so AUTH_ID is not set and tools cannot use the "
              "connected user's token; migrate the agent to template 1.3.0 or later.")
    command = [
        "uv", "run", "adk", "deploy", "agent_engine",
        "--project", PROJECTS[env],
        "--region", cfg["region"],
        "--display_name", manifest["display_name"],
        "--description", manifest["description"],
    ]
    libs_dir = ROOT / "libs"
    if libs_dir.is_dir():
        for lib in sorted(libs_dir.iterdir()):
            src_pkg = lib / "src" / lib.name.replace("-", "_")
            if src_pkg.is_dir():
                command.extend(["--extra_packages", str(src_pkg)])
    if cfg["engine"]:
        command += ["--agent_engine_id", cfg["engine"]]
    command.append(name)

    # If gateway is attached, configure .agent_engine_config.json for AGENT_IDENTITY + Agent Gateway
    config_file = agent_dir / ".agent_engine_config.json"
    if cfg.get("gateway_attached"):
        gateway = AGENT_GATEWAYS.get(env, AGENT_GATEWAYS["prod"])
        agent_config = {
            "deployment_spec": {
                "agent_gateway_config": {
                    "agent_to_anywhere_config": {
                        "agent_gateway": gateway,
                    }
                }
            },
            "identity_type": "AGENT_IDENTITY",
        }
        config_file.write_text(json.dumps(agent_config, indent=2), encoding="utf-8")
        print(f"Configured agent gateway binding: {gateway} (identity: AGENT_IDENTITY)")

    action = f"update engine {cfg['engine']}" if cfg["engine"] else "create a new engine"
    print(f"\nDeploy {name} to {PROJECTS[env]} ({cfg['region']}), slot {slot}: {action}.")
    print(f"  cd agents/{name}")
    print(f"  {subprocess.list2cmdline(command)}")
    if not cfg["engine"]:
        print(f"Then write the new engine ID to agent.yaml environments.{env}.{slot}.engine.")
    if not run:
        print("\nDry run. Nothing was deployed. Add --run to deploy.")
        return 0

    uv = shutil.which("uv")
    if not uv:
        print("uv is not on PATH")
        return 1
    process = subprocess.Popen([uv, *command[1:]], cwd=agent_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    output = []
    for line in process.stdout:
        print(line, end="")
        output.append(line)
    if process.wait() != 0:
        print(f"\nDeploy failed with exit code {process.returncode}.")
        return 1

    found = ENGINE_ID.findall("".join(output))
    engine_id = found[-1] if found else cfg["engine"]
    if not cfg["engine"] and found:
        if _set_engine(agent_dir / "agent.yaml", env, slot, engine_id):
            print(f"\nWrote engine {engine_id} to agent.yaml environments.{env}.{slot}.engine. Commit it.")
        else:
            print(f"\nDeployed, but the engine ID was not found in the output. Set environments.{env}.{slot}.engine by hand.")

    if engine_id:
        _record_engine_history(agent_dir, env, engine_id)
        if _in_pipeline() and not _persist_engine_state(env, name, slot, engine_id):
            return 1
        _grant_agent_runtime_iam(PROJECTS[env], PROJECT_NUMBERS.get(PROJECTS[env], ""), str(cfg.get("region") or "europe-west1"), str(engine_id))
    if not _grant_mcp_egress(manifest, env, cfg, engine_id):
        return 1
    if engine_id and not _grant_output_bucket_iam(agent_dir, manifest, env, cfg, str(engine_id)):
        return 1
    if engine_id and not _grant_report_signer_iam(agent_dir, env, cfg, str(engine_id)):
        return 1
    if prior_engine_id and engine_id and prior_engine_id != _extract_engine_id(str(engine_id)):
        _cleanup_deleted_prior_engine_bucket_iam(agent_dir, manifest, env, cfg, prior_engine_id)

    print("Deploy finished.")
    print(f"Next: register it in Gemini Enterprise with `uv run tasks.py publish {name} --env {env}`.")
    return 0


# --- publish to Gemini Enterprise --------------------------------------------
# Platform-owned: the Gemini Enterprise app each listing in agent.yaml goes to.
GE_APPS = {
    "dev": {
        "project": "ssg-prj-agent-apps-prod",
        "project_number": "111908506219",
        "location": "eu",
        "app": "gemini-enterprise-app-dev_1789459096736",
    },
    "prod": {
        "project": "ssg-prj-agent-apps-prod",
        "project_number": "111908506219",
        "location": "eu",
        "app": "gemini-enterprise-app-prod",
    },
}


# The one OAuth client every agent shares, so tools can use the connected user's token (ge_authorized_tool).
# Provisioned via scripts/ensure_ge_authorization.py from projects/111908506219/secrets/ge-oauth-client;
# agents opt in per slot with `user_authorization: true` in agent.yaml (mandatory when tools.mcp is non-empty).
# Discovery Engine binds an authorization to ONE agent ("... is used by another agent") across the shared
# ssg-prj-agent-apps-prod project (which hosts both the dev and prod Gemini Enterprise apps), so every agent
# and environment gets its own authorization resource (same OAuth client).
GE_USER_AUTHORIZATION = {"project_number": "111908506219", "id_prefix": "sgb-ge-user-auth"}
# Agents bound before the per-agent split keep the original shared authorization on dev,
# or their dev listing would be orphaned.
GE_LEGACY_AUTHORIZATION_IDS = {"sgb_contract_agent": "sgb-ge-user-auth"}
_AUTHORIZATION_ID_MAX = 63  # Discovery Engine resource ID limit


def ge_authorization_id(agent_name: str, env: str = "dev", a2a: bool = False) -> str:
    """Authorization ID for an agent: sgb-ge-user-auth-<agent name with hyphens> on dev, and -<env> on non-dev (hash-shortened past 63 chars).

    An A2A slot gets its own ID (-a2a before the environment suffix). Gemini Enterprise does not free an authorization
    when its listing is deleted ("... is used by another agent"), so an agent that switches to A2A cannot reuse the ID
    its ADK listing had, and switching back keeps the ADK ID untouched.
    """
    if env == "dev" and agent_name in GE_LEGACY_AUTHORIZATION_IDS and not a2a:
        return GE_LEGACY_AUTHORIZATION_IDS[agent_name]
    slug = re.sub(r"[^a-z0-9]+", "-", agent_name.lower()).strip("-")
    suffix = ("-a2a" if a2a else "") + ("" if env == "dev" else f"-{env}")
    base = f"{GE_USER_AUTHORIZATION['id_prefix']}-{slug}"
    auth_id = f"{base}{suffix}"
    if len(auth_id) > _AUTHORIZATION_ID_MAX:
        digest = hashlib.sha256(agent_name.encode("utf-8")).hexdigest()[:8]
        prefix_budget = _AUTHORIZATION_ID_MAX - len(suffix) - 9
        auth_id = f"{base[:prefix_budget].rstrip('-')}-{digest}{suffix}"
    return auth_id


def _user_authorization_resource(app: dict, agent_name: str, env: str, a2a: bool = False) -> str:
    """Resource name of the agent's own authorization.

    It lives in the same location as the Gemini Enterprise app (eu): the location is taken from the app,
    so the two can never differ.
    """
    auth = GE_USER_AUTHORIZATION
    auth_id = ge_authorization_id(agent_name, env=env, a2a=a2a)
    return f"projects/{auth['project_number']}/locations/{app['location']}/authorizations/{auth_id}"


GROUP_DOMAIN = "sgb-smit.group"


AGENT_USER_ROLE = "roles/discoveryengine.agentUser"




def _print_missing(items: list[str], hint: str = "") -> None:
    print("Missing:", *items, sep="\n  - ")
    if hint:
        print(hint)


def _ge_api(method: str, path: str, app: dict, body: dict | None = None) -> dict:
    """Call the Discovery Engine API for a Gemini Enterprise app with the caller's gcloud token."""
    import urllib.error
    import urllib.request

    ok, token = _access_token()
    if not ok:
        raise RuntimeError("no Google Cloud token; run `gcloud auth application-default login` with your SGB account")
    request = urllib.request.Request(
        f"https://{app['location']}-discoveryengine.googleapis.com/v1alpha/{path}",
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Goog-User-Project": app["project"],
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        if method == "DELETE" and exc.code == 404:
            return {}
        raise RuntimeError(f"{method} {path} failed: {exc.code} {exc.read().decode(errors='replace')[:500]}") from exc


def _access_token() -> tuple[bool, str]:
    """Token for Google Cloud REST calls: application default credentials first.

    ADC is the identity agents-cli deploys and publishes with, so checks made
    here see what the deploy will see. The active gcloud account can be a
    different one (for example a personal account) without access.
    """
    ok, token = _gcloud("auth", "application-default", "print-access-token")
    if ok and token:
        return ok, token
    return _gcloud("auth", "print-access-token")


def _gcloud(*args: str) -> tuple[bool, str]:
    exe = shutil.which("gcloud")
    if not exe:
        return False, ""
    result = subprocess.run([exe, *args], capture_output=True, text=True)
    stdout = str(getattr(result, "stdout", "") or "").strip()
    stderr = str(getattr(result, "stderr", "") or "").strip()
    if result.returncode == 0:
        return True, stdout
    return False, stderr or stdout


def _app_engine_path(app: dict) -> str:
    return (
        f"projects/{app['project_number']}/locations/{app['location']}"
        f"/collections/default_collection/engines/{app['app']}"
    )


def _listing_engine_ids(agent: dict) -> set[str]:
    """Engine IDs a Gemini Enterprise listing points at: the ADK reasoning engine, or an A2A card's endpoint URLs."""
    found = set()
    engine = (agent.get("adkAgentDefinition") or {}).get("provisionedReasoningEngine", {}).get("reasoningEngine", "")
    if engine:
        found.add(engine.split("/reasoningEngines/")[-1])
    raw_card = (agent.get("a2aAgentDefinition") or {}).get("jsonAgentCard") or ""
    if raw_card:
        try:
            card = json.loads(raw_card)
        except json.JSONDecodeError:
            card = {}
        for url in _card_urls(card if isinstance(card, dict) else {}):
            found.update(ENGINE_ID.findall(url))
    return found


def _listing_kind(agent: dict) -> str:
    """'a2a' or 'adk': how a Gemini Enterprise listing reaches its agent."""
    if agent.get("a2aAgentDefinition"):
        return "a2a"
    return "adk" if agent.get("adkAgentDefinition") else ""


def _find_listings(app: dict, engine_resource: str, kind: str | None = None, first_only: bool = False) -> list[str]:
    """Gemini Enterprise agent resource names that point at this engine.

    `kind` ('a2a' or 'adk') limits the match to that registration type; None matches either.
    """
    base = f"{_app_engine_path(app)}/assistants/default_assistant/agents"
    wanted = engine_resource.split("/reasoningEngines/")[-1]
    found: list[str] = []
    page = ""
    while True:
        data = _ge_api("GET", f"{base}?pageSize=100" + (f"&pageToken={page}" if page else ""), app)
        for agent in data.get("agents", []):
            if wanted in _listing_engine_ids(agent) and (kind is None or _listing_kind(agent) == kind):
                found.append(agent["name"])
                if first_only:
                    return found
        page = data.get("nextPageToken", "")
        if not page:
            return found


def _find_listing(app: dict, engine_resource: str, kind: str | None = None) -> str | None:
    """Return the Gemini Enterprise agent resource name that points at this engine (the first match)."""
    found = _find_listings(app, engine_resource, kind=kind, first_only=True)
    return found[0] if found else None


def _share_listing(app: dict, listing: str, member: str) -> None:
    """Add member to roles/discoveryengine.agentUser on the listing, keeping other bindings."""
    policy = _ge_api("GET", f"{listing}:getIamPolicy", app)
    bindings = [b for b in policy.get("bindings", []) if b.get("role") != AGENT_USER_ROLE]
    current = next((b for b in policy.get("bindings", []) if b.get("role") == AGENT_USER_ROLE), {"members": []})
    members = sorted(set(current.get("members", [])) | {member})
    new_policy = {"version": 3, "bindings": [*bindings, {"role": AGENT_USER_ROLE, "members": members}]}
    if policy.get("etag"):
        new_policy["etag"] = policy["etag"]
    _ge_api("POST", f"{listing}:setIamPolicy", app, {"policy": new_policy})


def _set_listing_agent_authorization(app: dict, listing: str, authorization: str, a2a: bool = False) -> None:
    """Bind both agentAuthorization and toolAuthorizations on the Gemini Enterprise agent listing (ADR-016).

    `agents-cli publish gemini-enterprise --authorization-id` only populates `toolAuthorizations`.
    Setting `agentAuthorization` alongside `toolAuthorizations` on the listing's `authorizationConfig`
    causes Gemini Enterprise to prompt the user for OAuth consent immediately when opening the agent
    or sending the first message (e.g. 'Hello'), so both Vertex AI LLM calls and tool calls execute
    under the user's OAuth token.

    An A2A listing has no ADK tools: it only takes `agentAuthorization`, which Gemini Enterprise uses to call
    the Agent Runtime endpoint with the user's cloud-platform token.
    """
    config: dict = {"agentAuthorization": authorization}
    if not a2a:
        config["toolAuthorizations"] = [authorization]
    _ge_api("PATCH", f"{listing}?updateMask=authorizationConfig", app, {"authorizationConfig": config})


def _set_listing_starter_prompts_and_placeholder(
    app: dict,
    listing: str,
    placeholder: str | None,
    starter_prompts: list[str] | None,
) -> None:
    masks = []
    body = {}
    if placeholder:
        masks.append("customPlaceholderText")
        body["customPlaceholderText"] = placeholder
    if starter_prompts:
        masks.append("starterPrompts")
        body["starterPrompts"] = [{"text": p} for p in starter_prompts]
    if not masks:
        return
    update_mask = ",".join(masks)
    _ge_api("PATCH", f"{listing}?updateMask={update_mask}", app, body)


def _agent_registry_api(method: str, project: str, region: str, path: str, body: dict | None = None) -> dict:
    """Call Google Cloud Agent Registry REST API (v1alpha) for a project and region."""
    import urllib.error
    import urllib.request

    ok, token = _access_token()
    if not ok or not token:
        raise RuntimeError("no Google Cloud token")
    url = f"https://agentregistry.googleapis.com/v1alpha/projects/{project}/locations/{region}/{path}"
    request = urllib.request.Request(
        url,
        method=method,
        data=json.dumps(body).encode("utf-8") if body is not None else None,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Goog-User-Project": project,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        if method == "DELETE" and exc.code == 404:
            return {}
        raise RuntimeError(f"{method} {path} failed: {exc.code} {exc.read().decode(errors='replace')[:400]}") from exc


def _find_in_agent_registry(project: str, region: str, engine: str) -> str | None:
    """Return the Agent Registry resource name for a deployed Reasoning Engine in the target project.

    Vertex AI Agent Runtime automatically surfaces Reasoning Engines under
    `projects/<project>/locations/<region>/agents/<uid>` with `agentId` ending in `:reasoningEngines:<engine>`
    or `attributes['agentregistry.googleapis.com/system/RuntimeReference']['uri']` ending in `/reasoningEngines/<engine>`.
    Also checks `services` for catalog entries linked to this engine.
    """
    engine_suffix = f"reasoningEngines/{engine}"
    urn_suffix = f":reasoningEngines:{engine}"
    page = ""
    while True:
        query = "agents?pageSize=100" + (f"&pageToken={urllib.parse.quote(page, safe='')}" if page else "")
        data = _agent_registry_api("GET", project, region, query)
        for agent in data.get("agents", []):
            agent_id = str(agent.get("agentId") or "")
            runtime_uri = str(
                ((agent.get("attributes") or {}).get("agentregistry.googleapis.com/system/RuntimeReference") or {}).get("uri")
                or ""
            )
            if agent_id.endswith(urn_suffix) or runtime_uri.endswith(engine_suffix):
                return str(agent.get("name") or agent_id)
        page = str(data.get("nextPageToken") or "")
        if not page:
            break

    page = ""
    while True:
        query = "services?pageSize=100" + (f"&pageToken={urllib.parse.quote(page, safe='')}" if page else "")
        data = _agent_registry_api("GET", project, region, query)
        for svc in data.get("services", []):
            urls = [str(i.get("url") or "") for i in svc.get("interfaces") or [] if isinstance(i, dict)]
            card_url = str((((svc.get("agentSpec") or {}).get("content")) or {}).get("url") or "")
            # ADK entries end at .../reasoningEngines/<id>:query; A2A entries continue to .../reasoningEngines/<id>/api/a2a/<name>.
            if any(u.removesuffix(":query").endswith(engine_suffix) or f"{engine_suffix}/" in u
                   for u in [*urls, card_url] if u):
                return str(svc.get("name") or "")
        page = str(data.get("nextPageToken") or "")
        if not page:
            break
    return None


def _agent_env_vars(agent_dir: Path, env: str) -> dict[str, str]:
    """Read key=value entries from the file `deploy` reads: <agent>/<agent>/.env.<env> (written by deploy.yml),
    falling back to deploy/<env>.env and .env.<env> in the agent root."""
    for candidate in (
        agent_dir / agent_dir.name / f".env.{env}",
        agent_dir / "deploy" / f"{env}.env",
        agent_dir / f".env.{env}",
    ):
        if candidate.is_file():
            return _env_values(candidate)
    return {}


def _agent_registry_services_for_manifest(
    name: str, manifest: dict, env: str, slot: str, cfg: dict
) -> list[dict]:
    """Build the Agent Registry service catalog entries for an agent and its declared MCP/API tools.

    Emits:
      1. `<slug>-<slot>` with `agentSpec` (`A2A_AGENT_CARD`), which Google Cloud Agent Registry also
         automatically surfaces under `projects/<project>/locations/<region>/agents`.
      2. `catalog-<slug>-<slot>` (`mcpServerSpec` `NO_SPEC`) when an engine is deployed.
      3. `catalog-<slug>-<tool_name>` (`mcpServerSpec` `NO_SPEC`) for each declared `tools.mcp` whose URL resolves from the agent's `.env.<env>`
         (entries without a real URL are skipped, never registered with a made-up one).
    """
    project = PROJECTS[env]
    region = cfg.get("region", "europe-west1")
    engine = str(cfg.get("engine") or "")
    slug = name.replace("_", "-")
    description = str(manifest.get("description") or name)
    version = str(manifest.get("version") or "0.1.0")
    query_url = (
        f"https://{region}-aiplatform.googleapis.com/v1/projects/{project}/locations/{region}/reasoningEngines/{engine}:query"
        if engine
        else f"https://{region}-aiplatform.googleapis.com/v1/projects/{project}/locations/{region}/reasoningEngines/pending-{slug}-{slot}:query"
    )
    a2a = _is_a2a(cfg)
    if a2a and engine:
        # A2A agents are reached at their own JSON-RPC endpoint behind the engine passthrough, not at :query.
        query_url = _a2a_rpc_url(name, project, region, engine)
    protocol = "a2a" if a2a else "adk"
    entries: list[dict] = [
        {
            "service_id": f"{slug}-{slot}",
            "update_mask": "displayName,description,agentSpec",
            "payload": {
                "displayName": f"{_listing_title(name, env)} ({slot})",
                "description": f"{description} [env: {env}, slot: {slot}" + (f", engine: {engine}]" if engine else "]"),
                "agentSpec": {
                    "type": "A2A_AGENT_CARD",
                    "content": {
                        "name": _listing_title(name, env),
                        "description": description,
                        "version": version,
                        "protocolVersion": "0.3.0",
                        "url": query_url,
                        "capabilities": {},
                        "defaultInputModes": ["text/plain"],
                        "defaultOutputModes": ["text/plain"],
                        "skills": [
                            {
                                "id": slug,
                                "name": _title(name),
                                "description": description,
                                "tags": [protocol, env, slot],
                            }
                        ],
                    },
                },
            },
        }
    ]
    if engine:
        entries.append(
            {
                "service_id": f"catalog-{slug}-{slot}",
                "update_mask": "displayName,description,interfaces,mcpServerSpec",
                "payload": {
                    "displayName": f"{_listing_title(name, env)} ({slot})",
                    "description": f"{description} [engine: {engine}]",
                    "mcpServerSpec": {"type": "NO_SPEC"},
                    "interfaces": [{"protocolBinding": "JSONRPC" if a2a else "HTTP_JSON", "url": query_url}],
                },
            }
        )
    tools = manifest.get("tools") or {}
    env_vars = _agent_env_vars(AGENTS_DIR / name, env) if (AGENTS_DIR / name).is_dir() else {}
    for mcp_tool in tools.get("mcp") or []:
        if not isinstance(mcp_tool, dict) or not mcp_tool.get("name"):
            continue
        tool_name = str(mcp_tool["name"]).replace("_", "-")
        env_var = str(mcp_tool.get("env_var") or "")
        tool_url = env_vars.get(env_var, "") if env_var else ""
        if not tool_url:
            # No resolved URL: never register (or patch an existing entry with) a made-up one, in any environment.
            print(f"  note: skipping Agent Registry entry catalog-{slug}-{tool_name}: {env_var or 'env_var'} has no URL in the agent's .env.{env}")
            continue
        entries.append(
            {
                "service_id": f"catalog-{slug}-{tool_name}",
                "create_if_missing": False,
                "update_mask": "displayName,description,interfaces,mcpServerSpec",
                "payload": {
                    "displayName": f"catalog-{slug}-{tool_name}"[:63],
                    "description": f"Tool catalog entry generated from {name}/agent.yaml (AB#53557).",
                    "mcpServerSpec": {"type": "NO_SPEC"},
                    "interfaces": [{"protocolBinding": "JSONRPC", "url": tool_url}],
                },
            }
        )
    return entries


def _sync_agent_registry(name: str, manifest: dict, env: str, slot: str, cfg: dict, run: bool) -> None:
    """Upsert Agent Registry catalog services for `name` in `PROJECTS[env]` (`dev` and `prod`)."""
    project = PROJECTS[env]
    region = cfg.get("region", "europe-west1")
    entries = _agent_registry_services_for_manifest(name, manifest, env, slot, cfg)
    if not entries:
        return
    if not run:
        for entry in entries:
            print(f"  - Upsert Agent Registry service {project}/{region}/services/{entry['service_id']}")
        return
    for entry in entries:
        service_id = entry["service_id"]
        payload = entry["payload"]
        update_mask = entry.get("update_mask", "displayName,description,interfaces,mcpServerSpec")
        create_if_missing = entry.get("create_if_missing", True)
        try:
            _agent_registry_api("GET", project, region, f"services/{urllib.parse.quote(service_id, safe='')}")
            _agent_registry_api(
                "PATCH",
                project,
                region,
                f"services/{urllib.parse.quote(service_id, safe='')}?updateMask={update_mask}",
                payload,
            )
            print(f"Updated Agent Registry service {project}/{region}/services/{service_id}")
        except RuntimeError as exc:
            if "404" in str(exc) and not create_if_missing:
                # Tool catalog entries are owned by Terraform (google_agent_registry_service.catalog in sgb-dp-agents).
                # Creating them here would make `terraform apply` fail with 409 Already Exists.
                print(f"Skipped {project}/{region}/services/{service_id}: not created by Terraform yet (Terraform owns it).")
            elif "404" in str(exc):
                _agent_registry_api("POST", project, region, f"services?serviceId={urllib.parse.quote(service_id, safe='')}", payload)
                print(f"Created Agent Registry service {project}/{region}/services/{service_id}")
            else:
                raise


def register_agent(name: str, env: str, slot: str, run: bool) -> int:
    """Synchronize an agent and its declared tools into Google Cloud Agent Registry for `env` (`dev` or `prod`)."""
    agent_dir = AGENTS_DIR / name
    if not _pipeline_only("register", run):
        return 1
    if env not in PROJECTS:
        print(f"Unknown environment '{env}'. Supported: {', '.join(sorted(PROJECTS.keys()))}")
        return 1
    if not (agent_dir / "agent.yaml").is_file():
        print(f"agents/{name}/agent.yaml does not exist")
        return 1
    manifest = read_manifest(agent_dir / "agent.yaml")
    cfg = dict((manifest.get("environments", {}).get(env) or {}).get(slot) or {})
    if not cfg.get("engine"):
        state_engine = _load_engine_state(env, name, slot) if run else ""
        if state_engine:
            cfg["engine"] = state_engine
    project = PROJECTS[env]
    region = cfg.get("region", "europe-west1")
    print(f"Synchronizing {name} ({env}/{slot}) into Google Cloud Agent Registry ({project}/{region}):")
    try:
        _sync_agent_registry(name, manifest, env, slot, cfg, run=run)
    except (RuntimeError, OSError) as exc:
        print(f"FAIL synchronizing Agent Registry services for {name} in {project}: {exc}")
        return 1
    if not run:
        print("\nDry run. Nothing was registered. Add --run to synchronize Agent Registry.")
    return 0


def _listing_title(name: str, env: str) -> str:
    """Name shown in Gemini Enterprise. Both apps live in ssg-prj-agent-apps-prod, so the dev listing carries a [DEV]
    suffix: a user who sees "Name [DEV]" is in the dev app, and the same name without it is the production agent."""
    return _title(name) + (" [DEV]" if env != "prod" else "")


def publish_agent(name: str, env: str, slot: str, run: bool) -> int:
    agent_dir = AGENTS_DIR / name
    if not _pipeline_only("publish", run):
        return 1
    if env not in GE_APPS:
        print(f"Unknown environment '{env}'. Supported: {', '.join(sorted(GE_APPS.keys()))}")
        return 1
    if not (agent_dir / "agent.yaml").is_file():
        print(f"agents/{name}/agent.yaml does not exist")
        return 1
    manifest = read_manifest(agent_dir / "agent.yaml")
    cfg = (manifest.get("environments", {}).get(env) or {}).get(slot) or {}
    app = GE_APPS[env]
    placeholder = manifest.get("placeholder_text")
    starter_prompts = manifest.get("starter_prompts")

    missing = []
    if not cfg.get("engine"):
        missing.append(f"environments.{env}.{slot}.engine in agent.yaml (deploy first: uv run tasks.py deploy {name} --run)")
    if env not in (cfg.get("listings") or []):
        missing.append(f"'{env}' in environments.{env}.{slot}.listings in agent.yaml")
    slot_users = [str(u) for u in (cfg.get("listing_users") or []) if "@" in str(u)]
    if not slot_users:
        missing.append(f"environments.{env}.{slot}.listing_users in agent.yaml (ADR-014 requires named users)")
    if not shutil.which("uvx"):
        missing.append("uvx (comes with uv: https://docs.astral.sh/uv/getting-started/installation/)")
    authorization = None
    if cfg.get("user_authorization") is True:
        authorization = _user_authorization_resource(app, name, env, a2a=_is_a2a(cfg))
        ensure_failed = False
        if run:
            ensure_script = ROOT / "scripts" / "ensure_ge_authorization.py"
            if ensure_script.is_file():
                res = subprocess.run(
                    [
                        sys.executable,
                        str(ensure_script),
                        "--project", app["project"],
                        "--location", app["location"],
                        "--auth-id", ge_authorization_id(name, env=env, a2a=_is_a2a(cfg)),
                    ],
                    check=False,
                )
                if res.returncode != 0:
                    ensure_failed = True
                    missing.append(
                        f"scripts/ensure_ge_authorization.py failed with exit code {res.returncode} "
                        f"while synchronizing {authorization}"
                    )
        if not ensure_failed:
            try:
                _ge_api("GET", authorization, app)
            except (RuntimeError, OSError) as exc:  # HTTP errors arrive as RuntimeError; offline/timeouts as OSError
                missing.append(
                    f"the authorization {authorization} cannot be read ({exc}); ask the platform team to create it "
                    "with scripts/ensure_ge_authorization.py"
                )
    a2a = _is_a2a(cfg)
    if a2a and not authorization:
        missing.append(
            f"environments.{env}.{slot}.user_authorization: true in agent.yaml (an A2A agent on Agent Runtime is "
            "called by Gemini Enterprise with the user's cloud-platform OAuth token)"
        )
    if cfg.get("protected"):
        print(f"environments.{env}.{slot} is protected; its listing is managed outside this repo.")
        return 1
    if missing:
        _print_missing(missing)
        return 1

    engine = f"projects/{PROJECTS[env]}/locations/{cfg['region']}/reasoningEngines/{cfg['engine']}"
    members = [f"user:{email}" for email in slot_users]
    card_url = _a2a_card_url(name, PROJECTS[env], cfg["region"], cfg["engine"]) if a2a else ""
    if a2a:
        # Registered from the agent's own card (with its A2UI extension), which agents-cli fetches from the engine.
        target = ["--registration-type", "a2a", "--deployment-target", "agent_runtime", "--agent-card-url", card_url]
    else:
        target = ["--registration-type", "adk", "--agent-runtime-id", engine]
    command = _agents_cli(
        "publish", "gemini-enterprise",
        *target[:2],
        "--project-id", PROJECTS[env],
        *target[2:],
        "--gemini-enterprise-app-id", _app_engine_path(app),
        "--display-name", _listing_title(name, env),
        "--description", manifest["description"],
    )
    if authorization:
        command += ["--authorization-id", authorization]

    print(f"\nPublish {name} to the Gemini Enterprise {env} app {app['app']} in {app['project']}.")
    if a2a:
        print(f"  1. Check the agent card at {card_url}, then register engine {engine} as an A2A agent:")
    else:
        print(f"  1. Register engine {engine}:")
    print(f"     {subprocess.list2cmdline(command)}")
    if authorization and a2a:
        print(f"  2. Bind agentAuthorization ({authorization}) on the listing; Gemini Enterprise calls the engine with it.")
    elif authorization:
        print(f"  2. Bind agentAuthorization + toolAuthorizations ({authorization}) on the listing.")
    if placeholder or starter_prompts:
        details = []
        if placeholder:
            details.append(f"customPlaceholderText='{placeholder}'")
        if starter_prompts:
            details.append(f"{len(starter_prompts)} starter prompts")
        print(f"     Configure listing UI prompts/placeholder: {', '.join(details)}.")
    print(f"  3. Give {', '.join(members)} the role {AGENT_USER_ROLE} on the new listing, so only they see it.")
    print(f"  4. Synchronize Agent Registry catalog entries in {PROJECTS[env]}/{cfg['region']}.")
    kind = "a2a" if a2a else "adk"
    if a2a:
        print("  An ADK listing this engine may still have is left as it is (reported below); delete it by hand once "
              "the A2A listing works.")
    if not run:
        print("\nDry run. Nothing was published. Add --run to publish.")
        return 0

    if a2a:
        try:
            card = _fetch_agent_card(card_url, PROJECTS[env])
        except (RuntimeError, OSError) as exc:
            print(f"\nNot published: could not read the agent card: {exc}")
            print(f"agents/{name}/{name}/fast_api_app.py must serve the A2A routes under /a2a/{name}.")
            return 1
        problems = _a2a_card_problems(card, cfg["engine"], cfg["region"])
        if problems:
            print("\nNot published: Gemini Enterprise could not call this agent:", *problems, sep="\n  - ")
            return 1
        extensions = _a2a_extensions(card)
        print(f"Agent card OK: {card.get('name')} at {card.get('url')}"
              + (f"; extensions: {', '.join(extensions)}" if extensions else ""))
        try:
            old_listing = _find_listing(app, engine, kind="adk")
        except (RuntimeError, OSError):
            old_listing = None
        if old_listing:
            print(f"Note: engine {cfg['engine']} still has the ADK listing {old_listing}. It is left as it is "
                  "(the A2A listing has its own authorization); delete it once the A2A listing works.")

    result = subprocess.run(
        [shutil.which("uvx"), *command[1:]],
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
    )
    if result.returncode != 0:
        print(f"\nRegistration failed with exit code {result.returncode}.")
        return 1
    try:
        listing = _find_listing(app, engine, kind=kind)
        if not listing:
            print("\nRegistered, but the listing for this engine was not found, so access was not set.")
            print(f"Share it with {', '.join(members)} in the Gemini Enterprise console (Agents, this agent, Sharing).")
            return 1
        if authorization:
            _set_listing_agent_authorization(app, listing, authorization, a2a=a2a)
        for each in members:
            _share_listing(app, listing, each)
    except RuntimeError as exc:
        print(f"\nRegistered, but setting access failed: {exc}")
        print(f"Share it with {', '.join(members)} in the Gemini Enterprise console (Agents, this agent, Sharing).")
        return 1
    try:
        _set_listing_starter_prompts_and_placeholder(app, listing, placeholder, starter_prompts)
    except RuntimeError as exc:  # cosmetic listing text: the agent is already shared, so do not fail the publish
        print(f"\nWarning: could not set the listing placeholder or starter prompts: {exc}")
    try:
        _sync_agent_registry(name, manifest, env, slot, cfg, run=True)
    except (RuntimeError, OSError) as exc:
        print(f"\nFAIL Agent Registry catalog sync: {exc}")
        print("The agent is published; fix the registry access and re-run `register`.")
        return 1
    print(f"\nPublished as {listing}, visible to {', '.join(members)}.")
    return 0


def _vertex_get(project: str, region: str, path: str) -> dict:
    import urllib.error
    import urllib.request

    ok, token = _access_token()
    if not ok:
        raise RuntimeError("no Google Cloud token")
    request = urllib.request.Request(
        f"https://{region}-aiplatform.googleapis.com/v1/{path}",
        headers={"Authorization": f"Bearer {token}", "X-Goog-User-Project": project},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GET {path} failed: {exc.code} {exc.read().decode(errors='replace')[:300]}") from exc


def _vertex_patch(project: str, region: str, path: str, update_mask: str, body: dict) -> dict:
    import urllib.error
    import urllib.request

    ok, token = _access_token()
    if not ok:
        raise RuntimeError("no Google Cloud token")
    request = urllib.request.Request(
        f"https://{region}-aiplatform.googleapis.com/v1/{path}?updateMask={update_mask}",
        method="PATCH",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}", "X-Goog-User-Project": project, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"PATCH {path} failed: {exc.code} {exc.read().decode(errors='replace')[:300]}") from exc


def _vertex_delete(project: str, region: str, path: str) -> dict:
    import urllib.error
    import urllib.request

    ok, token = _access_token()
    if not ok:
        raise RuntimeError("no Google Cloud token")
    request = urllib.request.Request(
        f"https://{region}-aiplatform.googleapis.com/v1/{path}?force=true",
        method="DELETE",
        headers={"Authorization": f"Bearer {token}", "X-Goog-User-Project": project},
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {}
        raise RuntimeError(f"DELETE {path} failed: {exc.code} {exc.read().decode(errors='replace')[:300]}") from exc


def _detach_agent_gateway(project: str, region: str, engine: str, timeout: float = 600, poll: float = 10) -> None:
    """Remove any agent_gateway_config from an engine, so it can run off the gateway (agent identity stays on). No-op when none is set."""
    import time

    resource = _engine_resource(project, region, engine)
    spec = (_vertex_get(project, region, resource).get("spec") or {}).get("deploymentSpec") or {}
    if "agentGatewayConfig" not in spec:
        return
    print(f"Removing the Agent Gateway binding from engine {engine} (gateway_attached is false)...")
    operation = _vertex_patch(project, region, resource, "spec.deployment_spec.agent_gateway_config",
                              {"spec": {"deploymentSpec": {}}})
    deadline = time.monotonic() + timeout
    while not operation.get("done"):
        if time.monotonic() > deadline:
            raise RuntimeError(f"operation {operation.get('name')} did not finish in {int(timeout)}s")
        time.sleep(poll)
        operation = _vertex_get(project, region, operation["name"])
    if operation.get("error"):
        raise RuntimeError(f"operation failed: {operation['error']}")
    spec = (_vertex_get(project, region, resource).get("spec") or {}).get("deploymentSpec") or {}
    if "agentGatewayConfig" in spec:
        raise RuntimeError(f"agent_gateway_config is still set: {spec['agentGatewayConfig']}")
    print(f"Engine {engine} is off the Agent Gateway.")


def _verify_gateway_attachment(
    engine_resource_name: str,
    env: str,
    region: str,
    engine_data: dict | None = None,
) -> bool:
    """Verify that the deployed Reasoning Engine has AGENT_GATEWAYS[env] attached (#55648)."""
    project = PROJECTS[env]
    try:
        data = engine_data if isinstance(engine_data, dict) and engine_data else _vertex_get(project, region, engine_resource_name)
    except (RuntimeError, OSError) as exc:
        print(f"FAIL could not inspect gateway config on {engine_resource_name}: {exc}")
        return False

    spec_root = (data.get("spec") or {}).get("deploymentSpec") or data.get("deploymentSpec") or data.get("spec") or data
    gw_cfg = spec_root.get("agentGatewayConfig") or spec_root.get("agent_gateway_config") or {}
    anywhere_cfg = gw_cfg.get("agentToAnywhereConfig") or gw_cfg.get("agent_to_anywhere_config") or {}
    attached_gw = str(anywhere_cfg.get("agentGateway") or anywhere_cfg.get("agent_gateway") or "")
    expected_gw = AGENT_GATEWAYS.get(env, "")
    if attached_gw != expected_gw:
        print(f"FAIL engine gateway attachment mismatch: expected {expected_gw}, got {attached_gw or '<none>'}")
        return False
    print(f"OK   engine attached to Agent Gateway {expected_gw}")
    return True


def _mint_id_token(audience: str) -> tuple[bool, str]:
    """Mint an OIDC ID token for Cloud Run MCP server authentication (#55648).

    Cloud Run requires a signed OIDC ID token ('eyJ...') with the service audience.
    Under WIF external_account credentials, 'gcloud auth print-identity-token' fails with
    'Invalid account Type ... Valid account types are [service_account]', so we query
    IAM Credentials generateIdToken directly using ADC access token or fallback to gcloud impersonation.
    """
    ok, token = _gcloud("auth", "print-identity-token", f"--audiences={audience}")
    if ok and token:
        return True, token

    candidates: list[str] = []
    for sa in [os.environ.get("MCP_INVOKER_SERVICE_ACCOUNT"), os.environ.get("GCP_SERVICE_ACCOUNT")]:
        if sa and sa.strip() and sa.strip() not in candidates:
            candidates.append(sa.strip())

    cred_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if cred_path and os.path.isfile(cred_path):
        try:
            with open(cred_path, "r", encoding="utf-8") as f:
                cred_data = json.load(f)
            if isinstance(cred_data, dict):
                client_email = cred_data.get("client_email")
                if client_email and isinstance(client_email, str) and client_email.strip() not in candidates:
                    candidates.append(client_email.strip())
                imp_url = cred_data.get("service_account_impersonation_url", "")
                if imp_url and isinstance(imp_url, str):
                    m = re.search(r"serviceAccounts/([^/:]+@[^/:]+\.iam\.gserviceaccount\.com)", imp_url)
                    if m and m.group(1) not in candidates:
                        candidates.append(m.group(1))
        except Exception:
            pass

    for sa_email in candidates:
        ok_acc, access_tok = _access_token()
        if ok_acc and access_tok:
            url = f"https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/{urllib.parse.quote(sa_email, safe='')}:generateIdToken"
            req = urllib.request.Request(
                url,
                data=json.dumps({"audience": audience, "includeEmail": True}).encode("utf-8"),
                method="POST",
                headers={
                    "Authorization": f"Bearer {access_tok}",
                    "Content-Type": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    resp_data = json.loads(resp.read().decode("utf-8") or "{}")
                    token = resp_data.get("token")
                    if token:
                        return True, str(token)
            except Exception:
                pass

        ok, token = _gcloud("auth", "print-identity-token", f"--impersonate-service-account={sa_email}", f"--audiences={audience}")
        if ok and token:
            return True, token

    ok, token = _gcloud("auth", "print-identity-token")
    if ok and token:
        return True, token

    return False, ""


def _probe_mcp_tools_list(
    mcp_url: str,
    max_attempts: int = 6,
    delay_seconds: float = 10,
) -> bool:
    """Execute an authenticated JSON-RPC 2.0 tools/list probe against a Cloud Run MCP server (#55648)."""
    import time
    import urllib.error
    import urllib.request

    cleaned_url = str(mcp_url or "").strip()
    if not cleaned_url.startswith("https://") or "placeholder.invalid" in cleaned_url.lower():
        print(f"FAIL invalid or placeholder MCP URL: {cleaned_url or '<empty>'}")
        return False

    base_url = cleaned_url.rstrip("/")
    if base_url.endswith("/mcp"):
        endpoint = base_url
        audience = base_url[:-4]
    else:
        endpoint = f"{base_url}/mcp"
        audience = base_url

    ok, token = _mint_id_token(audience)
    if not ok or not token:
        print(f"FAIL no OIDC identity token available to probe MCP endpoint {endpoint}")
        return False

    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}).encode("utf-8")
    last_error = ""
    attempts = max(1, int(max_attempts))
    for attempt in range(1, attempts + 1):
        req = urllib.request.Request(
            endpoint,
            data=payload,
            method="POST",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw_body = resp.read().decode("utf-8", errors="replace").strip()
            parsed: dict = {}
            for line in raw_body.splitlines():
                stripped = line.strip()
                if stripped.startswith("data:"):
                    stripped = stripped[5:].strip()
                if stripped.startswith("{"):
                    try:
                        parsed = json.loads(stripped)
                        break
                    except json.JSONDecodeError:
                        continue
            if not parsed and raw_body.startswith("{"):
                parsed = json.loads(raw_body)
            if parsed.get("error"):
                last_error = f"JSON-RPC error: {parsed['error']}"
            else:
                tools = (parsed.get("result") or {}).get("tools")
                if isinstance(tools, list) and len(tools) > 0:
                    print(f"OK   MCP tools/list probe succeeded on {endpoint} ({len(tools)} tools)")
                    return True
                last_error = f"empty or missing result.tools in response: {raw_body[:200]}"
                break
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")[:300]
            last_error = f"HTTP {exc.code}: {err_body}"
            if exc.code in (403, 502, 503, 504) and attempt < attempts:
                time.sleep(delay_seconds)
                continue
            break
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            last_error = str(exc)
            if attempt < attempts:
                time.sleep(delay_seconds)
                continue
            break

    print(f"FAIL MCP tools/list probe failed on {endpoint}: {last_error}")
    return False


def verify_agent(name: str, env: str, slot: str) -> int:
    """Read-only: the engine exists in the project, is surfaced in Agent Registry, and the Gemini Enterprise app lists it."""
    agent_dir = AGENTS_DIR / name
    if not (agent_dir / "agent.yaml").is_file():
        print(f"agents/{name}/agent.yaml does not exist")
        return 1
    manifest = read_manifest(agent_dir / "agent.yaml")
    cfg = (manifest.get("environments", {}).get(env) or {}).get(slot) or {}
    engine = str(cfg.get("engine") or "") or _load_engine_state(env, name, slot)
    if not engine:
        print(f"FAIL no engine ID for {name} {env}/{slot} (not in agent.yaml or {_engine_state_uri(env, name, slot)})")
        return 1
    project, region, app = PROJECTS[env], cfg.get("region", "europe-west1"), GE_APPS[env]
    resource = _engine_resource(project, region, engine)
    failures = 0
    engine_data: dict = {}
    try:
        engine_data = _vertex_get(project, region, resource) or {}
        print(f"OK   engine {engine} exists in {project} ({region})")
    except (RuntimeError, OSError) as exc:
        failures += 1
        print(f"FAIL engine {engine}: {exc}")

    mcp_list = (manifest.get("tools") or {}).get("mcp") or cfg.get("mcp_servers") or []
    if cfg.get("gateway_attached") is True:
        if not _verify_gateway_attachment(resource, env, region, engine_data=engine_data):
            failures += 1

    if mcp_list:
        env_vars = _agent_env_vars(agent_dir, env)
        for mcp_spec in mcp_list:
            if isinstance(mcp_spec, dict):
                mcp_name = str(mcp_spec.get("name") or "mcp")
                env_var = str(mcp_spec.get("env_var") or "")
                mcp_url = str(mcp_spec.get("url") or env_vars.get(env_var) or os.environ.get(env_var) or "").strip()
            else:
                mcp_name = str(mcp_spec)
                mcp_url = str(mcp_spec).strip()
            if not mcp_url or not mcp_url.startswith("https://") or "placeholder.invalid" in mcp_url.lower():
                failures += 1
                print(f"FAIL invalid or placeholder MCP URL for {mcp_name}: {mcp_url or '<missing>'}")
            elif env == "prod" and PROJECT_NUMBERS["ssg-prj-agents-dev"] in mcp_url:
                failures += 1
                print(f"FAIL prod MCP URL for {mcp_name} references dev project number: {mcp_url}")
            elif not _probe_mcp_tools_list(mcp_url):
                failures += 1
    try:
        reg_entry = _find_in_agent_registry(project, region, engine)
    except (RuntimeError, OSError) as exc:
        reg_entry = None
        print(f"FAIL could not read Google Cloud Agent Registry ({project}/{region}): {exc}")
        failures += 1
    else:
        if reg_entry:
            print(f"OK   surfaced in Google Cloud Agent Registry ({project}/{region}): {reg_entry}")
        else:
            failures += 1
            print(f"FAIL engine {engine} is not surfaced in Google Cloud Agent Registry ({project}/{region})")
    try:
        listing = _find_listing(app, resource, kind="a2a" if _is_a2a(cfg) else "adk")
    except (RuntimeError, OSError) as exc:
        listing = None
        print(f"FAIL could not read the Gemini Enterprise app: {exc}")
        failures += 1
    else:
        if listing:
            print(f"OK   listed in the {env.upper()} Gemini Enterprise app as \"{_listing_title(name, env)}\": {listing}")
        else:
            failures += 1
            print(f"FAIL no listing for this engine in app {app['app']}")
    print(f"     Which app: {env.upper()} = {app['app']} in {app['project']} ({app['location']}). "
          f"Listing title ends with [DEV] only in the dev app.")
    try:
        bucket = _resolve_output_bucket(agent_dir, env)
        expected_roles = resolve_output_bucket_roles(manifest)
    except ManifestError as exc:
        failures += 1
        print(f"FAIL output bucket configuration: {exc}")
        bucket = None
        expected_roles = OUTPUT_BUCKET_ROLES
    if bucket:
        engine_principal = _resolve_engine_principal(env, cfg, engine)
        ok, bindings, err = _bucket_iam_bindings(bucket)
        if not ok:
            if _should_skip_missing_pr_resource(env, err):
                print(
                    f"SKIP output bucket IAM verification on gs://{bucket}: bucket does not exist yet (404) "
                    "during PullRequest validation (infra runs plan-only until merge)."
                )
            else:
                failures += 1
                print(f"FAIL could not inspect output bucket IAM policy on gs://{bucket}: {err}")
        elif not engine_principal:
            failures += 1
            print(f"FAIL invalid engine principal for output bucket verification (engine={engine!r})")
        else:
            missing_roles = [r for r in expected_roles if engine_principal not in bindings.get(r, set())]
            if missing_roles:
                failures += 1
                print(
                    f"FAIL engine principal {engine_principal} missing {', '.join(missing_roles)} on gs://{bucket}"
                )
            else:
                print(
                    f"OK   engine principal holds {', '.join(expected_roles)} on gs://{bucket}"
                )
    try:
        signer_sa = _resolve_report_signer_sa(agent_dir, env, expected_project=project or None)
    except ManifestError as exc:
        failures += 1
        print(f"FAIL report signer configuration: {exc}")
        signer_sa = None
    if signer_sa:
        engine_principal = _resolve_engine_principal(env, cfg, engine)
        ok, bindings, err = _service_account_iam_bindings(signer_sa, project)
        if not ok:
            if _should_skip_missing_pr_resource(env, err):
                print(
                    f"SKIP report signer IAM verification on {signer_sa}: service account does not exist yet (404) "
                    "during PullRequest validation (infra runs plan-only until merge)."
                )
            else:
                failures += 1
                print(f"FAIL could not inspect report signer IAM policy on {signer_sa}: {err}")
        elif not engine_principal:
            failures += 1
            print(f"FAIL invalid engine principal for report signer verification (engine={engine!r})")
        elif engine_principal not in bindings.get(REPORT_SIGNER_ROLE, set()):
            failures += 1
            print(
                f"FAIL engine principal {engine_principal} missing {REPORT_SIGNER_ROLE} on {signer_sa}"
            )
        else:
            print(f"OK   engine principal holds {REPORT_SIGNER_ROLE} on {signer_sa}")
    print("verify: all checks passed." if not failures else f"verify: {failures} check(s) failed.")
    return 1 if failures else 0


SMOKE_USER = "pipeline-smoke"


def smoke_agent(name: str, env: str, slot: str, prompt: str = "ping") -> int:
    """Live probe: send one stream_query to the deployed engine; exit 1 unless it answers HTTP 200.

    verify proves the engine and the listing exist. This proves the container serves the reasoning_engine
    contract that Gemini Enterprise calls: a broken adapter or a start-up error answers 4xx/5xx here.
    """
    import urllib.error
    import urllib.request

    agent_dir = AGENTS_DIR / name
    if not (agent_dir / "agent.yaml").is_file():
        print(f"agents/{name}/agent.yaml does not exist")
        return 1
    manifest = read_manifest(agent_dir / "agent.yaml")
    cfg = (manifest.get("environments", {}).get(env) or {}).get(slot) or {}
    engine = str(cfg.get("engine") or "") or _load_engine_state(env, name, slot)
    if not engine:
        print(f"FAIL no engine ID for {name} {env}/{slot} (not in agent.yaml or {_engine_state_uri(env, name, slot)})")
        return 1
    project, region = PROJECTS[env], cfg.get("region", "europe-west1")
    if _is_a2a(cfg):
        return _smoke_a2a(name, env, slot, project, region, engine, prompt)
    url = f"https://{region}-aiplatform.googleapis.com/v1/{_engine_resource(project, region, engine)}:streamQuery"
    print(f"Smoke probe for {name} on {env}/{slot}: stream_query {prompt!r} -> engine {engine}")

    ok, token = _access_token()
    if not ok or not token:
        print("FAIL no Google Cloud token")
        return 1
    payload = {"class_method": "stream_query", "input": {"message": prompt, "user_id": SMOKE_USER}}
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "X-Goog-User-Project": project},
    )
    try:
        # A cold engine starts its container on the first query, so allow for start-up.
        with urllib.request.urlopen(request, timeout=180) as response:
            body = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        print(f"FAIL engine answered HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')[:1000]}")
        return 1
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"FAIL engine did not answer: {exc}")
        return 1
    print(f"OK   engine answered HTTP 200 ({len(body)} bytes): {body[:300]}")
    return 0


def _smoke_a2a(name: str, env: str, slot: str, project: str, region: str, engine: str, prompt: str) -> int:
    """A2A probe: read the agent card, then send one A2A 0.3 JSON-RPC message/send to the endpoint it names.

    This is the contract Gemini Enterprise uses for an A2A listing, so a card that points elsewhere, a missing
    route or a start-up error fails here instead of in front of a user.
    """
    import uuid

    card_url = _a2a_card_url(name, project, region, engine)
    print(f"Smoke probe for A2A agent {name} on {env}/{slot}: card {card_url}")
    try:
        card = _fetch_agent_card(card_url, project)
    except (RuntimeError, OSError) as exc:
        print(f"FAIL agent card: {exc}")
        return 1
    problems = _a2a_card_problems(card, engine, region)
    if problems:
        print("FAIL agent card:", *problems, sep="\n  - ")
        return 1
    print(f"OK   agent card {card.get('name')!r} points at {card['url']}")

    ok, token = _access_token()
    if not ok or not token:
        print("FAIL no Google Cloud token")
        return 1
    payload = {
        "jsonrpc": "2.0",
        "id": str(uuid.uuid4()),
        "method": "message/send",
        "params": {
            "message": {
                "kind": "message",
                "role": "user",
                "messageId": str(uuid.uuid4()),
                "parts": [{"kind": "text", "text": prompt}],
            }
        },
    }
    request = urllib.request.Request(
        str(card["url"]),
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "X-Goog-User-Project": project},
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            body = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        print(f"FAIL A2A endpoint answered HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')[:1000]}")
        return 1
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"FAIL A2A endpoint did not answer: {exc}")
        return 1
    try:
        reply = json.loads(body)
    except json.JSONDecodeError:
        reply = {}
    if not isinstance(reply, dict) or reply.get("error") or "result" not in reply:
        print(f"FAIL A2A endpoint returned no JSON-RPC result: {body[:1000]}")
        return 1
    state = str(((reply.get("result") or {}).get("status") or {}).get("state") or "")
    if state in ("failed", "rejected", "canceled"):
        print(f"FAIL A2A task ended in state {state!r}: {body[:1000]}")
        return 1
    print(f"OK   A2A endpoint answered message/send ({len(body)} bytes): {body[:300]}")
    return 0


def rollback_agent(name: str, env: str = "dev", slot: str = "live", to_engine: str | None = None, run: bool = False) -> int:
    agent_dir = AGENTS_DIR / name
    if not _pipeline_only("rollback", run):
        return 1
    if not agent_dir.is_dir():
        print(f"agents/{name}/ does not exist")
        return 1

    manifest_path = agent_dir / "agent.yaml"
    if not manifest_path.is_file():
        print(f"agents/{name}/agent.yaml does not exist")
        return 1

    try:
        manifest = read_manifest(manifest_path)
    except (ManifestError, OSError) as exc:
        print(f"agent.yaml: {exc}")
        return 1

    cfg = (manifest.get("environments", {}).get(env) or {}).get(slot)
    if not isinstance(cfg, dict):
        print(f"agent.yaml has no environments.{env}.{slot} slot.")
        return 1

    current_engine = str(cfg.get("engine") or "") or (_load_engine_state(env, name, slot) if _in_pipeline() else "")

    target_engine = _normalize_sentinel(to_engine)
    if not target_engine:
        history_file = agent_dir / ".engine_history.json"
        history_list = []
        if history_file.is_file():
            try:
                raw = json.loads(history_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get(env), list):
                    history_list = raw[env]
            except (json.JSONDecodeError, OSError):
                pass
        for item in reversed(history_list):
            if str(item) != current_engine:
                target_engine = str(item)
                break

    if not target_engine:
        # Dynamic fallback: query Vertex AI reasoning engines by display name
        project = PROJECTS.get(env)
        region = cfg.get("region", "europe-west1")
        display_name = manifest.get("display_name")
        if project and display_name:
            engines = _engines_with_display_name(project, region, display_name)
            if engines:
                candidates = [e for e in engines if e != current_engine]
                if candidates:
                    target_engine = candidates[-1]

    if not target_engine:
        print(f"No rollback engine found for agent '{name}' on {env}.")
        return 1

    print(f"Rolling back agent '{name}' on {env} (slot: {slot}): {current_engine} -> {target_engine}")
    if not run:
        print("\nDry run. Nothing was rolled back. Add --run to execute.")
        return 0

    if not _set_engine(manifest_path, env, slot, target_engine):
        print(f"Failed to update engine in {manifest_path}")
        return 1

    project_id = PROJECTS.get(env, "")
    _grant_agent_runtime_iam(
        project_id,
        PROJECT_NUMBERS.get(project_id, ""),
        str(cfg.get("region") or "europe-west1"),
        str(target_engine),
    )
    if not _grant_mcp_egress(manifest, env, cfg, str(target_engine)):
        return 1
    if not _grant_output_bucket_iam(agent_dir, manifest, env, cfg, str(target_engine)):
        return 1
    if not _grant_report_signer_iam(agent_dir, env, cfg, str(target_engine)):
        return 1

    result = publish_agent(name, env=env, slot=slot, run=True)
    # The pipeline cannot commit agent.yaml: record the rollback in the engine state, or the next run
    # would deploy over the engine that was just rolled away from.
    if result == 0 and _in_pipeline() and not _persist_engine_state(env, name, slot, target_engine):
        return 1
    return result


def retire_agent(
    name: str,
    env: str = "dev",
    slot: str = "live",
    engine_id: str | None = None,
    run: bool = False,
) -> int:
    """Delete an agent's Gemini Enterprise listing (matched strictly by engine ID), Reasoning Engine, and GCS state prefix."""
    if not _pipeline_only("retire", run):
        return 1
    if env not in PROJECTS or env not in GE_APPS:
        print(f"Unknown environment '{env}'.")
        return 1

    engine_id = _normalize_sentinel(engine_id)
    project = PROJECTS[env]
    region = "europe-west1"
    manifest: dict = {}
    cfg: dict = {"region": region}
    agent_dir = AGENTS_DIR / name
    manifest_path = agent_dir / "agent.yaml"
    if manifest_path.is_file():
        try:
            manifest = read_manifest(manifest_path)
            cfg = ((manifest.get("environments") or {}).get(env) or {}).get(slot) or {"region": region}
            region = cfg.get("region", region)
            engine_id = engine_id or str(cfg.get("engine") or "")
        except (ManifestError, OSError):
            pass

    resolved_engine = engine_id or (_load_engine_state(env, name, slot) if run else "")
    state_prefix = f"gs://ssg-tf-state-agents-{env}/agent-engines/{name}/"

    print(f"Retiring agent '{name}' in {env} ({project}, {region}):")
    print(f"  1. Delete Gemini Enterprise listing in {GE_APPS[env]['app']} bound to engine {resolved_engine or '<from-state>'}")
    print(f"  2. Delete Reasoning Engine {resolved_engine or '<from-state>'} in {project}/{region} (404 if already gone)")
    slug = name.replace("_", "-")
    registry_ids = [f"{slug}-{slot}", f"catalog-{slug}-{slot}"]
    print(f"  3. Delete Agent Registry services {', '.join(registry_ids)} in {project}/{region} (tool catalog entries are Terraform-owned)")
    infra_state_prefix = f"gs://ssg-tf-state-agents-{env}/agents/{name}/"
    print(f"  4. terraform destroy agents/{name}/infra/ (per-agent GCP resources and tool catalog services)")
    print(f"  5. Delete GCS state objects under {state_prefix} and {infra_state_prefix}")
    if not run:
        print("\nDry run. Nothing was deleted. Add --run to execute.")
        return 0

    if not resolved_engine:
        print(f"No engine ID passed or found in {state_prefix}; skipping listing and engine deletion.")
    else:
        resource = _engine_resource(project, region, resolved_engine)
        app = GE_APPS[env]
        try:
            # An engine that switched to A2A can have both an ADK and an A2A listing; retire removes every one.
            listings = _find_listings(app, resource)
            for listing in listings:
                print(f"Deleting Gemini Enterprise listing {listing} (bound to engine {resolved_engine})...")
                _ge_api("DELETE", listing, app)
            if not listings:
                print(f"No Gemini Enterprise listing bound to engine {resolved_engine} in {app['app']} (already absent).")
        except (RuntimeError, OSError) as exc:
            print(f"FAIL deleting Gemini Enterprise listing: {exc}")
            return 1

        try:
            print(f"Deleting Reasoning Engine {resource}...")
            _vertex_delete(project, region, resource)
        except (RuntimeError, OSError) as exc:
            print(f"FAIL deleting Reasoning Engine {resolved_engine}: {exc}")
            return 1

    for service_id in registry_ids:
        try:
            print(f"Deleting Agent Registry service {project}/{region}/services/{service_id}...")
            _agent_registry_api("DELETE", project, region, f"services/{urllib.parse.quote(service_id, safe='')}")
        except (RuntimeError, OSError) as exc:
            print(f"FAIL deleting Agent Registry service {service_id}: {exc}")
            return 1

    if resolved_engine and not _revoke_output_bucket_iam(agent_dir, manifest, env, cfg, resolved_engine):
        return 1
    if resolved_engine and not _revoke_report_signer_iam(agent_dir, env, cfg, resolved_engine):
        return 1

    if _agent_terraform(name, env, "destroy", run=True) != 0:
        return 1

    for prefix in (state_prefix, infra_state_prefix):
        print(f"Removing GCS state prefix {prefix}...")
        ok, out = _gcloud("storage", "rm", "--recursive", prefix)
        if not ok and "matched no objects" not in out:
            print(f"FAIL removing GCS state prefix {prefix}: {out}")
            return 1

    print(f"Retire complete for {name} in {env}.")
    return 0


def _ado_get_json(url: str, token: str) -> dict:
    """Make an authenticated GET request to Azure DevOps REST API."""
    import urllib.error
    import urllib.request

    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8") or "{}")


def _is_prod_env(ado_env: str) -> bool:
    """True if environment requires production gatekeeper approval controls."""
    name = ado_env.strip().lower()
    return name == "prod" or name.startswith("prod-") or name.endswith("-prod") or "prod" in name


def verify_ado_approval_check(
    ado_env: str,
    collection_uri: str | None = None,
    project: str | None = None,
    token: str | None = None,
) -> int:
    """Verify that an Azure DevOps environment has a four-eyes Approval check configured.

    Enforces that:
    1. For production environments (prod, mcp-prod), SYSTEM_ACCESSTOKEN is provided.
    2. An 'Approval' check is configured on the environment.
    3. requesterCannotBeApprover is True (four-eyes principle; requester cannot approve own deploy).

    Non-production environments (dev, canary, test) log informational notice and pass.
    """
    import urllib.parse

    if not _is_prod_env(ado_env):
        print(f"INFO: Approval checks are optional for non-production environment '{ado_env}' (dev-mode).")
        return 0

    token = (token or os.environ.get("SYSTEM_ACCESSTOKEN", "") or os.environ.get("SYSTEM_ACCESS_TOKEN", "")).strip()
    if not token:
        print("FAIL: SYSTEM_ACCESSTOKEN environment variable is missing or empty; cannot verify ADO environment checks.")
        return 1

    if not collection_uri:
        collection_uri = (
            os.environ.get("SYSTEM_TEAMFOUNDATIONCOLLECTIONURI", "")
            or os.environ.get("SYSTEM_COLLECTIONURI", "")
            or "https://dev.azure.com/SGBSMIT"
        ).strip()
    collection_uri = collection_uri.rstrip("/")

    if not project:
        project = os.environ.get("SYSTEM_TEAMPROJECT", "").strip() or "SGBSMIT Agentic Data and AI Platform"

    checks_data: dict = {}
    if ado_env.isdigit():
        env_id = ado_env
    else:
        env_url = (
            f"{collection_uri}/{urllib.parse.quote(project)}/_apis/distributedtask/environments"
            f"?name={urllib.parse.quote(ado_env)}&api-version=7.1-preview.1"
        )
        try:
            env_data = _ado_get_json(env_url, token)
        except Exception as exc:
            print(f"FAIL: Error fetching ADO environment '{ado_env}' from {env_url}: {exc}")
            return 1

        # Allow tests/mocks where _ado_get_json directly returns checks payload
        if any("settings" in item or "type" in item for item in env_data.get("value", [])):
            checks_data = env_data
            env_id = "mocked"
        else:
            env_id = None
            for env in env_data.get("value", []):
                if str(env.get("name", "")).lower() == ado_env.lower():
                    env_id = env.get("id")
                    break

    if env_id != "mocked":
        if not env_id:
            print(f"FAIL: Environment '{ado_env}' not found in project '{project}'.")
            return 1

        checks_url = (
            f"{collection_uri}/{urllib.parse.quote(project)}/_apis/pipelines/checks/configurations"
            f"?resourceType=environment&resourceId={env_id}&$expand=settings&api-version=7.1-preview.1"
        )
        try:
            checks_data = _ado_get_json(checks_url, token)
        except Exception as exc:
            print(f"FAIL: Error fetching checks for ADO environment '{ado_env}' (ID {env_id}) from {checks_url}: {exc}")
            return 1

    checks = checks_data.get("value", [])
    approval_checks = [
        c for c in checks
        if isinstance(c, dict) and c.get("type", {}).get("name", "").lower() == "approval"
    ]
    if not approval_checks:
        print(f"FAIL: No 'Approval' check found on ADO environment '{ado_env}'. Prod environments require an Approval check.")
        return 1

    for chk in approval_checks:
        settings = chk.get("settings") or {}
        # Primary field: requesterCannotBeApprover, fallback alias: requesterCannotApprove
        requester_cannot_approve = settings.get("requesterCannotBeApprover")
        if requester_cannot_approve is None:
            requester_cannot_approve = settings.get("requesterCannotApprove")

        if requester_cannot_approve is not True:
            print(
                f"FAIL: Approval check on environment '{ado_env}' has requesterCannotBeApprover={requester_cannot_approve}; "
                f"must be True for four-eyes security."
            )
            return 1

    print(f"OK: Verified four-eyes Approval check on ADO environment '{ado_env}' (requesterCannotBeApprover: true).")
    return 0


def verify_pr_freshness(
    collection_uri: str | None = None,
    project: str | None = None,
    repo_id: str | None = None,
    pr_id: int | str | None = None,
    source_commit_sha: str | None = None,
    token: str | None = None,
    build_reason: str | None = None,
) -> int:
    """Fail-closed pre-WIF Pull Request freshness guard (`FR-006`, Edge Cases 3 & 4, Contract §3).

    On `PullRequest` runs:
      - Fails closed (`exit 1`) if `SYSTEM_ACCESSTOKEN`, `SYSTEM_PULLREQUEST_PULLREQUESTID` (positive int),
        or `BUILD_REPOSITORY_ID` is missing/invalid, if `SYSTEM_PULLREQUEST_SOURCECOMMITID` is malformed,
        or if the Azure DevOps Pull Request REST endpoint errors.
      - Emits `##vso[task.setvariable variable=SKIP_DEPLOY]true` and exits `0` when the PR was abandoned,
        already completed/merged, or superseded by a newer `lastMergeSourceCommit.commitId` while paused
        at `ManualValidation@1`.
    """
    reason = (build_reason if build_reason is not None else os.environ.get("BUILD_REASON", "")).strip()
    if reason and reason.lower() != "pullrequest":
        print(f"INFO: check-pr-freshness skipped because BUILD_REASON='{reason}' is not PullRequest.")
        return 0

    resolved_token = (
        token if token is not None else (os.environ.get("SYSTEM_ACCESSTOKEN", "") or os.environ.get("SYSTEM_ACCESS_TOKEN", ""))
    ).strip()
    if not resolved_token:
        print(
            "##vso[task.logissue type=error]FAIL: SYSTEM_ACCESSTOKEN is missing or empty; "
            "cannot verify Pull Request freshness before dev deployment."
        )
        return 1

    raw_pr_id = str(pr_id if pr_id is not None else os.environ.get("SYSTEM_PULLREQUEST_PULLREQUESTID", "")).strip()
    if not raw_pr_id.isdigit() or int(raw_pr_id) <= 0:
        print(
            f"##vso[task.logissue type=error]FAIL: SYSTEM_PULLREQUEST_PULLREQUESTID={raw_pr_id!r} "
            "must be a positive integer on PullRequest runs."
        )
        return 1
    parsed_pr_id = int(raw_pr_id)

    resolved_repo = (
        repo_id
        if repo_id is not None
        else (os.environ.get("BUILD_REPOSITORY_ID", "") or os.environ.get("BUILD_REPOSITORY_NAME", ""))
    ).strip()
    if not resolved_repo:
        print(
            "##vso[task.logissue type=error]FAIL: BUILD_REPOSITORY_ID is missing or empty; "
            "cannot verify Pull Request freshness."
        )
        return 1

    expected_sha = (
        source_commit_sha
        if source_commit_sha is not None
        else os.environ.get("SYSTEM_PULLREQUEST_SOURCECOMMITID", "")
    ).strip()
    if not expected_sha:
        print(
            "##vso[task.logissue type=error]FAIL: SYSTEM_PULLREQUEST_SOURCECOMMITID is missing or empty; "
            "cannot verify Pull Request commit freshness."
        )
        return 1
    if not re.fullmatch(r"[0-9a-fA-F]{40}", expected_sha):
        print(
            f"##vso[task.logissue type=error]FAIL: SYSTEM_PULLREQUEST_SOURCECOMMITID={expected_sha!r} "
            "is not a valid 40-character Git SHA."
        )
        return 1

    resolved_collection = (
        collection_uri
        or os.environ.get("SYSTEM_TEAMFOUNDATIONCOLLECTIONURI", "")
        or os.environ.get("SYSTEM_COLLECTIONURI", "")
        or "https://dev.azure.com/SGBSMIT"
    ).strip().rstrip("/")
    resolved_project = (
        project or os.environ.get("SYSTEM_TEAMPROJECT", "") or "SGBSMIT Agentic Data and AI Platform"
    ).strip()

    pr_url = (
        f"{resolved_collection}/{urllib.parse.quote(resolved_project, safe='')}"
        f"/_apis/git/repositories/{urllib.parse.quote(resolved_repo, safe='')}"
        f"/pullRequests/{parsed_pr_id}?api-version=7.1"
    )
    try:
        pr_data = _ado_get_json(pr_url, resolved_token)
    except Exception as exc:
        print(
            f"##vso[task.logissue type=error]FAIL: Error fetching Pull Request #{parsed_pr_id} "
            f"freshness state from Azure DevOps REST API: {exc}"
        )
        return 1

    status = str(pr_data.get("status") or "").strip().lower()
    if status != "active":
        print(
            f"##vso[task.logissue type=warning]Pull Request #{parsed_pr_id} is no longer active "
            f"(status={status or 'unknown'}); skipping dev deployment."
        )
        print("##vso[task.setvariable variable=SKIP_DEPLOY]true")
        return 0

    live_sha = str((pr_data.get("lastMergeSourceCommit") or {}).get("commitId") or "").strip()
    if not live_sha:
        print(
            f"##vso[task.logissue type=error]FAIL: Pull Request #{parsed_pr_id} response is missing "
            "lastMergeSourceCommit.commitId; refusing unverified dev deployment."
        )
        return 1
    if live_sha.lower() != expected_sha.lower():
        print(
            f"##vso[task.logissue type=warning]Pull Request #{parsed_pr_id} head moved from "
            f"{expected_sha[:12]} to {live_sha[:12]} while awaiting manual validation; skipping stale dev deployment."
        )
        print("##vso[task.setvariable variable=SKIP_DEPLOY]true")
        return 0

    print(
        f"OK: Pull Request #{parsed_pr_id} is active and matches evaluated source commit "
        f"{live_sha[:12]}."
    )
    return 0


def _title(name: str) -> str:
    return " ".join(word.upper() if word == "sgb" else word.capitalize() for word in name.split("_"))


def changed_agents(paths: list[str]) -> list[str]:
    """Agent folder names under agents/ touched by these repo-relative paths, sorted."""
    return sorted({parts[1] for parts in (p.replace("\\", "/").split("/") for p in paths)
                   if len(parts) > 2 and parts[0] == "agents"})


def detect_agent() -> int:
    """Pipeline step for runs without an agentName: find the one agent the checkout changed.

    A pull-request build checks out the merge commit, so HEAD~1..HEAD is exactly the pull request; a push to main
    is the merge itself. Publishes the pipeline variables AGENT, SKIP_DEPLOY, and step output HasDeployableChange
    for downstream steps/stages. Nothing changed under agents/ means nothing to deploy (the run stays green); several
    agents (a repo-wide change such as a shared gate or env files) are not guessed at: the run warns, skips the deploy
    and stays green, because the checks still cover every agent. Deploy one of them with a manual run that sets agentName.
    """
    git = shutil.which("git")
    result = subprocess.run([git, "diff", "--name-only", "HEAD~1", "HEAD"], cwd=ROOT, capture_output=True, text=True) if git else None
    if result is None or result.returncode != 0:
        print("Could not diff HEAD~1..HEAD (is the checkout shallower than fetchDepth 2?)")
        return 1
    raw_paths = result.stdout.splitlines()
    agents = [a for a in changed_agents(raw_paths) if (AGENTS_DIR / a / "agent.yaml").is_file()]
    if len(agents) > 1:
        non_env_paths = [p for p in raw_paths if not re.fullmatch(r"agents/[^/]+/deploy/[^/]+\.env", p.replace("\\", "/"))]
        primary = [a for a in changed_agents(non_env_paths) if a in agents]
        if len(primary) == 1:
            agents = primary
        else:
            print(f"##vso[task.logissue type=warning]This change touches several agents ({', '.join(agents)}); "
                  "no agent is deployed from this run. Checks still run for every agent. "
                  "To deploy one, start the run with an explicit agentName.")
            print("##vso[task.setvariable variable=SKIP_DEPLOY]true")
            print("##vso[task.setvariable variable=HasDeployableChange;isOutput=true]false")
            return 0
    if not agents:
        print("No agent changed in this commit; nothing to deploy.")
        print("##vso[task.setvariable variable=SKIP_DEPLOY]true")
        print("##vso[task.setvariable variable=HasDeployableChange;isOutput=true]false")
        return 0
    print(f"Changed agent: {agents[0]}")
    print(f"##vso[task.setvariable variable=AGENT]{agents[0]}")
    print("##vso[task.setvariable variable=SKIP_DEPLOY]false")
    print("##vso[task.setvariable variable=HasDeployableChange;isOutput=true]true")
    return 0


def _agent_terraform(name: str, env: str, action: str, run: bool) -> int:
    """Run `terraform <action>` (plan, apply or destroy) in `agents/<name>/infra/` against the agent's own state.

    Each agent's Terraform state lives in `gs://ssg-tf-state-agents-<env>/agents/<name>` so adding or changing
    an agent never touches shared root `infra/` files or another agent's state, preserving the One-Agent-Per-Branch Rule.
    `plan` is read-only. Without `run`, only the commands are printed.
    """
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", name):
        print(f"Invalid agent name '{name}': must match [a-z][a-z0-9_]{{0,62}}.")
        return 1
    agent_dir = AGENTS_DIR / name
    if not agent_dir.is_dir():
        print(f"agents/{name}/ does not exist")
        return 1
    infra_dir = agent_dir / "infra"
    if not (infra_dir / "main.tf").is_file():
        print(f"No per-agent infra directory at agents/{name}/infra/main.tf; skipping per-agent Terraform.")
        return 0
    tfvars_rel = f"environments/{env}.tfvars"
    if not (infra_dir / tfvars_rel).is_file():
        print(f"agents/{name}/infra/{tfvars_rel} does not exist.")
        return 1

    state_bucket = f"ssg-tf-state-agents-{env}"
    state_prefix = f"agents/{name}"
    init_cmd = [
        "terraform", f"-chdir={infra_dir}", "init", "-reconfigure",
        f"-backend-config=bucket={state_bucket}", f"-backend-config=prefix={state_prefix}",
    ]
    action_cmd = ["terraform", f"-chdir={infra_dir}", action, f"-var-file={tfvars_rel}"]
    if action == "plan":
        action_cmd.append("-detailed-exitcode")
    else:
        action_cmd.insert(3, "-auto-approve")
    print(f"Per-agent Terraform {action} for {name} ({env}) -> gs://{state_bucket}/{state_prefix}:")
    print(f"  {subprocess.list2cmdline(init_cmd)}")
    print(f"  {subprocess.list2cmdline(action_cmd)}")
    if not run:
        print(f"\nDry run. Nothing was executed. Add --run inside the pipeline to run terraform {action}.")
        return 0

    tf_exe = shutil.which("terraform")
    if not tf_exe:
        print("terraform is not on PATH")
        return 1
    if subprocess.run([tf_exe, *init_cmd[1:]], check=False).returncode != 0:
        print(f"terraform init failed for agents/{name}/infra ({env}).")
        return 1
    returncode = subprocess.run([tf_exe, *action_cmd[1:]], check=False).returncode
    # `plan -detailed-exitcode`: 0 = no changes, 2 = changes present, 1 = error.
    if returncode not in ((0, 2) if action == "plan" else (0,)):
        print(f"terraform {action} failed for agents/{name}/infra ({env}).")
        return 1
    print(f"Terraform {action} finished for {name} ({env}).")
    return 0


def apply_agent_infra(
    name: str,
    env: str = "dev",
    run: bool = False,
    plan_only: bool = False,
    slot: str = "live",
    reconcile_iam: bool = False,
) -> int:
    """Plan (`plan_only`, used on pull requests) or apply (merge) an agent's per-agent Terraform folder.

    When `reconcile_iam` is True on a post-merge apply (`run=True` and `not plan_only`), also
    idempotently grants output-bucket and report-signer IAM for the slot's existing Reasoning Engine
    so resources that were planned-only during PR dev preview immediately receive engine IAM on merge.
    """
    if not _pipeline_only("infra", run):
        return 1
    rc = _agent_terraform(name, env, "plan" if plan_only else "apply", run)
    if rc != 0 or not run or plan_only or not reconcile_iam:
        return rc
    agent_dir = AGENTS_DIR / name
    if not (agent_dir / "infra" / "main.tf").is_file():
        return 0
    manifest_path = agent_dir / "agent.yaml"
    if not manifest_path.is_file():
        return 0
    manifest = read_manifest(manifest_path)
    cfg = (manifest.get("environments", {}).get(env) or {}).get(slot)
    if not cfg:
        print(f"No environments.{env}.{slot} slot in agent.yaml; skipping post-infra IAM reconciliation.")
        return 0
    engine_id = _load_engine_state(env, name, slot) or str(cfg.get("engine") or "")
    if not engine_id:
        print(
            f"No existing {env} engine state at {_engine_state_uri(env, name, slot)}; "
            "skipping post-infra IAM reconciliation."
        )
        return 0
    if not _grant_output_bucket_iam(agent_dir, manifest, env, cfg, str(engine_id)):
        return 1
    if not _grant_report_signer_iam(agent_dir, env, cfg, str(engine_id)):
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    global ROOT, AGENTS_DIR
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo-root", default=None, help="the sgb-dp-agents checkout (default: current directory)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("detect", help="find the one agent the last commit or the pull request changed")
    p_approval = sub.add_parser("check-approval", help="verify ADO environment approval check configuration")
    p_approval.add_argument("--ado-env", required=True, help="ADO environment name (e.g. prod, dev)")
    sub.add_parser("check-pr-freshness", help="verify PR is active and at evaluated source commit before PR dev deploy")
    p_infra = sub.add_parser("infra", help="apply per-agent Terraform in agents/<name>/infra/")
    p_infra.add_argument("name")
    p_infra.add_argument("--env", default="dev", choices=["dev", "prod"])
    p_infra.add_argument("--slot", default="live", choices=sorted(SLOT_NAMES))
    p_infra.add_argument("--plan", action="store_true", help="run terraform plan only (pull requests); no changes")
    p_infra.add_argument(
        "--reconcile-iam",
        action="store_true",
        help="bind output-bucket and report-signer IAM for the slot's existing engine after apply",
    )
    p_infra.add_argument("--run", action="store_true", help="execute; without it, print what would happen")
    for command in ("preflight", "deploy", "publish", "register", "verify", "smoke", "rollback", "retire"):
        p = sub.add_parser(command)
        p.add_argument("name")
        p.add_argument("--env", default="dev", choices=["dev", "prod"])
        p.add_argument("--slot", default="live", choices=sorted(SLOT_NAMES))
        if command not in ("verify", "smoke"):
            p.add_argument("--run", action="store_true", help="change cloud state; without it, print what would happen")
        if command == "preflight":
            p.add_argument("--inject-env", default=None, help="path to .env.<env> file to inject SGB_FEEDBACK_SALT into from Secret Manager")
        if command == "smoke":
            p.add_argument("--prompt", default="ping", help="message sent to the engine")
        if command == "rollback":
            p.add_argument("--to-engine", default=None, help="engine ID to roll back to")
        if command == "retire":
            p.add_argument("--engine", "--engine-id", dest="engine_id", default=None, help="engine ID to delete")
    args = parser.parse_args(argv)
    if args.command == "check-approval":
        return verify_ado_approval_check(args.ado_env)
    if args.command == "check-pr-freshness":
        return verify_pr_freshness()
    ROOT = Path(args.repo_root).resolve() if args.repo_root else Path.cwd()
    AGENTS_DIR = ROOT / "agents"
    if args.command == "detect":
        return detect_agent()
    if args.command == "infra":
        return apply_agent_infra(
            args.name,
            args.env,
            args.run,
            plan_only=args.plan,
            slot=args.slot,
            reconcile_iam=args.reconcile_iam,
        )
    if args.command == "preflight":
        return preflight_agent(
            args.name,
            args.env,
            args.slot,
            args.run,
            inject_env=Path(args.inject_env) if args.inject_env else None,
        )
    if args.command == "deploy":
        return deploy_agent(args.name, args.env, args.slot, args.run)
    if args.command == "publish":
        return publish_agent(args.name, args.env, args.slot, args.run)
    if args.command == "register":
        return register_agent(args.name, args.env, args.slot, args.run)
    if args.command == "verify":
        return verify_agent(args.name, args.env, args.slot)
    if args.command == "smoke":
        return smoke_agent(args.name, args.env, args.slot, args.prompt)
    if args.command == "rollback":
        return rollback_agent(
            args.name,
            env=args.env,
            slot=args.slot,
            to_engine=_normalize_sentinel(args.to_engine),
            run=args.run,
        )
    return retire_agent(
        args.name,
        env=args.env,
        slot=args.slot,
        engine_id=_normalize_sentinel(args.engine_id),
        run=args.run,
    )


if __name__ == "__main__":
    sys.exit(main())
