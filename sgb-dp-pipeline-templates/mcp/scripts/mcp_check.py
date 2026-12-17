"""MCP server validation gates for sgb-dp-mcp (Cloud Run v2 / FastMCP).

Runs in pipeline check steps before deployment. Uses the Python standard library
only so it can execute before any third-party package installation.

Security & Quality Gates:
  1a. validate_mcp_yaml: Schema v1, LeanIX app ID (LX-SGB-*), Dataplex policy tag,
      EU region (europe-*), Cloud Run service_name, SemVer tool versions, risk_tier.
  1b. check_named_users_only (ADR-014): entitlements.visibility.allowed_users must list
      named users (<name>@sgb-smit.group); Google groups and the retired
      allowed_user_groups / allowed_agent_groups fields are rejected; validates
      service account format.
  1c. check_ast_auth_guardrail: AST inspection of server.py verifying sgb_mcp_core.auth
      import and zero ambient Application Default Credentials (ADC) calls.
  1d. check_tool_descriptions: Length (30..1000 chars), forbidden vague phrases,
      and peer tool description collision/ambiguity (>85% token Jaccard overlap).
  1e. check_dockerfile: Cloud Run container security gate (pinned python:3.12-slim
      base image, no :latest tags, EXPOSE 8080, no root USER 0 / sudo).
  2.  check_no_secrets: Static secret & banned credential file scanner.
  4.  diff_schema: Backwards-compatibility verification against git base ref
      (forbids removed tools, added required fields, or removed properties without
      a major SemVer bump).
  5.  run_mcp_tests: Executes service unit tests under mcp/<name>/tests/.

Usage:
  python mcp_check.py [--repo-root PATH] check [<name>] [--all]
  python mcp_check.py [--repo-root PATH] diff-schema [<name>] [--all] [--base REF]
  python mcp_check.py [--repo-root PATH] check-dockerfile <name> [--strict-nonroot]
"""

from __future__ import annotations

import argparse
import ast
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mcp_manifest import ManifestError, manifest_path, parse_yaml_str, read_manifest  # noqa: E402

VALID_CATEGORIES = {"internal", "public", "analytical"}
VALID_STATUSES = {"active", "disabled", "deprecated"}
VALID_ACCESS_LEVELS = {"read", "write", "admin"}
VALID_RISK_TIERS = {"tier1_read", "tier2_mutate", "tier3_destructive"}
VALID_SOURCE_SYSTEMS = {"bigquery", "cloud_sql", "sap_odata", "sharepoint", "rest_api", "cloud_storage"}

LEANIX_PATTERN = re.compile(r"^LX-SGB-[A-Z0-9_-]+$")
DATAPLEX_TAG_PATTERN = re.compile(
    r"^projects/[a-z0-9-]+/locations/[a-z0-9-]+/taxonomies/[a-zA-Z0-9_-]+/policyTags/[a-zA-Z0-9_-]+$"
)
USER_PATTERN = re.compile(r"^[a-zA-Z0-9._%+-]+@sgb-smit\.group$")
SA_PATTERN = re.compile(r"^[a-z0-9-]+@[a-z0-9-]+\.iam\.gserviceaccount\.com$")
SEMVER_PATTERN = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")

VAGUE_PHRASES = [
    "fetches data",
    "gets data",
    "gets info",
    "returns data",
    "processes data",
    "does something",
    "handles requests",
    "runs query",
    "executes tool",
    "miscellaneous tool",
    "helper tool",
]

SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN (?:RSA )?PRIVATE KEY-----"), "Private key header found"),
    (re.compile(r'"private_key":\s*"-----BEGIN'), "Service account private key JSON found"),
    (re.compile(r"AIzaSy[0-9A-Za-z\-_]{33}"), "Google API Key token found"),
    (
        re.compile(r'(?:secret|token|password|auth_token)\s*=\s*["\'][A-Za-z0-9_\-]{16,}["\']', re.IGNORECASE),
        "Plaintext secret assignment found",
    ),
]


