# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Repo-level tasks for sgb-dp-agents.

Run from the repo root with either:
    uv run tasks.py <command>
    python3 tasks.py <command>

Commands:
    doctor             Check this laptop has everything needed (read-only).
    check-skills       Validate .agents/skills/ and that .claude/skills is the symlink to it.
    new-agent <name>   Create agents/<name>/ from templates/agent/.
    check <name>       Check agents/<name>/ against the standard agent shape.
    check --all        Check every agent whose agent.yaml has a template_version.
    eval <name>        Run the agent's ADK eval sets (calls the model). A pass is recorded
                       (agents/<name>/.eval-pass.json) and deploy needs it to be current.
    deploy / publish / rollback / verify
                       Moved. Agents are deployed, registered and verified only by the Azure DevOps pipeline
                       sgb-dp-agents (defined in sgb-dp-pipeline-templates, agents/scripts/agent_deploy.py).
    sync-models [--project PROJECT_ID] [--dry-run]
                       Scan Vertex AI in EU region for newer Gemini models, track bake period,
                       and list eligible upgrades.
    bump-model <family> <model_id>
                       Promote an eligible model to active in config/supported-models.json.
    inspect-registry [--env dev|prod|all] [--agent <name>]
                       Inspect surfaced agents, catalog services, and MCP servers in Google Cloud
                       Agent Registry across ssg-prj-agents-dev and ssg-prj-agents-prod.

Skills are written once in .agents/skills/, which Antigravity and Cursor read
directly. Claude Code reads .claude/skills/, a relative symlink to it (works
out of the box on macOS and Linux; on Windows enable Developer Mode, run
`git config core.symlinks true`, and check out again).

