# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Repo-level tasks for sgb-dp-mcp.

Run from the repo root with either:
    python tasks.py <command>
    uv run tasks.py <command>

Commands:
    doctor                 Check prerequisites (Python, git, uv, pip-audit, gcloud, terraform).
    new-mcp <name>         Scaffold a new MCP service from templates/mcp/.
    check <name>           Run the 5 security gates & tests on an MCP service.
    check --all            Run checks across all MCP services in mcp/*/.
    diff-schema <name>     Check schema backward compatibility against git base ref.
    generate-catalog       Generate human-facing documentation docs/catalog.md from all mcp.yaml.
    build-image / deploy / register / rollback / verify
                           Moved. MCP services are built, deployed, probed, rolled back and registered
                           only by the Azure DevOps pipeline sgb-dp-mcp (defined in sgb-dp-pipeline-templates,
                           pipelines/mcp-delivery.yml and mcp/scripts/mcp_deploy.py).

Standard library only.
"""

from __future__ import annotations

import argparse
import ast
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
MCP_DIR = ROOT / "mcp"
TEMPLATE_DIR = ROOT / "templates" / "mcp"
DOCS_DIR = ROOT / "docs"

SEMVER_REGEX = re.compile(r"^\d+\.\d+\.\d+$")
MCP_NAME_REGEX = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
TOOL_NAME_REGEX = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")
SGB_USER_EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+-]+@sgb-smit\.group$")

VAGUE_DESCRIPTION_PHRASES = [
    "fetches data",
    "runs tool",
    "handles data",
    "does something",
    "generic tool",
    "executes tool",
    "miscellaneous tool",
    "helper tool",
]

SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN (?:RSA )?PRIVATE KEY-----"), "Private key header found"),
    (re.compile(r'"private_key":\s*"-----BEGIN'), "Service account private key JSON found"),
    (re.compile(r"AIzaSy[0-9A-Za-z\-_]{33}"), "Google API Key token found"),
    (re.compile(r'(?:secret|token|password|auth_token)\s*=\s*["\'][A-Za-z0-9_\-]{16,}["\']', re.IGNORECASE), "Plaintext secret assignment found"),
]


# ===========================================================================
# Minimal Standard-Library YAML Parser
# ===========================================================================


class ManifestError(ValueError):
    """Raised when mcp.yaml parsing or structure validation fails."""
    pass


_MAP_ENTRY = re.compile(r"^[A-Za-z_][\w-]*:( |$)")


def _strip_comment(line: str) -> str:
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] == " "):
            return line[:i]
    return line


def _scalar(text: str, line_no: int) -> Any:
    text = text.strip()
    if not text:
        return None
    if text[0] in "\"'":
        if len(text) < 2 or text[-1] != text[0]:
            raise ManifestError(f"line {line_no}: unterminated quote in {text}")
        return text[1:-1]
    if text.startswith("["):
        if not text.endswith("]"):
            raise ManifestError(f"line {line_no}: unterminated [ list in {text}")
        inner = text[1:-1].strip()
        if not inner:
            return []
        items = []
        for part in inner.split(","):
            part_s = part.strip()
            if part_s:
                items.append(_scalar(part_s, line_no))
        return items
    if text == "{}":
        return {}
    if text.startswith("{"):
        raise ManifestError(f"line {line_no}: write mappings in block style, not {{...}}")
    lowered = text.lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    if lowered in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d+\.\d+", text):
        return float(text)
    return text


def _block(lines: list[tuple[int, int, str]], i: int, indent: int) -> tuple[Any, int]:
    text = lines[i][2]
    if text == "-" or text.startswith("- "):
        return _list(lines, i, indent)
    return _map(lines, i, indent)


def _map(lines: list[tuple[int, int, str]], i: int, indent: int) -> tuple[dict[str, Any], int]:
    result: dict[str, Any] = {}
    while i < len(lines) and lines[i][1] == indent:
        line_no, _, text = lines[i]
        if not _MAP_ENTRY.match(text):
            raise ManifestError(f"line {line_no}: expected 'key: value', got '{text}'")
        key, _, rest = text.partition(":")
        key = key.strip()
        rest = rest.strip()
        if key in result:
            raise ManifestError(f"line {line_no}: duplicate key '{key}'")
        i += 1
        if rest:
            result[key] = _scalar(rest, line_no)
        elif i < len(lines) and lines[i][1] > indent:
            result[key], i = _block(lines, i, lines[i][1])
        elif i < len(lines) and lines[i][1] == indent and (lines[i][2] == "-" or lines[i][2].startswith("- ")):
            result[key], i = _list(lines, i, indent)
        else:
            result[key] = None
    if i < len(lines) and lines[i][1] > indent:
        raise ManifestError(f"line {lines[i][0]}: unexpected indentation")
    return result, i


def _list(lines: list[tuple[int, int, str]], i: int, indent: int) -> tuple[list[Any], int]:
    result: list[Any] = []
    while i < len(lines) and lines[i][1] == indent and (lines[i][2] == "-" or lines[i][2].startswith("- ")):
        line_no, _, text = lines[i]
        rest = text[1:].strip()
        if not rest:
            i += 1
            if i < len(lines) and lines[i][1] > indent:
                item, i = _block(lines, i, lines[i][1])
            else:
                item = None
        elif _MAP_ENTRY.match(rest):
            lines[i] = (line_no, indent + 2, rest)
            item, i = _map(lines, i, indent + 2)
        else:
            item = _scalar(rest, line_no)
            i += 1
        result.append(item)
    return result, i


def parse_yaml_str(content: str) -> dict[str, Any]:
    lines = []
    for line_no, raw in enumerate(content.splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise ManifestError(f"line {line_no}: indent with spaces, not tabs")
        line = _strip_comment(raw).rstrip()
        if line.strip():
            lines.append((line_no, len(line) - len(line.lstrip(" ")), line.strip()))
    if not lines:
        return {}
    value, i = _block(lines, 0, lines[0][1])
    if i != len(lines):
        raise ManifestError(f"line {lines[i][0]}: unexpected indentation")
    if not isinstance(value, dict):
        raise ManifestError("top level must be a mapping")
    return value


def read_manifest(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    return parse_yaml_str(text)


# ===========================================================================
# Security Gate 1: Manifest, Named Users Only, AST Auth & Description Linter
# ===========================================================================


def validate_mcp_yaml(manifest: dict[str, Any], mcp_dir: Path | None = None) -> list[str]:
    """Gate 1a: Validates mcp.yaml schema and required governance attributes."""
    problems: list[str] = []

    if manifest.get("schema_version") != 1:
        problems.append("schema_version must be 1")

    name = manifest.get("name")
    if not isinstance(name, str) or not name.strip():
        problems.append("name is required and must be a non-empty string")
    elif mcp_dir and name != mcp_dir.name:
        problems.append(f"name '{name}' must match directory name '{mcp_dir.name}'")

    for field in ("display_name", "description", "owner"):
        val = manifest.get(field)
        if not isinstance(val, str) or not val.strip():
            problems.append(f"{field} must be a non-empty string")

    category = manifest.get("category")
    if category not in ("internal", "public", "analytical"):
        problems.append("category must be one of: 'internal', 'public', 'analytical'")

    leanix_app_id = manifest.get("leanix_app_id")
    if not isinstance(leanix_app_id, str) or not leanix_app_id.startswith("LX-SGB-"):
        problems.append("leanix_app_id is required and must start with 'LX-SGB-'")

    status = manifest.get("status")
    if status not in ("active", "disabled", "deprecated"):
        problems.append("status must be one of: 'active', 'disabled', 'deprecated'")

    runtime = manifest.get("runtime")
    if not isinstance(runtime, dict):
        problems.append("runtime must be a mapping")
    else:
        service_name = runtime.get("service_name")
        if not isinstance(service_name, str) or not service_name.strip():
            problems.append("runtime.service_name is required")
        region = runtime.get("region")
        if not isinstance(region, str) or not region.startswith("europe-"):
            problems.append("runtime.region must be an EU region (e.g. europe-west1)")

    data_product = manifest.get("data_product")
    if not isinstance(data_product, dict):
        problems.append("data_product must be a mapping")
    else:
        if not isinstance(data_product.get("name"), str) or not data_product.get("name"):
            problems.append("data_product.name is required")
        policy_tag = data_product.get("dataplex_policy_tag")
        if not isinstance(policy_tag, str) or not policy_tag.startswith("projects/"):
            problems.append("data_product.dataplex_policy_tag is required and must start with 'projects/'")

    rate_limiting = manifest.get("rate_limiting")
    if not isinstance(rate_limiting, dict):
        problems.append("rate_limiting must be a mapping")
    else:
        rpm = rate_limiting.get("max_requests_per_minute")
        burst = rate_limiting.get("burst_capacity")
        if not isinstance(rpm, int) or rpm <= 0:
            problems.append("rate_limiting.max_requests_per_minute must be an integer > 0")
        if not isinstance(burst, int) or burst <= 0:
            problems.append("rate_limiting.burst_capacity must be an integer > 0")

    tools = manifest.get("tools")
    if not isinstance(tools, list) or not tools:
        problems.append("tools must be a non-empty list of tool definitions")
    else:
        for idx, tool in enumerate(tools):
            prefix = f"tools[{idx}]"
            if not isinstance(tool, dict):
                problems.append(f"{prefix} must be a mapping")
                continue
            t_name = tool.get("name")
            if not isinstance(t_name, str) or not t_name.strip():
                problems.append(f"{prefix}.name is required")
            t_ver = tool.get("version")
            if not isinstance(t_ver, str) or not SEMVER_REGEX.match(t_ver):
                problems.append(f"{prefix}.version must be SemVer (e.g. 1.0.0)")
            t_desc = tool.get("description")
            if not isinstance(t_desc, str) or not t_desc.strip():
                problems.append(f"{prefix}.description is required")
            access_level = tool.get("access_level")
            if access_level not in ("read", "write"):
                problems.append(f"{prefix}.access_level must be 'read' or 'write'")
            risk_tier = tool.get("risk_tier")
            if risk_tier not in ("tier1_read", "tier2_mutate"):
                problems.append(f"{prefix}.risk_tier must be 'tier1_read' or 'tier2_mutate'")

    return problems


def check_ast_auth_guardrail(server_py_path: Path) -> list[str]:
    """Gate 1b: AST linter ensuring sgb_mcp_core.auth is mounted and zero ambient ADC."""
    problems: list[str] = []
    if not server_py_path.is_file():
        return [f"File {server_py_path} does not exist"]

    try:
        content = server_py_path.read_text(encoding="utf-8")
        tree = ast.parse(content, filename=str(server_py_path))
    except Exception as exc:
        return [f"AST parse error in {server_py_path}: {exc}"]

    auth_imported = False
    auth_calls_found = set()

    for node in ast.walk(tree):
        # 1. Check for sgb_mcp_core.auth import
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("sgb_mcp_core.auth") or alias.name == "sgb_mcp_core":
                    auth_imported = True
        elif isinstance(node, ast.ImportFrom):
            if node.module and ("sgb_mcp_core.auth" in node.module or node.module == "sgb_mcp_core"):
                auth_imported = True

        # 2. Check for forbidden ambient ADC credentials calls
        if isinstance(node, ast.Call):
            # Check for google.auth.default()
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "default":
                if isinstance(func.value, ast.Attribute) and func.value.attr == "auth":
                    problems.append("Forbidden ambient ADC credentials fallback detected: google.auth.default()")
                elif isinstance(func.value, ast.Name) and func.value.id in ("auth", "google_auth"):
                    problems.append("Forbidden ambient ADC credentials fallback detected: default()")
            elif isinstance(func, ast.Name) and func.id in ("extract_security_context", "get_delegated_user_token", "check_emergency_killswitch"):
                auth_calls_found.add(func.id)

    if not auth_imported:
        problems.append("sgb_mcp_core.auth is not imported; MCP servers must mount governance auth library")

    if auth_imported and not auth_calls_found:
        problems.append("No active auth guardrail calls found (must call extract_security_context / get_delegated_user_token / check_emergency_killswitch)")

    return problems


def check_named_users_only(manifest: dict[str, Any]) -> list[str]:
    """Gate 1b: Enforces named users in entitlements.visibility.allowed_users (ADR-014); no groups."""
    problems: list[str] = []
    entitlements = manifest.get("entitlements", {})
    if not isinstance(entitlements, dict):
        return problems

    visibility = entitlements.get("visibility", {})
    if not isinstance(visibility, dict):
        return ["entitlements.visibility is required"]

    for retired in ("allowed_user_groups", "allowed_agent_groups"):
        if retired in visibility:
            problems.append(
                f"entitlements.visibility.{retired} is retired per ADR-014; "
                "list named users in entitlements.visibility.allowed_users"
            )

    users = visibility.get("allowed_users")
    if not isinstance(users, list) or not users:
        problems.append("entitlements.visibility.allowed_users must be a non-empty list of named users")
    else:
        for entry in users:
            if not isinstance(entry, str) or not SGB_USER_EMAIL_REGEX.match(entry):
                problems.append(
                    f"'{entry}' in entitlements.visibility.allowed_users must be a named user "
                    "matching <name>@sgb-smit.group (no groups, no 'user:' prefix)"
                )

    return problems


def check_tool_descriptions(
    manifest: dict[str, Any],
    other_descriptions: dict[str, str] | None = None,
) -> list[str]:
    """Gate 1d: Enforces tool description quality, specificity, and low ambiguity."""
    problems: list[str] = []
    tools = manifest.get("tools", [])
    if not isinstance(tools, list):
        return problems

    # Gather peer descriptions for local ambiguity check
    all_descriptions: dict[str, str] = dict(other_descriptions or {})

    for tool in tools:
        if not isinstance(tool, dict):
            continue
        name = str(tool.get("name", "unknown"))
        desc = str(tool.get("description", "")).strip()

        # 1. Length rule: 30 to 1000 characters
        if len(desc) < 30:
            problems.append(f"Tool '{name}' description must be at least 30 characters (got {len(desc)})")
        elif len(desc) > 1000:
            problems.append(f"Tool '{name}' description exceeds maximum length of 1000 characters (got {len(desc)})")

        # 2. Vague phrasing rule
        desc_lower = desc.lower()
        for vague in VAGUE_DESCRIPTION_PHRASES:
            if vague in desc_lower:
                problems.append(f"Tool '{name}' description contains forbidden vague phrasing: '{vague}'")

        # 3. Ambiguity check against peer tools
        words_desc = set(re.findall(r"\w+", desc_lower))
        for peer_name, peer_desc in all_descriptions.items():
            if peer_name == name:
                continue
            words_peer = set(re.findall(r"\w+", peer_desc.lower()))
            if not words_desc or not words_peer:
                continue
            # Jaccard similarity of words
            intersection = len(words_desc & words_peer)
            union = len(words_desc | words_peer)
            jaccard = intersection / union if union > 0 else 0.0
            if jaccard >= 0.85:
                problems.append(
                    f"Tool '{name}' description has high ambiguity / collision with peer tool '{peer_name}' "
                    f"(similarity {jaccard:.2f})"
                )

        all_descriptions[name] = desc

    return problems


# ===========================================================================
# Security Gate 2: SBOM & Dependency Vulnerability Scan
# ===========================================================================


def audit_sbom(service_dir: Path) -> list[str]:
    """Gate 2: Runs dependency vulnerability scan via pip-audit / uv."""
    problems: list[str] = []
    pyproject = service_dir / "pyproject.toml"
    if not pyproject.is_file():
        return []

    # Check for uv pip audit or pip-audit
    uv_bin = shutil.which("uv")
    pip_audit_bin = shutil.which("pip-audit")

    if uv_bin:
        cmd = [uv_bin, "pip", "audit"]
        proc = subprocess.run(cmd, cwd=service_dir, capture_output=True, text=True)
        if proc.returncode != 0:
            # Check if pip audit simply isn't installed or failed on CVEs
            if (
                "No such file or directory" in proc.stderr
                or "no such subcommand" in proc.stderr.lower()
                or "unrecognized subcommand" in proc.stderr.lower()
            ):
                # Fallback to standalone pip-audit if uv pip audit subcommand is not present
                if pip_audit_bin:
                    proc2 = subprocess.run([pip_audit_bin], cwd=service_dir, capture_output=True, text=True)
                    if proc2.returncode != 0:
                        problems.append(f"Vulnerability audit detected CVEs: {proc2.stdout or proc2.stderr}")
            else:
                problems.append(f"SBOM vulnerability scan failed: {proc.stdout or proc.stderr}")
    elif pip_audit_bin:
        proc = subprocess.run([pip_audit_bin], cwd=service_dir, capture_output=True, text=True)
        if proc.returncode != 0:
            problems.append(f"Vulnerability audit detected CVEs: {proc.stdout or proc.stderr}")

    return problems


# ===========================================================================
# Security Gate 3: Secret Hygiene Scan
# ===========================================================================


def scan_secrets(service_dir: Path) -> list[str]:
    """Gate 3: Scans code and configs for plaintext credentials or private keys."""
    problems: list[str] = []
    skip_dirs = {".venv", "__pycache__", ".pytest_cache", ".git", ".tox"}

    for path in service_dir.rglob("*"):
        if not path.is_file():
            continue
        if any(part in skip_dirs for part in path.parts):
            continue
        if path.suffix in (".pyc", ".png", ".jpg", ".tar", ".gz", ".lock"):
            continue

        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        rel_path = path.relative_to(service_dir).as_posix()
        for pattern, desc in SECRET_PATTERNS:
            if pattern.search(content):
                problems.append(f"{rel_path}: {desc}")

    return problems


# ===========================================================================
# Security Gate 4: Breaking Change & Schema Diff
# ===========================================================================


def _get_git_file_content(path_in_repo: str, base_ref: str = "HEAD") -> str | None:
    """Read a file's content from a git base reference."""
    git_bin = shutil.which("git")
    if not git_bin:
        return None

    env = dict(os.environ)
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    cmd = [git_bin, "show", f"{base_ref}:{path_in_repo}"]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env)
    if proc.returncode == 0:
        return proc.stdout
    return None


def diff_schema(
    mcp_name: str,
    base_ref: str | None = None,
    mcp_base_dir: Path | None = None,
) -> list[str]:
    """Gate 4: Diffs tool schemas in mcp.yaml against base git ref to catch breaking changes.

    Rules:
    - Adding required parameters without a major SemVer bump is a breaking change.
    - Removing existing tools or input properties without a major SemVer bump is a breaking change.
    - Altering property types without a major SemVer bump is a breaking change.
    """
    if base_ref is None:
        base_ref = os.environ.get("BASE_REF")
        if not base_ref:
            git_bin = shutil.which("git")
            if git_bin:
                env = dict(os.environ)
                env["GIT_CONFIG_GLOBAL"] = "/dev/null"
                check_main = subprocess.run(
                    [git_bin, "rev-parse", "--verify", "origin/main"],
                    cwd=ROOT,
                    capture_output=True,
                    env=env,
                )
                base_ref = "origin/main" if check_main.returncode == 0 else "HEAD"
            else:
                base_ref = "HEAD"
    problems: list[str] = []
    base_dir = mcp_base_dir or MCP_DIR
    current_yaml_path = base_dir / mcp_name / "mcp.yaml"

    if not current_yaml_path.is_file():
        return [f"Current manifest not found at {current_yaml_path}"]

    try:
        new_manifest = read_manifest(current_yaml_path)
    except Exception as exc:
        return [f"Failed to read current mcp.yaml for {mcp_name}: {exc}"]

    # Fetch previous manifest from git
    git_rel_path = f"mcp/{mcp_name}/mcp.yaml"
    old_content = _get_git_file_content(git_rel_path, base_ref=base_ref)
    if not old_content:
        # File didn't exist in base ref -> new service, no breaking change possible
        return []

    try:
        old_manifest = parse_yaml_str(old_content)
    except Exception as exc:
        # If previous version had invalid yaml, flag warning
        return [f"Could not parse base ref {base_ref}:{git_rel_path}: {exc}"]

    old_tools = {t.get("name"): t for t in old_manifest.get("tools", []) if isinstance(t, dict)}
    new_tools = {t.get("name"): t for t in new_manifest.get("tools", []) if isinstance(t, dict)}

    for tool_name, old_t in old_tools.items():
        if tool_name not in new_tools:
            # Tool removed!
            old_ver = str(old_t.get("version", "1.0.0"))
            problems.append(f"Breaking change: tool '{tool_name}' (v{old_ver}) was removed without major SemVer increment")
            continue

        new_t = new_tools[tool_name]
        old_ver = str(old_t.get("version", "1.0.0"))
        new_ver = str(new_t.get("version", "1.0.0"))

        old_major = int(old_ver.split(".")[0]) if SEMVER_REGEX.match(old_ver) else 1
        new_major = int(new_ver.split(".")[0]) if SEMVER_REGEX.match(new_ver) else 1

        if new_major > old_major:
            # Major SemVer bumped -> breaking changes allowed
            continue

        # Same major version -> must be 100% backward compatible
        old_input = old_t.get("input_schema") or {}
        new_input = new_t.get("input_schema") or {}

        if isinstance(old_input, dict) and isinstance(new_input, dict):
            old_req = set(old_input.get("required") or [])
            new_req = set(new_input.get("required") or [])

            # 1. Added required parameters
            added_req = new_req - old_req
            if added_req:
                problems.append(
                    f"Breaking change in tool '{tool_name}': added new required parameters {sorted(added_req)} "
                    f"without major SemVer increment ({old_ver} -> {new_ver})"
                )

            # 2. Removed properties
            old_props = (old_input.get("properties") or {}) if isinstance(old_input.get("properties"), dict) else {}
            new_props = (new_input.get("properties") or {}) if isinstance(new_input.get("properties"), dict) else {}

            removed_props = set(old_props) - set(new_props)
            if removed_props:
                problems.append(
                    f"Breaking change in tool '{tool_name}': removed input parameters {sorted(removed_props)} "
                    f"without major SemVer increment ({old_ver} -> {new_ver})"
                )

            # 3. Type changes
            for prop_name, old_spec in old_props.items():
                if prop_name in new_props:
                    new_spec = new_props[prop_name]
                    if isinstance(old_spec, dict) and isinstance(new_spec, dict):
                        old_type = old_spec.get("type")
                        new_type = new_spec.get("type")
                        if old_type and new_type and old_type != new_type:
                            problems.append(
                                f"Breaking change in tool '{tool_name}': parameter '{prop_name}' type altered from "
                                f"'{old_type}' to '{new_type}' without major SemVer increment"
                            )

    return problems


# ===========================================================================
# Check Command Orchestration (5 Security Gates)
# ===========================================================================


def check_mcp_service(name: str) -> int:
    """Run all 5 security gates and tests on an MCP service."""
    service_dir = MCP_DIR / name
    if not service_dir.is_dir():
        print(f"Error: mcp/{name}/ does not exist")
        return 1

    manifest_path = service_dir / "mcp.yaml"
    if not manifest_path.is_file():
        print(f"Error: mcp/{name}/mcp.yaml not found")
        return 1

    print(f"\n=======================================================")
    print(f"Checking MCP Service: {name}")
    print(f"=======================================================")

    failed = False

    def report_gate(gate_name: str, problems: list[str]) -> None:
        nonlocal failed
        if problems:
            failed = True
            print(f"  [FAIL] {gate_name}")
            for p in problems:
                print(f"         - {p}")
        else:
            print(f"  [PASS] {gate_name}")

    try:
        manifest = read_manifest(manifest_path)
    except Exception as exc:
        report_gate("Gate 1: Manifest Syntax", [str(exc)])
        return 1

    # Gate 1: Manifest, Named Users Only, AST Auth, Description Lint
    report_gate("Gate 1a: Manifest Schema & Governance", validate_mcp_yaml(manifest, service_dir))
    report_gate("Gate 1b: Named-Users-Only Visibility Validation", check_named_users_only(manifest))

    # AST Auth Guardrail Check on all server files in src/
    ast_problems: list[str] = []
    src_dir = service_dir / "src"
    if src_dir.is_dir():
        server_files = [f for f in src_dir.rglob("*.py") if f.name == "server.py"]
        if not server_files:
            server_files = [f for f in src_dir.rglob("*.py") if f.name not in ("__init__.py", "__main__.py")]
        for py_file in server_files:
            ast_problems.extend(check_ast_auth_guardrail(py_file))
    report_gate("Gate 1c: AST Auth Guardrail & Zero ADC", ast_problems)

    # Tool descriptions lint
    report_gate("Gate 1d: Tool Description Quality & Ambiguity", check_tool_descriptions(manifest))

    # Gate 2: SBOM & Vulnerabilities
    report_gate("Gate 2: Dependency & SBOM Vulnerability Scan", audit_sbom(service_dir))

    # Gate 3: Secret Hygiene
    report_gate("Gate 3: Secret Hygiene Scan", scan_secrets(service_dir))

    # Gate 4: Breaking Change & Schema Diff
    report_gate("Gate 4: Schema Diff & Backward Compatibility", diff_schema(name))

    # Run Pytest in service tests directory
    tests_dir = service_dir / "tests"
    if tests_dir.is_dir():
        uv_bin = shutil.which("uv")
        if not uv_bin and (Path.home() / ".local" / "bin" / "uv").is_file():
            uv_bin = str(Path.home() / ".local" / "bin" / "uv")
        test_cmd = [uv_bin, "run", "pytest", "-q"] if uv_bin else [sys.executable, "-m", "unittest", "discover", "tests"]
        env = dict(os.environ)
        python_paths = [
            str(service_dir / "src"),
            str(ROOT / "libs" / "sgb_mcp_core" / "src"),
            str(ROOT),
        ]
        if env.get("PYTHONPATH"):
            python_paths.append(env["PYTHONPATH"])
        env["PYTHONPATH"] = os.pathsep.join(python_paths)
        if shutil.which("python3.12"):
            env.setdefault("UV_PYTHON", shutil.which("python3.12"))
        proc = subprocess.run(test_cmd, cwd=service_dir, capture_output=True, text=True, env=env)
        if proc.returncode != 0:
            report_gate("Unit & Contract Tests", [proc.stdout or proc.stderr or "Tests failed"])
        else:
            report_gate("Unit & Contract Tests", [])

    print(f"\nResult for {name}: {'FAILED' if failed else 'PASSED'}\n")
    return 1 if failed else 0


def check_all() -> int:
    """Check all MCP services in mcp/*/."""
    if not MCP_DIR.is_dir():
        print("No mcp/ directory found.")
        return 0

    services = sorted([p.name for p in MCP_DIR.iterdir() if p.is_dir() and (p / "mcp.yaml").is_file()])
    if not services:
        print("No active MCP services found under mcp/.")
        return 0

    results = [check_mcp_service(s) for s in services]
    return 1 if any(results) else 0


# ===========================================================================
# Tool Registration & Agent Registry Service Formatting
# ===========================================================================


def format_agent_registry_services(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    """Format mcp.yaml tools into google_agent_registry_service definitions.

    Pattern: catalog-<mcp_name>-<tool_name>
    """
    mcp_name = manifest.get("name", "unknown")
    runtime = manifest.get("runtime", {})
    service_name = runtime.get("service_name", mcp_name)
    region = runtime.get("region", "europe-west1")
    tools = manifest.get("tools", [])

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


# ===========================================================================
# CLI Commands: doctor, new-mcp, generate-catalog, build-image, deploy, register
# ===========================================================================


def doctor() -> int:
    """Check system tools and platform requirements."""
    failed = False

    def report(ok: bool, what: str, fix: str = "", optional: bool = False) -> None:
        nonlocal failed
        if not optional:
            failed = failed or not ok
        status = "ok  " if ok else ("WARN" if optional else "FAIL")
        print(f"  {status}  {what}")
        if not ok and fix:
            print(f"          fix: {fix}")

    print("Checking developer environment for sgb-dp-mcp:")

    # Python version
    has_py12 = shutil.which("python3.12") is not None
    py_ok = sys.version_info >= (3, 11) or has_py12 or shutil.which("uv") is not None
    py_info = f"Python {sys.version.split()[0]}"
    if sys.version_info < (3, 11) and has_py12:
        py_info += f" (Python 3.12 found at {shutil.which('python3.12')})"
    report(
        py_ok,
        f"{py_info} (>= 3.11 required)",
        "Install Python 3.12 (e.g. brew install python@3.12 or use uv)",
    )

    # git
    git_bin = shutil.which("git")
    report(bool(git_bin), f"git ({git_bin or 'not found'})", "Install git")

    # uv
    uv_bin = shutil.which("uv")
    report(bool(uv_bin), f"uv ({uv_bin or 'not found'})", "Install uv: curl -LsSf https://astral.sh/uv/install.sh | sh")

    # pip-audit / uv pip audit
    pip_audit_bin = shutil.which("pip-audit")
    report(
        bool(pip_audit_bin or uv_bin),
        f"pip-audit ({pip_audit_bin or 'available via uv'})",
        "Install pip-audit: uv tool install pip-audit",
    )

    # gcloud
    gcloud_bin = shutil.which("gcloud")
    report(bool(gcloud_bin), f"gcloud ({gcloud_bin or 'not found'})", "Install Google Cloud SDK")

    # Template
    report(TEMPLATE_DIR.is_dir(), f"templates/mcp/ exists ({TEMPLATE_DIR})", "Check templates directory")

    # Optional local deployment / build tools
    tf_bin = shutil.which("terraform")
    report(
        bool(tf_bin),
        f"terraform ({tf_bin or 'optional for local apply; managed via CI/CD'})",
        "Install Terraform >= 1.9 (brew install terraform) if applying locally",
        optional=True,
    )

    docker_bin = shutil.which("docker")
    report(
        bool(docker_bin),
        f"docker ({docker_bin or 'optional for local builds; Cloud Build used in CI'})",
        "Install Docker Desktop if building containers locally",
        optional=True,
    )

    print(f"\nDoctor check: {'FAILED' if failed else 'PASSED'}\n")
    return 1 if failed else 0


def new_mcp(
    name: str,
    display_name: str = "",
    description: str = "",
    owner: str = "",
) -> int:
    """Scaffold a new MCP service in mcp/<name>/ from templates/mcp/."""
    if not MCP_NAME_REGEX.match(name):
        print(f"Error: MCP name '{name}' must be lowercase kebab-case (e.g. sgb-partner-api-mcp)")
        return 1

    target_dir = MCP_DIR / name
    if target_dir.exists():
        print(f"Error: Target directory mcp/{name} already exists")
        return 1

    if not TEMPLATE_DIR.is_dir():
        print(f"Error: Template directory {TEMPLATE_DIR} does not exist")
        return 1

    disp_name = display_name or name.replace("-", " ").title()
    desc = description or f"Governed MCP service for {disp_name}"
    own = owner or "sgb-ai-platform"
    name_upper = name.upper().replace("-", "_")
    data_product_name = name.replace("-", "_")
    service_name = name

    substitutions = {
        "{{name}}": name,
        "{{display_name}}": disp_name,
        "{{description}}": desc,
        "{{owner}}": own,
        "{{service_name}}": service_name,
        "{{name_upper}}": name_upper,
        "{{data_product_name}}": data_product_name,
    }

    target_dir.mkdir(parents=True)

    # Copy files and replace variables
    for src_path in TEMPLATE_DIR.rglob("*"):
        rel_path = src_path.relative_to(TEMPLATE_DIR)
        rel_parts = [p.replace("{{name}}", name.replace("-", "_")) for p in rel_path.parts]
        dst_path = target_dir.joinpath(*rel_parts)

        if src_path.is_dir():
            dst_path.mkdir(parents=True, exist_ok=True)
        else:
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                content = src_path.read_text(encoding="utf-8")
                for placeholder, val in substitutions.items():
                    content = content.replace(placeholder, val)
                dst_path.write_text(content, encoding="utf-8")
            except UnicodeDecodeError:
                shutil.copy2(src_path, dst_path)

    print(f"Successfully created new MCP service at mcp/{name}/")
    print(f"Next steps:")
    print(f"  1. Review mcp/{name}/mcp.yaml")
    print(f"  2. Implement tools in mcp/{name}/src/{name.replace('-', '_')}/server.py")
    print(f"  3. Run: python tasks.py check {name}")
    return 0


def generate_catalog(output_file: Path | None = None) -> int:
    """Render human-facing documentation in docs/catalog.md from all mcp/*/mcp.yaml."""
    out_path = output_file or (DOCS_DIR / "catalog.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    services: list[dict[str, Any]] = []
    if MCP_DIR.is_dir():
        for s_dir in sorted(MCP_DIR.iterdir()):
            if s_dir.is_dir() and (s_dir / "mcp.yaml").is_file():
                try:
                    m = read_manifest(s_dir / "mcp.yaml")
                    services.append(m)
                except Exception as exc:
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
        run_name = s.get("runtime", {}).get("service_name", "-")
        lines.append(f"| `{name}` | {d_name} | `{owner}` | {cat} | `{lx}` | `{run_name}` |")

    lines.extend([
        "",
        "## Registered Tools",
        "",
        "| Service | Tool Name | Version | Risk Tier | Access | Description |",
        "|---|---|---|---|---|---|",
    ])

    for s in services:
        mcp_name = s.get("name", "-")
        for tool in s.get("tools", []):
            if isinstance(tool, dict):
                t_name = tool.get("name", "-")
                ver = tool.get("version", "-")
                tier = tool.get("risk_tier", "-")
                access = tool.get("access_level", "-")
                desc = tool.get("description", "").replace("|", "\\|")
                lines.append(f"| `{mcp_name}` | `{t_name}` | `{ver}` | `{tier}` | `{access}` | {desc} |")

    lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Generated MCP catalog at: {out_path}")
    return 0


MOVED_COMMANDS = ("build-image", "deploy", "register", "rollback", "verify")


def _moved_to_pipeline(command: str) -> int:
    print(
        f"`tasks.py {command}` has moved: MCP services are built, deployed, verified, rolled back and registered "
        "only by the Azure DevOps pipeline sgb-dp-mcp (defined in sgb-dp-pipeline-templates, "
        "pipelines/mcp-delivery.yml and mcp/scripts/mcp_deploy.py)."
    )
    print(
        "Push your branch and open a pull request: the pipeline runs on it and deploys the MCP service you changed "
        "to dev. Or open Azure DevOps > Pipelines > sgb-dp-mcp > Run pipeline."
    )
    return 1


# ===========================================================================
# CLI Dispatcher
# ===========================================================================


def main(argv: list[str] | None = None) -> int:
    first = (argv if argv is not None else sys.argv[1:])[:1]
    if first and first[0] in MOVED_COMMANDS:
        return _moved_to_pipeline(first[0])

    parser = argparse.ArgumentParser(prog="tasks.py", description="sgb-dp-mcp tasks harness")
    subparsers = parser.add_subparsers(dest="command")

    # doctor
    subparsers.add_parser("doctor", help="Check system prerequisites")

    # new-mcp
    p_new = subparsers.add_parser("new-mcp", help="Scaffold a new MCP service")
    p_new.add_argument("name", help="Name of new MCP service (e.g. sgb-partner-api-mcp)")
    p_new.add_argument("--display-name", default="", help="Display name")
    p_new.add_argument("--description", default="", help="Service description")
    p_new.add_argument("--owner", default="", help="Owning team (free text)")

    # check
    p_check = subparsers.add_parser("check", help="Run 5 security gates & tests on MCP service")
    p_check.add_argument("name", nargs="?", default="", help="Name of MCP service to check")
    p_check.add_argument("--all", action="store_true", help="Check all services in mcp/*/")

    # diff-schema
    p_diff = subparsers.add_parser("diff-schema", help="Check schema backward compatibility against base git ref")
    p_diff.add_argument("name", help="Name of MCP service")
    p_diff.add_argument("--base-ref", default="HEAD", help="Base git ref to compare against (default: HEAD)")

    # generate-catalog
    p_cat = subparsers.add_parser("generate-catalog", help="Render human-facing docs/catalog.md")
    p_cat.add_argument("--output", type=Path, default=None, help="Custom output path")

    # moved deployment commands
    for moved in MOVED_COMMANDS:
        subparsers.add_parser(moved, help="moved to the sgb-dp-mcp pipeline").add_argument("args", nargs="*")

    args = parser.parse_args(argv)

    if args.command == "doctor":
        return doctor()
    elif args.command == "new-mcp":
        return new_mcp(
            args.name,
            display_name=args.display_name,
            description=args.description,
            owner=args.owner,
        )
    elif args.command == "check":
        if args.all:
            return check_all()
        elif args.name:
            return check_mcp_service(args.name)
        else:
            print("Specify service name or --all")
            return 1
    elif args.command == "diff-schema":
        problems = diff_schema(args.name, base_ref=args.base_ref)
        if problems:
            print(f"Breaking changes detected in {args.name}:")
            for p in problems:
                print(f"  - {p}")
            return 1
        print(f"No breaking schema changes detected for {args.name} against {args.base_ref}.")
        return 0
    elif args.command == "generate-catalog":
        return generate_catalog(args.output)
    elif args.command in MOVED_COMMANDS:
        return _moved_to_pipeline(args.command)
    else:
        parser.print_help()
        return 0


if __name__ == "__main__":
    sys.exit(main())