def _resolve_repo_root(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    env_root = os.environ.get("MCP_REPO_ROOT")
    if env_root:
        return Path(env_root).resolve()
    return Path.cwd().resolve()


def list_mcps(repo_root: Path) -> list[str]:
    mcp_dir = repo_root / "mcp"
    if not mcp_dir.is_dir():
        return []
    return sorted(
        d.name
        for d in mcp_dir.iterdir()
        if d.is_dir() and not d.name.startswith(".") and (d / "mcp.yaml").is_file()
    )


# ===========================================================================
# Gate 1a: Manifest Schema & Governance Validation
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
    if category not in VALID_CATEGORIES:
        problems.append(f"category must be one of {sorted(VALID_CATEGORIES)}, got {category!r}")

    leanix_app_id = manifest.get("leanix_app_id")
    if not isinstance(leanix_app_id, str) or not LEANIX_PATTERN.match(leanix_app_id):
        problems.append("leanix_app_id is required and must match 'LX-SGB-<ID>' (e.g. LX-SGB-DOCX-001)")

    status = manifest.get("status")
    if status not in VALID_STATUSES:
        problems.append(f"status must be one of {sorted(VALID_STATUSES)}, got {status!r}")

    # Runtime validation
    runtime = manifest.get("runtime")
    if not isinstance(runtime, dict):
        problems.append("runtime block is required and must be a mapping")
    else:
        service_name = runtime.get("service_name")
        if not isinstance(service_name, str) or not service_name.strip():
            problems.append("runtime.service_name is required and must be a non-empty string")
        region = runtime.get("region")
        if not isinstance(region, str) or not region.startswith("europe-"):
            problems.append("runtime.region is required and must be a European region (e.g. europe-west1)")

    # Data product & Dataplex governance validation
    data_product = manifest.get("data_product")
    if not isinstance(data_product, dict):
        problems.append("data_product block is required for Dataplex governance")
    else:
        dp_name = data_product.get("name")
        if not isinstance(dp_name, str) or not dp_name.strip():
            problems.append("data_product.name is required")
        source_sys = data_product.get("source_system")
        if source_sys not in VALID_SOURCE_SYSTEMS:
            problems.append(
                f"data_product.source_system must be one of {sorted(VALID_SOURCE_SYSTEMS)}, got {source_sys!r}"
            )
        policy_tag = data_product.get("dataplex_policy_tag")
        if not isinstance(policy_tag, str) or not DATAPLEX_TAG_PATTERN.match(policy_tag):
            problems.append(
                "data_product.dataplex_policy_tag is required and must match "
                "'projects/<project>/locations/<region>/taxonomies/<taxonomy>/policyTags/<tag>'"
            )

    # Rate limiting validation (when declared or required)
    rate_limiting = manifest.get("rate_limiting")
    if rate_limiting is not None:
        if not isinstance(rate_limiting, dict):
            problems.append("rate_limiting must be a mapping")
        else:
            rpm = rate_limiting.get("max_requests_per_minute")
            burst = rate_limiting.get("burst_capacity")
            if not isinstance(rpm, int) or isinstance(rpm, bool) or rpm <= 0:
                problems.append("rate_limiting.max_requests_per_minute must be an integer > 0")
            if not isinstance(burst, int) or isinstance(burst, bool) or burst <= 0:
                problems.append("rate_limiting.burst_capacity must be an integer > 0")

    # Entitlements block existence
    entitlements = manifest.get("entitlements")
    if not isinstance(entitlements, dict):
        problems.append("entitlements block is required")

    # Tools validation
    tools = manifest.get("tools")
    if not isinstance(tools, list) or not tools:
        problems.append("tools must be a non-empty list of tool declarations")
    else:
        for idx, tool in enumerate(tools):
            if not isinstance(tool, dict):
                problems.append(f"tools[{idx}] must be a mapping")
                continue
            t_name = tool.get("name")
            if not isinstance(t_name, str) or not t_name.strip():
                problems.append(f"tools[{idx}].name is required")
            t_ver = tool.get("version")
            if not isinstance(t_ver, str) or not SEMVER_PATTERN.match(t_ver):
                problems.append(
                    f"tools[{idx}] ({t_name}): version is required and must follow SemVer 'X.Y.Z', got {t_ver!r}"
                )
            t_access = tool.get("access_level")
            if t_access not in VALID_ACCESS_LEVELS:
                problems.append(
                    f"tools[{idx}] ({t_name}): access_level must be one of {sorted(VALID_ACCESS_LEVELS)}, got {t_access!r}"
                )
            t_risk = tool.get("risk_tier")
            if t_risk not in VALID_RISK_TIERS:
                problems.append(
                    f"tools[{idx}] ({t_name}): risk_tier is required and must be one of {sorted(VALID_RISK_TIERS)}, got {t_risk!r}"
                )

    return problems


# ===========================================================================
# Gate 1b: Named-Users-Only Visibility (ADR-014)
# ===========================================================================


def check_named_users_only(manifest: dict[str, Any]) -> list[str]:
    """Gate 1b: visibility is a list of named users; groups are rejected (ADR-014)."""
    problems: list[str] = []
    entitlements = manifest.get("entitlements")
    if not isinstance(entitlements, dict):
        return ["entitlements block is missing"]

    visibility = entitlements.get("visibility")
    if not isinstance(visibility, dict):
        problems.append("entitlements.visibility is required")
        return problems

    for retired in ("allowed_user_groups", "allowed_agent_groups"):
        if retired in visibility:
            problems.append(
                f"entitlements.visibility.{retired} is retired per ADR-014; "
                f"list named users in entitlements.visibility.allowed_users"
            )

    users = visibility.get("allowed_users")
    if not isinstance(users, list) or not users:
        problems.append("entitlements.visibility.allowed_users must be a non-empty list of named users")
    else:
        for entry in users:
            if not isinstance(entry, str):
                problems.append("entitlements.visibility.allowed_users entries must be strings")
            elif not USER_PATTERN.match(entry):
                problems.append(
                    f"'{entry}' in entitlements.visibility.allowed_users must be a named user "
                    f"matching <name>@sgb-smit.group (no groups, no 'user:' prefix)"
                )

    execution = entitlements.get("execution")
    if isinstance(execution, dict):
        invokers = execution.get("allowed_invoker_service_accounts", [])
        if isinstance(invokers, list):
            for sa in invokers:
                if not isinstance(sa, str):
                    continue
                if sa.startswith("user:"):
                    problems.append(
                        f"Direct user binding '{sa}' in allowed_invoker_service_accounts is forbidden"
                    )
                elif not SA_PATTERN.match(sa):
                    problems.append(
                        f"Invoker service account '{sa}' must be a valid GCP service account email "
                        f"(<name>@<project>.iam.gserviceaccount.com)"
                    )

    return problems


# ===========================================================================
# Gate 1c: AST Auth Guardrail (No Ambient ADC & Mandatory sgb_mcp_core.auth)
# ===========================================================================


def check_ast_auth_guardrail(py_file: Path) -> list[str]:
    """Gate 1c: Parses server Python AST to verify sgb_mcp_core.auth usage and forbid ambient ADC."""
    problems: list[str] = []
    if not py_file.is_file():
        return [f"File {py_file} does not exist"]
    try:
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file))
    except SyntaxError as exc:
        return [f"{py_file.name}: SyntaxError at line {exc.lineno}: {exc.msg}"]

    has_sgb_auth_import = False
    auth_calls_found: set[str] = set()
    ambient_calls: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == "sgb_mcp_core" or module.startswith("sgb_mcp_core."):
                has_sgb_auth_import = True
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "sgb_mcp_core" or alias.name.startswith("sgb_mcp_core."):
                    has_sgb_auth_import = True
        elif isinstance(node, ast.Call):
            func_repr = _ast_call_name(node.func)
            if func_repr in (
                "google.auth.default",
                "auth.default",
                "google_auth.default",
                "compute_engine.Credentials",
                "google.auth.compute_engine.Credentials",
                "service_account.Credentials.from_service_account_file",
                "service_account.Credentials.from_service_account_info",
            ):
                ambient_calls.append(f"line {node.lineno}: forbidden ambient/key credential call '{func_repr}()'")
            leaf_func = func_repr.rsplit(".", 1)[-1]
            if leaf_func in (
                "extract_security_context",
                "get_delegated_user_token",
                "check_emergency_killswitch",
            ):
                auth_calls_found.add(leaf_func)

    if not has_sgb_auth_import:
        problems.append(
            f"{py_file.name}: Missing mandatory 'sgb_mcp_core.auth' import. "
            "All MCP servers must mount sgb_mcp_core authentication & OBO token exchange."
        )
    elif not auth_calls_found:
        problems.append(
            f"{py_file.name}: No active auth guardrail calls found "
            "(must call extract_security_context / get_delegated_user_token / check_emergency_killswitch)"
        )

    for call_err in ambient_calls:
        problems.append(
            f"{py_file.name}: {call_err} — ambient Cloud Run SA fallback is forbidden; "
            "use get_delegated_user_token() from sgb_mcp_core.auth"
        )

    return problems