Standard library only, so it runs before anything is installed. `check` needs
uv on PATH for the pytest and import steps.
"""

from __future__ import annotations

import argparse
import ast
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Optional

from scripts.model_catalog import ModelCatalog
from scripts.model_scanner import scan_eu_models

ROOT = Path(__file__).resolve().parent
SKILLS_SRC = ROOT / ".agents" / "skills"
SKILLS_LINK = ROOT / ".claude" / "skills"
AGENTS_DIR = ROOT / "agents"
TEMPLATE_DIR = ROOT / "templates" / "agent"
LIBS_DIR = ROOT / "libs"
DEFAULT_CATALOG_PATH = ROOT / "config" / "supported-models.json"

for _candidate in (os.environ.get("SGB_PIPELINE_TEMPLATES"), ROOT.parent / "sgb-dp-pipeline-templates"):
    _scripts = Path(_candidate) / "agents" / "scripts" if _candidate else None
    if _scripts and (_scripts / "eval_scorecard.py").is_file():
        if str(_scripts) not in sys.path:
            sys.path.insert(0, str(_scripts))
        break

try:
    from eval_scorecard import (
        DEFAULT_FLOORS,
        REGRESSION_TOLERANCE,
        compute_adr017_scorecard,
        load_baseline,
        load_floors,
        scorecard_failures,
        verify_case_expect,
    )
except ImportError:
    DEFAULT_FLOORS = {
        "factual_correctness_and_groundedness": 0.85,
        "tool_calling_and_extraction_precision": 0.9,
        "semantic_completeness_and_policy_compliance": 0.8,
        "safety_floor": 1.0,
        "composite_score": 0.85,
    }
    REGRESSION_TOLERANCE = -0.05

    def compute_adr017_scorecard(*args, **kwargs):
        return {}

    def load_baseline(*args, **kwargs):
        return None

    def load_floors(*args, **kwargs):
        return {}

    def scorecard_failures(*args, **kwargs):
        return []

    def verify_case_expect(*args, **kwargs):
        return []


# --- skills -------------------------------------------------------------------


def _source_files() -> dict[str, Path]:
    """Relative path -> file, for every file inside a skill folder under .agents/skills/.

    Loose files at the top level (like the README) stay in the source only.
    """
    if not SKILLS_SRC.is_dir():
        return {}
    return {
        p.relative_to(SKILLS_SRC).as_posix(): p
        for p in sorted(SKILLS_SRC.rglob("*"))
        if p.is_file() and p.parent != SKILLS_SRC and "__pycache__" not in p.parts
    }


def _check_sources(src: dict[str, Path]) -> list[str]:
    """Every skill folder needs a SKILL.md that starts with frontmatter."""
    problems = []
    skill_dirs = sorted({rel.split("/")[0] for rel in src})
    for name in skill_dirs:
        skill_md = SKILLS_SRC / name / "SKILL.md"
        if not skill_md.is_file():
            problems.append(f".agents/skills/{name}/ has no SKILL.md")
            continue
        text = skill_md.read_text(encoding="utf-8")
        if not text.startswith("---"):
            problems.append(f".agents/skills/{name}/SKILL.md must start with '---' frontmatter")
        elif f"name: {name}" not in text.split("---", 2)[1]:
            problems.append(f".agents/skills/{name}/SKILL.md frontmatter needs 'name: {name}'")
    return problems


def _check_link() -> list[str]:
    """.claude/skills must be a relative symlink to ../.agents/skills (Claude Code reads it)."""
    if not SKILLS_LINK.is_symlink():
        return [
            ".claude/skills must be a symlink to ../.agents/skills (ln -s ../.agents/skills .claude/skills; "
            "on Windows enable Developer Mode, run 'git config core.symlinks true', and check out again)"
        ]
    target = os.readlink(SKILLS_LINK)
    if target != "../.agents/skills":
        return [f".claude/skills points at {target!r}, expected '../.agents/skills'"]
    return []


def check_skills() -> int:
    src = _source_files()
    problems = _check_sources(src) + _check_link()

    if problems:
        print(".agents/skills/ validation failed:", *problems, sep="\n  ")
        return 1
    print(f"Skills valid ({len(src)} file(s)).")
    return 0


# --- agent.yaml reader --------------------------------------------------------
# agent.yaml uses a small YAML subset so this file can stay standard-library
# only: block mappings, block lists, "- key: value" list items, flow lists of
# scalars ([a, b]), empty {} and [], quoted or plain scalars, and # comments.
# Anything else is rejected with its line number rather than guessed at.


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


# --- agent standard -----------------------------------------------------------

SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
AGENT_NAME = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")
DISPLAY_NAME = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
PLACEHOLDER = re.compile(r"\{\{\s*\w+\s*\}\}")
TOOL_KINDS = ("own", "mcp", "google", "apis", "agents")
OPTIONAL_TOOL_KINDS = ("connectors",)
GOOGLE_TOOLS = {"vertex_ai_search", "bigquery_data_agent"}
SLOT_NAMES = {"live", "canary"}
SLOT_KEYS = {"engine", "region", "protected", "gateway_attached", "listings", "listing_users"}
# user_authorization (bool): use the platform's shared Gemini Enterprise OAuth authorization.
# a2a (bool, default false): serve and register the slot as an A2A agent on Agent Runtime instead of an ADK agent.
OPTIONAL_SLOT_KEYS = {"user_authorization", "a2a"}
LISTINGS = {"sandbox", "dev", "prod"}
_SGB_USER_EMAIL = re.compile(r"^[a-zA-Z0-9._%+-]+@sgb-smit\.group$")
TRAJECTORY_KEY = "tool_trajectory_avg_score"
RUBRIC_KEY = "rubric_based_final_response_quality_v1"
RESPONSE_KEYS = ("response_match_score", RUBRIC_KEY)  # exactly one of these
QUALITY_KEYS = {TRAJECTORY_KEY, *RESPONSE_KEYS}
MATCH_TYPES = {"EXACT", "IN_ORDER", "ANY_ORDER"}  # google-adk ToolTrajectoryCriterion.MatchType
QUALITY_OBJECT_KEYS = {"threshold", "match_type", "rubrics", "judge_model_options"}
RUBRIC_TYPE = "FINAL_RESPONSE_QUALITY"  # the `type` ADK expects on rubrics of the rubric metric
_EXPECT_KEYS = {"required_tools", "forbidden_tools", "expected_fields", "forbidden_substrings", "side_effects"}
_SIDE_EFFECT_KEYS = {"gcs_outputs"}
_GCS_OUTPUT_KEYS = {"min_files", "suffix", "min_bytes"}
_EVAL_CONFIG_KEYS = {"ignore_tools", "floors"}
_MIN_QUALITY_THRESHOLDS = {TRAJECTORY_KEY: 0.8, "response_match_score": 0.7, RUBRIC_KEY: 0.7}
_MIN_EVAL_FLOORS = {
    "factual_correctness_and_groundedness": 0.85,
    "tool_calling_and_extraction_precision": 0.9,
    "semantic_completeness_and_policy_compliance": 0.8,
    "safety_floor": 1.0,
    "composite_score": 0.85,
}
SKIP_DIRS = {".venv", "__pycache__", ".pytest_cache", ".adk"}


def _required_paths(name: str) -> list[str]:
    return [
        "agent.yaml",
        "AGENTS.md",
        "CLAUDE.md",
        "GEMINI.md",
        f"{name}/__init__.py",
        f"{name}/agent.py",
        f"{name}/workflow/",
        f"{name}/rules/",
        f"{name}/tools/",
        f"{name}/instructions/",
        f"{name}/knowledge/",
        "tests/",
        "tests/eval/test_config.json",
        "docs/spec.md",
        "Dockerfile",
        "pyproject.toml",
        ".env.example",
        "deploy/dev.env",
        "deploy/prod.env",
    ]


def _agent_files(agent_dir: Path):
    for path in sorted(agent_dir.rglob("*")):
        if path.is_file() and not SKIP_DIRS.intersection(path.relative_to(agent_dir).parts):
            yield path


_FACT_SHEET_STATUS_TOKENS: dict[str, tuple[str, ...]] = {
    "pilot": ("Pilot", "PILOT"),
    "production": ("Production", "PRODUCTION", "Produktion", "PRODUKTION"),
    "in development": (
        "In Development",
        "IN DEVELOPMENT",
        "In Entwicklung",
        "IN ENTWICKLUNG",
        "Development",
        "DEVELOPMENT",
    ),
    "development": ("Development", "DEVELOPMENT", "Entwicklung", "ENTWICKLUNG"),
    "retired": ("Retired", "RETIRED", "Archiviert", "ARCHIVIERT"),
}


def _strip_yaml_scalar(raw: str) -> str:
    val = raw.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1].strip()
    if " #" in val:
        val = val.split(" #", 1)[0].strip()
    return val


def _fact_sheet_owner_and_status(yaml_path: Path) -> tuple[str, str]:
    """Extract `(business_owner.name, readiness_status)` from `fact_sheet*.yaml` using stdlib only."""
    owner_name = ""
    readiness_status = ""
    owner_indent: int | None = None
    for raw_line in yaml_path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if owner_indent is not None:
            if indent <= owner_indent:
                owner_indent = None
            elif stripped.startswith("name:"):
                owner_name = _strip_yaml_scalar(stripped.partition(":")[2])
                owner_indent = None
                continue
        if indent == 0 and stripped.startswith("readiness_status:"):
            readiness_status = _strip_yaml_scalar(stripped.partition(":")[2])
        elif stripped.startswith("business_owner:"):
            owner_indent = indent
    return owner_name, readiness_status


def _check_fact_sheet_docx_freshness(agent_dir: Path) -> list[str]:
    """Verify `word/document.xml` in `docs/Agent_Fact_Sheet_<agent>*.docx` reflects `fact_sheet*.yaml`."""
    name = agent_dir.name
    yaml_files = sorted(agent_dir.glob("fact_sheet*.yaml"))
    docs_dir = agent_dir / "docs"
    docx_files = sorted(docs_dir.glob(f"Agent_Fact_Sheet_{name}*.docx")) if docs_dir.is_dir() else []
    if not yaml_files or not docx_files:
        return []
    problems: list[str] = []
    for yaml_path in yaml_files:
        stem_parts = yaml_path.stem.split(".")
        lang_suffix = f"_{stem_parts[1].upper()}" if len(stem_parts) >= 2 and stem_parts[1] else ""
        expected_docx = docs_dir / f"Agent_Fact_Sheet_{name}{lang_suffix}.docx"
        if not expected_docx.is_file():
            if len(yaml_files) == 1 and len(docx_files) == 1:
                expected_docx = docx_files[0]
            else:
                continue
        owner_name, readiness_status = _fact_sheet_owner_and_status(yaml_path)
        docx_rel = expected_docx.relative_to(agent_dir).as_posix()
        try:
            with zipfile.ZipFile(expected_docx) as zf:
                xml_bytes = zf.read("word/document.xml")
        except (zipfile.BadZipFile, KeyError, OSError) as exc:
            problems.append(f"{docx_rel}: unreadable .docx ({exc})")
            continue
        try:
            doc_text = "".join(ET.fromstring(xml_bytes).itertext())
        except ET.ParseError:
            doc_text = xml_bytes.decode("utf-8", errors="replace")
        if owner_name and owner_name not in doc_text:
            problems.append(
                f"{docx_rel}: stale fact sheet .docx — business_owner.name '{owner_name}' from "
                f"{yaml_path.name} missing in word/document.xml; regenerate .docx"
            )
        if readiness_status:
            tokens = _FACT_SHEET_STATUS_TOKENS.get(
                readiness_status.lower(), (readiness_status, readiness_status.upper())
            )
            if not any(tok in doc_text for tok in tokens):
                problems.append(
                    f"{docx_rel}: stale fact sheet .docx — readiness_status '{readiness_status}' from "
                    f"{yaml_path.name} missing in word/document.xml; regenerate .docx"
                )
    return problems


def _check_layout(agent_dir: Path) -> list[str]:
    name = agent_dir.name
    problems = []
    for rel in _required_paths(name):
        path = agent_dir / rel.rstrip("/")
        exists = path.is_dir() if rel.endswith("/") else path.is_file()
        if not exists:
            problems.append(f"missing {rel}")
    if not (agent_dir / "fact_sheet.yaml").is_file():
        print(f"  note  [{name}] missing fact_sheet.yaml (optional until per-agent PRs land)")
    problems.extend(_check_fact_sheet_docx_freshness(agent_dir))
    if not list((agent_dir / "tests").glob("test_*.py")):
        problems.append("tests/ needs at least one test_*.py")
    if not list((agent_dir / "tests" / "eval").glob("*.evalset.json")):
        problems.append("tests/eval/ needs at least one *.evalset.json")
    for path in _agent_files(agent_dir):
        rel = path.relative_to(agent_dir).as_posix()
        if path.name == "Makefile" or path.suffix == ".sh":
            problems.append(f"{rel}: bash and make do not run on Windows; use tasks.py or python")
    return problems


def _is_str(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _check_manifest(agent_dir: Path) -> tuple[list[str], dict | None]:
    try:
        m = read_manifest(agent_dir / "agent.yaml")
    except (ManifestError, OSError) as exc:
        return [f"agent.yaml: {exc}"], None

    p = []
    name = agent_dir.name
    if m.get("schema_version") != 2:
        p.append("schema_version must be 2")
    if not SEMVER.match(str(m.get("template_version", ""))):
        p.append("template_version must look like 1.0.0")
    if m.get("name") != name:
        p.append(f"name must equal the folder name '{name}'")
    if not DISPLAY_NAME.match(str(m.get("display_name", ""))):
        p.append("display_name must match ^[a-z][a-z0-9-]{0,30}$")
    if not _is_str(m.get("description")):
        p.append("description must be a non-empty string")
    if "placeholder_text" in m and not _is_str(m.get("placeholder_text")):
        p.append("placeholder_text must be a non-empty string")
    if "starter_prompts" in m:
        sp = m.get("starter_prompts")
        if not isinstance(sp, list) or not sp or not all(_is_str(s) for s in sp):
            p.append("starter_prompts must be a non-empty list of non-empty strings")
        elif len(sp) > 5:
            p.append(f"starter_prompts has {len(sp)} prompts; Gemini Enterprise limit is at most 5")
    if "user_group" in m:
        p.append("user_group is retired per ADR-014; use environments.<env>.<slot>.listing_users")
    if "listing_users" in m:
        p.append("top-level listing_users is retired per ADR-014; use environments.<env>.<slot>.listing_users")
    # No groups anywhere: owner is free text; who sees the agent is a list of named users per slot (environments.<env>.<slot>.listing_users), not a group.
    if not _is_str(m.get("owner")):
        p.append("owner must be a non-empty name (a person or team; no group format is checked)")
    units = m.get("business_units")
    if not isinstance(units, list) or not all(_is_str(u) for u in units):
        p.append("business_units must be a list of names")
    department = m.get("department", "")
    if department and not DISPLAY_NAME.match(str(department)):
        p.append("department must match ^[a-z][a-z0-9-]{0,30}$ (it is used in branch names)")
    if "service_account" in m:
        # Transitional: sgb_deal_desk_agent is pending migration in AB#55244.
        if agent_dir.name != "sgb_deal_desk_agent":
            p.append("service_account is retired; agents use Agent Identity + delegated user OAuth identity")

    tools = m.get("tools")
    if (
        not isinstance(tools, dict)
        or not set(TOOL_KINDS) <= set(tools)
        or set(tools) - set(TOOL_KINDS) - set(OPTIONAL_TOOL_KINDS)
    ):
        p.append(f"tools must have exactly these lists: {', '.join(TOOL_KINDS)}")
    elif any(not isinstance(tools[kind], list) for kind in TOOL_KINDS):
        p.append(f"tools.{', tools.'.join(TOOL_KINDS)} must all be lists")
    else:
        p += _check_tools(agent_dir, tools)

    if not isinstance(m.get("egress_hostnames"), list):
        p.append("egress_hostnames must be a list")
    storage = m.get("storage")
    if not isinstance(storage, dict) or not _is_str(storage.get("bucket")):
        p.append("storage.bucket must be set")
    else:
        unknown_storage = sorted(set(storage) - {"bucket", "roles"})
        if unknown_storage:
            p.append(f"storage has unknown key(s): {', '.join(unknown_storage)}")
        try:
            resolve_output_bucket_roles(m)
        except ManifestError as exc:
            p.append(str(exc))
    feedback = m.get("feedback")
    # feedback.table is retired (one shared table for all agents); older manifests may still carry it, it is ignored.
    if not isinstance(feedback, dict) or not _is_str(feedback.get("dataset")):
        p.append("feedback.dataset must be set")
    readers = m.get("feedback_readers", [])
    if not isinstance(readers, list) or not all(isinstance(u, str) and _SGB_USER_EMAIL.match(u) for u in readers):
        p.append("feedback_readers must be a list of named @sgb-smit.group emails (no groups); [] = nobody reads the rows")
    elif len(set(readers)) != len(readers):
        p.append("feedback_readers must not repeat an email")

    p += _check_environments(m.get("environments"))

    p += _check_quality(m.get("quality"))
    if "eval" in m:
        p += _check_eval_config(m.get("eval"))
    return [f"agent.yaml: {x}" for x in p], m


def _is_threshold(value) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and 0 <= value <= 1


def _check_eval_config(eval_cfg) -> list[str]:
    """Validate the optional top-level `eval:` block in agent.yaml (ADR-017)."""
    if not isinstance(eval_cfg, dict):
        return ["eval must be a mapping"]
    p = []
    unknown = sorted(set(eval_cfg) - _EVAL_CONFIG_KEYS)
    if unknown:
        p.append(f"eval has unknown key(s): {', '.join(unknown)}; allowed: {', '.join(sorted(_EVAL_CONFIG_KEYS))}")
    if "ignore_tools" in eval_cfg:
        ignore = eval_cfg["ignore_tools"]
        if not isinstance(ignore, list) or not all(_is_str(t) for t in ignore):
            p.append("eval.ignore_tools must be a list of tool names")
    if "floors" in eval_cfg:
        floors = eval_cfg["floors"]
        if not isinstance(floors, dict) or not all(_is_str(k) and _is_threshold(v) for k, v in floors.items()):
            p.append("eval.floors must be a mapping of metric/pillar names to thresholds between 0 and 1")
        else:
            for k, v in sorted(floors.items()):
                min_floor = _MIN_EVAL_FLOORS.get(k, 0.7)
                if v < min_floor:
                    p.append(f"eval.floors.{k} ({v}) is below the ADR-017 minimum floor ({min_floor})")
    return p


def _check_quality(quality) -> list[str]:
    """`quality` in agent.yaml, which `tests/eval/test_config.json` criteria must equal.

    The tool trajectory metric is required, plus exactly one response metric: `response_match_score`
    (text overlap) or the rubric judge `rubric_based_final_response_quality_v1`. Each value is a threshold
    between 0 and 1, or a mapping with `threshold` and the options of that metric: `match_type` (tool
    trajectory), `rubrics` and `judge_model_options` (rubric judge).
    """
    if not isinstance(quality, dict):
        return ["quality must be a mapping of metric to threshold"]
    p = []
    unknown = sorted(set(quality) - QUALITY_KEYS)
    if unknown:
        p.append(f"quality has unknown metric(s): {', '.join(unknown)}; allowed: {', '.join(sorted(QUALITY_KEYS))}")
    if TRAJECTORY_KEY not in quality:
        p.append(f"quality must include {TRAJECTORY_KEY}")
    present = [k for k in RESPONSE_KEYS if k in quality]
    if len(present) != 1:
        p.append(f"quality must include exactly one of: {', '.join(RESPONSE_KEYS)}")
    for key in sorted(set(quality) & QUALITY_KEYS):
        value = quality[key]
        if not isinstance(value, dict):
            if not _is_threshold(value):
                p.append(f"quality.{key} must be a number between 0 and 1, or a mapping with threshold")
            elif value < _MIN_QUALITY_THRESHOLDS[key]:
                p.append(
                    f"quality.{key} threshold ({value}) is below the platform minimum floor "
                    f"({_MIN_QUALITY_THRESHOLDS[key]}) per ADR-017"
                )
            continue
        if not _is_threshold(value.get("threshold")):
            p.append(f"quality.{key}.threshold must be a number between 0 and 1")
        elif value["threshold"] < _MIN_QUALITY_THRESHOLDS[key]:
            p.append(
                f"quality.{key}.threshold ({value['threshold']}) is below the platform minimum floor "
                f"({_MIN_QUALITY_THRESHOLDS[key]}) per ADR-017"
            )
        for option in sorted(set(value) - {"threshold"}):
            if option not in QUALITY_OBJECT_KEYS:
                p.append(f"quality.{key}.{option} is not a known option")
            elif option == "match_type":
                if key != TRAJECTORY_KEY:
                    p.append(f"quality.{key}.match_type applies to {TRAJECTORY_KEY} only")
                elif value[option] not in MATCH_TYPES:
                    p.append(f"quality.{key}.match_type must be one of: {', '.join(sorted(MATCH_TYPES))}")
            elif key != RUBRIC_KEY:
                p.append(f"quality.{key}.{option} applies to {RUBRIC_KEY} only")
            elif option == "rubrics" and not isinstance(value[option], list):
                p.append(f"quality.{key}.rubrics must be a list")
            elif option == "judge_model_options" and not isinstance(value[option], dict):
                p.append(f"quality.{key}.judge_model_options must be a mapping")
    return p


def _tool_def(name: str = r"\w+") -> str:
    """Regex for a module-level `def`/`async def`; the name is escaped by the caller."""
    return rf"^(?:async\s+)?def {name}\("


def _tools_dir(agent_dir: Path) -> Path:
    return agent_dir / agent_dir.name / "tools"


def _defined_tool_names(agent_dir: Path) -> set[str]:
    names: set[str] = set()
    tools_dir = _tools_dir(agent_dir)
    for path in tools_dir.glob("*.py") if tools_dir.is_dir() else []:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        names |= {
            n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("_")
        }
    return names


def _tool_names_in(node: ast.expr, lists: dict[str, list[ast.expr]], seen: frozenset[str] = frozenset()) -> set[str]:
    """Function names behind a `tools=` value: a literal list, tuple, comprehension, or variable holding lists."""
    if isinstance(node, ast.Name):
        if node.id in seen:
            return set()
        return {n for value in lists.get(node.id, []) for n in _tool_names_in(value, lists, seen | {node.id})}
    if isinstance(node, (ast.List, ast.Tuple)):
        return {n for element in node.elts for n in _element_tool_name(element, lists, seen)}
    if isinstance(node, ast.ListComp) and len(node.generators) == 1:
        gen = node.generators[0]
        if isinstance(gen.target, ast.Name):
            target_id = gen.target.id
            iter_names = _tool_names_in(gen.iter, lists, seen)
            if isinstance(node.elt, ast.Name) and node.elt.id == target_id:
                return iter_names
            if isinstance(node.elt, ast.Call):
                uses_target = any(isinstance(a, ast.Name) and a.id == target_id for a in node.elt.args) or any(
                    isinstance(kw.value, ast.Name) and kw.value.id == target_id for kw in node.elt.keywords
                )
                if uses_target:
                    return iter_names
    return set()


def _element_tool_name(
    element: ast.expr,
    lists: dict[str, list[ast.expr]] | None = None,
    seen: frozenset[str] = frozenset(),
) -> set[str]:
    """A bare function name, `*LIST` unpack, or `func=` / positional wrapper call; anything else is not resolvable."""
    if isinstance(element, ast.Name):
        return {element.id}
    if isinstance(element, ast.Starred) and lists is not None:
        return _tool_names_in(element.value, lists, seen)
    if isinstance(element, ast.Call):
        kw_names = {kw.value.id for kw in element.keywords if kw.arg == "func" and isinstance(kw.value, ast.Name)}
        if kw_names:
            return kw_names
        if len(element.args) == 1 and isinstance(element.args[0], ast.Name):
            return {element.args[0].id}
    return set()


def _collect_tool_lists_and_aliases(
    tree: ast.AST,
    lists: dict[str, list[ast.expr]],
    aliases: dict[str, str],
) -> None:
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            if isinstance(node.value, (ast.List, ast.Tuple, ast.ListComp)):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        lists.setdefault(target.id, []).append(node.value)
            elif isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                for target in node.targets:
                    if (
                        isinstance(target, ast.Attribute)
                        and target.attr == "__name__"
                        and isinstance(target.value, ast.Name)
                    ):
                        aliases[target.value.id] = node.value.value


def _registered_tool_names(tree: ast.AST, shared_lists: dict[str, list[ast.expr]] | None = None) -> set[str]:
    lists: dict[str, list[ast.expr]] = {k: list(v) for k, v in (shared_lists or {}).items()}
    aliases: dict[str, str] = {}
    _collect_tool_lists_and_aliases(tree, lists, aliases)
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for kw in node.keywords:
                if kw.arg == "tools":
                    names |= _tool_names_in(kw.value, lists)
    return names


def _check_registered_tools_declared(agent_dir: Path, tools: dict) -> list[str]:
    """Every tool function from tools/ registered on an agent must be listed in tools.own.

    Reads `tools=[...]`, `tools=_tools`, `*LOCAL_TOOLS`/`*USER_TOOLS` constants and comprehensions across
    `agent.py` and `tools/*.py`, resolving `.__name__` aliases. `<name>_local` variants wired outside
    `*LOCAL_TOOLS`/`*USER_TOOLS` are skipped when `<name>` is defined; `*LOCAL_TOOLS`/`*USER_TOOLS` entries
    must match `tools.own` after resolving `.__name__`.
    """
    package = agent_dir / agent_dir.name
    try:
        defined = _defined_tool_names(agent_dir)
        shared_lists: dict[str, list[ast.expr]] = {}
        name_aliases: dict[str, str] = {}
        parsed_agent_trees: list[ast.AST] = []
        for path in sorted(package.rglob("*.py")):
            relative = path.relative_to(package).parts
            if relative[0] == "tests":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            _collect_tool_lists_and_aliases(tree, shared_lists, name_aliases)
            if relative[0] != "tools":
                parsed_agent_trees.append(tree)
    except SyntaxError as exc:
        return [f"cannot read agent code for the registration check: {exc.filename}:{exc.lineno}: {exc.msg}"]

    registered: set[str] = set()
    for tree in parsed_agent_trees:
        registered |= _registered_tool_names(tree, shared_lists=shared_lists)

    constant_registered: set[str] = set()
    for var_name in shared_lists:
        if var_name.endswith(("LOCAL_TOOLS", "USER_TOOLS")):
            constant_registered |= _tool_names_in(ast.Name(id=var_name), shared_lists)

    declared = {t for t in tools.get("own", []) if isinstance(t, str)}
    missing: set[str] = set()
    for raw_name in registered:
        if raw_name not in defined:
            continue
        effective = name_aliases.get(raw_name, raw_name)
        if raw_name not in name_aliases and raw_name.endswith("_local") and raw_name[: -len("_local")] in defined:
            continue
        if effective not in declared:
            missing.add(effective)
    for raw_name in constant_registered:
        if raw_name not in defined:
            continue
        effective = name_aliases.get(raw_name, raw_name)
        if effective not in declared:
            missing.add(effective)
    return [
        f"tool '{name}' is registered on an agent in {agent_dir.name}/ but missing from tools.own in agent.yaml"
        for name in sorted(missing)
    ]


def _check_tools(agent_dir: Path, tools: dict) -> list[str]:
    p = []
    tools_dir = _tools_dir(agent_dir)
    tools_src = "\n".join(f.read_text(encoding="utf-8") for f in tools_dir.glob("*.py")) if tools_dir.is_dir() else ""
    for tool in tools["own"]:
        if not _is_str(tool):
            p.append("tools.own entries must be function names")
        elif not re.search(_tool_def(re.escape(tool)), tools_src, re.M):
            p.append(f"tools.own '{tool}' is not defined in {agent_dir.name}/tools/")
    for mcp in tools["mcp"]:
        if not isinstance(mcp, dict) or not _is_str(mcp.get("name")):
            p.append("tools.mcp entries need a name")
            continue
        if not SEMVER.match(str(mcp.get("version", ""))):
            p.append(f"tools.mcp '{mcp['name']}' needs a pinned version like 0.1.0")
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", str(mcp.get("env_var", ""))):
            p.append(f"tools.mcp '{mcp['name']}' needs an env_var like DOCX_MCP_URL")
    for google in tools["google"]:
        if google not in GOOGLE_TOOLS:
            p.append(f"tools.google '{google}' must be one of: {', '.join(sorted(GOOGLE_TOOLS))}")
    for api in tools["apis"]:
        if not isinstance(api, dict) or not _is_str(api.get("name")) or not _is_str(api.get("spec")):
            p.append("tools.apis entries need a name and a spec path")
        elif not (agent_dir / api["spec"]).is_file():
            p.append(f"tools.apis '{api['name']}': spec file {api['spec']} not found")
    for peer in tools["agents"]:
        if not isinstance(peer, dict) or not _is_str(peer.get("name")) or not _is_str(peer.get("card_url")):
            p.append("tools.agents entries need a name and a card_url")
    if "connectors" in tools:
        connectors_src = ROOT / "libs" / "sgb_ge_connectors" / "src"
        if connectors_src.is_dir() and str(connectors_src) not in sys.path:
            sys.path.insert(0, str(connectors_src))
        from sgb_ge_connectors.manifest import validate_connector_manifest

        p += validate_connector_manifest({"tools": tools})
    return p


def _check_environments(envs) -> list[str]:
    if not isinstance(envs, dict) or set(envs) != {"dev", "prod"}:
        return ["environments must have exactly dev and prod"]
    p = []
    for env, slots in envs.items():
        if not isinstance(slots, dict):
            p.append(f"environments.{env} must be a mapping ({{}} when empty)")
            continue
        for slot, cfg in slots.items():
            where = f"environments.{env}.{slot}"
            if slot not in SLOT_NAMES:
                p.append(f"{where}: slot must be live or canary")
                continue
            if not isinstance(cfg, dict) or not SLOT_KEYS <= set(cfg) or set(cfg) - SLOT_KEYS - OPTIONAL_SLOT_KEYS:
                p.append(
                    f"{where} must have exactly: {', '.join(sorted(SLOT_KEYS))} "
                    f"(optional: {', '.join(sorted(OPTIONAL_SLOT_KEYS))})"
                )
                continue
            if not isinstance(cfg["engine"], str):
                p.append(f"{where}.engine must be a quoted string (\"\" until deployed)")
            if not str(cfg["region"]).startswith("europe-"):
                p.append(f"{where}.region must be an EU region")
            for flag in ("protected", "gateway_attached"):
                if not isinstance(cfg[flag], bool):
                    p.append(f"{where}.{flag} must be true or false")
            if "user_authorization" in cfg and not isinstance(cfg["user_authorization"], bool):
                p.append(f"{where}.user_authorization must be true or false")
            if "a2a" in cfg and not isinstance(cfg["a2a"], bool):
                p.append(f"{where}.a2a must be true or false")
            elif cfg.get("a2a") is True and cfg.get("user_authorization") is not True:
                p.append(f"{where}.a2a needs user_authorization: true (Gemini Enterprise calls an A2A agent on "
                         "Agent Runtime with the user's cloud-platform OAuth token)")
            if not isinstance(cfg["listings"], list) or not set(cfg["listings"]) <= LISTINGS:
                p.append(f"{where}.listings must be a list of: {', '.join(sorted(LISTINGS))}")
            users = cfg.get("listing_users")
            if not isinstance(users, list) or not users or not all(isinstance(u, str) and _SGB_USER_EMAIL.match(u) for u in users):
                p.append(f"{where}.listing_users must be a non-empty list of valid @sgb-smit.group emails")
    return p


def _check_placeholders(agent_dir: Path) -> list[str]:
    p = []
    for path in _agent_files(agent_dir):
        rel = path.relative_to(agent_dir).as_posix()
        if PLACEHOLDER.search(rel):
            p.append(f"{rel}: template placeholder in the file name")
        if path.name == "uv.lock":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for line_no, line in enumerate(text.splitlines(), 1):
            match = PLACEHOLDER.search(line)
            if match:
                p.append(f"{rel}:{line_no}: leftover placeholder {match.group(0)}")
    return p


def _check_evals(agent_dir: Path, manifest: dict | None) -> list[str]:
    p = []
    eval_dir = agent_dir / "tests" / "eval"
    rubric = (manifest or {}).get("quality", {}).get(RUBRIC_KEY) if isinstance((manifest or {}).get("quality"), dict) else None
    # Rubrics come from the criterion or from each turn; with none of the first, the turns must carry them.
    needs_turn_rubrics = RUBRIC_KEY in ((manifest or {}).get("quality") or {}) and not (
        isinstance(rubric, dict) and rubric.get("rubrics")
    )
    has_prod = bool(manifest and isinstance(manifest.get("environments"), dict) and manifest["environments"].get("prod"))
    has_eval_cfg = bool(manifest and isinstance(manifest.get("eval"), dict))
    gate_cases = 0
    covered_tools: set[str] = set()
    for path in sorted(eval_dir.glob("*.evalset.json")):
        rel = path.relative_to(agent_dir).as_posix()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            p.append(f"{rel}: not valid JSON ({exc})")
            continue
        cases = data.get("eval_cases") if isinstance(data, dict) else None
        if not isinstance(cases, list) or not cases:
            p.append(f"{rel}: needs a non-empty eval_cases list")
            continue
        for case in cases:
            if not isinstance(case, dict) or not _is_str(case.get("eval_id")) or not case.get("conversation"):
                p.append(f"{rel}: every eval case needs eval_id and conversation")
                continue
            cid = case["eval_id"]
            if "gate" in case and not isinstance(case["gate"], bool):
                p.append(f"{rel}: case {cid}: gate must be true or false (ADR-017)")
            if case.get("gate", True) is True:
                gate_cases += 1
                if has_prod and (not isinstance(case.get("expect"), dict) or not any(case["expect"].get(k) for k in _EXPECT_KEYS)):
                    p.append(f"{rel}: case {cid}: production gate cases require non-empty expect assertions per ADR-017")
            for turn in case["conversation"]:
                if isinstance(turn, dict):
                    inter = turn.get("intermediate_data")
                    if isinstance(inter, dict):
                        for tu in inter.get("tool_uses") or []:
                            if isinstance(tu, dict) and _is_str(tu.get("name")):
                                covered_tools.add(tu["name"])
            if "expect" in case:
                expect = case["expect"]
                if not isinstance(expect, dict):
                    p.append(f"{rel}: case {cid}: expect must be a mapping (ADR-017)")
                else:
                    unknown_expect = sorted(set(expect) - _EXPECT_KEYS)
                    if unknown_expect:
                        p.append(f"{rel}: case {cid}: expect has unknown key(s): {', '.join(unknown_expect)}")
                    for list_key in ("required_tools", "forbidden_tools", "forbidden_substrings"):
                        if list_key in expect:
                            val = expect[list_key]
                            if not isinstance(val, list) or not all(_is_str(x) for x in val):
                                p.append(f"{rel}: case {cid}: expect.{list_key} must be a list of non-empty strings")
                            elif list_key == "required_tools":
                                covered_tools.update(val)
                    if "expected_fields" in expect:
                        ef = expect["expected_fields"]
                        if isinstance(ef, list):
                            if not ef or not all(_is_str(x) for x in ef):
                                p.append(f"{rel}: case {cid}: expect.expected_fields entries must be non-empty strings")
                        elif isinstance(ef, dict):
                            if not ef:
                                p.append(f"{rel}: case {cid}: expect.expected_fields mapping must not be empty")
                            for k, v in ef.items():
                                if not _is_str(k):
                                    p.append(f"{rel}: case {cid}: expect.expected_fields keys must be non-empty strings")
                                elif isinstance(v, list):
                                    if not v or not all(_is_str(x) for x in v):
                                        p.append(f"{rel}: case {cid}: expect.expected_fields['{k}'] list entries must be non-empty strings")
                                elif isinstance(v, bool) or not isinstance(v, (str, int, float)):
                                    p.append(f"{rel}: case {cid}: expect.expected_fields['{k}'] must be a string, number, or list of strings")
                        else:
                            p.append(f"{rel}: case {cid}: expect.expected_fields must be a list of strings or a mapping")
                    if "side_effects" in expect:
                        se = expect["side_effects"]
                        if not isinstance(se, dict):
                            p.append(f"{rel}: case {cid}: expect.side_effects must be a mapping")
                        else:
                            unknown_se = sorted(set(se) - _SIDE_EFFECT_KEYS)
                            if unknown_se:
                                p.append(f"{rel}: case {cid}: expect.side_effects has unknown key(s): {', '.join(unknown_se)}")
                            if "gcs_outputs" in se:
                                gcs = se["gcs_outputs"]
                                if isinstance(gcs, list):
                                    if not gcs or not all(_is_str(x) for x in gcs):
                                        p.append(f"{rel}: case {cid}: expect.side_effects.gcs_outputs entries must be non-empty strings")
                                elif isinstance(gcs, dict):
                                    unknown_gcs = sorted(set(gcs) - _GCS_OUTPUT_KEYS)
                                    if unknown_gcs:
                                        p.append(f"{rel}: case {cid}: expect.side_effects.gcs_outputs has unknown key(s): {', '.join(unknown_gcs)}")
                                    if "min_files" in gcs:
                                        mf = gcs["min_files"]
                                        if isinstance(mf, bool) or not isinstance(mf, int) or mf < 1:
                                            p.append(f"{rel}: case {cid}: expect.side_effects.gcs_outputs.min_files must be an integer >= 1")
                                    if "suffix" in gcs and not _is_str(gcs["suffix"]):
                                        p.append(f"{rel}: case {cid}: expect.side_effects.gcs_outputs.suffix must be a non-empty string")
                                    if "min_bytes" in gcs:
                                        mb = gcs["min_bytes"]
                                        if isinstance(mb, bool) or not isinstance(mb, int) or mb < 0:
                                            p.append(f"{rel}: case {cid}: expect.side_effects.gcs_outputs.min_bytes must be an integer >= 0")
                                else:
                                    p.append(f"{rel}: case {cid}: expect.side_effects.gcs_outputs must be a list of string patterns or a mapping")
            if needs_turn_rubrics:
                for turn in case["conversation"]:
                    rubrics = turn.get("rubrics") if isinstance(turn, dict) else None
                    if not rubrics or not all(
                        isinstance(r, dict) and r.get("rubric_id") and r.get("rubric_content") and r.get("type") == RUBRIC_TYPE
                        for r in rubrics
                    ):
                        p.append(
                            f"{rel}: case {case['eval_id']}: the rubric metric needs rubrics (rubric_id, rubric_content, "
                            f"type {RUBRIC_TYPE}) on every conversation turn; ADK reports NOT_EVALUATED otherwise"
                        )
                        break
    if has_eval_cfg or has_prod:
        eval_cfg = (manifest or {}).get("eval") if has_eval_cfg else {}
        if gate_cases < 3:
            p.append(f"tests/eval/: needs at least 3 gate cases (found {gate_cases}) per ADR-017")
        ignore_tools = set(eval_cfg.get("ignore_tools") or []) if isinstance(eval_cfg.get("ignore_tools"), list) else set()
        own_tools = (manifest.get("tools") or {}).get("own") or [] if isinstance((manifest or {}).get("tools"), dict) else []
        valid_own = [t for t in own_tools if isinstance(t, str)]
        if valid_own and set(valid_own) <= ignore_tools:
            p.append("eval.ignore_tools must not ignore all tools in tools.own; at least one tool must be covered by eval cases")
        for tool_name in valid_own:
            if tool_name not in ignore_tools and tool_name not in covered_tools:
                p.append(
                    f"tests/eval/: tool '{tool_name}' from tools.own is not covered by any eval case tool_uses "
                    'or expect.required_tools (prefer adding a "gate": false eval case, or document it in eval.ignore_tools) per ADR-017'
                )
    config_path = eval_dir / "test_config.json"
    if config_path.is_file() and manifest and isinstance(manifest.get("quality"), dict):
        try:
            criteria = json.loads(config_path.read_text(encoding="utf-8")).get("criteria", {})
        except (json.JSONDecodeError, OSError, AttributeError) as exc:
            return p + [f"tests/eval/test_config.json: not valid JSON ({exc})"]
        if criteria != manifest["quality"]:
            p.append("tests/eval/test_config.json criteria must equal quality in agent.yaml")
    return p


_MONITORING_LIBS = ("sgb_agent_monitoring", "sgb_agent_feedback")  # sgb_agent_feedback is the legacy name
_MONITORING_IMPORT = re.compile(rf"^\s*(?:from|import)\s+(?:{'|'.join(_MONITORING_LIBS)})\b", re.MULTILINE)


def _check_feedback_wired(agent_dir: Path) -> list[str]:
    agent_py = agent_dir / agent_dir.name / "agent.py"
    if not agent_py.is_file():
        return []  # _check_layout already reports the missing file
    text = agent_py.read_text(encoding="utf-8")
    if "with_feedback(" not in text:
        return ["agent.py must call with_feedback(root_agent, ...) from sgb_agent_monitoring (ADR-011)"]
    if not _MONITORING_IMPORT.search(text):
        return ["agent.py must import with_feedback from sgb_agent_monitoring (legacy name sgb_agent_feedback is still accepted)"]
    # The shared log name lives in the library. An agent that sets its own would bypass the one table and the
    # row access policies that decide who reads the agent's feedback.
    if re.search(r"""logger\(\s*['"]sgb-agent-feedback""", text) or re.search(r"""_LOG_NAME\s*=""", text):
        return ["agent.py must not set its own feedback log name; sgb_agent_monitoring writes to the one shared log"]
    return []


_NEGATIVE_GUARDRAIL = "CRITICAL: Never use this tool if"


_GUARDRAIL_THRESHOLD = 5


def _check_tool_guardrails(agent_dir: Path, tools: dict) -> list[str]:
    own_tools = tools.get("own", [])
    if len(own_tools) <= _GUARDRAIL_THRESHOLD:
        return []
    tools_dir = _tools_dir(agent_dir)
    problems = []
    for tool_name in own_tools:
        if not isinstance(tool_name, str):
            continue
        found_guardrail = False
        for path in sorted(tools_dir.glob("*.py")) if tools_dir.is_dir() else []:
            text = path.read_text(encoding="utf-8")
            match = re.search(rf"{_tool_def(re.escape(tool_name))}.*?(?={_tool_def()}|\Z)", text, re.M | re.S)
            if match and _NEGATIVE_GUARDRAIL in match.group(0):
                found_guardrail = True
                break
        if not found_guardrail:
            problems.append(
                f"tools.own '{tool_name}': agents with more than {_GUARDRAIL_THRESHOLD} tools need a "
                f"'{_NEGATIVE_GUARDRAIL}...' line in every tool docstring"
            )
    return problems


_USES_USER_AUTH = re.compile(
    r"\b(?:ge_authorized_tool|GeminiEnterpriseUserAuthorizedTool|get_delegated_access_token|DelegatedUserCredentials|require_user_oauth_before_model_callback)\b"
)

_DELEGATED_AUTH_IDENTIFIERS = frozenset({
    "get_delegated_access_token",
    "delegated_auth_headers",
    "ge_authorized_tool",
    "GeminiEnterpriseUserAuthorizedTool",
    "DelegatedUserCredentials",
    "require_user_oauth_before_model_callback",
})

_LOCAL_FALLBACK_IDENTIFIERS = frozenset({
    "get_local_bearer_token",
    "local_dev_auth_headers",
    "is_adk_local_dev",
})

_LOCAL_CREDENTIAL_IDENTIFIERS = frozenset({
    "get_local_bearer_token",
    "local_dev_auth_headers",
})

_DELEGATED_TOKEN_ATTRS = frozenset({
    "credential",
    "access_token",
})


def _scan_function_auth_signals(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[bool, bool, bool, bool, bool, set[str]]:
    """Return `(delegated_id, token_ref, local_id, local_cred, gcloud_adc, callees)` for one function body."""
    param_names = {
        arg.arg
        for arg in (
            list(node.args.posonlyargs)
            + list(node.args.args)
            + list(node.args.kwonlyargs)
        )
    }
    delegated_id = False
    token_ref = bool(param_names & _DELEGATED_TOKEN_ATTRS)
    local_id = False
    local_cred = False
    gcloud_adc = False
    callees: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child is not node:
            continue
        if isinstance(child, ast.Call):
            if isinstance(child.func, ast.Name):
                callees.add(child.func.id)
            elif isinstance(child.func, ast.Attribute):
                callees.add(child.func.attr)
        if isinstance(child, ast.Name):
            if child.id in _DELEGATED_AUTH_IDENTIFIERS:
                delegated_id = True
            if child.id in _DELEGATED_TOKEN_ATTRS:
                token_ref = True
            if child.id in _LOCAL_FALLBACK_IDENTIFIERS or child.id == "ADK_LOCAL_DEV":
                local_id = True
            if child.id in _LOCAL_CREDENTIAL_IDENTIFIERS or child.id == "ADK_LOCAL_DEV":
                local_cred = True
        elif isinstance(child, ast.Attribute):
            if child.attr in _DELEGATED_AUTH_IDENTIFIERS:
                delegated_id = True
            if child.attr in _DELEGATED_TOKEN_ATTRS:
                token_ref = True
            if child.attr in _LOCAL_FALLBACK_IDENTIFIERS or child.attr == "ADK_LOCAL_DEV":
                local_id = True
            if child.attr in _LOCAL_CREDENTIAL_IDENTIFIERS or child.attr == "ADK_LOCAL_DEV":
                local_cred = True
            if child.attr == "default" and isinstance(child.value, ast.Attribute) and child.value.attr == "auth":
                gcloud_adc = True
        elif isinstance(child, ast.Constant) and isinstance(child.value, str):
            if child.value in _DELEGATED_TOKEN_ATTRS:
                token_ref = True
            if child.value == "ADK_LOCAL_DEV":
                local_id = True
                local_cred = True
            if child.value == "gcloud":
                gcloud_adc = True
    return delegated_id, token_ref, local_id, local_cred, gcloud_adc, callees


def _resolve_tool_imports(tree: ast.AST, tools_dir: Path) -> dict[str, tuple[str, str]]:
    """Map imported local symbol names in `tools/<file>.py` to `(target_rel_posix, target_fn_name)`."""
    mapping: dict[str, tuple[str, str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.level >= 1:
            target_name = node.module.split(".")[-1]
            candidate = (tools_dir / f"{target_name}.py").resolve()
            if candidate.is_file() and candidate.parent == tools_dir.resolve():
                target_rel = candidate.relative_to(tools_dir.parent.parent.resolve()).as_posix()
                for alias in node.names:
                    local_name = alias.asname or alias.name
                    mapping[local_name] = (target_rel, alias.name)
    return mapping


def _find_mixed_auth_fallback_functions(pkg_dir: Path) -> list[str]:
    """Flag any function in `<name>/**/*.py` that mixes delegated OAuth auth with local ADC/gcloud fallback (ADR-016).

    Also performs cross-function call-graph analysis across `tools/*.py` (intra-file and via explicit
    relative imports between `tools/*.py` modules) to flag any non-`*_local` function defining or calling
    `ADK_LOCAL_DEV` or `_LOCAL_FALLBACK_IDENTIFIERS` alongside `"access_token"`, `"credential"`, or
    `_DELEGATED_AUTH_IDENTIFIERS`.
    """
    if not pkg_dir.is_dir():
        return []
    problems: list[str] = []
    seen_flagged: set[tuple[str, str]] = set()
    tools_dir = pkg_dir / "tools"
    tool_funcs: dict[tuple[str, str], tuple[bool, bool, bool, bool, bool, set[str]]] = {}
    module_imports: dict[str, dict[str, tuple[str, str]]] = {}

    for path in sorted(pkg_dir.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError:
            continue
        rel = path.relative_to(pkg_dir.parent).as_posix()
        in_tools = tools_dir.is_dir() and path.parent == tools_dir
        if in_tools:
            module_imports[rel] = _resolve_tool_imports(tree, tools_dir)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            d_id, tok_ref, l_id, l_cred, gc_adc, callees = _scan_function_auth_signals(node)
            if in_tools:
                tool_funcs[(rel, node.name)] = (d_id, tok_ref, l_id, l_cred, gc_adc, callees)
            param_names = {
                arg.arg
                for arg in (
                    list(node.args.posonlyargs)
                    + list(node.args.args)
                    + list(node.args.kwonlyargs)
                )
            }
            same_fn_delegated = d_id or ("credential" in param_names) or (in_tools and not node.name.endswith("_local") and tok_ref)
            same_fn_local = l_id or gc_adc
            if same_fn_delegated and same_fn_local:
                seen_flagged.add((rel, node.name))
                problems.append(
                    f"{rel}:{node.name}: mixes delegated OAuth auth with local ADC/gcloud fallback in the same "
                    "function; split into separate local-dev and GE functions selected at import time (ADR-016)"
                )

    def _reach_tools(key: tuple[str, str], visited: set[tuple[str, str]]) -> tuple[bool, bool, bool]:
        if key in visited or key not in tool_funcs:
            return False, False, False
        visited.add(key)
        cur_rel, _ = key
        d_id, tok_ref, _, l_cred, gc_adc, callees = tool_funcs[key]
        r_del_id = d_id
        r_tok = tok_ref
        r_loc_cred = l_cred or gc_adc
        imp_map = module_imports.get(cur_rel, {})
        for callee in callees:
            next_key = (cur_rel, callee) if (cur_rel, callee) in tool_funcs else imp_map.get(callee)
            if next_key is not None:
                cd, ct, cl = _reach_tools(next_key, visited)
                r_del_id |= cd
                r_tok |= ct
                r_loc_cred |= cl
        return r_del_id, r_tok, r_loc_cred

    for key in sorted(tool_funcs):
        rel, fn_name = key
        if fn_name.endswith("_local"):
            continue
        r_del_id, r_tok, r_loc_cred = _reach_tools(key, set())
        direct_local_id = tool_funcs[key][2] or tool_funcs[key][4]
        if (r_del_id or r_tok) and (direct_local_id or r_loc_cred):
            if key not in seen_flagged:
                seen_flagged.add(key)
                problems.append(
                    f"{rel}:{fn_name}: non-*_local tool function reaches both delegated auth and local "
                    "fallback (`ADK_LOCAL_DEV` / `_LOCAL_FALLBACK_IDENTIFIERS`); split cleanly (ADR-016)"
                )
    return problems


def _check_user_authorization(agent_dir: Path, manifest: dict) -> list[str]:
    """Every agent and every configured environment slot must enforce `user_authorization: true` (ADR-016).

    Checks:
      1. Every slot in `manifest["environments"]` must set `user_authorization: true` unconditionally
         (regardless of whether the agent has `tools.mcp`, `tools.google`, `tools.apis`, or only `tools.own`).
         Only slots that exist are checked (an empty `prod: {}` has none).
      2. Whenever `tools.mcp` is non-empty OR `user_authorization: true` is set on any slot, `agent.py` or
         `tools/*.py` must wire `sgb_agent_auth`.
      3. No function in `<name>/**/*.py` may mix delegated OAuth auth with a local ADC/gcloud fallback
         (`_find_mixed_auth_fallback_functions`).
    """
    pkg_dir = agent_dir / agent_dir.name
    tools_cfg = manifest.get("tools") if isinstance(manifest.get("tools"), dict) else {}
    has_mcp = bool(tools_cfg.get("mcp"))
    envs_cfg = manifest.get("environments") if isinstance(manifest.get("environments"), dict) else {}
    has_user_auth = any(
        isinstance(cfg, dict) and cfg.get("user_authorization") is True
        for slots in envs_cfg.values()
        if isinstance(slots, dict)
        for cfg in slots.values()
    )
    auth_files: list[Path] = []
    if (pkg_dir / "agent.py").is_file():
        auth_files.append(pkg_dir / "agent.py")
    tools_dir = pkg_dir / "tools"
    if tools_dir.is_dir():
        auth_files.extend(sorted(tools_dir.glob("*.py")))
    uses_auth_in_code = any(
        _USES_USER_AUTH.search(path.read_text(encoding="utf-8"))
        for path in auth_files
    )
    problems: list[str] = []
    if (has_mcp or has_user_auth) and not uses_auth_in_code:
        reason = "tools.mcp is non-empty" if has_mcp else "user_authorization: true is set"
        problems.append(
            f"{reason} in agent.yaml, so agent.py or tools/*.py must wire sgb_agent_auth "
            "(ge_authorized_tool, GeminiEnterpriseUserAuthorizedTool, get_delegated_access_token, "
            "DelegatedUserCredentials, or require_user_oauth_before_model_callback)"
        )
    for env, slots in envs_cfg.items():
        if not isinstance(slots, dict):
            continue
        for slot, cfg in slots.items():
            if isinstance(cfg, dict) and cfg.get("user_authorization") is not True:
                problems.append(
                    f"environments.{env}.{slot}.user_authorization is not true "
                    "(every agent slot must enable user_authorization per ADR-016)"
                )
    problems.extend(_find_mixed_auth_fallback_functions(pkg_dir))
    return problems


_CROSS_ENV_MARKERS = {
    "dev": (
        "ssg-prj-agents-prod",
        "630363036273",
        "ssg-prj-data-prod",
        "695863413203",
        "osjohcnuxq-ew.a.run.app",
        "-output-prod",
    ),
    "prod": (
        "ssg-prj-agents-dev",
        "203848094741",
        "ssg-prj-data-dev",
        "397546924729",
        "wwivbulcca-ew.a.run.app",
    ),
}
_EXPECTED_PROJECTS = {
    "dev": ("ssg-prj-agents-dev", "ssg-prj-data-dev"),
    "prod": ("ssg-prj-agents-prod", "ssg-prj-data-prod"),
}


def _check_env_isolation(agent_dir: Path, manifest: dict | None) -> list[str]:
    """Enforce Dev-to-Dev and Prod-to-Prod isolation in deploy/<env>.env, infra/environments/<env>.tfvars, and agent.yaml."""
    problems: list[str] = []
    tools_cfg = (manifest or {}).get("tools") if isinstance((manifest or {}).get("tools"), dict) else {}
    mcp_list = list(tools_cfg.get("mcp") or []) + list((manifest or {}).get("mcp_servers") or [])
    envs_cfg = (manifest or {}).get("environments") if isinstance((manifest or {}).get("environments"), dict) else {}
    dev_engines: set[str] = set()
    for slot_cfg in (envs_cfg.get("dev") or {}).values() if isinstance(envs_cfg.get("dev"), dict) else ():
        if isinstance(slot_cfg, dict) and str(slot_cfg.get("engine", "")).strip():
            dev_engines.add(str(slot_cfg["engine"]).strip())
    for slot, slot_cfg in ((envs_cfg.get("prod") or {}).items() if isinstance(envs_cfg.get("prod"), dict) else ()):
        if isinstance(slot_cfg, dict):
            prod_eng = str(slot_cfg.get("engine", "")).strip()
            if prod_eng and prod_eng in dev_engines:
                problems.append(
                    f"agent.yaml: environments.prod.{slot}.engine '{prod_eng}' must not equal a dev engine ID"
                )
    eng_map = (manifest or {}).get("engine")
    if isinstance(eng_map, dict):
        dev_e = str(eng_map.get("dev", "")).strip()
        prod_e = str(eng_map.get("prod", "")).strip()
        if dev_e and prod_e and dev_e == prod_e:
            problems.append(f"agent.yaml: engine.prod '{prod_e}' must not equal engine.dev")

    for env in ("dev", "prod"):
        rel = f"deploy/{env}.env"
        env_path = agent_dir / rel
        if not env_path.is_file():
            continue
        values = _env_values(env_path)
        expected_agent_prj, expected_data_prj = _EXPECTED_PROJECTS[env]
        if values.get("GOOGLE_CLOUD_PROJECT") != expected_agent_prj:
            problems.append(f"{rel}: GOOGLE_CLOUD_PROJECT must be {expected_agent_prj}")
        if values.get("AGENT_PROJECT_ID") != expected_agent_prj:
            problems.append(f"{rel}: AGENT_PROJECT_ID must be {expected_agent_prj}")
        if values.get("DATA_PLATFORM_PROJECT") != expected_data_prj:
            problems.append(f"{rel}: DATA_PLATFORM_PROJECT must be {expected_data_prj}")
        if values.get("GRPC_DNS_RESOLVER") != "native":
            problems.append(f"{rel}: GRPC_DNS_RESOLVER must be native")
        if values.get("ENVIRONMENT") and values.get("ENVIRONMENT") != env:
            problems.append(f"{rel}: ENVIRONMENT must be {env}")
        if values.get("SGB_FEEDBACK_SALT"):
            problems.append(f"{rel}: SGB_FEEDBACK_SALT must be empty in git (injected by pipeline)")
        if values.get("FEEDBACK_IDENTITY_SALT"):
            problems.append(f"{rel}: FEEDBACK_IDENTITY_SALT must be empty in git (injected by pipeline)")
        if env == "prod" and (
            values.get("SGB_FEEDBACK_SALT") == "sgb-dev-default-salt-change-me"
            or values.get("FEEDBACK_IDENTITY_SALT") == "sgb-dev-default-salt-change-me"
        ):
            problems.append(
                f"{rel}: production feedback salt must not equal the dev default 'sgb-dev-default-salt-change-me'"
            )
        if "ADK_LOCAL_DEV" in values:
            problems.append(f"{rel}: ADK_LOCAL_DEV must not be set in deploy/*.env (ADR-016)")
        if env == "prod" and values.get("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "").lower() == "true":
            problems.append(
                f"{rel}: OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT must be false in prod (ADR-011)"
            )
        for mcp_entry in mcp_list:
            if isinstance(mcp_entry, dict) and mcp_entry.get("env_var"):
                env_var = str(mcp_entry["env_var"])
                mcp_val = values.get(env_var, "").strip()
                if not mcp_val:
                    problems.append(f"{rel}: missing required MCP URL variable {env_var}")
                elif not mcp_val.startswith("https://"):
                    problems.append(f"{rel}: {env_var} must start with https:// ({mcp_val})")
                elif "placeholder.invalid" in mcp_val:
                    problems.append(f"{rel}: {env_var} must not contain placeholder.invalid ({mcp_val})")
        for key, val in values.items():
            if key.endswith("_MCP_URL"):
                if not val.strip().startswith("https://"):
                    problems.append(f"{rel}: {key} must start with https:// ({val})")
                elif "placeholder.invalid" in val:
                    problems.append(f"{rel}: {key} must not contain placeholder.invalid ({val})")
        other = "prod" if env == "dev" else "dev"
        for key, val in values.items():
            for marker in _CROSS_ENV_MARKERS[env]:
                if marker in val:
                    problems.append(f"{rel}: {key} references {other} resource '{marker}' ({val})")
        if env == "prod" and values.get("GCS_BUCKET", "").endswith("-output"):
            problems.append(f"{rel}: GCS_BUCKET '{values['GCS_BUCKET']}' points at a dev output bucket")
        expected_agent_prj, _ = _EXPECTED_PROJECTS[env]
        try:
            resolve_output_bucket(agent_dir, env)
            resolve_report_signer_sa(agent_dir, env, expected_project=expected_agent_prj)
        except ManifestError as exc:
            problems.append(f"{rel}: {exc}")

    infra_dir = agent_dir / "infra"
    if infra_dir.is_dir():
        for req_rel in (
            "infra/main.tf",
            "infra/variables.tf",
            "infra/terraform.tf",
            "infra/environments/dev.tfvars",
            "infra/environments/prod.tfvars",
        ):
            if not (agent_dir / req_rel).is_file():
                problems.append(f"missing {req_rel}")
        for env in ("dev", "prod"):
            tfvars_rel = f"infra/environments/{env}.tfvars"
            tfvars_path = agent_dir / tfvars_rel
            if not tfvars_path.is_file():
                continue
            text = tfvars_path.read_text(encoding="utf-8")
            expected_agent_prj, _ = _EXPECTED_PROJECTS[env]
            match = re.search(r'^\s*project_id\s*=\s*"([^"]*)"', text, re.M)
            if not match or match.group(1) != expected_agent_prj:
                found = match.group(1) if match else "unset"
                problems.append(f"{tfvars_rel}: project_id must be exactly {expected_agent_prj} (is {found})")
            other = "prod" if env == "dev" else "dev"
            for marker in _CROSS_ENV_MARKERS[env]:
                if marker in text:
                    problems.append(f"{tfvars_rel}: references {other} resource '{marker}'")
        tf_text = "\n".join(
            f.read_text(encoding="utf-8")
            for f in sorted(infra_dir.rglob("*"))
            if f.is_file() and f.suffix in (".tf", ".tfvars") and ".terraform" not in f.parts
        )
        if not re.search(r'managed_by\s*=\s*"terraform"', tf_text):
            problems.append('infra/: FinOps label managed_by = "terraform" is missing')
        if not re.search(r"cost_center\s*=", tf_text):
            problems.append("infra/: FinOps label cost_center is missing")
        if re.search(r'"group:[^"]*"|\bgroup:\$\{', tf_text):
            problems.append("infra/: group: IAM bindings are retired (ADR-014); bind users through the delegated OAuth identity")
        if re.search(r'^\s*variable\s+"engine_id"|^\s*engine_id\s*=', tf_text, re.M):
            problems.append(
                "infra/: manual engine_id in Terraform/tfvars is forbidden (AB#56075); "
                "output bucket and signer IAM are granted dynamically per live engine by agent_deploy.py"
            )
        if re.search(
            r'^\s*resource\s+"google_(?:storage_bucket|service_account)_iam_(?:member|binding|policy)"'
            r'[^{]*\{(?:[^{}]|\{[^{}]*\})*(?:reasoningEngines/|engine_principal)',
            tf_text,
            re.M | re.S,
        ):
            problems.append(
                "infra/: per-engine google_storage_bucket_iam_* / google_service_account_iam_* bindings in Terraform are forbidden (AB#56075); "
                "agent_deploy.py manages per-engine IAM while Terraform retains human viewers"
            )
        problems.extend(_terraform_validate(infra_dir))
    return problems


def _terraform_validate(infra_dir: Path) -> list[str]:
    """`terraform fmt -check` and `terraform validate` (backend-less init). Skipped with a notice off the pipeline
    when terraform is not installed; the pipeline always installs the pinned version."""
    tf = shutil.which("terraform")
    if not tf:
        print("  note: terraform is not on PATH; skipping terraform fmt/validate")
        return []
    problems: list[str] = []
    steps = (
        ("fmt -check", [tf, f"-chdir={infra_dir}", "fmt", "-check", "-recursive"]),
        ("init", [tf, f"-chdir={infra_dir}", "init", "-backend=false", "-input=false"]),
        ("validate", [tf, f"-chdir={infra_dir}", "validate"]),
    )
    for label, cmd in steps:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            tail = (res.stdout + res.stderr).strip().splitlines()[-5:]
            problems.append(f"infra/: terraform {label} failed: {' | '.join(tail)}")
            if label == "init":
                break
    return problems


def _check_env_isolation(agent_dir: Path, manifest: dict | None) -> list[str]:
    """Enforce Dev-to-Dev and Prod-to-Prod isolation in deploy/<env>.env, infra/environments/<env>.tfvars, and agent.yaml."""
    problems: list[str] = []
    tools_cfg = (manifest or {}).get("tools") if isinstance((manifest or {}).get("tools"), dict) else {}
    mcp_list = list(tools_cfg.get("mcp") or []) + list((manifest or {}).get("mcp_servers") or [])
    envs_cfg = (manifest or {}).get("environments") if isinstance((manifest or {}).get("environments"), dict) else {}
    dev_engines: set[str] = set()
    for slot_cfg in (envs_cfg.get("dev") or {}).values() if isinstance(envs_cfg.get("dev"), dict) else ():
        if isinstance(slot_cfg, dict) and str(slot_cfg.get("engine", "")).strip():
            dev_engines.add(str(slot_cfg["engine"]).strip())
    for slot, slot_cfg in ((envs_cfg.get("prod") or {}).items() if isinstance(envs_cfg.get("prod"), dict) else ()):
        if isinstance(slot_cfg, dict):
            prod_eng = str(slot_cfg.get("engine", "")).strip()
            if prod_eng and prod_eng in dev_engines:
                problems.append(
                    f"agent.yaml: environments.prod.{slot}.engine '{prod_eng}' must not equal a dev engine ID"
                )
    eng_map = (manifest or {}).get("engine")
    if isinstance(eng_map, dict):
        dev_e = str(eng_map.get("dev", "")).strip()
        prod_e = str(eng_map.get("prod", "")).strip()
        if dev_e and prod_e and dev_e == prod_e:
            problems.append(f"agent.yaml: engine.prod '{prod_e}' must not equal engine.dev")

    for env in ("dev", "prod"):
        rel = f"deploy/{env}.env"
        env_path = agent_dir / rel
        if not env_path.is_file():
            continue
        values = _env_values(env_path)
        expected_agent_prj, expected_data_prj = _EXPECTED_PROJECTS[env]
        if values.get("GOOGLE_CLOUD_PROJECT") != expected_agent_prj:
            problems.append(f"{rel}: GOOGLE_CLOUD_PROJECT must be {expected_agent_prj}")
        if values.get("AGENT_PROJECT_ID") != expected_agent_prj:
            problems.append(f"{rel}: AGENT_PROJECT_ID must be {expected_agent_prj}")
        if values.get("DATA_PLATFORM_PROJECT") != expected_data_prj:
            problems.append(f"{rel}: DATA_PLATFORM_PROJECT must be {expected_data_prj}")
        if values.get("GRPC_DNS_RESOLVER") != "native":
            problems.append(f"{rel}: GRPC_DNS_RESOLVER must be native")
        if values.get("ENVIRONMENT") and values.get("ENVIRONMENT") != env:
            problems.append(f"{rel}: ENVIRONMENT must be {env}")
        if values.get("SGB_FEEDBACK_SALT"):
            problems.append(f"{rel}: SGB_FEEDBACK_SALT must be empty in git (injected by pipeline)")
        if values.get("FEEDBACK_IDENTITY_SALT"):
            problems.append(f"{rel}: FEEDBACK_IDENTITY_SALT must be empty in git (injected by pipeline)")
        if env == "prod" and (
            values.get("SGB_FEEDBACK_SALT") == "sgb-dev-default-salt-change-me"
            or values.get("FEEDBACK_IDENTITY_SALT") == "sgb-dev-default-salt-change-me"
        ):
            problems.append(
                f"{rel}: production feedback salt must not equal the dev default 'sgb-dev-default-salt-change-me'"
            )
        if "ADK_LOCAL_DEV" in values:
            problems.append(f"{rel}: ADK_LOCAL_DEV must not be set in deploy/*.env (ADR-016)")
        if env == "prod" and values.get("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "").lower() == "true":
            problems.append(
                f"{rel}: OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT must be false in prod (ADR-011)"
            )
        for mcp_entry in mcp_list:
            if isinstance(mcp_entry, dict) and mcp_entry.get("env_var"):
                env_var = str(mcp_entry["env_var"])
                mcp_val = values.get(env_var, "").strip()
                if not mcp_val:
                    problems.append(f"{rel}: missing required MCP URL variable {env_var}")
                elif not mcp_val.startswith("https://"):
                    problems.append(f"{rel}: {env_var} must start with https:// ({mcp_val})")
                elif "placeholder.invalid" in mcp_val:
                    problems.append(f"{rel}: {env_var} must not contain placeholder.invalid ({mcp_val})")
        for key, val in values.items():
            if key.endswith("_MCP_URL"):
                if not val.strip().startswith("https://"):
                    problems.append(f"{rel}: {key} must start with https:// ({val})")
                elif "placeholder.invalid" in val:
                    problems.append(f"{rel}: {key} must not contain placeholder.invalid ({val})")
        other = "prod" if env == "dev" else "dev"
        for key, val in values.items():
            for marker in _CROSS_ENV_MARKERS[env]:
                if marker in val:
                    problems.append(f"{rel}: {key} references {other} resource '{marker}' ({val})")
        if env == "prod" and values.get("GCS_BUCKET", "").endswith("-output"):
            problems.append(f"{rel}: GCS_BUCKET '{values['GCS_BUCKET']}' points at a dev output bucket")
        expected_agent_prj, _ = _EXPECTED_PROJECTS[env]
        try:
            resolve_output_bucket(agent_dir, env)
            resolve_report_signer_sa(agent_dir, env, expected_project=expected_agent_prj)
        except ManifestError as exc:
            problems.append(f"{rel}: {exc}")

    infra_dir = agent_dir / "infra"
    if infra_dir.is_dir():
        for req_rel in (
            "infra/main.tf",
            "infra/variables.tf",
            "infra/terraform.tf",
            "infra/environments/dev.tfvars",
            "infra/environments/prod.tfvars",
        ):
            if not (agent_dir / req_rel).is_file():
                problems.append(f"missing {req_rel}")
        for env in ("dev", "prod"):
            tfvars_rel = f"infra/environments/{env}.tfvars"
            tfvars_path = agent_dir / tfvars_rel
            if not tfvars_path.is_file():
                continue
            text = tfvars_path.read_text(encoding="utf-8")
            expected_agent_prj, _ = _EXPECTED_PROJECTS[env]
            match = re.search(r'^\s*project_id\s*=\s*"([^"]*)"', text, re.M)
            if not match or match.group(1) != expected_agent_prj:
                found = match.group(1) if match else "unset"
                problems.append(f"{tfvars_rel}: project_id must be exactly {expected_agent_prj} (is {found})")
            other = "prod" if env == "dev" else "dev"
            for marker in _CROSS_ENV_MARKERS[env]:
                if marker in text:
                    problems.append(f"{tfvars_rel}: references {other} resource '{marker}'")
        tf_text = "\n".join(
            f.read_text(encoding="utf-8")
            for f in sorted(infra_dir.rglob("*"))
            if f.is_file() and f.suffix in (".tf", ".tfvars") and ".terraform" not in f.parts
        )
        if not re.search(r'managed_by\s*=\s*"terraform"', tf_text):
            problems.append('infra/: FinOps label managed_by = "terraform" is missing')
        if not re.search(r"cost_center\s*=", tf_text):
            problems.append("infra/: FinOps label cost_center is missing")
        if re.search(r'"group:[^"]*"|\bgroup:\$\{', tf_text):
            problems.append("infra/: group: IAM bindings are retired (ADR-014); bind users through the delegated OAuth identity")
        if re.search(r'^\s*variable\s+"engine_id"|^\s*engine_id\s*=', tf_text, re.M):
            problems.append(
                "infra/: manual engine_id in Terraform/tfvars is forbidden (AB#56075); "
                "output bucket and signer IAM are granted dynamically per live engine by agent_deploy.py"
            )
        if re.search(
            r'^\s*resource\s+"google_(?:storage_bucket|service_account)_iam_(?:member|binding|policy)"'
            r'[^{]*\{(?:[^{}]|\{[^{}]*\})*(?:reasoningEngines/|engine_principal)',
            tf_text,
            re.M | re.S,
        ):
            problems.append(
                "infra/: per-engine google_storage_bucket_iam_* / google_service_account_iam_* bindings in Terraform are forbidden (AB#56075); "
                "agent_deploy.py manages per-engine IAM while Terraform retains human viewers"
            )
        problems.extend(_terraform_validate(infra_dir))
    return problems


def _run(agent_dir: Path, args: list[str]) -> tuple[bool, str]:
    uv = shutil.which("uv")
    if not uv:
        return False, "uv is not on PATH"
    result = subprocess.run([uv, "run", *args], cwd=agent_dir, capture_output=True, text=True)
    return result.returncode == 0, (result.stdout + result.stderr).strip()


CHECK_STEPS = ("layout", "manifest", "isolation", "evals", "governance", "tests")


def _write_junit_xml(path: Path, suite_name: str, cases: list[tuple[str, str, list[str]]]) -> None:
    """Write JUnit XML test results for Azure DevOps PublishTestResults@2."""
    path.parent.mkdir(parents=True, exist_ok=True)
    failures = sum(1 for _, _, probs in cases if probs)
    suite = ET.Element(
        "testsuite",
        name=suite_name,
        tests=str(len(cases)),
        failures=str(failures),
        errors="0",
    )
    for classname, name, probs in cases:
        tc = ET.SubElement(suite, "testcase", classname=classname, name=name)
        if probs:
            fail = ET.SubElement(tc, "failure", message=probs[0])
            fail.text = "\n".join(probs)
    tree = ET.ElementTree(suite)
    ET.indent(tree, space="  ")
    tree.write(path, encoding="utf-8", xml_declaration=True)


def check_agent(name: str, only: str | None = None, junit_xml: str | None = None) -> int:
    agent_dir = AGENTS_DIR / name
    if not agent_dir.is_dir():
        print(f"agents/{name}/ does not exist")
        return 1

    label = f" ({only})" if only else ""
    print(f"Checking agents/{name}/{label}")
    failed = False
    junit_cases: list[tuple[str, str, list[str]]] = []
    in_pipeline = bool(os.environ.get("TF_BUILD"))

    def report(step: str, problems: list[str]) -> None:
        nonlocal failed
        junit_cases.append((f"{name}.check", step, list(problems)))
        if problems:
            failed = True
            print(f"  FAIL  {step}", *problems, sep="\n          ")
            if in_pipeline:
                for prob in problems:
                    print(f"##vso[task.logissue type=error][{name}][{step}] {prob}")
        else:
            print(f"  ok    {step}")

    manifest_problems, manifest = _check_manifest(agent_dir)
    if only in (None, "layout"):
        report("layout", _check_layout(agent_dir))
    if only in (None, "manifest"):
        report("agent.yaml", manifest_problems)
    if only in (None, "layout"):
        report("placeholders", _check_placeholders(agent_dir))
    if only in (None, "isolation"):
        report("environment isolation", _check_env_isolation(agent_dir, manifest))
    if only in (None, "evals"):
        report("eval sets", _check_evals(agent_dir, manifest))
    if only in (None, "governance"):
        report("feedback telemetry (ADR-011)", _check_feedback_wired(agent_dir))
        if manifest and isinstance(manifest.get("tools"), dict):
            report("tool guardrails", _check_tool_guardrails(agent_dir, manifest["tools"]))
            report("registered tools declared", _check_registered_tools_declared(agent_dir, manifest["tools"]))
        if manifest and isinstance(manifest.get("environments"), dict):
            report("user authorization", _check_user_authorization(agent_dir, manifest))

    if failed:
        if junit_xml:
            _write_junit_xml(Path(junit_xml), f"{name}.check", junit_cases)
        msg = " (tests not run until the checks above pass)" if only is None else ""
        print(f"check {name}: failed{msg}")
        return 1

    if only in (None, "tests"):
        ok, output = _run(agent_dir, ["pytest", "-q"])
        report("unit tests (uv run pytest)", [] if ok else output.splitlines()[-20:])
        ok, output = _run(agent_dir, ["python", "-c", f"import {name}"])
        report("agent imports", [] if ok else output.splitlines()[-20:])

    if junit_xml:
        _write_junit_xml(Path(junit_xml), f"{name}.check", junit_cases)
    print(f"check {name}: {'failed' if failed else 'passed'}")
    return 1 if failed else 0


def check_all(only: str | None = None, junit_xml: str | None = None) -> int:
    names = []
    for agent_dir in sorted(p for p in AGENTS_DIR.iterdir() if p.is_dir()):
        manifest_path = agent_dir / "agent.yaml"
        try:
            on_template = manifest_path.is_file() and "template_version" in read_manifest(manifest_path)
        except ManifestError:
            on_template = True  # let check report the error
        if on_template:
            names.append(agent_dir.name)
        else:
            print(f"Skipping agents/{agent_dir.name}/: not on the agent template yet (no template_version)")
    if not names:
        print("No agents on the template.")
        return 0
    results = []
    for name in names:
        out_xml = junit_xml
        if junit_xml and len(names) > 1:
            p = Path(junit_xml)
            out_xml = str(p.with_name(f"{p.stem}-{name}{p.suffix}"))
        results.append(check_agent(name, only=only, junit_xml=out_xml))
    return 1 if any(results) else 0


# --- doctor -------------------------------------------------------------------


def doctor() -> int:
    """Check that this laptop can build, run and deploy agents. Read-only."""
    failed = False

    def report(ok: bool, what: str, fix: str = "") -> None:
        nonlocal failed
        failed = failed or not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {what}" + ("" if ok else f"\n          fix: {fix}"))

    def quiet(*args: str) -> tuple[bool, str]:
        exe = shutil.which(args[0])
        if not exe:
            return False, ""
        result = subprocess.run([exe, *args[1:]], capture_output=True, text=True)
        return result.returncode == 0, result.stdout.strip()

    print("Checking prerequisites")
    report(sys.version_info >= (3, 11), f"Python {sys.version.split()[0]} runs tasks.py", "install uv; it brings its own Python")
    for tool, fix in (
        ("git", "install Git for Windows: https://git-scm.com/download/win"),
        ("uv", "install uv: https://docs.astral.sh/uv/getting-started/installation/"),
        ("gcloud", "install the Google Cloud CLI: https://cloud.google.com/sdk/docs/install"),
        ("uvx", f"comes with uv; runs the pinned agents-cli {AGENTS_CLI_VERSION} for deploy and publish"),
    ):
        report(shutil.which(tool) is not None, f"{tool} is on PATH", fix)
    if shutil.which("gcloud"):
        ok, account = quiet("gcloud", "config", "get-value", "account")
        report(ok and bool(account), f"gcloud signed in{f' as {account}' if account else ''}", "gcloud auth login (opens a browser to sign in)")
        ok, _ = quiet("gcloud", "auth", "application-default", "print-access-token")
        report(ok, "application default credentials work", "gcloud auth application-default login (opens a browser to sign in)")
    skill_problems = _check_sources(_source_files()) + _check_link()
    report(not skill_problems, ".claude/skills links to a valid .agents/skills", "uv run tasks.py check-skills lists what is wrong")
    report(TEMPLATE_DIR.is_dir(), "templates/agent/ exists", "pull the latest main")

    print("doctor: " + ("FAILED, fix the lines above" if failed else "all checks passed"))
    return 1 if failed else 0


# --- eval ---------------------------------------------------------------------


EVAL_COUNT = re.compile(r"^\s*Tests (passed|failed): (\d+)\s*$", re.M)
# ADK counts a metric it could not run (for example rubrics missing) as a passed case.
EVAL_NOT_EVALUATED = re.compile(r"^Metric: (\S+), Status: NOT_EVALUATED\b", re.M)


def _eval_outcome(returncode: int, output: str) -> tuple[bool, str]:
    """Pass or fail for one `adk eval` run, read from its "Eval Run Summary".

    `adk eval` exits 0 even when cases fail (google-adk 2.9.1, cli_eval), so the
    exit code only catches crashes. Fail closed: a missing summary or zero cases
    run is a failure, not a pass.
    """
    if returncode != 0:
        return False, f"adk eval exited with code {returncode}"
    start = re.search(r"^Eval Run Summary\s*$", output, re.M)
    if not start:
        return False, "no Eval Run Summary in the adk eval output"
    # Count only inside the summary block; the detailed results that follow
    # (after a line of asterisks) include the agent's own replies.
    summary = re.split(r"^\*{10,}\s*$", output[start.end():], maxsplit=1, flags=re.M)[0]
    counts = {"passed": 0, "failed": 0}
    found = False
    for kind, number in EVAL_COUNT.findall(summary):
        counts[kind] += int(number)
        found = True
    if not found:
        return False, "no Eval Run Summary in the adk eval output"
    total = counts["passed"] + counts["failed"]
    if total == 0:
        return False, "no eval cases ran"
    if counts["failed"]:
        return False, f"{counts['failed']} of {total} cases failed"
    skipped = EVAL_NOT_EVALUATED.findall(output[start.end():])
    if skipped:
        return False, f"{len(skipped)} metric result(s) not evaluated ({', '.join(sorted(set(skipped)))}); ADK counts them as passed"
    return True, f"{counts['passed']} of {total} cases passed"






def _evalset_target(evalset: Path, rel: str, full: bool) -> str:
    """Return `rel` or `rel:case1,case2` when filtering to `gate: true` cases (ADR-017)."""
    if full:
        return rel
    try:
        data = json.loads(evalset.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return rel
    cases = data.get("eval_cases") if isinstance(data, dict) else None
    if not isinstance(cases, list) or not cases:
        return rel
    all_ids = [c["eval_id"] for c in cases if isinstance(c, dict) and _is_str(c.get("eval_id"))]
    gate_ids = [
        c["eval_id"]
        for c in cases
        if isinstance(c, dict) and _is_str(c.get("eval_id")) and c.get("gate", True) is True
    ]
    if gate_ids and len(gate_ids) < len(all_ids):
        return f"{rel}:{','.join(gate_ids)}"
    return rel


_verify_case_expect = verify_case_expect


def _check_expect_results(agent_dir: Path, evalset: Path, full: bool = False) -> list[str]:
    """Verify inline `expect` assertions, scorecard floors, and baseline non-regression against `.adk/eval_history`."""
    try:
        data = json.loads(evalset.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    cases = data.get("eval_cases") if isinstance(data, dict) else None
    if not isinstance(cases, list):
        return []
    manifest_path = agent_dir / "agent.yaml"
    floors = load_floors(manifest_path if manifest_path.is_file() else agent_dir)
    baseline_path = agent_dir / "tests" / "eval" / "baseline_scorecard.json"
    has_baseline = baseline_path.is_file()
    manifest: dict = {}
    if manifest_path.is_file():
        try:
            manifest = read_manifest(manifest_path)
        except ManifestError:
            manifest = {}
    eval_cfg = manifest.get("eval") if isinstance(manifest.get("eval"), dict) else {}
    has_custom_floors = bool(eval_cfg.get("floors"))
    ran_cases = [
        c
        for c in cases
        if isinstance(c, dict) and _is_str(c.get("eval_id")) and (full or c.get("gate", True) is True)
    ]
    cases_with_expect = [c for c in ran_cases if isinstance(c.get("expect"), dict) and c.get("expect")]
    if not cases_with_expect and not has_custom_floors and not has_baseline:
        return []
    history = agent_dir / agent_dir.name / ".adk" / "eval_history"
    if not history.is_dir():
        return [f"{evalset.name}: no .adk/eval_history directory found to verify expect assertions"]
    files = sorted(history.glob("*.evalset_result.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    eval_set_id = data.get("eval_set_id")
    chosen = None
    for path in files:
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, str):
                loaded = json.loads(loaded)
        except (json.JSONDecodeError, OSError):
            continue
        if isinstance(loaded, dict) and (not eval_set_id or loaded.get("eval_set_id") == eval_set_id):
            chosen = loaded
            break
    if not chosen:
        return [f"{evalset.name}: no matching evalset_result.json found in .adk/eval_history"]
    case_results = [
        c for c in (chosen.get("eval_case_results") or []) if isinstance(c, dict) and _is_str(c.get("eval_id"))
    ]
    by_id = {c["eval_id"]: c for c in case_results}
    problems: list[str] = []
    for case in cases_with_expect:
        cid = case["eval_id"]
        if cid not in by_id:
            problems.append(f"case {cid}: missing from evalset_result.json")
        else:
            problems.extend(verify_case_expect(cid, case["expect"], by_id[cid]))
    if has_custom_floors or has_baseline:
        expect_map = {c["eval_id"]: c["expect"] for c in cases_with_expect}
        paired_cases = [(c["eval_id"], c) for c in case_results]
        scorecard = compute_adr017_scorecard(paired_cases, expect_map=expect_map)
        baseline = load_baseline(baseline_path) if has_baseline else None
        problems.extend(scorecard_failures(scorecard, floors, baseline=baseline, tolerance=REGRESSION_TOLERANCE))
    return problems


def eval_agent(name: str, full: bool = False, junit_xml: str | None = None) -> int:
    """Run the agent's ADK eval sets against the quality thresholds. Calls the model."""
    agent_dir = AGENTS_DIR / name
    if check_agent(name) != 0:
        print("Eval stopped: fix the check failures first.")
        return 1
    if not (agent_dir / name / ".env").is_file():
        print(f"{name}/.env is missing. Copy .env.example to {name}/.env and fill it in.")
        return 1
    uv = shutil.which("uv")
    if not uv:
        print("uv is not on PATH")
        return 1
    evalsets = sorted((agent_dir / "tests" / "eval").glob("*.evalset.json"))
    if not evalsets:
        print(f"No eval sets in agents/{name}/tests/eval/.")
        print(f"\neval {name}: failed")
        return 1
    child_env = {
        **os.environ,
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
        "ADK_LOCAL_DEV": "1",
        "SGB_FEEDBACK_DISABLED": "true",
    }
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(errors="replace")
    failed = False
    in_pipeline = bool(os.environ.get("TF_BUILD"))
    junit_cases: list[tuple[str, str, list[str]]] = []
    for evalset in evalsets:
        rel = evalset.relative_to(agent_dir).as_posix()
        target = _evalset_target(evalset, rel, full)
        print(f"\nRunning {target}")
        process = subprocess.Popen(
            [uv, "run", "--group", "eval", "adk", "eval", name, target,
             "--config_file_path", "tests/eval/test_config.json", "--print_detailed_results"],
            cwd=agent_dir, env=child_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
        )
        output = []
        for line in process.stdout:
            print(line, end="", flush=True)
            output.append(line)
        passed, reason = _eval_outcome(process.wait(), "".join(output))
        expect_problems: list[str] = []
        if passed:
            expect_problems = _check_expect_results(agent_dir, evalset, full=full)
            if expect_problems:
                passed = False
                reason = f"{reason}, but expect assertions failed: {'; '.join(expect_problems)}"
        print(f"{rel}: {reason}")
        if not passed and in_pipeline:
            print(f"##vso[task.logissue type=error][{name}][eval:{rel}] {reason}")
        try:
            data = json.loads(evalset.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = {}
        raw_cases = data.get("eval_cases") if isinstance(data, dict) else None
        ran_ids = [
            c["eval_id"]
            for c in (raw_cases or [])
            if isinstance(c, dict) and _is_str(c.get("eval_id")) and (full or c.get("gate", True) is True)
        ]
        if ran_ids:
            global_probs = [p for p in expect_problems if not p.startswith("case ")]
            for cid in ran_ids:
                c_probs = [p for p in expect_problems if p.startswith(f"case {cid}:")] + global_probs
                if not passed and not expect_problems:
                    c_probs = [reason]
                junit_cases.append((f"{name}.eval.{evalset.stem}", cid, c_probs))
        else:
            junit_cases.append((f"{name}.eval", rel, [] if passed else [reason]))
        failed = failed or not passed
    if junit_xml:
        _write_junit_xml(Path(junit_xml), f"{name}.eval", junit_cases)
    print(f"\neval {name}: {'failed' if failed else 'passed'}")
    return 1 if failed else 0











# --- deploy with agents-cli ---------------------------------------------------
# Agents on the container server (template 1.3.0+, <name>/fast_api_app.py)
# deploy with agents-cli to Agent Runtime, like `publish` registers them.
# Pinned, and run through uvx so every laptop and CI use the same version.
AGENTS_CLI_VERSION = "1.9.0"






















def _in_pipeline() -> bool:
    """True in an Azure DevOps pipeline: TF_BUILD and the collection URI are set by Azure itself.

    The eval gate is skipped only here, because the stage order is the gate in the pipeline. A generic `CI`
    variable (common in shells and dev containers) must not count. Someone can still export these by hand: this
    is a guard against accidents, not against a determined person (a stamp published as a pipeline artifact
    would be the stronger form; it is on the backlog).
    """
    return bool(os.getenv("TF_BUILD") or os.getenv("SYSTEM_TEAMFOUNDATIONCOLLECTIONURI"))


def _in_ci() -> bool:
    """True in a pipeline or when CI is set; the older laptop check for prod deploys uses this."""
    return _in_pipeline() or bool(os.getenv("AZURE_PIPELINES_BUILD_ID") or os.getenv("CI"))






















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




















# --- verify -------------------------------------------------------------------






# --- rollback agent -----------------------------------------------------------




# --- new agent ----------------------------------------------------------------


def _title(name: str) -> str:
    return " ".join(word.upper() if word == "sgb" else word.capitalize() for word in name.split("_"))


def new_agent(name: str) -> int:
    display_name = name.replace("_", "-")
    if not AGENT_NAME.match(name) or len(display_name) > 27:
        print("Agent name must be snake_case (for example sgb_scm_escalation_agent), at most 27 characters.")
        return 1
    target = AGENTS_DIR / name
    if target.exists():
        print(f"agents/{name}/ already exists")
        return 1
    if not TEMPLATE_DIR.is_dir():
        print("templates/agent/ is missing")
        return 1

    values = {
        "name": name,
        "display_name": display_name,
        "title": _title(name),
        "date": datetime.date.today().isoformat(),
        "template_version": (TEMPLATE_DIR / "VERSION").read_text(encoding="utf-8").strip(),
    }

    def fill(text: str) -> str:
        return PLACEHOLDER.sub(lambda m: values.get(m.group(0).strip("{} "), m.group(0)), text)

    for path in sorted(TEMPLATE_DIR.rglob("*")):
        rel = path.relative_to(TEMPLATE_DIR)
        if not path.is_file() or "__pycache__" in rel.parts or rel.as_posix() == "VERSION":
            continue
        dest = target / fill(rel.as_posix())
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            dest.write_text(fill(path.read_text(encoding="utf-8")), encoding="utf-8")
        except UnicodeDecodeError:
            shutil.copyfile(path, dest)

    print(f"Created agents/{name}/ from templates/agent {values['template_version']}.")
    print("Next:")
    print(f"  1. Fill in agents/{name}/docs/spec.md and agent.yaml (owner, business_units, feedback_readers).")
    print(f"  2. uv run tasks.py check {name}")
    return 0


def _get_auth_token() -> str:
    """Retrieve Google OAuth access token from environment or gcloud CLI."""
    token = os.environ.get("GOOGLE_OAUTH_ACCESS_TOKEN")
    if token:
        return token.strip()

    try:
        proc = subprocess.run(
            ["gcloud", "auth", "print-access-token"],
            capture_output=True,
            text=True,
            check=True,
        )
        return proc.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError) as err:
        raise RuntimeError(
            f"Failed to obtain auth token via 'gcloud auth print-access-token': {err}"
        ) from err


def sync_models_cmd(
    project_id: Optional[str] = None,
    dry_run: bool = False,
    catalog_path: Optional[Path | str] = None,
) -> int:
    """
    Scan for models or report catalog status.

    - Loads ModelCatalog from config/supported-models.json.
    - In dry-run mode: prints current active models and any pending/eligible upgrades
      without making network calls.
    - In live mode: fetches auth token via gcloud or GOOGLE_OAUTH_ACCESS_TOKEN,
      calls scan_eu_models, prints discovered models, and prints any eligible upgrades.
    """
    path = Path(catalog_path) if catalog_path is not None else DEFAULT_CATALOG_PATH
    if not path.exists():
        print(f"Error: Catalog configuration not found at {path}", file=sys.stderr)
        return 1

    catalog = ModelCatalog.load(path)

    print("=== SGB Model Sync Status ===")
    print(f"Catalog file: {path}")
    print("Active models:")
    for family, mid in sorted(catalog.active_models.items()):
        print(f"  - {family}: {mid}")

    if dry_run:
        print("\n[Dry-run mode: skipping remote Vertex AI model scan]")
        pending_models = [
            m for m in catalog.discovered_models if m.status == "pending_bake"
        ]
        if pending_models:
            print("\nDiscovered models pending bake period:")
            for m in pending_models:
                print(f"  - {m.id} (family: {m.family}, rank: {m.version_rank}, first seen: {m.first_seen_in_eu_utc})")
        else:
            print("\nNo models currently pending bake period.")

        print("\nEligible upgrades:")
        eligible_any = False
        for family in sorted(catalog.active_models.keys()):
            eligible = catalog.get_eligible_upgrade(family)
            if eligible:
                eligible_any = True
                print(f"  - [{family}] {catalog.active_models.get(family)} -> {eligible.id} (rank: {eligible.version_rank})")
        if not eligible_any:
            print("  None. All active models are up-to-date or candidate bake periods have not elapsed.")
        return 0

    target_project = project_id or os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("GCP_PROJECT")
    if not target_project:
        print(
            "Error: Project ID must be specified via --project flag or GOOGLE_CLOUD_PROJECT environment variable.",
            file=sys.stderr,
        )
        return 1

    try:
        auth_token = _get_auth_token()
    except RuntimeError as err:
        print(f"Error obtaining credentials: {err}", file=sys.stderr)
        return 1

    print(f"\nScanning Vertex AI EU models for project: {target_project}...")
    try:
        result = scan_eu_models(project_id=target_project, auth_token=auth_token, catalog=catalog)
    except Exception as err:
        print(f"Error scanning EU models: {err}", file=sys.stderr)
        return 1

    catalog.save()

    print("\nScan results:")
    if result.newly_discovered:
        print(f"  Newly discovered ({len(result.newly_discovered)}):")
        for mid in result.newly_discovered:
            print(f"    + {mid} (registered as pending_bake)")
    else:
        print("  Newly discovered: None")

    if result.existing_pending:
        print(f"  Existing pending ({len(result.existing_pending)}):")
        for mid in result.existing_pending:
            print(f"    * {mid}")

    print("\nEligible upgrades:")
    if result.eligible_upgrades:
        for m in result.eligible_upgrades:
            curr = catalog.active_models.get(m.family, "none")
            print(f"  - [{m.family}] {curr} -> {m.id} (rank: {m.version_rank}, first seen: {m.first_seen_in_eu_utc})")
    else:
        print("  None.")

    return 0


def bump_model_cmd(
    family: str,
    model_id: str,
    catalog_path: Optional[Path | str] = None,
) -> int:
    """
    Updates active_models[family] = model_id in config/supported-models.json,
    sets entry.status = "active" for the bumped model, and saves catalog.
    """
    path = Path(catalog_path) if catalog_path is not None else DEFAULT_CATALOG_PATH
    if not path.exists():
        print(f"Error: Catalog configuration not found at {path}", file=sys.stderr)
        return 1

    catalog = ModelCatalog.load(path)

    entry = catalog.get_model(model_id)
    if entry is None:
        print(
            f"Error: Model '{model_id}' was not found in catalog discovered_models.",
            file=sys.stderr,
        )
        return 1

    if entry.family != family:
        print(
            f"Error: Model family mismatch for '{model_id}': expected '{family}', got '{entry.family}'.",
            file=sys.stderr,
        )
        return 1

    old_model = catalog.active_models.get(family)
    catalog.active_models[family] = model_id
    entry.status = "active"

    # Save catalog
    catalog.save()
    print(f"Successfully bumped '{family}' model from '{old_model}' to '{model_id}'.")
    return 0


def fact_sheet(
    name: str | None = None,
    all_agents: bool = False,
    out: str | None = None,
    lang: str = "en",
) -> int:
    agents_dir = Path("agents")
    script_path = Path("scripts/generate_fact_sheet.py")
    
    if not script_path.exists():
        print(f"Error: {script_path} not found.")
        return 1

    root_docs = Path(out) if out else Path("docs/handover/fact-sheets")
    root_docs.mkdir(parents=True, exist_ok=True)

    agents = []
    if all_agents:
        for d in agents_dir.iterdir():
            if d.is_dir() and (d / "fact_sheet.yaml").exists():
                agents.append(d.name)
    elif name:
        if (agents_dir / name / "fact_sheet.yaml").exists():
            agents.append(name)
        else:
            print(f"Error: agents/{name}/fact_sheet.yaml not found.")
            return 1
    else:
        print("Specify an agent name or --all")
        return 1

    success = True
    uv = shutil.which("uv")
    suffix = f"_{lang.upper()}" if lang != "en" else ""
    for agent in agents:
        out_docx = agents_dir / agent / "docs" / f"Agent_Fact_Sheet_{agent}{suffix}.docx"
        out_docx.parent.mkdir(parents=True, exist_ok=True)
        
        cmd = (
            [uv, "run", str(script_path), str(agents_dir / agent), str(out_docx), "--lang", lang]
            if uv
            else [sys.executable, str(script_path), str(agents_dir / agent), str(out_docx), "--lang", lang]
        )
        res = subprocess.run(cmd)
        if res.returncode != 0:
            print(f"Failed to generate fact sheet for {agent}")
            success = False
        else:
            shutil.copy(out_docx, root_docs / out_docx.name)
            print(f"Copied to {root_docs / out_docx.name}")

    return 0 if success else 1


def eval_report_cmd(name: str) -> int:
    """Generate Word evaluation report from newest ADK evalset results."""
    script_path = ROOT / ".agents" / "skills" / "eval-report" / "scripts" / "build_eval_report.py"
    if not script_path.exists():
        print(f"Error: {script_path} not found.")
        return 1
    agent_dir = ROOT / "agents" / name
    if not agent_dir.exists():
        print(f"Error: Agent directory {agent_dir} not found.")
        return 1
    uv = shutil.which("uv")
    cmd = (
        [uv, "run", "--with", "python-docx", "python", str(script_path), f"agents/{name}"]
        if uv
        else [sys.executable, str(script_path), f"agents/{name}"]
    )
    res = subprocess.run(cmd, cwd=ROOT)
    return res.returncode


REGISTRY_PROJECTS = {"dev": "ssg-prj-agents-dev", "prod": "ssg-prj-agents-prod"}


def _fetch_registry_collection(project: str, region: str, collection: str, token: str) -> list[dict]:
    import urllib.error
    import urllib.request

    items: list[dict] = []
    page = ""
    while True:
        query = f"{collection}?pageSize=100" + (f"&pageToken={page}" if page else "")
        url = f"https://agentregistry.googleapis.com/v1alpha/projects/{project}/locations/{region}/{query}"
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "X-Goog-User-Project": project,
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read() or b"{}")
        items.extend(data.get(collection) or [])
        page = str(data.get("nextPageToken") or "")
        if not page:
            break
    return items


def inspect_registry_cmd(
    env: str = "all",
    region: str = "europe-west1",
    agent_filter: Optional[str] = None,
) -> int:
    """List surfaced agents, services, and MCP servers in Google Cloud Agent Registry for dev (`ssg-prj-agents-dev`) and/or prod (`ssg-prj-agents-prod`)."""
    try:
        token = _get_auth_token()
    except RuntimeError as err:
        print(f"Error obtaining Google Cloud credentials: {err}", file=sys.stderr)
        return 1

    envs = ["dev", "prod"] if env == "all" else [env]
    slug_filter = agent_filter.replace("_", "-") if agent_filter else None
    for target_env in envs:
        project = REGISTRY_PROJECTS[target_env]
        print(f"\n=== Google Cloud Agent Registry: {target_env.upper()} ({project} / {region}) ===")
        try:
            agents = _fetch_registry_collection(project, region, "agents", token)
            services = _fetch_registry_collection(project, region, "services", token)
            mcp_servers = _fetch_registry_collection(project, region, "mcpServers", token)
        except Exception as exc:
            print(f"  ERROR reading Agent Registry in {project}/{region}: {exc}")
            continue

        if slug_filter:
            agents = [a for a in agents if slug_filter in json.dumps(a) or (agent_filter or "") in json.dumps(a)]
            services = [s for s in services if slug_filter in json.dumps(s) or (agent_filter or "") in json.dumps(s)]
            mcp_servers = [m for m in mcp_servers if slug_filter in json.dumps(m) or (agent_filter or "") in json.dumps(m)]

        print(f"\n  Agents ({len(agents)}):")
        for a in agents:
            uid = str(a.get("name") or "").split("/")[-1]
            disp = a.get("displayName") or uid
            aid = a.get("agentId") or ""
            ver = a.get("version") or "-"
            print(f"    - {disp} (uid={uid}, version={ver}, agentId={aid})")

        print(f"\n  Catalog Services ({len(services)}):")
        for s in services:
            sid = str(s.get("name") or "").split("/")[-1]
            disp = s.get("displayName") or sid
            kind = "agentSpec" if s.get("agentSpec") else ("mcpServerSpec" if s.get("mcpServerSpec") else "endpoint")
            ifaces = ", ".join(f"{i.get('protocolBinding')}:{i.get('url')}" for i in (s.get("interfaces") or []))
            print(f"    - {sid} [{kind}] — {disp}" + (f" ({ifaces})" if ifaces else ""))

        print(f"\n  MCP Servers ({len(mcp_servers)}):")
        for m in mcp_servers:
            mid = str(m.get("name") or "").split("/")[-1]
            disp = m.get("displayName") or mid
            ifaces = ", ".join(f"{i.get('protocolBinding')}:{i.get('url')}" for i in (m.get("interfaces") or []))
            print(f"    - {mid} — {disp}" + (f" ({ifaces})" if ifaces else ""))
    return 0


def _moved_to_pipeline(command: str) -> int:
    print(f"`tasks.py {command}` has moved: agents are deployed, registered and verified only by the Azure DevOps "
          "pipeline sgb-dp-agents (defined in sgb-dp-pipeline-templates, pipelines/agent-delivery.yml).")
    print("Push your branch and open a pull request: the pipeline runs on it and deploys the agent you changed to dev. "
          "Or open Azure DevOps > Pipelines > sgb-dp-agents > Run pipeline.")
    return 1


def main(argv: Optional[list[str]] = None) -> int:
    first = (argv if argv is not None else sys.argv[1:])[:1]
    if first and first[0] in ("deploy", "publish", "rollback", "verify"):
        return _moved_to_pipeline(first[0])
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check-skills")
    new = sub.add_parser("new-agent")
    new.add_argument("name")
    check = sub.add_parser("check")
    target = check.add_mutually_exclusive_group(required=True)
    target.add_argument("name", nargs="?")
    target.add_argument("--all", action="store_true")
    check.add_argument("--only", choices=CHECK_STEPS, default=None, help="run only one check group")
    check.add_argument("--junit-xml", dest="junit_xml", default=None, help="write JUnit XML test results to path")
    sub.add_parser("doctor")
    sub.add_parser("catalog", help="Generate docs/agent-catalog.md")
    fs_p = sub.add_parser("fact-sheet", help="Generate an executive Agent Fact Sheet.")
    fs_target = fs_p.add_mutually_exclusive_group(required=True)
    fs_target.add_argument("name", nargs="?")
    fs_target.add_argument("--all", action="store_true")
    fs_p.add_argument("--out", dest="out", default=None, help="directory to copy fact sheets to (default: docs/handover/fact-sheets)")
    fs_p.add_argument("--lang", choices=("en", "de"), default="en", help="Language for fact sheet (default: en)")
    er_p = sub.add_parser("eval-report", help="Generate an evaluation Word report (.docx) from ADK eval results.")
    er_p.add_argument("name", help="Agent name")
    evaluate = sub.add_parser("eval")
    evaluate.add_argument("name")
    evaluate.add_argument("--full", action="store_true", help="run all eval cases including gate: false (ADR-017)")
    evaluate.add_argument("--junit-xml", dest="junit_xml", default=None, help="write JUnit XML test results to path")
    for moved in ("deploy", "publish", "rollback", "verify"):
        sub.add_parser(moved, help="moved to the sgb-dp-agents pipeline").add_argument("args", nargs="*")

    # sync-models
    sync_p = sub.add_parser(
        "sync-models",
        help="Scan Vertex AI EU models endpoint, register new models, and check upgrade eligibility.",
    )
    sync_p.add_argument(
        "--project",
        dest="project_id",
        default=None,
        help="GCP Project ID to query Vertex AI endpoints (falls back to GOOGLE_CLOUD_PROJECT env var).",
    )
    sync_p.add_argument(
        "--dry-run",
        dest="dry_run",
        action="store_true",
        default=False,
        help="Inspect local catalog state without querying remote Vertex AI endpoints.",
    )

    # bump-model
    bump_p = sub.add_parser(
        "bump-model",
        help="Promote an eligible model to active in the supported models catalog.",
    )
    bump_p.add_argument(
        "family",
        type=str,
        help="Model family ('flash' or 'pro').",
    )
    bump_p.add_argument(
        "model_id",
        type=str,
        help="Model ID to promote (e.g. 'gemini-3.9-flash').",
    )

    # inspect-registry
    reg_p = sub.add_parser(
        "inspect-registry",
        help="Inspect surfaced agents, catalog services, and MCP servers in Google Cloud Agent Registry for dev and prod.",
    )
    reg_p.add_argument(
        "--env",
        choices=("dev", "prod", "all"),
        default="all",
        help="Target environment ('dev' = ssg-prj-agents-dev, 'prod' = ssg-prj-agents-prod, or 'all').",
    )
    reg_p.add_argument(
        "--region",
        default="europe-west1",
        help="Agent Registry region (default: europe-west1).",
    )
    reg_p.add_argument(
        "--agent",
        dest="agent_filter",
        default=None,
        help="Optional agent name filter (e.g. sgb_contract_agent).",
    )

    args = parser.parse_args(argv)

    if args.command == "check-skills":
        return check_skills()
    if args.command == "new-agent":
        return new_agent(args.name)
    if args.command == "catalog":
        return subprocess.run([sys.executable, "scripts/generate_catalog.py"]).returncode
    if args.command == "doctor":
        return doctor()
    if args.command == "fact-sheet":
        return fact_sheet(args.name, args.all, out=args.out, lang=args.lang)
    if args.command == "eval-report":
        return eval_report_cmd(args.name)
    if args.command == "eval":
        os.environ.setdefault("SGB_WORKLOAD", "evaluation")
        agent_name = getattr(args, "name", None) or "agent"
        os.environ.setdefault("SGB_AGENT_NAME", f"{agent_name}_eval")
        return eval_agent(args.name, full=args.full, junit_xml=args.junit_xml)
    if args.command in ("deploy", "publish", "rollback", "verify"):
        return _moved_to_pipeline(args.command)
    if args.command == "sync-models":
        return sync_models_cmd(project_id=args.project_id, dry_run=args.dry_run)
    if args.command == "bump-model":
        return bump_model_cmd(family=args.family, model_id=args.model_id)
    if args.command == "inspect-registry":
        return inspect_registry_cmd(env=args.env, region=args.region, agent_filter=args.agent_filter)
    return (
        check_all(only=args.only, junit_xml=args.junit_xml)
        if args.all
        else check_agent(args.name, only=args.only, junit_xml=args.junit_xml)
    )


if __name__ == "__main__":
    sys.exit(main())
