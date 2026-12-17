"""Parser for agent.yaml (a small YAML subset) and .env files, shared by agent_check.py and agent_deploy.py.

Standard library only, so the pipeline scripts run before anything is installed.
"""

from __future__ import annotations

import re
from pathlib import Path


class ManifestError(ValueError):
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


def _scalar(text: str, line_no: int):
    if text[0] in "\"'":
        if len(text) < 2 or text[-1] != text[0]:
            raise ManifestError(f"line {line_no}: unterminated quote")
        return text[1:-1]
    if text.startswith("["):
        if not text.endswith("]"):
            raise ManifestError(f"line {line_no}: unterminated [ list")
        inner = text[1:-1].strip()
        return [_scalar(part.strip(), line_no) for part in inner.split(",")] if inner else []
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


def _block(lines: list, i: int, indent: int):
    text = lines[i][2]
    if text == "-" or text.startswith("- "):
        return _list(lines, i, indent)
    return _map(lines, i, indent)


def _map(lines: list, i: int, indent: int):
    result: dict = {}
    while i < len(lines) and lines[i][1] == indent:
        line_no, _, text = lines[i]
        if not _MAP_ENTRY.match(text):
            raise ManifestError(f"line {line_no}: expected 'key: value'")
        key, _, rest = text.partition(":")
        rest = rest.strip()
        if key in result:
            raise ManifestError(f"line {line_no}: duplicate key '{key}'")
        i += 1
        if rest:
            result[key] = _scalar(rest, line_no)
        elif i < len(lines) and lines[i][1] > indent:
            result[key], i = _block(lines, i, lines[i][1])
        elif i < len(lines) and lines[i][1] == indent and (lines[i][2] == "-" or lines[i][2].startswith("- ")):
            # "key:" followed by a list at the same indent is valid YAML too.
            result[key], i = _list(lines, i, indent)
        else:
            result[key] = None
    if i < len(lines) and lines[i][1] > indent:
        raise ManifestError(f"line {lines[i][0]}: unexpected indentation")
    return result, i


def _list(lines: list, i: int, indent: int):
    result: list = []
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
            # "- key: value" starts a mapping indented two past the dash.
            lines[i] = (line_no, indent + 2, rest)
            item, i = _map(lines, i, indent + 2)
        else:
            item = _scalar(rest, line_no)
            i += 1
        result.append(item)
    return result, i


def read_manifest(path: Path) -> dict:
    lines = []
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise ManifestError(f"line {line_no}: indent with spaces, not tabs")
        line = _strip_comment(raw).rstrip()
        if line.strip():
            lines.append((line_no, len(line) - len(line.lstrip(" ")), line.strip()))
    if not lines:
        raise ManifestError("file is empty")
    value, i = _block(lines, 0, lines[0][1])
    if i != len(lines):
        raise ManifestError(f"line {lines[i][0]}: unexpected indentation")
    if not isinstance(value, dict):
        raise ManifestError("top level must be a mapping")
    return value