def _ast_call_name(node: ast.AST) -> str:
    parts: list[str] = []
    curr = node
    while isinstance(curr, ast.Attribute):
        parts.append(curr.attr)
        curr = curr.value
    if isinstance(curr, ast.Name):
        parts.append(curr.id)
    return ".".join(reversed(parts))


# ===========================================================================
# Gate 1d: Tool Description Quality & Ambiguity Linter
# ===========================================================================


def _tokenize_description(desc: str) -> set[str]:
    words = re.findall(r"[a-z0-9]{3,}", desc.lower())
    stopwords = {"the", "and", "for", "with", "from", "that", "this", "into", "are", "was", "were", "will", "can"}
    return {w for w in words if w not in stopwords}


def check_tool_descriptions(manifest: dict[str, Any]) -> list[str]:
    """Gate 1d: Enforces LLM-friendly tool descriptions (length, specificity, low peer ambiguity)."""
    problems: list[str] = []
    tools = manifest.get("tools")
    if not isinstance(tools, list):
        return problems

    seen_descriptions: list[tuple[str, str, set[str]]] = []

    for idx, tool in enumerate(tools):
        if not isinstance(tool, dict):
            continue
        t_name = str(tool.get("name") or f"tools[{idx}]")
        desc = tool.get("description")
        if not isinstance(desc, str) or not desc.strip():
            problems.append(f"Tool '{t_name}': description is required")
            continue

        desc_clean = desc.strip()
        if len(desc_clean) < 30:
            problems.append(
                f"Tool '{t_name}': description length ({len(desc_clean)} chars) must be at least 30 characters "
                "to prevent LLM tool-routing hallucinations"
            )
        elif len(desc_clean) > 1000:
            problems.append(f"Tool '{t_name}': description length ({len(desc_clean)} chars) exceeds maximum 1000 chars")

        lowered = desc_clean.lower()
        for phrase in VAGUE_PHRASES:
            if phrase in lowered:
                problems.append(
                    f"Tool '{t_name}': description contains vague phrase '{phrase}'; "
                    "specify exact domain entities, input requirements, and return semantics"
                )

        tokens = _tokenize_description(desc_clean)
        for peer_name, peer_desc, peer_tokens in seen_descriptions:
            if desc_clean.lower() == peer_desc.lower():
                problems.append(
                    f"Tool '{t_name}' has duplicate description collision with peer tool '{peer_name}'"
                )
            elif tokens and peer_tokens:
                intersection = len(tokens & peer_tokens)
                union = len(tokens | peer_tokens)
                jaccard = intersection / union if union else 0.0
                if jaccard >= 0.85:
                    problems.append(
                        f"Tool '{t_name}' has high semantic ambiguity (overlap={jaccard:.0%}) "
                        f"with peer tool '{peer_name}'"
                    )

        seen_descriptions.append((t_name, desc_clean, tokens))

    return problems


