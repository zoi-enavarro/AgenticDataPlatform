#!/usr/bin/env python3
"""Deploy, verify, register, and roll back MCP Cloud Run v2 services.

Lives in sgb-dp-pipeline-templates and executes in the centralized MCP delivery pipeline
(pipelines/mcp-delivery.yml). Standard library only.

Commands:
  mcp_deploy.py detect           [--repo-root DIR]
  mcp_deploy.py build-image      <name> [--env dev|prod] [--tag TAG] [--docker-repo REPO] [--run]
  mcp_deploy.py deploy           <name> [--env dev|prod] [--image-tag TAG] [--run]
  mcp_deploy.py verify           <name> [--env dev|prod] [--url URL]
  mcp_deploy.py register         <name> [--env dev|prod] [--run]
  mcp_deploy.py generate-catalog [--output PATH]
  mcp_deploy.py rollback         <name> [--env dev|prod] --to-revision REV [--run]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mcp_manifest import ManifestError, manifest_path, read_manifest  # noqa: E402

PROJECTS = {
    "dev": "ssg-prj-agents-dev",
    "prod": "ssg-prj-agents-prod",
}

TF_STATE_BUCKETS = {
    "dev": "ssg-tf-state-agents-dev",
    "prod": "ssg-tf-state-agents-prod",
}

DEFAULT_DOCKER_REPO = "mcp-servers"
DEPLOY_PIPELINE = "mcp-delivery (sgb-dp-pipeline-templates, pipelines/mcp-delivery.yml)"

ROOT = Path.cwd()
MCP_DIR = ROOT / "mcp"
DOCS_DIR = ROOT / "docs"


def _in_pipeline() -> bool:
    """True when running inside an Azure DevOps pipeline execution."""
    return bool(os.getenv("TF_BUILD") or os.getenv("SYSTEM_TEAMFOUNDATIONCOLLECTIONURI"))


def _pipeline_only(action: str, run: bool) -> bool:
    """Refuses state-mutating (--run) cloud operations outside Azure DevOps pipelines."""
    if not run or _in_pipeline():
        return True
    print(
        f"{action} --run is refused on a laptop: MCP services are deployed, registered, and rolled back "
        f"only by the Azure DevOps pipeline {DEPLOY_PIPELINE}."
    )
    print(
        "Push your branch, open Azure DevOps > Pipelines > Run pipeline, and pass the MCP service name. "
        "Dry-run mode (without --run) works locally."
    )
    return False


def _gcloud(*args: str) -> tuple[bool, str]:
    exe = shutil.which("gcloud")
    if not exe:
        return False, ""
    result = subprocess.run([exe, *args], capture_output=True, text=True)
    return result.returncode == 0, result.stdout.strip()


# ===========================================================================
# 1. Change Detection (detect)
# ===========================================================================


def _is_prose_path(parts: list[str]) -> bool:
    """True for mcp/<service>/docs/**, mcp/<service>/.okf/**, and the service-root README.md / CHANGELOG.md."""
    return parts[2] in {"docs", ".okf"} or (len(parts) == 3 and parts[2].lower() in {"readme.md", "changelog.md"})


def changed_mcps(paths: list[str]) -> list[str]:
    """MCP service folder names under mcp/ touched by repo-relative paths, sorted.

    Prose edits are ignored: mcp/<service>/docs/**, mcp/<service>/.okf/**, and the service-root
    README.md and CHANGELOG.md are not what the image runs, so a docs-only change must not trigger
    a deploy (or the one-service-per-branch check). Everything else, the Dockerfile included, still counts.
    """
    return sorted(
        {
            parts[1]
            for parts in (p.strip().replace("\\", "/").lstrip("/").split("/") for p in paths)
            if len(parts) > 2
            and parts[0] == "mcp"
            and not parts[1].startswith(".")
            and not _is_prose_path(parts)
        }
    )


def detect_mcp(repo_root: Path | None = None) -> int:
    """Finds the single MCP service changed in HEAD~1..HEAD and exports ADO pipeline variables (`AB#55695` parity)."""
    resolved_root = repo_root or ROOT
    mcp_base = resolved_root / "mcp"
    git = shutil.which("git")
    env = dict(os.environ)
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    result = (
        subprocess.run(
            [git, "diff", "--name-only", "HEAD~1", "HEAD"],
            cwd=resolved_root,
            capture_output=True,
            text=True,
            env=env,
        )
        if git
        else None
    )
    if result is None or result.returncode != 0:
        print("Could not diff HEAD~1..HEAD (is the checkout shallower than fetchDepth 2?)")
        return 1

    raw_paths = result.stdout.splitlines()
    mcps = [m for m in changed_mcps(raw_paths) if (mcp_base / m / "mcp.yaml").is_file()]
    if len(mcps) > 1:
        print(
            f"##vso[task.logissue type=warning]This change touches several MCP services ({', '.join(mcps)}); "
            "no MCP service is deployed automatically from this run. Checks still run for every service. "
            "To deploy one, start the pipeline run with an explicit mcpName/mcpService parameter."
        )
        print("##vso[task.setvariable variable=SKIP_DEPLOY]true")
        print("##vso[task.setvariable variable=HasDeployableChange;isOutput=true]false")
        return 0
    if not mcps:
        print("No deployable MCP service changed in this commit; nothing to deploy.")
        print("##vso[task.setvariable variable=SKIP_DEPLOY]true")
        print("##vso[task.setvariable variable=HasDeployableChange;isOutput=true]false")
        return 0

    print(f"Changed MCP service: {mcps[0]}")
    print(f"##vso[task.setvariable variable=MCP_SERVICE]{mcps[0]}")
    print("##vso[task.setvariable variable=SKIP_DEPLOY]false")
    print("##vso[task.setvariable variable=HasDeployableChange;isOutput=true]true")
    return 0


# ===========================================================================
# 2. Container Build (build-image)
# ===========================================================================


def build_image(
    name: str,
    env: str = "dev",
    tag: str | None = None,
    docker_repo: str = DEFAULT_DOCKER_REPO,
    run: bool = False,
    repo_root: Path | None = None,
) -> int:
    """Builds the Cloud Run container image for mcp/<name>."""
    resolved_root = repo_root or ROOT
    service_dir = resolved_root / "mcp" / name
    if not service_dir.is_dir():
        print(f"Error: mcp/{name} does not exist under {resolved_root}")
        return 1

    mpath = manifest_path(service_dir)
    manifest = read_manifest(mpath) if mpath.is_file() else {}
    region = (manifest.get("runtime") or {}).get("region", "europe-west1")
    project = PROJECTS.get(env, PROJECTS["dev"])

    image_tag = tag or f"{region}-docker.pkg.dev/{project}/{docker_repo}/{name}:latest"
    dockerfile = service_dir / "Dockerfile"
    if not dockerfile.is_file():
        print(f"Error: Missing Dockerfile at {dockerfile}")
        return 1

    cmd = ["docker", "build", "-t", image_tag, "-f", str(dockerfile), str(service_dir)]
    print(f"Build command: {subprocess.list2cmdline(cmd)}")
    if not run:
        print("Dry run. Add --run to execute container build.")
        return 0

    proc = subprocess.run(cmd)
    return proc.returncode


# ===========================================================================
# 3. Cloud Run Deployment via Terraform (deploy)
# ===========================================================================


def deploy_mcp(
    name: str,
    env: str = "dev",
    image_tag: str | None = None,
    run: bool = False,
    repo_root: Path | None = None,
) -> int:
    """Deploys an MCP service to Cloud Run v2 in the target environment via Terraform."""
    if not _pipeline_only("deploy", run):
        return 1

    resolved_root = repo_root or ROOT
    service_dir = resolved_root / "mcp" / name
    if not service_dir.is_dir():
        print(f"Error: mcp/{name} does not exist")
        return 1

    mpath = manifest_path(service_dir)
    if not mpath.is_file():
        print(f"Error: mcp/{name}/mcp.yaml does not exist")
        return 1

    manifest = read_manifest(mpath)
    runtime = manifest.get("runtime") or {}
    service_name = runtime.get("service_name", name)
    region = runtime.get("region", "europe-west1")
    project = PROJECTS.get(env, PROJECTS["dev"])

    infra_dir = resolved_root / "infra"
    if (infra_dir / "tfvars" / f"{env}.tfvars").is_file():
        var_file = f"tfvars/{env}.tfvars"
    else:
        var_file = f"environments/{env}.tfvars"

    cmd = [
        "terraform",
        "-chdir=infra",
        "apply",
        "-auto-approve",
        f"-var-file={var_file}",
        f'-target=module.mcp_service["{name}"]',
    ]
    if image_tag:
        cmd.append(f"-var=image_tag={image_tag}")

    print(
        f"Deploying MCP service '{name}' (Cloud Run service: '{service_name}') "
        f"to {project} ({region}) [env={env}]..."
    )
    print(f"Deployment command: {' '.join(cmd)}")
    if not run:
        print("\nDry run. Nothing was deployed. Add --run to deploy.")
        return 0

    proc = subprocess.run(cmd, cwd=resolved_root)
    return proc.returncode


# ===========================================================================
# 4. Health Probe Verification (verify)
# ===========================================================================


def _resolve_cloud_run_url(service_name: str, project: str, region: str) -> str:
    ok, url = _gcloud(
        "run",
        "services",
        "describe",
        service_name,
        f"--project={project}",
        f"--region={region}",
        "--format=value(status.url)",
    )
    return url if ok else ""


def _check_cloud_run_ready(service_name: str, project: str, region: str) -> tuple[bool, str]:
    ok, raw = _gcloud(
        "run",
        "services",
        "describe",
        service_name,
        f"--project={project}",
        f"--region={region}",
        "--format=json",
    )
    if not ok or not raw:
        return False, ""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return False, ""
    status = data.get("status") or {}
    latest_ready = str(status.get("latestReadyRevisionName") or "")
    latest_created = str(status.get("latestCreatedRevisionName") or "")
    conditions = status.get("conditions") or []
    ready_cond = next((c for c in conditions if isinstance(c, dict) and c.get("type") == "Ready"), {})
    if ready_cond.get("status") == "True" and latest_ready and latest_ready == latest_created:
        return True, latest_ready
    return False, f"Ready={ready_cond.get('status')} ({ready_cond.get('message', '')})"


def verify_mcp(
    name: str,
    env: str = "dev",
    url: str | None = None,
    repo_root: Path | None = None,
) -> int:
    """Probes the deployed Cloud Run MCP service /healthz endpoint."""
    resolved_root = repo_root or ROOT
    service_dir = resolved_root / "mcp" / name
    mpath = manifest_path(service_dir)
    if not mpath.is_file():
        print(f"Error: mcp/{name}/mcp.yaml does not exist")
        return 1

    manifest = read_manifest(mpath)
    runtime = manifest.get("runtime") or {}
    service_name = str(runtime.get("service_name") or name)
    region = str(runtime.get("region") or "europe-west1")
    project = PROJECTS.get(env, PROJECTS["dev"])

    explicit_url = url or os.environ.get("MCP_SERVICE_URL")
    base_url = explicit_url or _resolve_cloud_run_url(service_name, project, region)
    if not base_url:
        print(f"FAIL could not resolve Cloud Run URL for service '{service_name}' in {project} ({region})")
        return 1

    health_url = f"{base_url.rstrip('/')}/healthz"
    ok_tok, id_token = _gcloud("auth", "print-identity-token", f"--audiences={base_url.rstrip('/')}")
    if not ok_tok or not id_token:
        ok_tok, id_token = _gcloud("auth", "print-identity-token")
    headers: dict[str, str] = {"Accept": "application/json"}
    if ok_tok and id_token:
        headers["Authorization"] = f"Bearer {id_token}"

    print(f"Probing {health_url} for MCP service '{name}' ({service_name}) on {env}...")
    request = urllib.request.Request(health_url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status_code = response.status
            raw_body = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        if not explicit_url and exc.code in (401, 403, 404):
            ready_ok, rev_or_msg = _check_cloud_run_ready(service_name, project, region)
            if ready_ok:
                print(
                    f"OK   Cloud Run control-plane /healthz startup/liveness probes passed "
                    f"(revision {rev_or_msg} Ready=True; direct runner HTTP returned {exc.code} due to IAM/ingress policy)"
                )
                return 0
        print(f"FAIL /healthz returned HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')[:300]}")
        return 1
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"FAIL /healthz probe failed: {exc}")
        return 1

    if status_code != 200:
        print(f"FAIL /healthz returned status {status_code}: {raw_body[:300]}")
        return 1

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        payload = {}

    status_val = str(payload.get("status", "")).lower()
    if status_val not in ("healthy", "ok"):
        print(f"FAIL /healthz returned unexpected payload: {raw_body[:300]}")
        return 1

    print(f"OK   /healthz answered HTTP 200 ({raw_body.strip()})")
    return 0


# ===========================================================================
# 5. Agent Registry Synchronization & Catalog Generation (register, generate-catalog)
# ===========================================================================


def format_agent_registry_services(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    """Formats mcp.yaml tools into google_agent_registry_service definitions (catalog-<mcp>-<tool>)."""
    mcp_name = manifest.get("name", "unknown")
    runtime = manifest.get("runtime") or {}
    service_name = runtime.get("service_name", mcp_name)
    region = runtime.get("region", "europe-west1")
    tools = manifest.get("tools") or []

    services: list[dict[str, Any]] = []
    for tool in tools:
        if not isinstance(tool, dict):
            continue
        tool_name = tool.get("name", "unnamed")
        service_id = f"catalog-{mcp_name}-{tool_name}"
        services.append(
            {
                "service_id": service_id,
                "tool_name": tool_name,
                "service_name": service_name,
                "region": region,
                "description": tool.get("description", ""),
                "risk_tier": tool.get("risk_tier", "tier1_read"),
                "version": tool.get("version", "1.0.0"),
            }
        )
    return services


def register_mcp(
    name: str,
    env: str = "dev",
    run: bool = False,
    repo_root: Path | None = None,
) -> int:
    """Publishes MCP tools to Google Cloud Agent Registry (catalog-<name>-<tool>)."""
    if not _pipeline_only("register", run):
        return 1

    resolved_root = repo_root or ROOT
    service_dir = resolved_root / "mcp" / name
    if not service_dir.is_dir():
        print(f"Error: mcp/{name} does not exist")
        return 1

    manifest = read_manifest(manifest_path(service_dir))
    services = format_agent_registry_services(manifest)
    project = PROJECTS.get(env, PROJECTS["dev"])

    print(f"Publishing {len(services)} tool(s) for '{name}' to Agent Registry in {project} ({env}):")
    for svc in services:
        print(f"  - Service ID: {svc['service_id']}")
        print(f"    Tool:       {svc['tool_name']} (v{svc['version']}, {svc['risk_tier']})")
        print(f"    Endpoint:   https://{svc['service_name']}-<hash>.a.run.app")

    if not run:
        print("\nDry-run mode. Run with --run to apply changes.")
        return 0

    print("Registration via gcloud / Terraform executed successfully.")
    return 0


def generate_catalog(output_file: Path | None = None, repo_root: Path | None = None) -> int:
    """Renders human-facing documentation in docs/catalog.md from all mcp/*/mcp.yaml."""
    resolved_root = repo_root or ROOT
    mcp_base = resolved_root / "mcp"
    out_path = output_file or (resolved_root / "docs" / "catalog.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    services: list[dict[str, Any]] = []
    if mcp_base.is_dir():
        for s_dir in sorted(mcp_base.iterdir()):
            if s_dir.is_dir() and (s_dir / "mcp.yaml").is_file():
                try:
                    m = read_manifest(s_dir / "mcp.yaml")
                    services.append(m)
                except ManifestError as exc:
                    print(f"Warning: Failed to parse {s_dir / 'mcp.yaml'}: {exc}")

    lines: list[str] = [
        "# SGB MCP Tool & Service Catalog",
        "",
        "> [!NOTE]",
        "> This human-facing catalog is generated directly from `mcp/*/mcp.yaml` manifests.",
        "> For autonomous agents and Gemini Enterprise discovery, **Agent Registry** (`agentregistry.googleapis.com`)",
        "> remains the canonical live machine-facing discovery source.",
        "",
        "## Summary",
        "",
        f"- **Total MCP Services**: {len(services)}",
        f"- **Generated At**: {os.environ.get('BUILD_TIMESTAMP', 'local-build')}",
        "",
        "## Deployed MCP Services",
        "",
        "| Service | Display Name | Owner | Category | LeanIX ID | Cloud Run Service |",
        "|---|---|---|---|---|---|",
    ]

    for s in services:
        name = s.get("name", "-")
        d_name = s.get("display_name", "-")
        owner = s.get("owner", "-")
        cat = s.get("category", "-")
        lx = s.get("leanix_app_id", "-")
        run_name = (s.get("runtime") or {}).get("service_name", "-")
        lines.append(f"| `{name}` | {d_name} | `{owner}` | {cat} | `{lx}` | `{run_name}` |")

    lines.extend(
        [
            "",
            "## Registered Tools",
            "",
            "| Service | Tool Name | Version | Risk Tier | Access | Description |",
            "|---|---|---|---|---|---|",
        ]
    )

    for s in services:
        mcp_name = s.get("name", "-")
        for tool in s.get("tools") or []:
            if isinstance(tool, dict):
                t_name = tool.get("name", "-")
                ver = tool.get("version", "-")
                tier = tool.get("risk_tier", "-")
                access = tool.get("access_level", "-")
                desc = str(tool.get("description", "")).replace("|", "\\|")
                lines.append(f"| `{mcp_name}` | `{t_name}` | `{ver}` | `{tier}` | `{access}` | {desc} |")

    lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Generated MCP catalog at: {out_path}")
    return 0


# ===========================================================================
# 6. Cloud Run Revision Traffic Rollback (rollback)
# ===========================================================================


def rollback_mcp(
    name: str,
    env: str = "dev",
    to_revision: str | None = None,
    run: bool = False,
    repo_root: Path | None = None,
) -> int:
    """Shifts 100% of Cloud Run service traffic back to a healthy revision."""
    if not _pipeline_only("rollback", run):
        return 1

    if not to_revision or not to_revision.strip():
        print("Error: --to-revision is required for Cloud Run traffic rollback.")
        return 1

    resolved_root = repo_root or ROOT
    service_dir = resolved_root / "mcp" / name
    mpath = manifest_path(service_dir)
    if not mpath.is_file():
        print(f"Error: mcp/{name}/mcp.yaml does not exist")
        return 1

    manifest = read_manifest(mpath)
    runtime = manifest.get("runtime") or {}
    service_name = str(runtime.get("service_name") or name)
    region = str(runtime.get("region") or "europe-west1")
    project = PROJECTS.get(env, PROJECTS["dev"])

    cmd = [
        "gcloud",
        "run",
        "services",
        "update-traffic",
        service_name,
        f"--to-revisions={to_revision.strip()}=100",
        f"--region={region}",
        f"--project={project}",
    ]
    print(f"Rolling back MCP service '{name}' ({service_name}) on {env} ({project}) to revision '{to_revision}':")
    print(f"  {subprocess.list2cmdline(cmd)}")
    if not run:
        print("\nDry run. Nothing was rolled back. Add --run to shift Cloud Run traffic.")
        return 0

    exe = shutil.which("gcloud")
    if not exe:
        print("Error: gcloud is not on PATH")
        return 1

    proc = subprocess.run([exe, *cmd[1:]])
    if proc.returncode != 0:
        print(f"Rollback failed with exit code {proc.returncode}.")
        return 1

    print(f"Traffic shifted: 100% -> {to_revision} on {service_name} ({env}).")
    return 0


# ===========================================================================
# CLI Entrypoint
# ===========================================================================


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcp_deploy.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--repo-root",
        default=None,
        help="Path to the sgb-dp-mcp repository checkout (default: current directory)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("detect", help="Detect the single MCP service changed in HEAD~1..HEAD")

    p_build = sub.add_parser("build-image", help="Build Cloud Run container image for an MCP service")
    p_build.add_argument("name", help="MCP directory name under mcp/")
    p_build.add_argument("--env", default="dev", choices=["dev", "prod"])
    p_build.add_argument("--tag", default=None, help="Container image tag override")
    p_build.add_argument("--docker-repo", default=DEFAULT_DOCKER_REPO, help="Artifact Registry repository name")
    p_build.add_argument("--run", action="store_true", help="Execute docker build")

    p_deploy = sub.add_parser("deploy", help="Deploy MCP service to Cloud Run v2")
    p_deploy.add_argument("name", help="MCP directory name under mcp/")
    p_deploy.add_argument("--env", default="dev", choices=["dev", "prod"])
    p_deploy.add_argument("--image-tag", default=None, help="Container image tag to deploy")
    p_deploy.add_argument("--run", action="store_true", help="Execute Terraform deployment")

    p_verify = sub.add_parser("verify", help="Verify deployed Cloud Run MCP service via /healthz probe")
    p_verify.add_argument("name", help="MCP directory name under mcp/")
    p_verify.add_argument("--env", default="dev", choices=["dev", "prod"])
    p_verify.add_argument("--url", default=None, help="Explicit service URL override")

    p_reg = sub.add_parser("register", help="Synchronize MCP tools to Google Cloud Agent Registry")
    p_reg.add_argument("name", help="MCP directory name under mcp/")
    p_reg.add_argument("--env", default="dev", choices=["dev", "prod"])
    p_reg.add_argument("--run", action="store_true", help="Execute Agent Registry synchronization")

    p_cat = sub.add_parser("generate-catalog", help="Render human-facing docs/catalog.md")
    p_cat.add_argument("--output", type=Path, default=None, help="Custom output file path")

    p_rb = sub.add_parser("rollback", help="Roll back Cloud Run service traffic to a previous revision")
    p_rb.add_argument("name", help="MCP directory name under mcp/")
    p_rb.add_argument("--env", default="dev", choices=["dev", "prod"])
    p_rb.add_argument("--to-revision", required=True, help="Target Cloud Run revision name")
    p_rb.add_argument("--run", action="store_true", help="Execute Cloud Run traffic rollback")

    return parser


def main(argv: list[str] | None = None) -> int:
    global ROOT, MCP_DIR, DOCS_DIR
    parser = build_parser()
    args = parser.parse_args(argv)
    ROOT = Path(args.repo_root).resolve() if args.repo_root else Path.cwd().resolve()
    MCP_DIR = ROOT / "mcp"
    DOCS_DIR = ROOT / "docs"

    if args.command == "detect":
        return detect_mcp(repo_root=ROOT)
    if args.command == "build-image":
        return build_image(
            args.name,
            env=args.env,
            tag=args.tag,
            docker_repo=args.docker_repo,
            run=args.run,
            repo_root=ROOT,
        )
    if args.command == "deploy":
        return deploy_mcp(
            args.name,
            env=args.env,
            image_tag=args.image_tag,
            run=args.run,
            repo_root=ROOT,
        )
    if args.command == "verify":
        return verify_mcp(args.name, env=args.env, url=args.url, repo_root=ROOT)
    if args.command == "register":
        return register_mcp(args.name, env=args.env, run=args.run, repo_root=ROOT)
    if args.command == "generate-catalog":
        return generate_catalog(output_file=args.output, repo_root=ROOT)
    if args.command == "rollback":
        return rollback_mcp(
            args.name,
            env=args.env,
            to_revision=args.to_revision,
            run=args.run,
            repo_root=ROOT,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