def _env_values(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


_TFVARS_OUTPUT_BUCKET = re.compile(r'^\s*output_bucket\s*=\s*"([^"]*)"', re.M)
_TF_STORAGE_BUCKET_RESOURCE = re.compile(r'^\s*resource\s+"google_storage_bucket"\s+"', re.M)
_SIGNER_SA_RE = re.compile(r"^[a-z0-9-]+@([a-z0-9-]+)\.iam\.gserviceaccount\.com$")


def infra_has_storage_bucket(agent_dir: Path) -> bool:
    """Return True when the agent's per-agent Terraform actually declares a `google_storage_bucket`."""
    infra_dir = agent_dir / "infra"
    if not infra_dir.is_dir():
        return False
    for tf_file in sorted(infra_dir.rglob("*.tf")):
        if ".terraform" in tf_file.parts or not tf_file.is_file():
            continue
        if _TF_STORAGE_BUCKET_RESOURCE.search(tf_file.read_text(encoding="utf-8")):
            return True
    return False


def read_tfvars_output_bucket(path: Path) -> str:
    """Return the non-empty `output_bucket` string from a `.tfvars` file, or empty string."""
    if not path.is_file():
        return ""
    match = _TFVARS_OUTPUT_BUCKET.search(path.read_text(encoding="utf-8"))
    return match.group(1).strip() if match else ""


def resolve_output_bucket(agent_dir: Path, env: str) -> str | None:
    """Resolve the environment-scoped output GCS bucket for agents that provision one in Terraform.

    Returns `None` when `infra/*.tf` declares no `google_storage_bucket` resource OR when
    `infra/environments/<env>.tfvars` leaves `output_bucket` unset/empty (bucketless agents and
    scaffolded templates still carry default `output_bucket`/`GCS_BUCKET` values).
    Raises `ManifestError` when a bucket is provisioned and `deploy/<env>.env` specifies a
    non-empty `GCS_BUCKET` that disagrees with `tfvars`.
    """
    if not infra_has_storage_bucket(agent_dir):
        return None
    tfvars_bucket = read_tfvars_output_bucket(agent_dir / "infra" / "environments" / f"{env}.tfvars")
    if not tfvars_bucket:
        return None
    env_bucket = _env_values(agent_dir / "deploy" / f"{env}.env").get("GCS_BUCKET", "").strip()
    if env_bucket and tfvars_bucket != env_bucket:
        raise ManifestError(
            f"output_bucket in infra/environments/{env}.tfvars ({tfvars_bucket!r}) "
            f"does not match GCS_BUCKET in deploy/{env}.env ({env_bucket!r})"
        )
    return tfvars_bucket


def resolve_report_signer_sa(
    agent_dir: Path,
    env: str,
    expected_project: str | None = None,
) -> str | None:
    """Return the validated `GCS_REPORT_SIGNER_SA` email from `deploy/<env>.env`, or None."""
    sa_email = _env_values(agent_dir / "deploy" / f"{env}.env").get("GCS_REPORT_SIGNER_SA", "").strip()
    if not sa_email:
        return None
    match = _SIGNER_SA_RE.fullmatch(sa_email)
    if not match:
        raise ManifestError(
            f"GCS_REPORT_SIGNER_SA in deploy/{env}.env ({sa_email!r}) must be a valid "
            "<account>@<project>.iam.gserviceaccount.com service account email"
        )
    if expected_project and match.group(1) != expected_project:
        raise ManifestError(
            f"GCS_REPORT_SIGNER_SA in deploy/{env}.env ({sa_email!r}) must belong to {expected_project}"
        )
    return sa_email


DEFAULT_OUTPUT_BUCKET_ROLES = (
    "roles/storage.objectCreator",
    "roles/storage.objectViewer",
)
ALLOWED_OUTPUT_BUCKET_ROLES = frozenset({
    "roles/storage.objectCreator",
    "roles/storage.objectViewer",
    "roles/storage.objectUser",
})


def resolve_output_bucket_roles(manifest: dict | None) -> tuple[str, ...]:
    """Return validated GCS bucket roles to bind for an agent's per-engine principal.

    Defaults to non-destructive create + read (`DEFAULT_OUTPUT_BUCKET_ROLES`) unless
    `storage.roles` explicitly selects from `ALLOWED_OUTPUT_BUCKET_ROLES`.
    """
    storage = (manifest or {}).get("storage")
    if not isinstance(storage, dict) or "roles" not in storage or storage.get("roles") is None:
        return DEFAULT_OUTPUT_BUCKET_ROLES
    raw_roles = storage["roles"]
    if not isinstance(raw_roles, list) or not raw_roles:
        raise ManifestError("storage.roles must be a non-empty list of GCS object roles")
    roles: list[str] = []
    seen: set[str] = set()
    for role in raw_roles:
        if not isinstance(role, str) or not role.strip():
            raise ManifestError("storage.roles entries must be non-empty strings")
        cleaned = role.strip()
        if cleaned not in ALLOWED_OUTPUT_BUCKET_ROLES:
            allowed = ", ".join(sorted(ALLOWED_OUTPUT_BUCKET_ROLES))
            raise ManifestError(f"storage.roles entry {cleaned!r} is not allowed; choose from: {allowed}")
        if cleaned in seen:
            raise ManifestError(f"storage.roles contains duplicate entry {cleaned!r}")
        seen.add(cleaned)
        roles.append(cleaned)
    return tuple(roles)