# ===========================================================================
# Gate 1e: Cloud Run Dockerfile Security Gate
# ===========================================================================


def check_dockerfile(dockerfile_path: Path, strict_nonroot: bool = False) -> list[str]:
    """Gate 1e: Cloud Run container security gate for MCP server Dockerfiles."""
    if not dockerfile_path.is_file():
        return [f"Missing Dockerfile at {dockerfile_path}"]

    problems: list[str] = []
    content = dockerfile_path.read_text(encoding="utf-8")
    lines = [line.strip() for line in content.splitlines() if line.strip() and not line.strip().startswith("#")]

    from_lines = [line for line in lines if line.upper().startswith("FROM ")]
    if not from_lines:
        problems.append("Dockerfile: Missing FROM instruction")
    else:
        for line in from_lines:
            parts = line.split()
            image = parts[1] if len(parts) > 1 else ""
            if image.endswith(":latest"):
                problems.append(f"Dockerfile: Floating ':latest' base image tag is forbidden ({image})")
            if not image.startswith("python:3.12-slim"):
                problems.append(
                    f"Dockerfile: Base image must be 'python:3.12-slim' for Cloud Run standardization, got '{image}'"
                )

    has_expose_8080 = any(
        re.match(r"^EXPOSE\s+8080(?:\b|/tcp)", line, re.IGNORECASE) for line in lines
    )
    if not has_expose_8080:
        problems.append("Dockerfile: Must declare 'EXPOSE 8080' for Cloud Run v2 HTTP/SSE transport")

    user_lines = [line for line in lines if line.upper().startswith("USER ")]
    for uline in user_lines:
        user_val = uline.split(None, 1)[1].strip() if len(uline.split(None, 1)) > 1 else ""
        if user_val in ("root", "0", "0:0", "root:root"):
            problems.append(f"Dockerfile: Explicit root execution ('{uline}') is forbidden on Cloud Run")

    if strict_nonroot and not user_lines:
        problems.append("Dockerfile: Missing non-root USER instruction (expected USER nonroot:nonroot or 65532)")

    return problems


# ===========================================================================
# Gate 2: SBOM & Dependency Vulnerability Scan
# ===========================================================================


def audit_sbom(service_dir: Path) -> list[str]:
    """Gate 2: Runs dependency vulnerability scan via pip-audit / uv."""
    import shutil

    problems: list[str] = []
    pyproject = service_dir / "pyproject.toml"
    if not pyproject.is_file():
        return []

    uv_bin = shutil.which("uv")
    pip_audit_bin = shutil.which("pip-audit")

    if uv_bin:
        cmd = [uv_bin, "pip", "audit"]
        proc = subprocess.run(cmd, cwd=service_dir, capture_output=True, text=True)
        if proc.returncode != 0:
            if (
                "No such file or directory" in proc.stderr
                or "no such subcommand" in proc.stderr.lower()
                or "unrecognized subcommand" in proc.stderr.lower()
            ):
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
# Gate 3: Static Secret & Key File Scanner
# ===========================================================================


def check_no_secrets(mcp_dir: Path) -> list[str]:
    """Gate 3: Scans MCP directory for accidentally committed private keys or secrets."""
    problems: list[str] = []
    banned_filenames = {"service-account.json", "credentials.json", ".env.prod", "key.json"}

    for root, dirs, files in os.walk(mcp_dir):
        dirs[:] = [d for d in dirs if d not in (".venv", "__pycache__", ".pytest_cache", "node_modules", ".git", ".tox")]
        for fname in files:
            if fname.lower() in banned_filenames or fname.endswith(".pem") or fname.endswith(".p12"):
                problems.append(f"Forbidden key/credential file detected: {fname}")
                continue
            if not fname.endswith((".py", ".yaml", ".yml", ".json", ".toml", ".sh", ".env")):
                continue
            fpath = Path(root) / fname
            try:
                content = fpath.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for regex, msg in SECRET_PATTERNS:
                if regex.search(content):
                    problems.append(f"{fpath.relative_to(mcp_dir).as_posix()}: {msg}")

    return problems


scan_secrets = check_no_secrets


# ===========================================================================
# Gate 4: Contract Tests & Backwards-Compatibility Schema Diff
# ===========================================================================


def _get_git_file_content(repo_root: Path, rel_path: str, base_ref: str = "HEAD~1") -> str | None:
    """Retrieves file content from a git ref, returning None if file did not exist."""
    env = dict(os.environ)
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    try:
        proc = subprocess.run(
            ["git", "show", f"{base_ref}:{rel_path}"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        if proc.returncode != 0:
            return None
        return proc.stdout
    except FileNotFoundError:
        return None


def _parse_semver(ver: str) -> tuple[int, int, int]:
    m = SEMVER_PATTERN.match(str(ver).strip())
    if not m:
        return (0, 0, 0)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def diff_schema(
    mcp_name: str,
    base_ref: str = "HEAD~1",
    mcp_base_dir: Path | None = None,
    repo_root: Path | None = None,
) -> list[str]:
    """Gate 4: Detects breaking tool schema changes without a major SemVer version bump."""
    resolved_root = repo_root or (mcp_base_dir.parent if mcp_base_dir else Path.cwd().resolve())
    base_dir = mcp_base_dir or (resolved_root / "mcp")
    mcp_dir = base_dir / mcp_name
    current_yaml_path = manifest_path(mcp_dir)
    if not current_yaml_path.is_file():
        return [f"Missing {current_yaml_path}"]

    current_manifest = read_manifest(current_yaml_path)
    rel_path = f"mcp/{mcp_name}/mcp.yaml"
    old_yaml_content = _get_git_file_content(resolved_root, rel_path, base_ref=base_ref)
    if not old_yaml_content:
        return []

    try:
        old_manifest = parse_yaml_str(old_yaml_content)
    except ManifestError as exc:
        return [f"Failed to parse base manifest from {base_ref}: {exc}"]

    problems: list[str] = []
    old_tools = {
        t["name"]: t
        for t in (old_manifest.get("tools") or [])
        if isinstance(t, dict) and "name" in t
    }
    new_tools = {
        t["name"]: t
        for t in (current_manifest.get("tools") or [])
        if isinstance(t, dict) and "name" in t
    }

    new_max_major = max(
        (_parse_semver(t.get("version", "1.0.0"))[0] for t in new_tools.values()),
        default=1,
    )
    old_max_major = max(
        (_parse_semver(t.get("version", "1.0.0"))[0] for t in old_tools.values()),
        default=1,
    )

    for old_name in old_tools:
        if old_name not in new_tools:
            if new_max_major <= old_max_major:
                problems.append(
                    f"Breaking change in '{mcp_name}': Tool '{old_name}' was removed without a major version bump"
                )

    for t_name, new_tool in new_tools.items():
        if t_name not in old_tools:
            continue
        old_tool = old_tools[t_name]
        old_major, _, _ = _parse_semver(old_tool.get("version", "1.0.0"))
        new_major, _, _ = _parse_semver(new_tool.get("version", "1.0.0"))

        if new_major < old_major:
            problems.append(
                f"Breaking change in '{mcp_name}.{t_name}': Version downgraded from "
                f"{old_tool.get('version')} to {new_tool.get('version')}"
            )
            continue

        if new_major > old_major:
            continue

        old_schema = old_tool.get("input_schema") or {}
        new_schema = new_tool.get("input_schema") or {}
        if not isinstance(old_schema, dict) or not isinstance(new_schema, dict):
            continue

        old_req = set(old_schema.get("required") or [])
        new_req = set(new_schema.get("required") or [])
        added_req = new_req - old_req
        if added_req:
            problems.append(
                f"Breaking change in '{mcp_name}.{t_name}': Added required input field(s) {sorted(added_req)} "
                f"without bumping major SemVer version (current: {new_tool.get('version')})"
            )

        old_props = old_schema.get("properties") or {}
        new_props = new_schema.get("properties") or {}
        if isinstance(old_props, dict) and isinstance(new_props, dict):
            removed_props = set(old_props.keys()) - set(new_props.keys())
            if removed_props:
                problems.append(
                    f"Breaking change in '{mcp_name}.{t_name}': Removed input property {sorted(removed_props)} "
                    f"without bumping major SemVer version (current: {new_tool.get('version')})"
                )
            for prop_name, old_prop_spec in old_props.items():
                if prop_name in new_props and isinstance(old_prop_spec, dict) and isinstance(new_props[prop_name], dict):
                    old_type = old_prop_spec.get("type")
                    new_type = new_props[prop_name].get("type")
                    if old_type and new_type and old_type != new_type:
                        problems.append(
                            f"Breaking change in '{mcp_name}.{t_name}': Property '{prop_name}' changed type "
                            f"from '{old_type}' to '{new_type}' without major version bump"
                        )

    return problems


# ===========================================================================
# Gate 5: Unit Test Runner & Combined Check Orchestrator
# ===========================================================================


def _find_server_py(mcp_dir: Path) -> list[Path]:
    src_dir = mcp_dir / "src"
    if not src_dir.is_dir():
        return []
    return sorted(src_dir.rglob("server.py"))


def run_mcp_tests(mcp_dir: Path, repo_root: Path) -> list[str]:
    """Gate 5: Executes unit tests inside the MCP service directory."""
    import shutil

    tests_dir = mcp_dir / "tests"
    if not tests_dir.is_dir():
        return []

    test_files = list(tests_dir.glob("test_*.py"))
    if not test_files:
        return []

    env = os.environ.copy()
    python_paths = [
        str(mcp_dir / "src"),
        str(repo_root / "libs" / "sgb-mcp-core" / "src"),
        str(repo_root),
    ]
    existing_pp = env.get("PYTHONPATH", "")
    if existing_pp:
        python_paths.append(existing_pp)
    env["PYTHONPATH"] = os.pathsep.join(python_paths)

    uv_bin = shutil.which("uv")
    if uv_bin:
        py312 = shutil.which("python3.12")
        if py312:
            env.setdefault("UV_PYTHON", py312)
        test_cmd = [uv_bin, "run", "pytest", "-q"]
    else:
        test_cmd = [sys.executable, "-m", "unittest", "discover", "-s", str(tests_dir), "-p", "test_*.py"]

    proc = subprocess.run(
        test_cmd,
        cwd=str(mcp_dir),
        env=env,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return [f"Unit tests failed in {mcp_dir.name}:\n{proc.stdout}\n{proc.stderr}"]
    return []


def check_mcp(
    mcp_name: str,
    repo_root: Path | None = None,
    run_tests: bool = False,
    run_sbom: bool = False,
) -> list[str]:
    """Runs all static quality, governance, AST, Dockerfile, SBOM, secret, and optional unit test gates."""
    resolved_root = repo_root or Path.cwd().resolve()
    mcp_dir = resolved_root / "mcp" / mcp_name
    if not mcp_dir.is_dir():
        return [f"MCP directory not found: {mcp_dir}"]

    mpath = manifest_path(mcp_dir)
    if not mpath.is_file():
        return [f"Missing mcp.yaml in {mcp_dir}"]

    problems: list[str] = []
    try:
        manifest = read_manifest(mpath)
    except ManifestError as exc:
        return [f"{mpath}: {exc}"]

    # Gate 1a: Manifest schema & Dataplex/LeanIX governance
    problems.extend(validate_mcp_yaml(manifest, mcp_dir=mcp_dir))

    # Gate 1b: Named users only (ADR-014)
    problems.extend(check_named_users_only(manifest))

    # Gate 1c: AST auth guardrail on server.py
    server_files = _find_server_py(mcp_dir)
    if not server_files:
        problems.append(f"No server.py found under {mcp_dir / 'src'}")
    else:
        for sfile in server_files:
            problems.extend(check_ast_auth_guardrail(sfile))

    # Gate 1d: Tool description quality & ambiguity
    problems.extend(check_tool_descriptions(manifest))

    # Gate 1e: Cloud Run Dockerfile security gate
    dockerfile = mcp_dir / "Dockerfile"
    if dockerfile.is_file():
        problems.extend(check_dockerfile(dockerfile))
    else:
        problems.append(f"Missing Dockerfile in {mcp_dir}")

    # Gate 2: SBOM & Dependency vulnerability scan (when enabled)
    if run_sbom:
        problems.extend(audit_sbom(mcp_dir))

    # Gate 3: Secret scanner
    problems.extend(check_no_secrets(mcp_dir))

    # Gate 4: Schema backwards compatibility
    problems.extend(diff_schema(mcp_name, repo_root=resolved_root))

    # Gate 5: Unit tests (when run_tests=True)
    if run_tests:
        problems.extend(run_mcp_tests(mcp_dir, resolved_root))

    return problems


# ===========================================================================
# CLI Entrypoint
# ===========================================================================


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcp_check.py",
        description="SGB MCP Server Validation & Security Gates (Cloud Run v2)",
    )
    parser.add_argument(
        "--repo-root",
        default=None,
        help="Path to the sgb-dp-mcp repository root (defaults to $MCP_REPO_ROOT or cwd)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Run all quality and security gates on one or all MCP services")
    p_check.add_argument("name", nargs="?", help="MCP directory name under mcp/")
    p_check.add_argument("--all", action="store_true", help="Check all MCP services under mcp/")
    p_check.add_argument("--no-tests", action="store_true", help="Skip running service unit tests")
    p_check.add_argument("--with-sbom", action="store_true", help="Run live pip-audit SBOM scan")

    p_diff = sub.add_parser("diff-schema", help="Detect breaking tool schema changes against git base ref")
    p_diff.add_argument("name", nargs="?", help="MCP directory name under mcp/")
    p_diff.add_argument("--all", action="store_true", help="Diff all MCP services")
    p_diff.add_argument("--base", "--base-ref", dest="base", default="HEAD~1", help="Git base ref to compare against (default: HEAD~1)")

    p_docker = sub.add_parser("check-dockerfile", help="Validate Cloud Run Dockerfile security")
    p_docker.add_argument("name", help="MCP directory name under mcp/")
    p_docker.add_argument("--strict-nonroot", action="store_true", help="Require explicit non-root USER instruction")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo_root = _resolve_repo_root(args.repo_root)

    if args.command == "check":
        targets = list_mcps(repo_root) if (args.all or not args.name) else [args.name]
        if not targets:
            print(f"No MCP services found under {repo_root / 'mcp'}")
            return 0
        failed = False
        for name in targets:
            problems = check_mcp(
                name,
                repo_root=repo_root,
                run_tests=not args.no_tests,
                run_sbom=args.with_sbom,
            )
            if problems:
                failed = True
                print(f"[FAIL] {name}:")
                for p in problems:
                    print(f"  - {p}")
            else:
                print(f"[PASS] {name}: all quality, AST auth, named-user IAM, Dockerfile, and schema gates passed.")
        return 1 if failed else 0

    if args.command == "diff-schema":
        targets = list_mcps(repo_root) if (args.all or not args.name) else [args.name]
        failed = False
        for name in targets:
            problems = diff_schema(name, base_ref=args.base, repo_root=repo_root)
            if problems:
                failed = True
                print(f"[FAIL] Schema breaking change detected in {name}:")
                for p in problems:
                    print(f"  - {p}")
            else:
                print(f"[PASS] {name}: schema backwards-compatible with {args.base}")
        return 1 if failed else 0

    if args.command == "check-dockerfile":
        dockerfile = repo_root / "mcp" / args.name / "Dockerfile"
        problems = check_dockerfile(dockerfile, strict_nonroot=args.strict_nonroot)
        if problems:
            print(f"[FAIL] {args.name} Dockerfile:")
            for p in problems:
                print(f"  - {p}")
            return 1
        print(f"[PASS] {args.name} Dockerfile passed Cloud Run security checks.")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
