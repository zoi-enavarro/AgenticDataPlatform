#!/usr/bin/env python3
"""SGB-DP Autonomous Antigravity SDK PR Review Agent (AB#55772 / AB#55774).

Executes an embedded two-axis Pull Request review inside Azure DevOps CI using
`google-antigravity==0.1.23` (`vertex=True`) and keyless WIF, then enforces the
deterministic Clarity Matrix (`CLEAR_PASS`, `AMBIGUOUS_ESCALATE_HUMAN`, `CLEAR_FAIL`).
"""

from __future__ import annotations

import argparse
import asyncio
import fnmatch
import html
import inspect
import json
import logging
import os
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Literal, Optional

try:
    from pydantic import BaseModel, Field, ValidationError

    _HAS_PYDANTIC = True
except ImportError:  # pragma: no cover - used in bare stdlib --mode preflight before wheel install
    _HAS_PYDANTIC = False

    class ValidationError(ValueError):  # type: ignore[no-redef]
        """Stdlib fallback ValidationError when pydantic is not yet installed in preflight mode."""

    def Field(default: Any = None, *, default_factory: Any = None, **_kwargs: Any) -> Any:  # type: ignore[no-redef]
        return default_factory() if default_factory is not None else default

    class BaseModel:  # type: ignore[no-redef]
        """Minimal fail-closed stdlib model fallback for `--mode preflight` / `--finalize-preflight`."""

        def __init__(self, **kwargs: Any) -> None:
            for key, value in kwargs.items():
                setattr(self, key, value)

        @classmethod
        def model_validate(cls, data: Any) -> Any:
            if isinstance(data, cls):
                return data
            if not isinstance(data, dict):
                raise ValidationError(f"{cls.__name__} expected dict, got {type(data).__name__}")
            d = dict(data)
            if cls.__name__ == "StandardsFinding":
                if d.get("category") not in ("hard_violation", "judgement_call"):
                    raise ValidationError(f"Invalid StandardsFinding.category: {d.get('category')!r}")
                if not str(d.get("rule_id") or "") or not str(d.get("file_path") or "") or not str(d.get("message") or ""):
                    raise ValidationError("StandardsFinding requires non-empty rule_id, file_path, and message")
                conf = float(d["confidence"])
                if not (0.0 <= conf <= 1.0):
                    raise ValidationError("StandardsFinding.confidence out of [0.0, 1.0]")
                d["confidence"] = conf
                d.setdefault("line_number", None)
                if d["line_number"] is not None and int(d["line_number"]) < 1:
                    raise ValidationError("StandardsFinding.line_number must be >= 1")
            elif cls.__name__ == "SpecFinding":
                if d.get("category") not in ("spec_defect", "spec_ambiguity"):
                    raise ValidationError(f"Invalid SpecFinding.category: {d.get('category')!r}")
                if not str(d.get("message") or ""):
                    raise ValidationError("SpecFinding requires non-empty message")
                conf = float(d["confidence"])
                if not (0.0 <= conf <= 1.0):
                    raise ValidationError("SpecFinding.confidence out of [0.0, 1.0]")
                d["confidence"] = conf
                d.setdefault("work_item_id", None)
                d.setdefault("file_path", None)
                d.setdefault("line_number", None)
            elif cls.__name__ == "PRReviewResult":
                if not str(d.get("summary") or ""):
                    raise ValidationError("PRReviewResult.summary must be non-empty")
                if d.get("spec_status") not in ("found_clear", "underspecified", "missing"):
                    raise ValidationError(f"Invalid PRReviewResult.spec_status: {d.get('spec_status')!r}")
                conf = float(d["overall_confidence"])
                if not (0.0 <= conf <= 1.0):
                    raise ValidationError("PRReviewResult.overall_confidence out of [0.0, 1.0]")
                d["overall_confidence"] = conf
                mod = sys.modules[cls.__module__]
                d["standards_findings"] = [
                    mod.StandardsFinding.model_validate(x) for x in d.get("standards_findings", [])
                ]
                d["spec_findings"] = [mod.SpecFinding.model_validate(x) for x in d.get("spec_findings", [])]
                d["linked_work_item_ids"] = [int(x) for x in d.get("linked_work_item_ids", [])]
                d["escalation_questions"] = [str(x) for x in d.get("escalation_questions", [])]
            return cls(**d)

        @classmethod
        def model_validate_json(cls, raw: str) -> Any:
            try:
                parsed = json.loads(raw)
            except Exception as exc:
                raise ValidationError(f"Invalid JSON for {cls.__name__}: {exc}") from exc
            return cls.model_validate(parsed)

        def model_dump(self) -> dict[str, Any]:
            out: dict[str, Any] = {}
            for key, value in self.__dict__.items():
                if isinstance(value, list):
                    out[key] = [item.model_dump() if hasattr(item, "model_dump") else item for item in value]
                else:
                    out[key] = value
            return out

_ANTIGRAVITY_IMPORT_ERROR: Optional[ImportError] = None
try:
    from google.antigravity import Agent, LocalAgentConfig
    try:
        from google.antigravity.types import BuiltinTools, CapabilitiesConfig
    except ImportError:
        from google.antigravity import BuiltinTools, CapabilitiesConfig  # type: ignore[attr-defined,no-redef]
except ImportError as _ag_exc:
    Agent = None  # type: ignore[assignment,misc]
    LocalAgentConfig = None  # type: ignore[assignment,misc]
    BuiltinTools = None  # type: ignore[assignment,misc]
    CapabilitiesConfig = None  # type: ignore[assignment,misc]
    _ANTIGRAVITY_IMPORT_ERROR = _ag_exc

try:
    from google.antigravity import hooks as ag_hooks  # type: ignore[attr-defined]
except ImportError:
    try:
        import google.antigravity.hooks as ag_hooks  # type: ignore[no-redef]
    except ImportError:
        ag_hooks = None  # type: ignore[assignment]

try:
    from google.antigravity.types import HookResult as AgHookResult
except ImportError:
    try:
        from google.antigravity.hooks.hooks import HookResult as AgHookResult  # type: ignore[no-redef]
    except ImportError:
        AgHookResult = None  # type: ignore[assignment,misc]

try:
    from google.antigravity.types import ModelAPIRetryConfig, RetryConfig
except ImportError:
    ModelAPIRetryConfig = None  # type: ignore[assignment,misc]
    RetryConfig = None  # type: ignore[assignment,misc]

CLEAR_PASS = "CLEAR_PASS"
AMBIGUOUS_ESCALATE_HUMAN = "AMBIGUOUS_ESCALATE_HUMAN"
CLEAR_FAIL = "CLEAR_FAIL"
SKIPPED_DRAFT = "SKIPPED_DRAFT"
SKIPPED_SUPERSEDED = "SKIPPED_SUPERSEDED"
SKIPPED_OFF = "SKIPPED_OFF"
SKIPPED_EMPTY_DIFF = "SKIPPED_EMPTY_DIFF"
VerdictType = Literal["CLEAR_PASS", "AMBIGUOUS_ESCALATE_HUMAN", "CLEAR_FAIL"]
PipelineReviewVerdict = Literal[
    "CLEAR_PASS",
    "AMBIGUOUS_ESCALATE_HUMAN",
    "CLEAR_FAIL",
    "SKIPPED_DRAFT",
    "SKIPPED_SUPERSEDED",
    "SKIPPED_OFF",
    "SKIPPED_EMPTY_DIFF",
]
VALID_PIPELINE_VERDICTS: frozenset[str] = frozenset(
    {
        CLEAR_PASS,
        AMBIGUOUS_ESCALATE_HUMAN,
        CLEAR_FAIL,
        SKIPPED_DRAFT,
        SKIPPED_SUPERSEDED,
        SKIPPED_OFF,
        SKIPPED_EMPTY_DIFF,
    }
)

ReviewModeType = Literal["off", "advisory", "mandatory"]
ReviewEnvironmentType = Literal["dev", "prod"]
VALID_REVIEW_MODES: tuple[str, ...] = ("off", "advisory", "mandatory")
VALID_REVIEW_ENVIRONMENTS: tuple[str, ...] = ("dev", "prod")
DEFAULT_DEV_REVIEW_MODE: ReviewModeType = "advisory"
DEFAULT_PROD_REVIEW_MODE: ReviewModeType = "mandatory"
DEFAULT_DEV_BRANCH = "develop"

EXEC_MODE_SINGLE_PASS_AI = "CONSOLIDATED_SINGLE_PASS_AI"
EXEC_MODE_DRAFT_PR = "SHORT_CIRCUIT_DRAFT_PR"
EXEC_MODE_SUPERSEDED_PR = "SHORT_CIRCUIT_SUPERSEDED_PR"
EXEC_MODE_MISSING_WORK_ITEM = "SHORT_CIRCUIT_MISSING_WORK_ITEM"
EXEC_MODE_BLANK_WORK_ITEM = "SHORT_CIRCUIT_BLANK_WORK_ITEM"
EXEC_MODE_NOISE_ONLY_DIFF = "SHORT_CIRCUIT_NOISE_ONLY_DIFF"
EXEC_MODE_GIT_DIFF_ERROR = "SHORT_CIRCUIT_GIT_DIFF_ERROR"
EXEC_MODE_POLICY_OFF = "policy_off"
EXEC_MODE_EMPTY_DIFF = "empty_diff"
ExecutionMode = Literal[
    "CONSOLIDATED_SINGLE_PASS_AI",
    "SHORT_CIRCUIT_DRAFT_PR",
    "SHORT_CIRCUIT_SUPERSEDED_PR",
    "SHORT_CIRCUIT_MISSING_WORK_ITEM",
    "SHORT_CIRCUIT_BLANK_WORK_ITEM",
    "SHORT_CIRCUIT_NOISE_ONLY_DIFF",
    "SHORT_CIRCUIT_GIT_DIFF_ERROR",
    "policy_off",
    "empty_diff",
]
VALID_EXECUTION_MODES: frozenset[str] = frozenset(
    {
        EXEC_MODE_SINGLE_PASS_AI,
        EXEC_MODE_DRAFT_PR,
        EXEC_MODE_SUPERSEDED_PR,
        EXEC_MODE_MISSING_WORK_ITEM,
        EXEC_MODE_BLANK_WORK_ITEM,
        EXEC_MODE_NOISE_ONLY_DIFF,
        EXEC_MODE_GIT_DIFF_ERROR,
        EXEC_MODE_POLICY_OFF,
        EXEC_MODE_EMPTY_DIFF,
    }
)

CONFIDENCE_THRESHOLD = 0.85
THREAD_MARKER = "<!-- antigravity-pr-review-agent -->"
LEGACY_THREAD_MARKER = "<!-- sgb-antigravity-pr-review -->"
INLINE_VIOLATION_PREFIXES = (
    "**[Blocking Issue — `",
    "**[Work Item Mismatch — `",
    "**[Hard Violation — `",
    "**[Work Item Spec Defect — `",
)
DEFAULT_ESCALATION_REVIEWER = "EXT-Naraya@sgb-trafo.de"
ESCALATION_REVIEWER_PEERS: tuple[str, ...] = (
    "EXT-Naraya@sgb-trafo.de",
    "EXT-Safi@sgb-trafo.de",
    "EXT-Navarr@sgb-trafo.de",
)
STANDARD_TARGET_REFS: frozenset[str] = frozenset({"refs/heads/main", "refs/heads/develop"})
EVAL_CONFIG_REVIEWABLE_BASENAMES: frozenset[str] = frozenset({"test_config.json", "baseline_scorecard.json"})
MAX_EVALSET_SUMMARY_LINES = 40
DEFAULT_REVIEW_MODEL = "gemini-3.5-flash"
DEFAULT_REVIEW_TIMEOUT_SECONDS = 300
DEFAULT_MAX_DIFF_CHARS = 32_000
DEFAULT_MAX_FILE_DIFF_LINES = 300
DEFAULT_MAX_TOOL_CALLS = 5
DEFAULT_API_MAX_RETRIES = 2
DEFAULT_GIT_DIFF_TOOL_MAX_CHARS = 12_000

KNOWN_REVIEWER_IDS: dict[str, str] = {
    "ext-naraya@sgb-trafo.de": "a547c1d2-d9d8-67c3-89e7-f748cf1b825b",
    "ext-navarr@sgb-trafo.de": "324eb439-2724-6084-b45d-8ae8213bfbbf",
    "extern.emerson.navarro@sgb-smit.group": "324eb439-2724-6084-b45d-8ae8213bfbbf",
    "ext-safi@sgb-trafo.de": "f65178f3-e48b-6187-aff5-273e7bd46b17",
    "extern.omar.safi@sgb-smit.group": "f65178f3-e48b-6187-aff5-273e7bd46b17",
    "ext-annau@sgb-trafo.de": "1f3d9133-adf5-6d3e-871c-6ccd1c94e4f0",
    "ext-rauser@sgb-trafo.de": "7cd6a0de-c950-6f41-a757-331eaa4361ee",
}

PROTECTED_GOVERNANCE_GLOBS: tuple[str, ...] = (
    "infra/workload_identity.tf",
    "**/infra/workload_identity.tf",
    "*/infra/workload_identity.tf",
    "infra/locals.tf",
    "**/infra/locals.tf",
    "*/infra/locals.tf",
    "docs/adrs/**",
    "docs/adrs/*",
    ".azuredevops/**",
    ".azuredevops/*",
    "azure-pipelines.yml",
    "**/azure-pipelines.yml",
    "pipelines/**",
    "pipelines/*",
    ".agents/skills/code-review/**",
    ".agents/skills/code-review/*",
    "agents/skills/code-review/**",
    "agents/skills/code-review/*",
    "agents/scripts/**",
    "agents/*.yml",
    "agents/*.yaml",
    "gcp/**",
    "mcp/*.yml",
    "mcp/*.yaml",
    "mcp/scripts/**",
    "security/**",
    "terraform/**",
)

SCRUBBED_ENV_EXACT: frozenset[str] = frozenset(
    {"SYSTEM_ACCESSTOKEN", "SYSTEM_OIDCREQUESTURI", "ADO_PAT", "AZURE_DEVOPS_EXT_PAT", "GITHUB_TOKEN"}
)
SCRUBBED_ENV_SUBSTRINGS: tuple[str, ...] = (
    "_PAT",
    "PAT_",
    "SECRET",
    "PASSWORD",
    "PRIVATE_KEY",
    "ACCESS_TOKEN",
    "ACCESSTOKEN",
    "OIDCREQUESTURI",
    "INDEX_URL",
)


class StandardsFinding(BaseModel):
    """A code review finding against repository engineering rules, ADRs, or code quality."""

    category: Literal["hard_violation", "judgement_call"]
    rule_id: str = Field(min_length=1, description="Short rule or ADR identifier, e.g. 'EU-RESIDENCY' or 'ADR-019'.")
    file_path: str = Field(min_length=1, description="Repository-relative file path.")
    line_number: Optional[int] = Field(default=None, ge=1, description="1-based line number in the modified file.")
    message: str = Field(
        min_length=1,
        description=(
            "1-2 short sentences in plain everyday English explaining what is wrong and how to fix it. "
            "Use zero jargon (no 'Fowler smell', 'Axis 1', 'hard_violation', 'diff hunk', or 'governance posture')."
        ),
    )
    confidence: float = Field(ge=0.0, le=1.0)


class SpecFinding(BaseModel):
    """A code review finding against linked Azure DevOps Work Item requirements (AB#<id>)."""

    category: Literal["spec_defect", "spec_ambiguity"]
    work_item_id: Optional[int] = Field(default=None, ge=1)
    file_path: Optional[str] = None
    line_number: Optional[int] = Field(default=None, ge=1)
    message: str = Field(
        min_length=1,
        description=(
            "1-2 short sentences in plain everyday English explaining what differs from or is unclear in the linked work item. "
            "Use zero internal schema terms or jargon."
        ),
    )
    confidence: float = Field(ge=0.0, le=1.0)


class PRReviewResult(BaseModel):
    """Structured output schema enforced via LocalAgentConfig(response_schema=PRReviewResult)."""

    summary: str = Field(
        min_length=1,
        description=(
            "2-3 short, coherent sentences in plain everyday English summarizing what changed and the review outcome. "
            "Avoid jargon (no 'two-axis', 'Axis 1/2', 'hydrated', 'found_clear', 'Fowler smell', 'diff hunk', or enum names) "
            "and do not repeat individual findings word-for-word."
        ),
    )
    spec_status: Literal["found_clear", "underspecified", "missing"]
    linked_work_item_ids: list[int] = Field(default_factory=list)
    standards_findings: list[StandardsFinding] = Field(default_factory=list)
    spec_findings: list[SpecFinding] = Field(default_factory=list)
    escalation_questions: list[str] = Field(
        default_factory=list,
        description=(
            "Short, direct questions in plain English for a human reviewer when a genuine question remains. "
            "Leave empty when there are none, and never repeat issues already listed in standards_findings or spec_findings."
        ),
    )
    overall_confidence: float = Field(ge=0.0, le=1.0)


RemediationClass = Literal[
    "POLICY_MANDATORY_HUMAN",
    "CONTRIBUTOR_REMEDIABLE",
    "TECHNICAL_EXECUTION_FAILURE",
    "BLOCKING_DEFECT",
]
TriggerCode = Literal[
    "PROTECTED_PATHS",
    "MISSING_WORK_ITEM_SPEC",
    "UNDERSPECIFIED_WORK_ITEM",
    "LOW_CONFIDENCE",
    "STANDARDS_JUDGEMENT_CALL",
    "SPEC_AMBIGUITY",
    "OPEN_ESCALATION_QUESTIONS",
    "TECHNICAL_EXECUTION_ERROR",
    "HARD_VIOLATION",
    "SPEC_DEFECT",
    "NOISE_ONLY_DIFF",
    "UNINSPECTED_EXCLUDED_FILES",
    "DIFF_TRUNCATED",
]

VALID_REMEDIATION_CLASSES: frozenset[str] = frozenset(
    {
        "POLICY_MANDATORY_HUMAN",
        "CONTRIBUTOR_REMEDIABLE",
        "TECHNICAL_EXECUTION_FAILURE",
        "BLOCKING_DEFECT",
    }
)
VALID_TRIGGER_CODES: frozenset[str] = frozenset(
    {
        "PROTECTED_PATHS",
        "MISSING_WORK_ITEM_SPEC",
        "UNDERSPECIFIED_WORK_ITEM",
        "LOW_CONFIDENCE",
        "STANDARDS_JUDGEMENT_CALL",
        "SPEC_AMBIGUITY",
        "OPEN_ESCALATION_QUESTIONS",
        "TECHNICAL_EXECUTION_ERROR",
        "HARD_VIOLATION",
        "SPEC_DEFECT",
        "NOISE_ONLY_DIFF",
        "UNINSPECTED_EXCLUDED_FILES",
        "DIFF_TRUNCATED",
    }
)
ALLOWED_AMBIGUOUS_DEV_DEPLOY_TRIGGERS: frozenset[str] = frozenset(
    {
        "STANDARDS_JUDGEMENT_CALL",
        "SPEC_AMBIGUITY",
        "OPEN_ESCALATION_QUESTIONS",
        "LOW_CONFIDENCE",
        "DIFF_TRUNCATED",
        "UNINSPECTED_EXCLUDED_FILES",
    }
)
VALID_SPEC_STATUSES: frozenset[str] = frozenset({"found_clear", "underspecified", "missing"})
MAX_REVIEW_SUMMARY_CHARS = 350

_REDACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]+"), r"\1 [REDACTED]"),
    (re.compile(r"(?i)\b(basic)\s+[A-Za-z0-9._~+/=-]+"), r"\1 [REDACTED]"),
    (re.compile(r"(?i)oauth2accesstoken:[^\s@]+@"), "oauth2accesstoken:[REDACTED]@"),
    (re.compile(r"(https?://)[^/\s:@]+:[^/\s@]+@"), r"\1[REDACTED]@"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"), "[REDACTED_JWT]"),
    (re.compile(r"\bya29\.[A-Za-z0-9._-]+\b"), "[REDACTED_TOKEN]"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{16,}\b"), "[REDACTED_TOKEN]"),
)


def _redact_sensitive_tokens(text: str) -> str:
    """Redact accidental bearer, OAuth, JWT, or URL userinfo credentials before log/comment emission."""
    if not text:
        return ""
    cleaned = str(text)
    for pattern, replacement in _REDACT_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def _sanitize_vso_single_line(text: str, max_chars: int = MAX_REVIEW_SUMMARY_CHARS) -> str:
    """Sanitize a string for safe single-line `##vso[task.setvariable ...]` emission (`<= 350` chars)."""
    redacted = _redact_sensitive_tokens(text or "")
    no_vso = re.sub(r"##vso", "", redacted, flags=re.IGNORECASE)
    no_semi = no_vso.replace(";", ",")
    no_brackets = no_semi.replace("[", "(").replace("]", ")")
    single_line = re.sub(r"[\r\n\t]+", " ", no_brackets)
    collapsed = re.sub(r" {2,}", " ", single_line).strip()
    if len(collapsed) > max_chars:
        if max_chars <= 3:
            return collapsed[:max_chars]
        return collapsed[: max_chars - 3].rstrip(" ,") + "..."
    return collapsed


@dataclass(frozen=True)
class EscalationTrigger:
    """Deterministic escalation or blocking defect trigger (`data-model.md` §1)."""

    code: TriggerCode
    remediation_class: RemediationClass
    headline: str
    items: list[str] = field(default_factory=list)
    guidance: str = ""

    def __post_init__(self) -> None:
        if self.code not in VALID_TRIGGER_CODES:
            raise ValueError(f"Invalid EscalationTrigger.code: {self.code!r}")
        if self.remediation_class not in VALID_REMEDIATION_CLASSES:
            raise ValueError(f"Invalid EscalationTrigger.remediation_class: {self.remediation_class!r}")
        normalized_headline = re.sub(r"[\r\n]+", " ", _redact_sensitive_tokens(self.headline)).strip()
        if not normalized_headline:
            raise ValueError("EscalationTrigger.headline must be non-empty")
        normalized_guidance = _redact_sensitive_tokens(self.guidance).strip()
        if not normalized_guidance:
            raise ValueError("EscalationTrigger.guidance must be non-empty")
        normalized_items = [_redact_sensitive_tokens(str(item)).strip() for item in self.items if str(item).strip()]
        object.__setattr__(self, "headline", normalized_headline)
        object.__setattr__(self, "guidance", normalized_guidance)
        object.__setattr__(self, "items", normalized_items)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "remediation_class": self.remediation_class,
            "headline": self.headline,
            "items": list(self.items),
            "guidance": self.guidance,
        }

    def model_dump(self) -> dict[str, Any]:
        return self.to_dict()


@dataclass(frozen=True)
class EscalationDiagnosticSummary:
    """Structured diagnostic summary shared across `stdout`, `ReviewSummary`, JSON output, and PR thread (`data-model.md` §2)."""

    verdict: PipelineReviewVerdict
    overall_confidence: Optional[float]
    spec_status: Literal["found_clear", "underspecified", "missing"]
    confidence_threshold: float = CONFIDENCE_THRESHOLD
    linked_work_item_ids: list[int] = field(default_factory=list)
    triggers: list[EscalationTrigger] = field(default_factory=list)
    concise_pipeline_summary: str = ""
    can_reach_clear_pass_via_edits: bool = field(init=False)

    def __post_init__(self) -> None:
        if self.verdict not in VALID_PIPELINE_VERDICTS:
            raise ValueError(f"Invalid verdict: {self.verdict!r}")
        if self.overall_confidence is not None and not (0.0 <= float(self.overall_confidence) <= 1.0):
            raise ValueError(f"overall_confidence must be in [0.0, 1.0] or None, got {self.overall_confidence!r}")
        if self.spec_status not in VALID_SPEC_STATUSES:
            raise ValueError(f"Invalid spec_status: {self.spec_status!r}")
        clean_wids = [int(w) for w in self.linked_work_item_ids]
        if any(w <= 0 for w in clean_wids):
            raise ValueError(f"linked_work_item_ids must contain positive integers, got {clean_wids!r}")
        triggerless_verdict = self.verdict in (
            CLEAR_PASS,
            SKIPPED_DRAFT,
            SKIPPED_SUPERSEDED,
            SKIPPED_OFF,
            SKIPPED_EMPTY_DIFF,
        )
        if triggerless_verdict != (len(self.triggers) == 0):
            raise ValueError(
                f"EscalationDiagnosticSummary.triggers must be empty iff verdict in "
                f"(CLEAR_PASS, SKIPPED_DRAFT, SKIPPED_SUPERSEDED, SKIPPED_OFF, SKIPPED_EMPTY_DIFF) "
                f"(verdict={self.verdict!r}, len(triggers)={len(self.triggers)})"
            )
        derived_can_reach = (not triggerless_verdict) and not any(
            t.remediation_class == "POLICY_MANDATORY_HUMAN" for t in self.triggers
        )
        sanitized_summary = _sanitize_vso_single_line(self.concise_pipeline_summary or self.verdict)
        object.__setattr__(self, "linked_work_item_ids", clean_wids)
        object.__setattr__(self, "triggers", list(self.triggers))
        object.__setattr__(self, "can_reach_clear_pass_via_edits", derived_can_reach)
        object.__setattr__(self, "concise_pipeline_summary", sanitized_summary)

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "overall_confidence": self.overall_confidence,
            "confidence_threshold": self.confidence_threshold,
            "spec_status": self.spec_status,
            "linked_work_item_ids": list(self.linked_work_item_ids),
            "can_reach_clear_pass_via_edits": self.can_reach_clear_pass_via_edits,
            "triggers": [t.to_dict() for t in self.triggers],
            "concise_pipeline_summary": self.concise_pipeline_summary,
        }


DEFAULT_LOCKFILE_NAMES: frozenset[str] = frozenset(
    {
        "uv.lock",
        "poetry.lock",
        "pipfile.lock",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "cargo.lock",
        "go.sum",
        "composer.lock",
        "gemfile.lock",
        ".terraform.lock.hcl",
    }
)
DEFAULT_EXCLUDED_NOISE_GLOBS: tuple[str, ...] = (
    "*.lock.hcl",
    "**/eval/**/*.evalset.json",
    "*.evalset.json",
    "**/tests/eval/**/*.json",
    "**/__snapshots__/**",
    "**/*.snap",
    "**/fixtures/**/*.json",
    "**/cassettes/**",
    "*.min.js",
    "*.min.css",
    "*.map",
)
DEFAULT_BINARY_AND_RENDERED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".svg",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".ico",
        ".woff",
        ".woff2",
        ".ttf",
        ".pdf",
        ".docx",
        ".xlsx",
        ".pptx",
        ".zip",
        ".gz",
        ".tgz",
        ".whl",
        ".pyc",
        ".parquet",
        ".avro",
    }
)
STATIC_VISUAL_OR_DOC_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".svg",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".ico",
        ".woff",
        ".woff2",
        ".ttf",
        ".pdf",
        ".docx",
        ".xlsx",
        ".pptx",
    }
)


@dataclass(frozen=True)
class DiffNoiseExclusionPolicy:
    """Immutable classification configuration governing omitted diff hunks (`data-model.md` §2)."""

    lockfile_names: frozenset[str] = DEFAULT_LOCKFILE_NAMES
    excluded_globs: tuple[str, ...] = DEFAULT_EXCLUDED_NOISE_GLOBS
    binary_and_rendered_extensions: frozenset[str] = DEFAULT_BINARY_AND_RENDERED_EXTENSIONS
    max_file_diff_lines: int = DEFAULT_MAX_FILE_DIFF_LINES
    max_total_diff_chars: int = DEFAULT_MAX_DIFF_CHARS

    def __post_init__(self) -> None:
        if int(self.max_file_diff_lines) < 20:
            raise ValueError(f"max_file_diff_lines must be >= 20, got {self.max_file_diff_lines!r}")
        if not (1_000 <= int(self.max_total_diff_chars) <= 40_000):
            raise ValueError(f"max_total_diff_chars must be in [1000, 40000], got {self.max_total_diff_chars!r}")
        object.__setattr__(self, "lockfile_names", frozenset(s.lower() for s in self.lockfile_names))
        object.__setattr__(self, "excluded_globs", tuple(self.excluded_globs))
        object.__setattr__(
            self,
            "binary_and_rendered_extensions",
            frozenset(s.lower() if s.startswith(".") else f".{s.lower()}" for s in self.binary_and_rendered_extensions),
        )
        object.__setattr__(self, "max_file_diff_lines", int(self.max_file_diff_lines))
        object.__setattr__(self, "max_total_diff_chars", int(self.max_total_diff_chars))


@dataclass(frozen=True)
class FilteredReviewContextPayload:
    """Bounded inspection payload prepared deterministically before AI invocation (`data-model.md` §3)."""

    changed_files: list[str]
    included_files: list[str]
    excluded_noise_files: list[str]
    truncated_files: list[str]
    filtered_diff: str
    raw_diff_chars: int
    sent_diff_chars: int
    source_diff_truncated: bool
    max_total_diff_chars: int = DEFAULT_MAX_DIFF_CHARS

    def __post_init__(self) -> None:
        changed_set = set(self.changed_files)
        included_set = set(self.included_files)
        excluded_set = set(self.excluded_noise_files)
        if not included_set.issubset(changed_set):
            raise ValueError("included_files must be a subset of changed_files")
        if not excluded_set.issubset(changed_set):
            raise ValueError("excluded_noise_files must be a subset of changed_files")
        if included_set & excluded_set:
            raise ValueError("included_files and excluded_noise_files must be disjoint")
        if any(f in excluded_set or f not in changed_set for f in self.truncated_files):
            raise ValueError("truncated_files must be non-noise changed_files")
        if int(self.raw_diff_chars) < 0:
            raise ValueError("raw_diff_chars must be >= 0")
        if len(self.filtered_diff) > int(self.max_total_diff_chars) + 256:
            raise ValueError(
                f"len(filtered_diff)={len(self.filtered_diff)} exceeds max_total_diff_chars + 256 ({self.max_total_diff_chars + 256})"
            )
        if not (0 <= int(self.sent_diff_chars) <= len(self.filtered_diff)):
            raise ValueError(
                f"sent_diff_chars={self.sent_diff_chars} must satisfy 0 <= sent_diff_chars <= len(filtered_diff) ({len(self.filtered_diff)})"
            )
        expected_truncated = len(self.truncated_files) > 0
        if bool(self.source_diff_truncated) != expected_truncated:
            raise ValueError(
                f"source_diff_truncated ({self.source_diff_truncated}) must equal len(truncated_files) > 0 ({expected_truncated})"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "changed_files": list(self.changed_files),
            "included_files": list(self.included_files),
            "excluded_noise_files": list(self.excluded_noise_files),
            "truncated_files": list(self.truncated_files),
            "filtered_diff": self.filtered_diff,
            "raw_diff_chars": int(self.raw_diff_chars),
            "sent_diff_chars": int(self.sent_diff_chars),
            "source_diff_truncated": bool(self.source_diff_truncated),
            "max_total_diff_chars": int(self.max_total_diff_chars),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FilteredReviewContextPayload:
        return cls(
            changed_files=list(data.get("changed_files", [])),
            included_files=list(data.get("included_files", [])),
            excluded_noise_files=list(data.get("excluded_noise_files", [])),
            truncated_files=list(data.get("truncated_files", [])),
            filtered_diff=str(data.get("filtered_diff", "")),
            raw_diff_chars=int(data.get("raw_diff_chars", 0)),
            sent_diff_chars=int(data.get("sent_diff_chars", 0)),
            source_diff_truncated=bool(data.get("source_diff_truncated", False)),
            max_total_diff_chars=int(data.get("max_total_diff_chars", DEFAULT_MAX_DIFF_CHARS)),
        )


@dataclass(frozen=True)
class PreFlightShortCircuitDecision:
    """Deterministic `$0` pre-AI evaluation outcome (`data-model.md` §4)."""

    should_run_ai: bool
    execution_mode: ExecutionMode
    verdict: Optional[PipelineReviewVerdict] = None
    reason: str = ""

    def __post_init__(self) -> None:
        if self.execution_mode not in VALID_EXECUTION_MODES:
            raise ValueError(f"Invalid execution_mode: {self.execution_mode!r}")
        if self.should_run_ai:
            if self.verdict is not None:
                raise ValueError("verdict must be None when should_run_ai is True")
            if self.execution_mode != EXEC_MODE_SINGLE_PASS_AI:
                raise ValueError("execution_mode must be CONSOLIDATED_SINGLE_PASS_AI when should_run_ai is True")
        else:
            if self.verdict is None or self.verdict not in VALID_PIPELINE_VERDICTS:
                raise ValueError(f"verdict must be a valid PipelineReviewVerdict when should_run_ai is False, got {self.verdict!r}")
            normalized_reason = re.sub(r"[\r\n]+", " ", _redact_sensitive_tokens(self.reason)).strip()
            if not normalized_reason:
                raise ValueError("reason must be a single-line non-empty string when should_run_ai is False")
            object.__setattr__(self, "reason", normalized_reason)

    def to_dict(self) -> dict[str, Any]:
        return {
            "should_run_ai": bool(self.should_run_ai),
            "execution_mode": self.execution_mode,
            "verdict": self.verdict,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PreFlightShortCircuitDecision:
        return cls(
            should_run_ai=bool(data["should_run_ai"]),
            execution_mode=data["execution_mode"],
            verdict=data.get("verdict"),
            reason=str(data.get("reason") or ""),
        )


def normalize_branch_name(branch: str) -> str:
    """Normalize a Git branch or ref (`refs/heads/develop`, `origin/develop`) to its bare branch name."""
    cleaned = (branch or "").strip()
    for prefix in ("refs/heads/", "refs/remotes/origin/", "origin/"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
            break
    return cleaned.strip("/")


def validate_review_mode(value: str, *, field_name: str = "review_mode") -> ReviewModeType:
    """Validate and normalize a review policy mode (`off`, `advisory`, `mandatory`) (`FR-005`, `FR-012`)."""
    normalized = (value or "").strip().lower()
    if normalized not in VALID_REVIEW_MODES:
        raise ValueError(
            f"Invalid {field_name} {value!r}: expected one of {', '.join(VALID_REVIEW_MODES)}."
        )
    return normalized  # type: ignore[return-value]


def validate_review_environment(value: str, *, field_name: str = "review_environment") -> ReviewEnvironmentType:
    """Validate and normalize a review target environment (`dev`, `prod`) (`FR-005`, `FR-012`)."""
    normalized = (value or "").strip().lower()
    if normalized not in VALID_REVIEW_ENVIRONMENTS:
        raise ValueError(
            f"Invalid {field_name} {value!r}: expected one of {', '.join(VALID_REVIEW_ENVIRONMENTS)}."
        )
    return normalized  # type: ignore[return-value]


@dataclass(frozen=True)
class EnvironmentReviewPolicy:
    """Per-repository PR review policy configured in pipeline YAML (`ADR-023` / `AB#56503`)."""

    dev_review_mode: ReviewModeType = DEFAULT_DEV_REVIEW_MODE
    prod_review_mode: ReviewModeType = DEFAULT_PROD_REVIEW_MODE
    dev_branch: str = DEFAULT_DEV_BRANCH

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "dev_review_mode",
            validate_review_mode(self.dev_review_mode, field_name="dev_review_mode"),
        )
        object.__setattr__(
            self,
            "prod_review_mode",
            validate_review_mode(self.prod_review_mode, field_name="prod_review_mode"),
        )
        norm_dev = normalize_branch_name(self.dev_branch)
        if not norm_dev:
            raise ValueError("Invalid dev_branch '': expected a non-empty branch name (for example, 'develop').")
        object.__setattr__(self, "dev_branch", norm_dev)


@dataclass(frozen=True)
class ResolvedReviewPolicy:
    """Effective runtime PR review policy resolved from target branch (`FR-005`, `FR-006`)."""

    target_branch: str
    review_environment: ReviewEnvironmentType
    review_mode: ReviewModeType
    human_override_permitted: bool

    def __post_init__(self) -> None:
        env = validate_review_environment(self.review_environment, field_name="review_environment")
        mode = validate_review_mode(self.review_mode, field_name="review_mode")
        object.__setattr__(self, "target_branch", normalize_branch_name(self.target_branch) or "main")
        object.__setattr__(self, "review_environment", env)
        object.__setattr__(self, "review_mode", mode)
        object.__setattr__(self, "human_override_permitted", bool(mode == "advisory"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_branch": self.target_branch,
            "review_environment": self.review_environment,
            "review_mode": self.review_mode,
            "human_override_permitted": self.human_override_permitted,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ResolvedReviewPolicy:
        mode = validate_review_mode(str(data.get("review_mode", "")), field_name="review_mode")
        env = validate_review_environment(str(data.get("review_environment", "")), field_name="review_environment")
        return cls(
            target_branch=str(data.get("target_branch") or "main"),
            review_environment=env,
            review_mode=mode,
            human_override_permitted=bool(mode == "advisory"),
        )


def resolve_review_policy(
    *,
    target_branch: str = "",
    base_ref: str = "origin/main",
    dev_branch: str = DEFAULT_DEV_BRANCH,
    dev_review_mode: str = DEFAULT_DEV_REVIEW_MODE,
    prod_review_mode: str = DEFAULT_PROD_REVIEW_MODE,
    review_mode_override: str = "",
    review_environment_override: str = "",
) -> ResolvedReviewPolicy:
    """Resolve `review_environment` and `review_mode` from target branch + strict enum validation (`FR-005`, `FR-012`)."""
    policy = EnvironmentReviewPolicy(
        dev_review_mode=dev_review_mode,  # type: ignore[arg-type]
        prod_review_mode=prod_review_mode,  # type: ignore[arg-type]
        dev_branch=dev_branch,
    )
    norm_target = normalize_branch_name(target_branch) or normalize_branch_name(base_ref) or "main"

    if (review_environment_override or "").strip():
        resolved_env = validate_review_environment(review_environment_override, field_name="review_environment")
    else:
        resolved_env = "dev" if norm_target == policy.dev_branch else "prod"

    if (review_mode_override or "").strip():
        resolved_mode = validate_review_mode(review_mode_override, field_name="review_mode")
    else:
        resolved_mode = policy.dev_review_mode if resolved_env == "dev" else policy.prod_review_mode

    return ResolvedReviewPolicy(
        target_branch=norm_target,
        review_environment=resolved_env,
        review_mode=resolved_mode,
        human_override_permitted=(resolved_mode == "advisory"),
    )


VALID_TOKEN_USAGE_KEYS: tuple[str, ...] = (
    "prompt_tokens",
    "output_tokens",
    "cached_tokens",
    "thinking_tokens",
    "total_tokens",
)


@dataclass(frozen=True)
class ReviewEfficiencyTelemetrySummary:
    """Per-run FinOps efficiency summary emitted to `stdout` and `--output-json` (`data-model.md` §5, `FR-012`, `SC-005`)."""

    execution_mode: ExecutionMode
    ai_invoked: bool
    subagents_spawned: int
    changed_files_total: int
    diff_included_files: int
    excluded_noise_files: int
    raw_diff_chars: int
    sent_diff_chars: int
    diff_budget_chars: int
    source_diff_truncated: bool
    tool_calls_count: int
    max_tool_calls: int
    elapsed_seconds: float
    token_usage: Optional[dict[str, Optional[int]]] = None

    def __post_init__(self) -> None:
        if self.execution_mode not in VALID_EXECUTION_MODES:
            raise ValueError(f"Invalid execution_mode: {self.execution_mode!r}")
        if int(self.subagents_spawned) != 0:
            raise ValueError(f"subagents_spawned must always be 0 (FR-005), got {self.subagents_spawned!r}")
        total = int(self.changed_files_total)
        included = int(self.diff_included_files)
        excluded = int(self.excluded_noise_files)
        if total < 0:
            raise ValueError("changed_files_total must be >= 0")
        if not (0 <= included <= total):
            raise ValueError(f"diff_included_files ({included}) must be in [0, {total}]")
        if not (0 <= excluded <= total):
            raise ValueError(f"excluded_noise_files ({excluded}) must be in [0, {total}]")
        if int(self.raw_diff_chars) < 0 or int(self.sent_diff_chars) < 0:
            raise ValueError("raw_diff_chars and sent_diff_chars must be >= 0")
        if int(self.tool_calls_count) < 0:
            raise ValueError("tool_calls_count must be >= 0")
        if not self.ai_invoked and (int(self.sent_diff_chars) != 0 or int(self.tool_calls_count) != 0):
            raise ValueError("sent_diff_chars and tool_calls_count must be 0 when ai_invoked is False")
        rounded_elapsed = round(max(0.0, float(self.elapsed_seconds)), 3)
        normalized_usage: Optional[dict[str, Optional[int]]] = None
        if self.token_usage is not None:
            normalized_usage = {
                k: (int(self.token_usage[k]) if self.token_usage.get(k) is not None else None)
                for k in VALID_TOKEN_USAGE_KEYS
            }
        object.__setattr__(self, "subagents_spawned", 0)
        object.__setattr__(self, "changed_files_total", total)
        object.__setattr__(self, "diff_included_files", included)
        object.__setattr__(self, "excluded_noise_files", excluded)
        object.__setattr__(self, "raw_diff_chars", int(self.raw_diff_chars))
        object.__setattr__(self, "sent_diff_chars", int(self.sent_diff_chars))
        object.__setattr__(self, "diff_budget_chars", int(self.diff_budget_chars))
        object.__setattr__(self, "tool_calls_count", int(self.tool_calls_count))
        object.__setattr__(self, "max_tool_calls", int(self.max_tool_calls))
        object.__setattr__(self, "elapsed_seconds", rounded_elapsed)
        object.__setattr__(self, "token_usage", normalized_usage)

    def to_dict(self) -> dict[str, Any]:
        return {
            "execution_mode": self.execution_mode,
            "ai_invoked": bool(self.ai_invoked),
            "subagents_spawned": 0,
            "changed_files_total": self.changed_files_total,
            "diff_included_files": self.diff_included_files,
            "excluded_noise_files": self.excluded_noise_files,
            "raw_diff_chars": self.raw_diff_chars,
            "sent_diff_chars": self.sent_diff_chars,
            "diff_budget_chars": self.diff_budget_chars,
            "source_diff_truncated": bool(self.source_diff_truncated),
            "tool_calls_count": self.tool_calls_count,
            "max_tool_calls": self.max_tool_calls,
            "elapsed_seconds": self.elapsed_seconds,
            "token_usage": dict(self.token_usage) if self.token_usage is not None else None,
        }


def scrub_agent_env(env: Optional[dict[str, str]] = None) -> dict[str, str]:
    """Return a copy of `env` with `SYSTEM_ACCESSTOKEN`, index credentials, and secret/PAT variables removed."""
    source = os.environ if env is None else env
    return {
        k: v
        for k, v in source.items()
        if k.upper() not in SCRUBBED_ENV_EXACT
        and not any(sub in k.upper() for sub in SCRUBBED_ENV_SUBSTRINGS)
        and "oauth2accesstoken:" not in str(v).lower()
    }


def check_stacked_target_branch_warning(target_ref_name: str) -> Optional[str]:
    """Return a `STACKED_TARGET_BRANCH` warning if `target_ref_name` targets neither `refs/heads/main` nor `refs/heads/develop` (`#18644`)."""
    cleaned = (target_ref_name or "").strip()
    if not cleaned:
        return None
    canonical = cleaned if cleaned.startswith("refs/") else f"refs/heads/{normalize_branch_name(cleaned)}"
    if canonical in STANDARD_TARGET_REFS:
        return None
    return (
        f"STACKED_TARGET_BRANCH: PR targets '{cleaned}' instead of 'refs/heads/main' or 'refs/heads/develop'. "
        "Retarget to main/develop before merging or merge stacked PRs in order."
    )


def resolve_escalation_reviewer(cli_value: str = "", env: Optional[dict[str, str]] = None) -> str:
    """Resolve the human escalation reviewer from CLI argument, environment variable, or default."""
    source_env = os.environ if env is None else env
    return (
        (cli_value or "").strip()
        or source_env.get("SGB_PR_ESCALATION_REVIEWER", "").strip()
        or DEFAULT_ESCALATION_REVIEWER
    )


def resolve_skill_dir(repo_root: Path, fallback_skill_dir: Path) -> Path:
    """Return the central `fallback_skill_dir` when present so un-bumped consumer `SKILL.md` files never shadow single-pass instructions (`FR-013`)."""
    if (fallback_skill_dir / "SKILL.md").is_file():
        return fallback_skill_dir
    repo_skill_dir = repo_root / ".agents" / "skills" / "code-review"
    if (repo_skill_dir / "SKILL.md").is_file():
        return repo_skill_dir
    raise FileNotFoundError(
        f"Neither central fallback ({fallback_skill_dir / 'SKILL.md'}) nor repo skill ({repo_skill_dir / 'SKILL.md'}) exists."
    )


def load_custom_rules(repo_root: Path, fallback_skill_dir: Optional[Path] = None, max_chars: int = 24_000) -> str:
    """Load repository-specific `.agents/skills/code-review/custom/rules.md` (with central fallback) upfront (`FR-007`, `FR-013`)."""
    candidates: list[Path] = [repo_root / ".agents" / "skills" / "code-review" / "custom" / "rules.md"]
    if fallback_skill_dir is not None:
        candidates.append(fallback_skill_dir / "custom" / "rules.md")
    for rules_path in candidates:
        if rules_path.is_file():
            text = rules_path.read_text(encoding="utf-8").strip()
            if len(text) > max_chars:
                return text[:max_chars] + "\n... [custom/rules.md truncated; use view_file for remaining rules]"
            return text
    return ""


def _match_glob_pattern(norm_lower: str, base_lower: str, pattern: str) -> bool:
    """Match normalized POSIX path against glob `pattern` with full multi-`**` directory recursion (`FR-008`)."""
    pat = pattern.strip().replace("\\", "/").lstrip("/").lower()
    if not pat:
        return False
    if "/" not in pat:
        return fnmatch.fnmatchcase(base_lower, pat) or fnmatch.fnmatchcase(norm_lower, pat)
    pat_parts: list[str] = []
    for seg in pat.split("/"):
        if not seg:
            continue
        if seg == "**" and pat_parts and pat_parts[-1] == "**":
            continue
        pat_parts.append(seg)
    path_parts = [seg for seg in norm_lower.split("/") if seg]
    if not pat_parts:
        return False
    failed: set[tuple[int, int]] = set()

    def _match(pi: int, fi: int) -> bool:
        if (pi, fi) in failed:
            return False
        if pi == len(pat_parts):
            return fi == len(path_parts)
        token = pat_parts[pi]
        if token == "**":
            if pi == len(pat_parts) - 1:
                ok = fi < len(path_parts)
            else:
                ok = _match(pi + 1, fi) or (fi < len(path_parts) and _match(pi, fi + 1))
        else:
            ok = fi < len(path_parts) and fnmatch.fnmatchcase(path_parts[fi], token) and _match(pi + 1, fi + 1)
        if not ok:
            failed.add((pi, fi))
        return ok

    return _match(0, 0)


def is_excluded_noise_file(path: str, policy: Optional[DiffNoiseExclusionPolicy] = None) -> bool:
    """Return True if `path` is a non-reviewable lockfile, evaluation/snapshot fixture, or binary/rendered artifact (`FR-008`)."""
    active = policy or DiffNoiseExclusionPolicy()
    norm = path.strip().replace("\\", "/").lstrip("/")
    if not norm:
        return False
    basename = norm.rsplit("/", 1)[-1]
    lower_base = basename.lower()
    lower_norm = norm.lower()
    if lower_base in EVAL_CONFIG_REVIEWABLE_BASENAMES:
        return False
    if lower_base in active.lockfile_names:
        return True
    if lower_norm.endswith(".tar.gz"):
        return True
    dot_idx = lower_base.rfind(".")
    if dot_idx > 0 and lower_base[dot_idx:] in active.binary_and_rendered_extensions:
        return True
    for pattern in active.excluded_globs:
        if _match_glob_pattern(lower_norm, lower_base, pattern):
            return True
    return False


def _matches_lockfile_or_excluded_glob(path: str, policy: Optional[DiffNoiseExclusionPolicy] = None) -> bool:
    """Return True when `path` matches a text-based lockfile or excluded fixture/eval/snapshot/minified glob."""
    active = policy or DiffNoiseExclusionPolicy()
    norm = path.strip().replace("\\", "/").lstrip("/")
    if not norm:
        return False
    basename = norm.rsplit("/", 1)[-1]
    lower_base = basename.lower()
    lower_norm = norm.lower()
    if lower_base in EVAL_CONFIG_REVIEWABLE_BASENAMES:
        return False
    if lower_base in active.lockfile_names:
        return True
    for pattern in active.excluded_globs:
        if _match_glob_pattern(lower_norm, lower_base, pattern):
            return True
    return False


def _is_static_visual_or_doc_asset(path: str, policy: Optional[DiffNoiseExclusionPolicy] = None) -> bool:
    """Return True for pure static visual/font/office-doc exports (`.png`, `.svg`, `.pdf`, `.docx`, etc.) not matching lockfile/eval globs."""
    norm = path.strip().replace("\\", "/").lstrip("/")
    if not norm or _matches_lockfile_or_excluded_glob(norm, policy):
        return False
    lower_base = norm.rsplit("/", 1)[-1].lower()
    if lower_base.endswith(".tar.gz"):
        return False
    dot_idx = lower_base.rfind(".")
    return dot_idx > 0 and lower_base[dot_idx:] in STATIC_VISUAL_OR_DOC_EXTENSIONS


def uninspected_review_sensitive_excluded_files(
    changed_files: list[str],
    excluded_noise_files: Optional[list[str]] = None,
    policy: Optional[DiffNoiseExclusionPolicy] = None,
) -> list[str]:
    """Return excluded files that require human sign-off (lockfiles, `.whl`/archives/binaries, `*.evalset.json`, fixtures/snapshots, minified bundles)."""
    active = policy or DiffNoiseExclusionPolicy()
    candidates: list[str] = []
    seen: set[str] = set()
    for fpath in list(excluded_noise_files or []):
        if fpath and fpath not in seen:
            seen.add(fpath)
            candidates.append(fpath)
    for fpath in changed_files:
        if fpath and fpath not in seen and is_excluded_noise_file(fpath, active):
            seen.add(fpath)
            candidates.append(fpath)
    return [fpath for fpath in candidates if not _is_static_visual_or_doc_asset(fpath, active)]


def has_uninspected_binary_package_files(
    changed_files: list[str],
    excluded_noise_files: Optional[list[str]] = None,
    policy: Optional[DiffNoiseExclusionPolicy] = None,
) -> bool:
    """Return True if any excluded file is an unreviewed binary/archive package (`.whl`, `.pyc`, `.zip`, `.gz`, `.tgz`, `.parquet`, `.avro`, or unknown binary)."""
    active = policy or DiffNoiseExclusionPolicy()
    for fpath in uninspected_review_sensitive_excluded_files(changed_files, excluded_noise_files, active):
        if not _matches_lockfile_or_excluded_glob(fpath, active):
            return True
    return False


def _is_binary_only_diff_section(sec_text: str) -> bool:
    """Return True when a per-file git diff section reports binary changes with zero text diff hunks."""
    has_binary_marker = False
    for raw_line in sec_text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("@@ ") or stripped == "@@":
            return False
        if (stripped.startswith("Binary files ") and stripped.endswith(" differ")) or stripped.startswith("GIT binary patch"):
            has_binary_marker = True
    return has_binary_marker


def is_zero_reviewable_diff(
    filtered_context: FilteredReviewContextPayload,
    *,
    git_diff_failed: bool = False,
) -> bool:
    """Return True when a PR modified >= 1 file but yielded 0 reviewable diff hunks after filtering (`FR-008`)."""
    if git_diff_failed or not filtered_context.changed_files:
        return False
    return (not filtered_context.included_files) or (not filtered_context.filtered_diff.strip())


_DIFF_FILE_HEADER_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")


def parse_git_diff_sections(raw_diff: str) -> list[tuple[str, str]]:
    """Split a unified `git diff` string into `(b_file_path, section_text)` pairs."""
    if not raw_diff:
        return []
    lines = raw_diff.splitlines(keepends=True)
    sections: list[tuple[str, list[str]]] = []
    current_path: Optional[str] = None
    current_lines: list[str] = []
    for line in lines:
        if line.startswith("diff --git "):
            if current_path is not None:
                sections.append((current_path, current_lines))
            header = line.rstrip("\r\n")
            match = _DIFF_FILE_HEADER_RE.match(header)
            if match:
                current_path = match.group(2).strip().lstrip("/")
            else:
                parts = header.split(" b/", 1)
                current_path = parts[1].strip().lstrip("/") if len(parts) == 2 else header
            current_lines = [line]
        else:
            if current_path is None:
                current_path = "__raw_diff__"
                current_lines = [line]
            else:
                current_lines.append(line)
    if current_path is not None:
        sections.append((current_path, current_lines))
    return [(p, "".join(chunk)) for p, chunk in sections]


_EVAL_ID_LINE_RE = re.compile(r'"eval_id"\s*:\s*"([^"]+)"')
_GATE_LINE_RE = re.compile(r'"gate"\s*:\s*(true|false)\b', re.IGNORECASE)
_TOOL_NAME_LINE_RE = re.compile(r'"name"\s*:\s*"([A-Za-z_][A-Za-z0-9_]*)"')
_TOOL_LIST_INLINE_RE = re.compile(r'"(?:required_tools|forbidden_tools)"\s*:\s*\[([^\]]*)\]')
_QUOTED_TOKEN_RE = re.compile(r'"([A-Za-z_][A-Za-z0-9_]*)"')


def _summarize_single_evalset_section(sec_path: str, sec_text: str) -> list[str]:
    added_cases: list[str] = []
    removed_cases: list[str] = []
    gate_false: list[str] = []
    gate_true: list[str] = []
    tools_seen: list[str] = []
    current_case = ""
    in_tool_list = False

    def _add_unique(bucket: list[str], val: str) -> None:
        if val and val not in bucket:
            bucket.append(val)

    for raw_line in sec_text.splitlines():
        if raw_line.startswith(("diff --git ", "--- ", "+++ ", "@@ ")):
            in_tool_list = False
            continue
        is_add = raw_line.startswith("+")
        is_rem = raw_line.startswith("-")
        body = raw_line[1:] if (is_add or is_rem) else raw_line

        id_match = _EVAL_ID_LINE_RE.search(body)
        if id_match:
            cid = id_match.group(1).strip()
            current_case = cid
            if is_add:
                _add_unique(added_cases, cid)
            elif is_rem:
                _add_unique(removed_cases, cid)

        if not is_add:
            if "]" in body:
                in_tool_list = False
            continue

        gate_match = _GATE_LINE_RE.search(body)
        if gate_match:
            flag = gate_match.group(1).lower()
            label = current_case or f"case@{len(gate_false) + len(gate_true) + 1}"
            if flag == "false":
                _add_unique(gate_false, label)
            else:
                _add_unique(gate_true, label)

        name_match = _TOOL_NAME_LINE_RE.search(body)
        if name_match:
            _add_unique(tools_seen, name_match.group(1))

        inline_list = _TOOL_LIST_INLINE_RE.search(body)
        if inline_list:
            for tok in _QUOTED_TOKEN_RE.findall(inline_list.group(1)):
                _add_unique(tools_seen, tok)
            in_tool_list = False
        elif '"required_tools"' in body or '"forbidden_tools"' in body:
            in_tool_list = "[" in body and "]" not in body
        elif in_tool_list:
            for tok in _QUOTED_TOKEN_RE.findall(body):
                _add_unique(tools_seen, tok)
            if "]" in body:
                in_tool_list = False

    lines = [f"- `{sec_path}`:"]
    if added_cases:
        lines.append(f"  +eval_cases ({len(added_cases)}): {', '.join(added_cases[:8])}" + (" ..." if len(added_cases) > 8 else ""))
    if removed_cases:
        lines.append(f"  -eval_cases ({len(removed_cases)}): {', '.join(removed_cases[:8])}" + (" ..." if len(removed_cases) > 8 else ""))
    if gate_false:
        lines.append(f"  gate=false ({len(gate_false)}): {', '.join(gate_false[:8])}" + (" ..." if len(gate_false) > 8 else ""))
    if gate_true:
        lines.append(f"  gate=true ({len(gate_true)}): {', '.join(gate_true[:8])}" + (" ..." if len(gate_true) > 8 else ""))
    if tools_seen:
        lines.append(f"  tools: {', '.join(tools_seen[:12])}" + (" ..." if len(tools_seen) > 12 else ""))
    if len(lines) == 1:
        lines.append("  metadata/formatting updates (no case ID, gate, or tool changes)")
    return lines


def summarize_evalset_diff(diff_text: str, *, max_lines: int = MAX_EVALSET_SUMMARY_LINES) -> str:
    """Summarize changed `*.evalset.json` diff hunks into `<= 40` compact lines (case IDs, `gate` flags, tools)."""
    if not diff_text or not diff_text.strip():
        return ""
    sections = parse_git_diff_sections(diff_text)
    eval_sections = [(p, txt) for p, txt in sections if p.lower().endswith(".evalset.json")]
    if not eval_sections and len(sections) == 1 and sections[0][0] == "__raw_diff__":
        eval_sections = [("evalset.json", sections[0][1])]
    if not eval_sections:
        return ""
    out_lines: list[str] = []
    for sec_path, sec_text in eval_sections:
        out_lines.extend(_summarize_single_evalset_section(sec_path, sec_text))
    cap = max(1, min(MAX_EVALSET_SUMMARY_LINES, int(max_lines)))
    if len(out_lines) > cap:
        if cap == 1:
            return out_lines[0]
        omitted = len(out_lines) - (cap - 1)
        out_lines = out_lines[: cap - 1] + [f"... (+{omitted} more evalset summary line(s) omitted)"]
    return "\n".join(out_lines)


def summarize_evalset_diffs(raw_diff: str, *, max_lines: int = MAX_EVALSET_SUMMARY_LINES) -> str:
    """Alias for `summarize_evalset_diff` across a multi-file raw git diff (`<= 40` lines)."""
    return summarize_evalset_diff(raw_diff, max_lines=max_lines)


def build_filtered_diff_payload(
    *,
    changed_files: list[str],
    raw_diff: str,
    policy: Optional[DiffNoiseExclusionPolicy] = None,
    infer_changed_files: bool = False,
) -> FilteredReviewContextPayload:
    """Filter non-reviewable noise files and apply `300`-line/file & `32,000`-char ceilings (`FR-008`, `FR-009`)."""
    active_policy = policy or DiffNoiseExclusionPolicy()
    sections = parse_git_diff_sections(raw_diff)
    effective_changed = list(changed_files)
    if infer_changed_files:
        for sec_path, _ in sections:
            if sec_path != "__raw_diff__" and sec_path not in effective_changed:
                effective_changed.append(sec_path)
    elif not effective_changed and sections:
        effective_changed = [sec_path for sec_path, _ in sections if sec_path != "__raw_diff__"]

    binary_section_paths = {
        sec_path
        for sec_path, sec_text in sections
        if sec_path != "__raw_diff__" and _is_binary_only_diff_section(sec_text)
    }

    included_files: list[str] = []
    excluded_noise_files: list[str] = []
    for fpath in effective_changed:
        if is_excluded_noise_file(fpath, active_policy) or fpath in binary_section_paths:
            excluded_noise_files.append(fpath)
        else:
            included_files.append(fpath)

    excluded_set = set(excluded_noise_files)
    changed_set = set(effective_changed)
    truncated_files: list[str] = []

    def _mark_truncated(path_name: str) -> None:
        target = path_name
        if target not in changed_set or target in excluded_set:
            target = included_files[0] if included_files else ""
        if target and target not in truncated_files:
            truncated_files.append(target)

    rendered_chunks: list[str] = []
    used_chars = 0
    max_total = active_policy.max_total_diff_chars
    max_lines = active_policy.max_file_diff_lines

    for sec_path, sec_text in sections:
        if sec_path != "__raw_diff__" and (
            sec_path in excluded_set or sec_path in binary_section_paths or is_excluded_noise_file(sec_path, active_policy)
        ):
            continue
        sec_lines = sec_text.splitlines(keepends=True)
        if len(sec_lines) > max_lines:
            omitted_lines = len(sec_lines) - max_lines
            sec_text = (
                "".join(sec_lines[:max_lines])
                + f"\n[... file diff truncated after {max_lines} lines ({omitted_lines} lines omitted) ...]\n"
            )
            _mark_truncated(sec_path)

        remaining = max_total - used_chars
        if remaining <= 0:
            _mark_truncated(sec_path)
            continue
        if len(sec_text) > remaining:
            marker = f"\n[... total diff budget ({max_total} chars) reached; remaining diff truncated ...]\n"
            slice_budget = max(0, remaining - len(marker))
            if slice_budget > 0:
                sec_text = sec_text[:slice_budget] + marker
            elif remaining >= len(marker):
                sec_text = marker
            else:
                sec_text = marker[: max(0, max_total + 256 - used_chars)]
            rendered_chunks.append(sec_text)
            used_chars += len(sec_text)
            _mark_truncated(sec_path)
            # Mark any subsequent non-noise sections as truncated as well
            seen_current = False
            for later_path, _ in sections:
                if later_path == sec_path:
                    seen_current = True
                    continue
                if seen_current and later_path != "__raw_diff__" and later_path not in excluded_set and not is_excluded_noise_file(later_path, active_policy):
                    _mark_truncated(later_path)
            break
        rendered_chunks.append(sec_text)
        used_chars += len(sec_text)

    filtered_diff = "".join(rendered_chunks)
    return FilteredReviewContextPayload(
        changed_files=effective_changed,
        included_files=included_files,
        excluded_noise_files=excluded_noise_files,
        truncated_files=truncated_files,
        filtered_diff=filtered_diff,
        raw_diff_chars=len(raw_diff),
        sent_diff_chars=len(filtered_diff),
        source_diff_truncated=len(truncated_files) > 0,
        max_total_diff_chars=max_total,
    )


def make_git_tools(
    repo_root: Path,
    base_ref: str,
    head_ref: str,
    *,
    budget: Optional[ToolExplorationBudget] = None,
    noise_policy: Optional[DiffNoiseExclusionPolicy] = None,
    max_output_chars: int = DEFAULT_GIT_DIFF_TOOL_MAX_CHARS,
) -> list[Callable[..., str]]:
    """Build read-only Python function tools (`git_diff`, `git_log`) for `LocalAgentConfig(tools=...)`."""
    resolved_root = repo_root.resolve()
    active_policy = noise_policy or DiffNoiseExclusionPolicy()

    def _check_budget(tool_name: str, args_dict: dict[str, Any]) -> Optional[str]:
        if budget is None or budget.hook_attached:
            return None
        decision = budget.decide({"toolCall": {"name": tool_name, "args": args_dict}})
        if getattr(decision, "allow", None) is False:
            reason = getattr(decision, "message", None) or getattr(decision, "reason", None) or "Tool call denied"
            return f"[TOOL_BUDGET_DENIED] {reason}"
        if isinstance(decision, dict) and decision.get("decision") == "deny":
            return f"[TOOL_BUDGET_DENIED] {decision.get('reason', 'Tool call denied')}"
        return None

    def _validate_relpath(file_path: str) -> str:
        cleaned = file_path.strip()
        if not cleaned:
            return ""
        if cleaned.startswith("-"):
            raise ValueError("file_path must not start with '-'")
        (resolved_root / cleaned).resolve().relative_to(resolved_root)
        return cleaned

    def git_diff(file_path: str = "") -> str:
        """Return the three-dot merge-base git diff (noise-filtered and bounded to <= 12,000 chars)."""
        safe_path = _validate_relpath(file_path)
        denied = _check_budget("git_diff", {"file_path": safe_path})
        if denied is not None:
            return denied
        if safe_path and is_excluded_noise_file(safe_path, active_policy):
            return f"[diff omitted for excluded machine-generated/binary noise file: {safe_path}]"
        cmd = ["git", "-C", str(resolved_root), "diff", "--no-renames", f"{base_ref}...{head_ref}"]
        if safe_path:
            cmd.extend(["--", safe_path])
        raw = subprocess.run(cmd, capture_output=True, text=True, check=False).stdout
        if not safe_path and raw:
            filtered = build_filtered_diff_payload(
                changed_files=[],
                raw_diff=raw,
                policy=DiffNoiseExclusionPolicy(
                    lockfile_names=active_policy.lockfile_names,
                    excluded_globs=active_policy.excluded_globs,
                    binary_and_rendered_extensions=active_policy.binary_and_rendered_extensions,
                    max_file_diff_lines=active_policy.max_file_diff_lines,
                    max_total_diff_chars=max(1_000, min(40_000, int(max_output_chars))),
                ),
                infer_changed_files=True,
            ).filtered_diff
            return filtered
        if len(raw) > max_output_chars:
            return raw[:max_output_chars] + f"\n[... git_diff tool output truncated at {max_output_chars} chars ...]"
        return raw

    def git_log(max_count: int = 10) -> str:
        """Return recent commit subjects in the PR merge-base range."""
        bounded = max(1, min(int(max_count), 50))
        denied = _check_budget("git_log", {"max_count": bounded})
        if denied is not None:
            return denied
        cmd = ["git", "-C", str(resolved_root), "log", "--oneline", f"-n{bounded}", f"{base_ref}..{head_ref}"]
        return subprocess.run(cmd, capture_output=True, text=True, check=False).stdout

    return [git_diff, git_log]


def _matches_protected_glob(path: str, protected_globs: tuple[str, ...] = PROTECTED_GOVERNANCE_GLOBS) -> bool:
    norm = path.strip().replace("\\", "/").lstrip("/")
    if not norm:
        return False
    lower_norm = norm.lower()
    lower_base = lower_norm.rsplit("/", 1)[-1]
    for pattern in protected_globs:
        if _match_glob_pattern(lower_norm, lower_base, pattern):
            return True
        if pattern.endswith("/**"):
            prefix = pattern[:-3].rstrip("/").lower()
            if lower_norm == prefix or lower_norm.startswith(prefix + "/"):
                return True
    return False


def matched_protected_paths(
    changed_files: list[str],
    protected_globs: tuple[str, ...] = PROTECTED_GOVERNANCE_GLOBS,
) -> list[str]:
    """Return changed file paths matching protected governance globs."""
    return [f for f in changed_files if _matches_protected_glob(f, protected_globs)]


def compute_deterministic_verdict(
    result: Optional[PRReviewResult],
    changed_files: list[str],
    confidence_threshold: float = CONFIDENCE_THRESHOLD,
    protected_globs: tuple[str, ...] = PROTECTED_GOVERNANCE_GLOBS,
    *,
    git_diff_failed: bool = False,
    source_diff_truncated: bool = False,
    noise_only_diff: bool = False,
    excluded_noise_files: Optional[list[str]] = None,
) -> VerdictType:
    """Enforce the Clarity Matrix deterministically in Python (`FR-008`, `FR-010`, `FR-011`)."""
    if git_diff_failed or noise_only_diff or result is None or matched_protected_paths(changed_files, protected_globs):
        return AMBIGUOUS_ESCALATE_HUMAN
    if result.spec_status in ("missing", "underspecified"):
        return AMBIGUOUS_ESCALATE_HUMAN
    has_blocking_violation = any(
        sf.category == "hard_violation" and sf.confidence >= confidence_threshold for sf in result.standards_findings
    )
    has_blocking_spec_defect = any(
        wf.category == "spec_defect" and wf.confidence >= confidence_threshold for wf in result.spec_findings
    )
    if source_diff_truncated:
        if has_blocking_violation or has_blocking_spec_defect:
            return CLEAR_FAIL
        return AMBIGUOUS_ESCALATE_HUMAN
    if result.overall_confidence < confidence_threshold:
        return AMBIGUOUS_ESCALATE_HUMAN
    if has_blocking_violation or has_blocking_spec_defect:
        return CLEAR_FAIL
    if uninspected_review_sensitive_excluded_files(changed_files, excluded_noise_files):
        return AMBIGUOUS_ESCALATE_HUMAN
    if result.standards_findings or result.spec_findings or result.escalation_questions:
        return AMBIGUOUS_ESCALATE_HUMAN
    return CLEAR_PASS


def collect_escalation_triggers(
    verdict: PipelineReviewVerdict,
    result: Optional[PRReviewResult],
    changed_files: list[str],
    protected_globs: tuple[str, ...] = PROTECTED_GOVERNANCE_GLOBS,
    confidence_threshold: float = CONFIDENCE_THRESHOLD,
    *,
    git_diff_failed: bool = False,
    execution_error: Optional[str] = None,
    noise_only_diff: bool = False,
    excluded_noise_files: Optional[list[str]] = None,
    source_diff_truncated: bool = False,
    truncated_files: Optional[list[str]] = None,
    short_circuit_spec_status: Optional[Literal["missing", "underspecified"]] = None,
    short_circuit_work_item_ids: Optional[list[int]] = None,
) -> list[EscalationTrigger]:
    """Collect every active escalation or blocking-failure trigger without short-circuiting (`FR-002`–`FR-010`, Edge Cases 1–5)."""
    if verdict in (CLEAR_PASS, SKIPPED_DRAFT, SKIPPED_SUPERSEDED, SKIPPED_OFF, SKIPPED_EMPTY_DIFF):
        return []

    triggers: list[EscalationTrigger] = []

    protected = matched_protected_paths(changed_files, protected_globs)
    if protected:
        triggers.append(
            EscalationTrigger(
                code="PROTECTED_PATHS",
                remediation_class="POLICY_MANDATORY_HUMAN",
                headline=f"Protected Files Changed ({len(protected)})",
                items=list(protected),
                guidance=(
                    "A teammate must review changes to pipeline, infrastructure, or review-rule files before merge."
                ),
            )
        )

    if noise_only_diff:
        noise_items = list(excluded_noise_files or changed_files) or [
            "All changed files are generated lockfiles, snapshots, or binary files"
        ]
        triggers.append(
            EscalationTrigger(
                code="NOISE_ONLY_DIFF",
                remediation_class="POLICY_MANDATORY_HUMAN",
                headline=f"Generated or Binary Files Only ({len(noise_items)})",
                items=noise_items,
                guidance=(
                    "Automated review skips generated and binary files. Ask a teammate to review these changes."
                ),
            )
        )
    else:
        uninspected_items = uninspected_review_sensitive_excluded_files(changed_files, excluded_noise_files)
        if uninspected_items:
            triggers.append(
                EscalationTrigger(
                    code="UNINSPECTED_EXCLUDED_FILES",
                    remediation_class="POLICY_MANDATORY_HUMAN",
                    headline=f"Files Skipped by Automated Review ({len(uninspected_items)})",
                    items=uninspected_items,
                    guidance=(
                        "Lockfiles, package archives, evaluation sets, test snapshots, and minified files are skipped "
                        "by automated review and need a teammate's check."
                    ),
                )
            )

    if short_circuit_spec_status == "missing" and result is None:
        triggers.append(
            EscalationTrigger(
                code="MISSING_WORK_ITEM_SPEC",
                remediation_class="CONTRIBUTOR_REMEDIABLE",
                headline="No Linked Work Item",
                items=["No AB#<id> work item was found in the PR links, title, description, or commits"],
                guidance=(
                    "Link an Azure DevOps work item (AB#<id>) with a clear Business Need, To Do, and "
                    "Definition of Done, then re-run."
                ),
            )
        )
    elif short_circuit_spec_status == "underspecified" and result is None:
        wi_items = [f"AB#{wid}" for wid in (short_circuit_work_item_ids or [])] or [
            "The linked work item has an empty Description and Acceptance Criteria"
        ]
        triggers.append(
            EscalationTrigger(
                code="UNDERSPECIFIED_WORK_ITEM",
                remediation_class="CONTRIBUTOR_REMEDIABLE",
                headline="Work Item Needs More Detail",
                items=wi_items,
                guidance=(
                    "Fill in the Business Need, To Do, and Definition of Done (or Acceptance Criteria) "
                    "on the linked work item, then re-run."
                ),
            )
        )

    is_intentional_short_circuit = noise_only_diff or (short_circuit_spec_status in ("missing", "underspecified"))
    if git_diff_failed or execution_error or (result is None and not is_intentional_short_circuit):
        err_item = _redact_sensitive_tokens(
            execution_error
            or (
                "Could not compute the git diff against the target branch"
                if git_diff_failed
                else "The automated review service did not return a valid result"
            )
        )
        triggers.append(
            EscalationTrigger(
                code="TECHNICAL_EXECUTION_ERROR",
                remediation_class="TECHNICAL_EXECUTION_FAILURE",
                headline="Automated Review Could Not Complete",
                items=[err_item],
                guidance=(
                    "Re-run the pipeline if this was a temporary glitch, or check the pr_review step logs."
                ),
            )
        )

    if source_diff_truncated:
        trunc_items = list(truncated_files or []) or [
            "Changes exceeded the 300-line per-file or 32,000-character review limit"
        ]
        triggers.append(
            EscalationTrigger(
                code="DIFF_TRUNCATED",
                remediation_class="CONTRIBUTOR_REMEDIABLE",
                headline=f"Large Change Partially Reviewed ({len(trunc_items)})",
                items=trunc_items,
                guidance=(
                    "Some files exceeded the 300-line per-file or 32,000-character review limit. "
                    "Split into smaller pull requests or ask a teammate to review."
                ),
            )
        )

    if result is not None:
        if result.spec_status == "missing":
            wi_items = [f"AB#{wid}" for wid in result.linked_work_item_ids] or [
                "No AB#<id> work item was found in the PR links, title, description, or commits"
            ]
            triggers.append(
                EscalationTrigger(
                    code="MISSING_WORK_ITEM_SPEC",
                    remediation_class="CONTRIBUTOR_REMEDIABLE",
                    headline="No Linked Work Item",
                    items=wi_items,
                    guidance=(
                        "Link an Azure DevOps work item (AB#<id>) with a clear Business Need, To Do, and "
                        "Definition of Done, then re-run."
                    ),
                )
            )
        elif result.spec_status == "underspecified":
            wi_items = [f"AB#{wid}" for wid in result.linked_work_item_ids] or [
                "The linked work item is missing clear requirements or acceptance criteria"
            ]
            triggers.append(
                EscalationTrigger(
                    code="UNDERSPECIFIED_WORK_ITEM",
                    remediation_class="CONTRIBUTOR_REMEDIABLE",
                    headline="Work Item Needs More Detail",
                    items=wi_items,
                    guidance=(
                        "Fill in the Business Need, To Do, and Definition of Done (or Acceptance Criteria) "
                        "on the linked work item so all changes are covered."
                    ),
                )
            )

        if result.overall_confidence < confidence_threshold:
            conf_pct = int(round(result.overall_confidence * 100))
            thresh_pct = int(round(confidence_threshold * 100))
            triggers.append(
                EscalationTrigger(
                    code="LOW_CONFIDENCE",
                    remediation_class="CONTRIBUTOR_REMEDIABLE",
                    headline=f"Low Review Confidence ({conf_pct}% < {thresh_pct}%)",
                    items=[
                        f"Review confidence was {conf_pct}%, below the {thresh_pct}% threshold needed for automatic approval"
                    ],
                    guidance=(
                        "Clarify the open questions below or add missing detail to the linked work item."
                    ),
                )
            )

        blocking_std = [
            sf for sf in result.standards_findings if sf.category == "hard_violation" and sf.confidence >= confidence_threshold
        ]
        if blocking_std:
            triggers.append(
                EscalationTrigger(
                    code="HARD_VIOLATION",
                    remediation_class="BLOCKING_DEFECT",
                    headline=f"Blocking Rule Issues ({len(blocking_std)})",
                    items=[
                        f"`{sf.file_path}:{sf.line_number or 1}` (`{_redact_sensitive_tokens(sf.rule_id)}`): "
                        f"{_redact_sensitive_tokens(sf.message)}"
                        for sf in blocking_std
                    ],
                    guidance="Fix every blocking issue listed above and push a new commit.",
                )
            )

        blocking_spec = [
            wf for wf in result.spec_findings if wf.category == "spec_defect" and wf.confidence >= confidence_threshold
        ]
        if blocking_spec:
            triggers.append(
                EscalationTrigger(
                    code="SPEC_DEFECT",
                    remediation_class="BLOCKING_DEFECT",
                    headline=f"Work Item Mismatches ({len(blocking_spec)})",
                    items=[
                        f"{f'`{wf.file_path}:{wf.line_number or 1}` ' if wf.file_path else ''}"
                        f"(`{f'AB#{wf.work_item_id}' if wf.work_item_id else 'Work item'}`): "
                        f"{_redact_sensitive_tokens(wf.message)}"
                        for wf in blocking_spec
                    ],
                    guidance=(
                        "Update the code to match the linked work item (or update the agreed ticket scope) "
                        "and push a new commit."
                    ),
                )
            )

        ambiguous_std = [
            sf
            for sf in result.standards_findings
            if not (sf.category == "hard_violation" and sf.confidence >= confidence_threshold)
        ]
        if ambiguous_std:
            triggers.append(
                EscalationTrigger(
                    code="STANDARDS_JUDGEMENT_CALL",
                    remediation_class="CONTRIBUTOR_REMEDIABLE",
                    headline=f"Code & Design Suggestions ({len(ambiguous_std)})",
                    items=[
                        f"`{sf.file_path}:{sf.line_number or 1}` (`{_redact_sensitive_tokens(sf.rule_id)}`): "
                        f"{_redact_sensitive_tokens(sf.message)}"
                        for sf in ambiguous_std
                    ],
                    guidance=(
                        "Address these suggestions in code, or note in the work item why the current approach is intentional."
                    ),
                )
            )

        ambiguous_spec = [
            wf
            for wf in result.spec_findings
            if not (wf.category == "spec_defect" and wf.confidence >= confidence_threshold)
        ]
        if ambiguous_spec:
            triggers.append(
                EscalationTrigger(
                    code="SPEC_AMBIGUITY",
                    remediation_class="CONTRIBUTOR_REMEDIABLE",
                    headline=f"Unclear Work Item Details ({len(ambiguous_spec)})",
                    items=[
                        f"{f'`{wf.file_path}:{wf.line_number or 1}` ' if wf.file_path else ''}"
                        f"(`{f'AB#{wf.work_item_id}' if wf.work_item_id else 'Work item'}`): "
                        f"{_redact_sensitive_tokens(wf.message)}"
                        for wf in ambiguous_spec
                    ],
                    guidance=(
                        "Clarify the expected behavior in the linked work item or adjust the code so both match."
                    ),
                )
            )

        if result.escalation_questions:
            triggers.append(
                EscalationTrigger(
                    code="OPEN_ESCALATION_QUESTIONS",
                    remediation_class="CONTRIBUTOR_REMEDIABLE",
                    headline=f"Questions for Reviewer ({len(result.escalation_questions)})",
                    items=[_redact_sensitive_tokens(q) for q in result.escalation_questions],
                    guidance="Answer these questions in the PR or work item, or address them in the code.",
                )
            )

    if not triggers:
        triggers.append(
            EscalationTrigger(
                code="TECHNICAL_EXECUTION_ERROR",
                remediation_class="TECHNICAL_EXECUTION_FAILURE",
                headline="Automated Review Needs a Teammate's Check",
                items=["No specific findings were recorded; check the pr_review step logs for details"],
                guidance="Re-run the pipeline or ask a teammate to review this pull request.",
            )
        )

    return triggers


def format_escalation_brief(
    verdict: PipelineReviewVerdict,
    triggers: list[EscalationTrigger],
    result: Optional[PRReviewResult] = None,
    max_chars: int = MAX_REVIEW_SUMMARY_CHARS,
    *,
    short_circuit_reason: str = "",
) -> str:
    """Build a single-line plain-English summary (`<= 350` chars) for `ReviewSummary` and `ManualValidation@1` (`FR-006`)."""
    if verdict == CLEAR_PASS:
        conf = f"{int(round(result.overall_confidence * 100))}%" if result else "n/a"
        wi = (
            ", ".join(f"AB#{wid}" for wid in result.linked_work_item_ids)
            if (result and result.linked_work_item_ids)
            else "none"
        )
        return _sanitize_vso_single_line(
            f"Approved ({conf} confidence, work items: {wi}). All automated checks passed.",
            max_chars=max_chars,
        )
    if verdict == SKIPPED_DRAFT:
        detail = short_circuit_reason or "Pull request is in draft mode, so automated review and dev deploy were skipped."
        return _sanitize_vso_single_line(f"Skipped (draft PR): {detail}", max_chars=max_chars)
    if verdict == SKIPPED_SUPERSEDED:
        detail = short_circuit_reason or "Pull request was updated with a newer commit or closed, so automated review was skipped."
        return _sanitize_vso_single_line(f"Skipped (superseded): {detail}", max_chars=max_chars)
    if verdict == SKIPPED_OFF:
        detail = short_circuit_reason or "Automated review is set to 'off' for this target environment."
        return _sanitize_vso_single_line(f"Skipped (review off): {detail}", max_chars=max_chars)
    if verdict == SKIPPED_EMPTY_DIFF:
        detail = short_circuit_reason or "Pull request has zero changed files compared to its target branch."
        return _sanitize_vso_single_line(f"Skipped (empty diff): {detail}", max_chars=max_chars)

    parts: list[str] = []
    for trig in triggers:
        if trig.code == "PROTECTED_PATHS":
            preview = ", ".join(trig.items[:2]) + (f" +{len(trig.items) - 2} more" if len(trig.items) > 2 else "")
            parts.append(f"protected files changed ({preview})")
        elif trig.code == "NOISE_ONLY_DIFF":
            preview = ", ".join(trig.items[:2]) + (f" +{len(trig.items) - 2} more" if len(trig.items) > 2 else "")
            parts.append(f"generated or binary files only ({preview})")
        elif trig.code == "UNINSPECTED_EXCLUDED_FILES":
            preview = ", ".join(trig.items[:2]) + (f" +{len(trig.items) - 2} more" if len(trig.items) > 2 else "")
            parts.append(f"files skipped by automated review ({preview})")
        elif trig.code == "DIFF_TRUNCATED":
            preview = ", ".join(trig.items[:2]) + (f" +{len(trig.items) - 2} more" if len(trig.items) > 2 else "")
            parts.append(f"large change partially reviewed ({preview})")
        elif trig.code == "MISSING_WORK_ITEM_SPEC":
            parts.append("no linked work item")
        elif trig.code == "UNDERSPECIFIED_WORK_ITEM":
            preview = ", ".join(trig.items[:2])
            parts.append(f"work item needs more detail ({preview})")
        elif trig.code == "LOW_CONFIDENCE":
            conf = f"{int(round(result.overall_confidence * 100))}%" if result else "low"
            thresh = f"{int(round(CONFIDENCE_THRESHOLD * 100))}%"
            parts.append(f"low confidence ({conf} < {thresh})")
        elif trig.code == "STANDARDS_JUDGEMENT_CALL":
            parts.append(f"{len(trig.items)} code/design suggestion(s)")
        elif trig.code == "SPEC_AMBIGUITY":
            parts.append(f"{len(trig.items)} unclear work item detail(s)")
        elif trig.code == "OPEN_ESCALATION_QUESTIONS":
            parts.append(f"{len(trig.items)} question(s) for reviewer")
        elif trig.code == "TECHNICAL_EXECUTION_ERROR":
            first_err = trig.items[0][:80] if trig.items else "review error"
            parts.append(f"review could not complete ({first_err})")
        elif trig.code == "HARD_VIOLATION":
            parts.append(f"{len(trig.items)} blocking rule issue(s)")
        elif trig.code == "SPEC_DEFECT":
            parts.append(f"{len(trig.items)} work item mismatch(es)")
        else:
            parts.append(trig.headline)

    prefix = "Needs human review: " if verdict == AMBIGUOUS_ESCALATE_HUMAN else "Changes requested: "
    has_policy_lock = any(t.remediation_class == "POLICY_MANDATORY_HUMAN" for t in triggers)
    suffix = " Teammate review is required." if (verdict == AMBIGUOUS_ESCALATE_HUMAN and has_policy_lock) else ""
    raw = prefix + ", ".join(parts) + "." + suffix
    return _sanitize_vso_single_line(raw, max_chars=max_chars)


def build_diagnostic_summary(
    verdict: PipelineReviewVerdict,
    result: Optional[PRReviewResult],
    changed_files: list[str],
    protected_globs: tuple[str, ...] = PROTECTED_GOVERNANCE_GLOBS,
    confidence_threshold: float = CONFIDENCE_THRESHOLD,
    *,
    git_diff_failed: bool = False,
    execution_error: Optional[str] = None,
    noise_only_diff: bool = False,
    excluded_noise_files: Optional[list[str]] = None,
    source_diff_truncated: bool = False,
    truncated_files: Optional[list[str]] = None,
    short_circuit_spec_status: Optional[Literal["missing", "underspecified"]] = None,
    short_circuit_work_item_ids: Optional[list[int]] = None,
    short_circuit_reason: str = "",
) -> EscalationDiagnosticSummary:
    """Construct the canonical `EscalationDiagnosticSummary` used by console logs, JSON report, VSO outputs, and PR comments."""
    triggers = collect_escalation_triggers(
        verdict,
        result,
        changed_files=changed_files,
        protected_globs=protected_globs,
        confidence_threshold=confidence_threshold,
        git_diff_failed=git_diff_failed,
        execution_error=execution_error,
        noise_only_diff=noise_only_diff,
        excluded_noise_files=excluded_noise_files,
        source_diff_truncated=source_diff_truncated,
        truncated_files=truncated_files,
        short_circuit_spec_status=short_circuit_spec_status,
        short_circuit_work_item_ids=short_circuit_work_item_ids,
    )
    brief = format_escalation_brief(verdict, triggers, result=result, short_circuit_reason=short_circuit_reason)
    if result is not None:
        linked_ids = [wid for wid in result.linked_work_item_ids if wid > 0]
        resolved_spec_status: Literal["found_clear", "underspecified", "missing"] = result.spec_status
    else:
        linked_ids = [wid for wid in (short_circuit_work_item_ids or []) if wid > 0]
        if short_circuit_spec_status in ("missing", "underspecified"):
            resolved_spec_status = short_circuit_spec_status
        elif linked_ids:
            resolved_spec_status = "found_clear"
        else:
            resolved_spec_status = "missing"
    return EscalationDiagnosticSummary(
        verdict=verdict,
        overall_confidence=result.overall_confidence if result is not None else None,
        confidence_threshold=confidence_threshold,
        spec_status=resolved_spec_status,
        linked_work_item_ids=linked_ids,
        triggers=triggers,
        concise_pipeline_summary=brief,
    )


def _format_verdict_title(verdict: PipelineReviewVerdict) -> str:
    """Return a concise plain-English verdict heading."""
    return {
        CLEAR_PASS: "Approved",
        AMBIGUOUS_ESCALATE_HUMAN: "Needs Human Review",
        CLEAR_FAIL: "Changes Requested",
        SKIPPED_DRAFT: "Skipped (Draft PR)",
        SKIPPED_SUPERSEDED: "Skipped (Newer Commit Available)",
        SKIPPED_OFF: "Skipped (Review Off)",
        SKIPPED_EMPTY_DIFF: "Skipped (Empty Diff)",
    }.get(verdict, verdict)


def _format_work_item_line(diag: EscalationDiagnosticSummary) -> str:
    """Return a concise plain-English work item status line without internal enum literals."""
    wi_str = ", ".join(f"AB#{wid}" for wid in diag.linked_work_item_ids)
    status_label = {
        "found_clear": "clear",
        "underspecified": "needs more detail",
        "missing": "missing",
    }[diag.spec_status]
    if wi_str:
        return f"{wi_str} ({status_label})"
    return "None linked"


def _format_confidence_line(overall_confidence: Optional[float], threshold: float) -> str:
    """Return a percentage confidence line in plain English."""
    thresh_pct = int(round(threshold * 100))
    if overall_confidence is None:
        return "Not run"
    conf_pct = int(round(overall_confidence * 100))
    if overall_confidence < threshold:
        return f"{conf_pct}% ({thresh_pct}% needed for auto-approval)"
    return f"{conf_pct}%"


def _describe_clear_pass_path(
    diag: EscalationDiagnosticSummary,
    *,
    review_environment: Optional[ReviewEnvironmentType] = None,
    review_mode: Optional[ReviewModeType] = None,
) -> str:
    """Return plain-English next-step guidance distinguishing mandatory teammate review from author fixes (`SC-002`)."""
    if diag.verdict == CLEAR_PASS:
        return "None — all automated checks passed."
    if diag.verdict == SKIPPED_DRAFT:
        return "Mark the pull request Ready for Review to run automated review."
    if diag.verdict == SKIPPED_SUPERSEDED:
        return "None — a newer commit or closed pull request replaced this run."
    if diag.verdict == SKIPPED_OFF:
        return "None — automated PR review is set to 'off' for this target environment."
    if diag.verdict == SKIPPED_EMPTY_DIFF:
        return "None — no changed files relative to the target branch."
    has_protected_policy = any(t.code == "PROTECTED_PATHS" for t in diag.triggers)
    has_noise_policy = any(t.code == "NOISE_ONLY_DIFF" for t in diag.triggers)
    has_excluded_artifacts_policy = any(t.code == "UNINSPECTED_EXCLUDED_FILES" for t in diag.triggers)
    has_policy = any(t.remediation_class == "POLICY_MANDATORY_HUMAN" for t in diag.triggers)
    has_remediable_or_defect = any(
        t.remediation_class in ("CONTRIBUTOR_REMEDIABLE", "BLOCKING_DEFECT") for t in diag.triggers
    )
    if has_policy:
        if has_protected_policy:
            if has_remediable_or_defect:
                return "Ask a teammate to review the protected files, and address the items below."
            return "Ask a teammate to review the protected files below."
        if has_noise_policy:
            if has_remediable_or_defect:
                return "Ask a teammate to review the generated or binary files, and address the items below."
            return "Ask a teammate to review the generated or binary files below."
        if has_excluded_artifacts_policy:
            if has_remediable_or_defect:
                return "Ask a teammate to check the skipped files, and address the items below."
            return "Ask a teammate to check the skipped files below."
    if all(t.remediation_class == "TECHNICAL_EXECUTION_FAILURE" for t in diag.triggers):
        return "Re-run the pipeline if this was a temporary glitch, or check the pr_review step logs."
    if diag.verdict == CLEAR_FAIL:
        if review_mode == "advisory":
            env_label = review_environment or "dev"
            return (
                f"Fix the issues below, or — if the team agrees on a temporary exception in `{env_label}` — "
                f"resolve the PR comment thread with a short one-line reason and approve the PR."
            )
        return "Fix the blocking issues below and push a new commit."
    return "Address the items below and push a new commit, or ask a teammate to review."


def can_allow_ambiguous_dev_deploy(
    diag: EscalationDiagnosticSummary,
    result: Optional[PRReviewResult],
    *,
    changed_files: list[str],
    excluded_noise_files: Optional[list[str]] = None,
    git_diff_failed: bool = False,
    execution_error: Optional[str] = None,
) -> bool:
    """Return True iff `approve_ambiguous_dev_deploy` may offer optional `dev` deployment (`AB#56256`).

    Restricted strictly to completed AI reviews with clear linked work items (`spec_status == "found_clear"`),
    zero technical failures, zero protected governance paths, zero blocking defects, and zero uninspected
    binary/archive packages (`.whl`, `.pyc`, `.zip`, `.gz`, `.tgz`, `.parquet`, `.avro`, or unknown binaries).
    """
    if diag.verdict != AMBIGUOUS_ESCALATE_HUMAN or result is None:
        return False
    if git_diff_failed or execution_error:
        return False
    if diag.spec_status != "found_clear" or not diag.triggers:
        return False
    if any(t.code not in ALLOWED_AMBIGUOUS_DEV_DEPLOY_TRIGGERS for t in diag.triggers):
        return False
    if has_uninspected_binary_package_files(changed_files, excluded_noise_files):
        return False
    return True


def compute_needs_human_dev_deploy_confirm(
    *,
    verdict: PipelineReviewVerdict,
    review_environment: ReviewEnvironmentType,
    review_mode: ReviewModeType,
    allow_ambiguous_dev_deploy: bool,
    git_diff_failed: bool = False,
    execution_error: Optional[str] = None,
) -> bool:
    """Return True iff Stage 2 should pause for human preview-deploy confirmation on a `dev` PR (`FR-003`, `SC-006`).

    True ONLY when `review_environment == "dev"`, no git-diff or SDK execution failure occurred, and either:
    - `verdict == AMBIGUOUS_ESCALATE_HUMAN` with `allow_ambiguous_dev_deploy == True`, OR
    - `review_mode == "advisory"` with `verdict == CLEAR_FAIL`.
    """
    if review_environment != "dev":
        return False
    if git_diff_failed or execution_error:
        return False
    if verdict == AMBIGUOUS_ESCALATE_HUMAN and allow_ambiguous_dev_deploy:
        return True
    if review_mode == "advisory" and verdict == CLEAR_FAIL:
        return True
    return False


def format_console_diagnostics(
    diag: EscalationDiagnosticSummary,
    result: Optional[PRReviewResult] = None,
    execution_error: Optional[str] = None,
    *,
    short_circuit_reason: str = "",
    review_environment: Optional[ReviewEnvironmentType] = None,
    review_mode: Optional[ReviewModeType] = None,
    stacked_target_warning: Optional[str] = None,
) -> str:
    """Render the `ANTIGRAVITY PR REVIEW DIAGNOSTICS` report to `stdout` (`FR-001`–`FR-004`, Contract §2.2)."""
    sep = "=" * 80
    conf_str = _format_confidence_line(diag.overall_confidence, diag.confidence_threshold)
    wi_str = _format_work_item_line(diag)
    if result is not None:
        summary_text = _redact_sensitive_tokens(result.summary)
    elif short_circuit_reason:
        summary_text = _redact_sensitive_tokens(short_circuit_reason)
    elif execution_error:
        summary_text = (
            f"Automated review could not complete ({_redact_sensitive_tokens(execution_error)}). "
            f"A teammate should review this pull request."
        )
    else:
        summary_text = "Automated review did not return a valid result. A teammate should review this pull request."

    lines = [
        sep,
        "ANTIGRAVITY PR REVIEW DIAGNOSTICS",
        sep,
        f"Result             : {_format_verdict_title(diag.verdict)} ({diag.verdict})",
    ]
    if review_environment and review_mode:
        lines.append(f"Review Policy      : {review_environment} — {review_mode.capitalize()} Mode")
    if stacked_target_warning:
        lines.append(f"Warning            : {stacked_target_warning}")
    lines.extend(
        [
            f"Work Item          : {wi_str}",
            f"Confidence         : {conf_str}",
            f"Next Step          : {_describe_clear_pass_path(diag, review_environment=review_environment, review_mode=review_mode)}",
            "",
            "Summary:",
            f"  {summary_text}",
        ]
    )

    if diag.triggers:
        lines.extend(["", f"Items to Address ({len(diag.triggers)}):"])
        for idx, trig in enumerate(diag.triggers, start=1):
            lines.append(f"  [{idx}] {trig.headline}")
            for item in trig.items:
                lines.append(f"      - {item}")
            lines.append(f"      -> {trig.guidance}")
            if idx < len(diag.triggers):
                lines.append("")

    lines.append(sep)
    return "\n".join(lines)


def format_efficiency_telemetry(
    telemetry: ReviewEfficiencyTelemetrySummary,
    *,
    timeout_seconds: float = DEFAULT_REVIEW_TIMEOUT_SECONDS,
) -> str:
    """Render the mandatory `ANTIGRAVITY PR REVIEW EFFICIENCY TELEMETRY` block (`FR-012`, `SC-005`, Contract §2.2)."""
    sep = "-" * 80
    if not telemetry.ai_invoked:
        usage_line = "n/a ($0 pre-flight short-circuit)"
    elif telemetry.token_usage is not None:
        u = telemetry.token_usage
        parts = [
            f"prompt={u['prompt_tokens']:,}" if u.get("prompt_tokens") is not None else "prompt=n/a",
            f"output={u['output_tokens']:,}" if u.get("output_tokens") is not None else "output=n/a",
            f"cached={u['cached_tokens'] or 0:,}",
        ]
        if u.get("thinking_tokens") is not None:
            parts.append(f"thinking={u['thinking_tokens']:,}")
        parts.append(f"total={u['total_tokens']:,}" if u.get("total_tokens") is not None else "total=n/a")
        usage_line = " | ".join(parts)
    else:
        usage_line = "unavailable from SDK metadata"

    timeout_str = f"{int(timeout_seconds)}s" if float(timeout_seconds).is_integer() else f"{timeout_seconds:.2f}s"
    lines = [
        sep,
        "ANTIGRAVITY PR REVIEW EFFICIENCY TELEMETRY",
        sep,
        f"Execution Mode     : {telemetry.execution_mode}",
        f"AI Model Invoked   : {str(telemetry.ai_invoked).lower()} (subagents_spawned={telemetry.subagents_spawned})",
        (
            f"Files (Changed)    : {telemetry.changed_files_total} total | "
            f"{telemetry.diff_included_files} included in diff | "
            f"{telemetry.excluded_noise_files} noise-excluded"
        ),
        (
            f"Diff Payload       : {telemetry.sent_diff_chars:,} sent chars / {telemetry.diff_budget_chars:,} budget "
            f"(raw: {telemetry.raw_diff_chars:,} chars | truncated: {str(telemetry.source_diff_truncated).lower()})"
        ),
        f"Exploration Bounds : {telemetry.tool_calls_count} / {telemetry.max_tool_calls} read-only tool calls",
        f"Elapsed Duration   : {telemetry.elapsed_seconds:.3f}s (timeout budget: {timeout_str})",
        f"Token Usage        : {usage_line}",
        sep,
    ]
    return "\n".join(lines)


def format_summary_markdown(
    verdict: VerdictType,
    result: Optional[PRReviewResult],
    protected_paths: Optional[list[str]] = None,
    execution_error: Optional[str] = None,
    *,
    changed_files: Optional[list[str]] = None,
    git_diff_failed: bool = False,
    confidence_threshold: float = CONFIDENCE_THRESHOLD,
    noise_only_diff: bool = False,
    excluded_noise_files: Optional[list[str]] = None,
    source_diff_truncated: bool = False,
    truncated_files: Optional[list[str]] = None,
    short_circuit_spec_status: Optional[Literal["missing", "underspecified"]] = None,
    short_circuit_work_item_ids: Optional[list[int]] = None,
    short_circuit_reason: str = "",
    review_environment: Optional[ReviewEnvironmentType] = None,
    review_mode: Optional[ReviewModeType] = None,
    stacked_target_warning: Optional[str] = None,
) -> str:
    """Render the PR summary thread Markdown from the same trigger diagnostics printed to `stdout` (`FR-005`, `FR-013`)."""
    effective_changed = list(changed_files) if changed_files is not None else list(protected_paths or [])
    matched_prot = list(protected_paths) if protected_paths is not None else matched_protected_paths(effective_changed)
    for prot_path in matched_prot:
        if prot_path not in effective_changed:
            effective_changed.append(prot_path)

    diag = build_diagnostic_summary(
        verdict,
        result,
        changed_files=effective_changed,
        confidence_threshold=confidence_threshold,
        git_diff_failed=git_diff_failed,
        execution_error=execution_error,
        noise_only_diff=noise_only_diff,
        excluded_noise_files=excluded_noise_files,
        source_diff_truncated=source_diff_truncated,
        truncated_files=truncated_files,
        short_circuit_spec_status=short_circuit_spec_status,
        short_circuit_work_item_ids=short_circuit_work_item_ids,
        short_circuit_reason=short_circuit_reason,
    )

    _FILE_LIST_TRIGGER_CODES = frozenset(
        {"PROTECTED_PATHS", "NOISE_ONLY_DIFF", "UNINSPECTED_EXCLUDED_FILES", "DIFF_TRUNCATED"}
    )
    if result:
        summary_text = _redact_sensitive_tokens(result.summary)
    elif short_circuit_reason:
        summary_text = _redact_sensitive_tokens(short_circuit_reason)
    elif execution_error:
        summary_text = (
            f"Automated review could not complete (`{_redact_sensitive_tokens(execution_error)}`). "
            f"A teammate should review this pull request."
        )
    else:
        summary_text = "Automated review did not return a valid result. A teammate should review this pull request."

    heading = f"### PR Review: {_format_verdict_title(verdict)}"
    if review_environment and review_mode:
        heading = f"{heading} (`{review_environment}` — {review_mode.capitalize()} Mode)"

    lines = [
        THREAD_MARKER,
        heading,
        "",
    ]
    if review_mode == "advisory" and verdict == CLEAR_FAIL:
        env_label = review_environment or "dev"
        lines.extend(
            [
                (
                    f"> **Advisory mode (`{env_label}`):** This review did not fail the PR build. "
                    "If the team agrees to proceed with a temporary exception, resolve this comment thread "
                    "with a short one-line reason and approve the PR."
                ),
                "",
            ]
        )
    if stacked_target_warning:
        lines.extend([f"> **Warning (`STACKED_TARGET_BRANCH`):** {_redact_sensitive_tokens(stacked_target_warning)}", ""])
    lines.extend(
        [
            summary_text,
            "",
            f"- **Work item**: {_format_work_item_line(diag)}",
        ]
    )
    if diag.overall_confidence is not None:
        lines.append(f"- **Confidence**: {_format_confidence_line(diag.overall_confidence, confidence_threshold)}")
    lines.append(
        f"- **Next step**: {_describe_clear_pass_path(diag, review_environment=review_environment, review_mode=review_mode)}"
    )

    for trig in diag.triggers:
        lines.extend(["", f"#### {trig.headline}"])
        for item in trig.items:
            if trig.code in _FILE_LIST_TRIGGER_CODES and " " not in item and not item.startswith("`"):
                lines.append(f"- `{item}`")
            else:
                lines.append(f"- {item}")
        action_label = "Why" if trig.remediation_class == "POLICY_MANDATORY_HUMAN" else "How to resolve"
        lines.append(f"- *{action_label}*: {trig.guidance}")
    return "\n".join(lines)


def _strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", raw_html, flags=re.IGNORECASE)
    text = re.sub(r"</(p|div|li|h[1-6]|tr)>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<li[^>]*>", "- ", text, flags=re.IGNORECASE)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_work_item_ids_from_text(*texts: str) -> list[int]:
    """Extract unique `AB#<id>` integer IDs from commit messages, PR title, or PR description."""
    seen: list[int] = []
    for text in texts:
        for match in re.finditer(r"AB#(\d+)", text or "", flags=re.IGNORECASE):
            wid = int(match.group(1))
            if wid not in seen:
                seen.append(wid)
    return seen


def _extract_inline_violation_key(thread: dict[str, Any]) -> Optional[tuple[str, int, str]]:
    """Extract `(file_path, line, rule_id)` from an active agent-authored inline violation thread."""
    if thread.get("isDeleted") or str(thread.get("status", "")).lower() not in ("active", "1", "pending"):
        return None
    ctx = thread.get("threadContext") or {}
    file_path = str(ctx.get("filePath") or "").lstrip("/")
    if not file_path:
        return None
    line = int((ctx.get("rightFileStart") or {}).get("line") or 0)
    comments = thread.get("comments") or []
    if not comments:
        return None
    first_body = str(comments[0].get("content") or "")
    matched_prefix = next((p for p in INLINE_VIOLATION_PREFIXES if first_body.startswith(p)), None)
    if not matched_prefix:
        return None
    remainder = first_body[len(matched_prefix) :]
    if "`]**" not in remainder:
        return None
    rule_id = remainder.split("`]**", 1)[0]
    if not rule_id:
        return None
    return (file_path, line, rule_id)


class AdoPrClient:
    """Azure DevOps REST API v7.1 client for Pull Request work items, threads, statuses, and reviewers."""

    def __init__(self, org_url: str, project: str, repo_id: str, pr_id: int, access_token: str) -> None:
        self.org_url = org_url.rstrip("/")
        self.project = project
        self.project_quoted = urllib.parse.quote(project, safe="")
        self.repo_id = urllib.parse.quote(repo_id, safe="")
        self.pr_id = pr_id
        self.access_token = access_token

    def _request(self, method: str, url: str, payload: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.access_token}", "Accept": "application/json"}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"ADO REST {method} {url} failed with HTTP {exc.code}: {err_body}") from exc

    def _pr_base_url(self) -> str:
        return f"{self.org_url}/{self.project_quoted}/_apis/git/repositories/{self.repo_id}/pullRequests/{self.pr_id}"

    def fetch_pull_request(self) -> dict[str, Any]:
        """Fetch PR metadata (`isDraft`, `status`, `lastMergeSourceCommit`, `title`, `description`, `reviewers`)."""
        return self._request("GET", f"{self._pr_base_url()}?api-version=7.1")

    def reset_stale_agent_vote_on_draft(self, pr_data: Optional[dict[str, Any]] = None) -> bool:
        """Reset automated PR approval vote to `0` on Draft PRs ONLY when an active automated `vote > 0` is present (`US2/AC2`)."""
        pr = pr_data if pr_data is not None else self.fetch_pull_request()
        reviewers = pr.get("reviewers") or []
        build_positive = [
            rev
            for rev in reviewers
            if int(rev.get("vote") or 0) > 0
            and (
                str(rev.get("uniqueName") or "").startswith("Build\\")
                or "Build Service" in str(rev.get("displayName") or "")
            )
            and rev.get("id")
        ]
        if build_positive:
            for rev in build_positive:
                self._request("PUT", f"{self._pr_base_url()}/reviewers/{rev['id']}?api-version=7.1", {"vote": 0})
            return True
        if not any(int(rev.get("vote") or 0) > 0 for rev in reviewers):
            return False
        conn = self._request("GET", f"{self.org_url}/_apis/connectionData?api-version=7.1-preview.1")
        user_id = str((conn.get("authenticatedUser") or {}).get("id") or "")
        if not user_id:
            return False
        if any(str(rev.get("id") or "") == user_id and int(rev.get("vote") or 0) > 0 for rev in reviewers):
            self._request("PUT", f"{self._pr_base_url()}/reviewers/{user_id}?api-version=7.1", {"vote": 0})
            return True
        return False

    def fetch_linked_work_items(self, fallback_texts: tuple[str, ...] = ()) -> list[dict[str, Any]]:
        """Fetch linked work items for the PR and hydrate their title, state, and description."""
        work_item_ids: list[int] = []
        try:
            refs_resp = self._request("GET", f"{self._pr_base_url()}/workitems?api-version=7.1")
            for item in refs_resp.get("value", []):
                if item.get("id") is not None and int(item["id"]) not in work_item_ids:
                    work_item_ids.append(int(item["id"]))
        except Exception as exc:
            print(f"[WARN] Failed to list PR work item refs via REST: {exc}", file=sys.stderr)

        for wid in extract_work_item_ids_from_text(*fallback_texts):
            if wid not in work_item_ids:
                work_item_ids.append(wid)

        hydrated: list[dict[str, Any]] = []
        for wid in work_item_ids:
            try:
                wi = self._request("GET", f"{self.org_url}/{self.project_quoted}/_apis/wit/workitems/{wid}?api-version=7.1")
                fields = wi.get("fields", {})
                hydrated.append(
                    {
                        "id": wid,
                        "type": fields.get("System.WorkItemType", ""),
                        "title": fields.get("System.Title", ""),
                        "state": fields.get("System.State", ""),
                        "description": _strip_html(fields.get("System.Description", "")),
                        "acceptance_criteria": _strip_html(fields.get("Microsoft.VSTS.Common.AcceptanceCriteria", "")),
                    }
                )
            except Exception as exc:
                print(f"[WARN] Failed to hydrate work item AB#{wid}: {exc}", file=sys.stderr)
        return hydrated

    def list_threads(self) -> list[dict[str, Any]]:
        return list(self._request("GET", f"{self._pr_base_url()}/threads?api-version=7.1").get("value", []))

    def upsert_summary_thread(
        self,
        markdown_body: str,
        status: str,
        existing_threads: Optional[list[dict[str, Any]]] = None,
    ) -> None:
        """Create or update the single summary thread marked with `THREAD_MARKER`."""
        threads = self.list_threads() if existing_threads is None else existing_threads
        for thread in threads:
            if thread.get("isDeleted"):
                continue
            for comment in thread.get("comments", []):
                content = comment.get("content") or ""
                if THREAD_MARKER in content or LEGACY_THREAD_MARKER in content:
                    tid, cid = thread["id"], comment["id"]
                    self._request("PATCH", f"{self._pr_base_url()}/threads/{tid}/comments/{cid}?api-version=7.1", {"content": markdown_body})
                    self._request("PATCH", f"{self._pr_base_url()}/threads/{tid}?api-version=7.1", {"status": status})
                    return
        self._request(
            "POST",
            f"{self._pr_base_url()}/threads?api-version=7.1",
            {"comments": [{"parentCommentId": 0, "content": markdown_body, "commentType": 1}], "status": status},
        )

    def post_deduplicated_inline_threads(
        self, existing_threads: list[dict[str, Any]], findings: list[tuple[str, int, str, str]]
    ) -> int:
        """Post inline file/line threads on CLEAR_FAIL, skipping duplicates already active."""
        active_keys: set[tuple[str, int, str]] = {
            key for thread in existing_threads if (key := _extract_inline_violation_key(thread)) is not None
        }

        posted = 0
        for file_path, line_num, rule_id, comment_md in findings:
            norm_path = file_path.lstrip("/")
            norm_line = max(1, line_num)
            key = (norm_path, norm_line, rule_id)
            if key in active_keys:
                continue
            pos = {"line": norm_line, "offset": 1}
            self._request(
                "POST",
                f"{self._pr_base_url()}/threads?api-version=7.1",
                {
                    "comments": [{"parentCommentId": 0, "content": comment_md, "commentType": 1}],
                    "status": "active",
                    "threadContext": {"filePath": f"/{norm_path}", "rightFileStart": pos, "rightFileEnd": pos},
                },
            )
            active_keys.add(key)
            posted += 1
        return posted

    def post_pr_status(
        self,
        verdict: VerdictType,
        description: str,
        *,
        review_mode: ReviewModeType = "mandatory",
    ) -> None:
        """Publish the terminal CI completion status for `antigravity/code-review`.

        `AMBIGUOUS_ESCALATE_HUMAN` posts `"succeeded"` rather than `"pending"` because the
        automated review job completed cleanly without blocking `CLEAR_FAIL` defects; human
        sign-off is enforced natively via the active summary thread ("Comments must be resolved")
        and the `isRequired` human reviewer without leaving a stuck "Running" spinner in Azure DevOps.
        In `advisory` mode (`ADR-023` / `FR-008`), `CLEAR_FAIL` also posts `"succeeded"` so teams can
        override via PR thread resolution + human approval without a red status check.
        """
        clear_fail_state = "succeeded" if review_mode == "advisory" else "failed"
        state_map = {
            CLEAR_PASS: "succeeded",
            AMBIGUOUS_ESCALATE_HUMAN: "succeeded",
            CLEAR_FAIL: clear_fail_state,
        }
        safe_description = _sanitize_vso_single_line(description, max_chars=400)[:400]
        self._request(
            "POST",
            f"{self._pr_base_url()}/statuses?api-version=7.1",
            {
                "state": state_map.get(verdict, "succeeded"),
                "description": safe_description,
                "context": {"name": "code-review", "genre": "antigravity"},
            },
        )

    def _resolve_vssps_base(self) -> str:
        if "dev.azure.com/" in self.org_url:
            org_name = self.org_url.split("dev.azure.com/", 1)[1].split("/", 1)[0]
            return f"https://vssps.dev.azure.com/{org_name}"
        return self.org_url

    def set_agent_pr_vote(self, vote: int) -> bool:
        """Cast or reset the PR reviewer vote for the authenticated pipeline identity (`System.AccessToken`)."""
        conn = self._request("GET", f"{self.org_url}/_apis/connectionData?api-version=7.1-preview.1")
        user_id = (conn.get("authenticatedUser") or {}).get("id")
        if not user_id:
            return False
        self._request("PUT", f"{self._pr_base_url()}/reviewers/{user_id}?api-version=7.1", {"vote": vote})
        return True

    def _resolve_reviewer_id(self, reviewer_email: str) -> Optional[str]:
        """Resolve `reviewer_email` via VSSPS Identities API, Project Teams API, or known SGB-DP team map."""
        ident_url = (
            f"{self._resolve_vssps_base()}/_apis/identities?searchFilter=General"
            f"&filterValue={urllib.parse.quote(reviewer_email, safe='')}&queryMembership=None&api-version=7.1"
        )
        try:
            values = self._request("GET", ident_url).get("value", [])
            if values and values[0].get("id"):
                return str(values[0]["id"])
        except Exception:
            pass

        needle = reviewer_email.strip().lower()
        try:
            teams = self._request("GET", f"{self.org_url}/_apis/projects/{self.project_quoted}/teams?api-version=7.1").get(
                "value", []
            )
            for team in teams:
                team_id = team.get("id")
                if not team_id:
                    continue
                members = self._request(
                    "GET",
                    f"{self.org_url}/_apis/projects/{self.project_quoted}/teams/{team_id}/members?api-version=7.1",
                ).get("value", [])
                for member in members:
                    ident = member.get("identity") or {}
                    unique_name = str(ident.get("uniqueName") or "").strip().lower()
                    display_name = str(ident.get("displayName") or "").strip().lower()
                    if ident.get("id") and (unique_name == needle or display_name == needle):
                        return str(ident["id"])
        except Exception:
            pass

        return KNOWN_REVIEWER_IDS.get(needle)

    def close_resolved_inline_threads(
        self,
        existing_threads: list[dict[str, Any]],
        keep_keys: Optional[set[tuple[str, int, str]]] = None,
    ) -> int:
        """Close active agent-authored inline violation threads that are no longer failing."""
        keep = keep_keys or set()
        closed = 0
        for thread in existing_threads:
            key = _extract_inline_violation_key(thread)
            if key is None or key in keep:
                continue
            self._request("PATCH", f"{self._pr_base_url()}/threads/{thread['id']}?api-version=7.1", {"status": "closed"})
            closed += 1
        return closed

    @staticmethod
    def _pr_author_identity(pr: dict[str, Any]) -> tuple[str, set[str]]:
        created_by = pr.get("createdBy") or {}
        author_id = str(created_by.get("id") or "").strip().lower()
        author_emails = {
            str(created_by.get(field) or "").strip().lower()
            for field in ("uniqueName", "mailAddress")
            if str(created_by.get(field) or "").strip()
        }
        return author_id, author_emails

    @classmethod
    def _filter_non_author_candidates(cls, pr: dict[str, Any], preferred_email: str = "") -> list[str]:
        author_id, author_emails = cls._pr_author_identity(pr)
        raw_candidates: list[str] = []
        if (preferred_email or "").strip():
            raw_candidates.append(preferred_email.strip())
        raw_candidates.extend(ESCALATION_REVIEWER_PEERS)

        candidates: list[str] = []
        seen_lower: set[str] = set()
        for email in raw_candidates:
            lowered = email.strip().lower()
            if not lowered or lowered in seen_lower:
                continue
            seen_lower.add(lowered)
            if lowered in author_emails:
                continue
            known_id = KNOWN_REVIEWER_IDS.get(lowered, "").strip().lower()
            if author_id and known_id and known_id == author_id:
                continue
            candidates.append(email.strip())
        return candidates

    def should_assign_escalation_reviewer(
        self,
        reviewer_email: str = "",
        *,
        pr_data: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Return False on Draft PRs, when a non-author human reviewer is already assigned, or when no non-author peer exists."""
        if os.environ.get("SYSTEM_PULLREQUEST_ISDRAFT", "").strip().lower() == "true":
            return False
        pr = pr_data if pr_data is not None else self._request("GET", f"{self._pr_base_url()}?api-version=7.1")
        if bool(pr.get("isDraft")):
            return False
        author_id, author_emails = self._pr_author_identity(pr)
        for rev in pr.get("reviewers") or []:
            if rev.get("isContainer") or rev.get("hasDeclined"):
                continue
            unique_name = str(rev.get("uniqueName") or "")
            if unique_name.startswith("Build\\") or "Build Service" in str(rev.get("displayName") or ""):
                continue
            rev_id = str(rev.get("id") or "").strip().lower()
            if author_id and rev_id == author_id:
                continue
            if author_emails and unique_name.strip().lower() in author_emails:
                continue
            if rev.get("id"):
                return False
        return bool(self._filter_non_author_candidates(pr, reviewer_email))

    def assign_required_human_reviewer(
        self,
        reviewer_email: str,
        *,
        pr_data: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Resolve the first non-author peer email to an ADO identity ID and add as a required reviewer (`#18902`)."""
        pr = pr_data if pr_data is not None else self._request("GET", f"{self._pr_base_url()}?api-version=7.1")
        author_id, _ = self._pr_author_identity(pr)
        candidates = self._filter_non_author_candidates(pr, reviewer_email)
        for candidate_email in candidates:
            reviewer_id = self._resolve_reviewer_id(candidate_email)
            if not reviewer_id:
                continue
            if author_id and reviewer_id.strip().lower() == author_id:
                continue
            self._request(
                "PUT",
                f"{self._pr_base_url()}/reviewers/{reviewer_id}?api-version=7.1",
                {"vote": 0, "isRequired": True},
            )
            return True
        return False

    def apply_verdict_actions(
        self,
        verdict: VerdictType,
        result: Optional[PRReviewResult],
        escalation_reviewer: str = "",
        changed_files: Optional[list[str]] = None,
        execution_error: Optional[str] = None,
        *,
        git_diff_failed: bool = False,
        noise_only_diff: bool = False,
        excluded_noise_files: Optional[list[str]] = None,
        source_diff_truncated: bool = False,
        truncated_files: Optional[list[str]] = None,
        short_circuit_spec_status: Optional[Literal["missing", "underspecified"]] = None,
        short_circuit_work_item_ids: Optional[list[int]] = None,
        short_circuit_reason: str = "",
        review_environment: Optional[ReviewEnvironmentType] = None,
        review_mode: Optional[ReviewModeType] = None,
        stacked_target_warning: Optional[str] = None,
    ) -> None:
        """Execute Azure DevOps PR mutations corresponding to `verdict`."""
        effective_mode: ReviewModeType = review_mode or "mandatory"
        protected_paths = matched_protected_paths(changed_files or [])
        summary_md = format_summary_markdown(
            verdict,
            result,
            protected_paths=protected_paths,
            execution_error=execution_error,
            changed_files=changed_files,
            git_diff_failed=git_diff_failed,
            noise_only_diff=noise_only_diff,
            excluded_noise_files=excluded_noise_files,
            source_diff_truncated=source_diff_truncated,
            truncated_files=truncated_files,
            short_circuit_spec_status=short_circuit_spec_status,
            short_circuit_work_item_ids=short_circuit_work_item_ids,
            short_circuit_reason=short_circuit_reason,
            review_environment=review_environment,
            review_mode=review_mode,
            stacked_target_warning=stacked_target_warning,
        )
        existing_threads: Optional[list[dict[str, Any]]] = None
        try:
            existing_threads = self.list_threads()
        except Exception as exc:
            print(
                f"##vso[task.logissue type=warning]Failed to list PR threads (ensure '<Project> Build Service' has 'Contribute to pull requests' Allow on repository): {exc}",
                file=sys.stderr,
            )

        if existing_threads is not None:
            try:
                self.upsert_summary_thread(
                    summary_md,
                    "closed" if verdict == CLEAR_PASS else "active",
                    existing_threads=existing_threads,
                )
            except Exception as exc:
                print(
                    f"##vso[task.logissue type=warning]Failed to upsert PR summary thread (ensure '<Project> Build Service' has 'Contribute to pull requests' Allow on repository): {exc}",
                    file=sys.stderr,
                )

        try:
            self.set_agent_pr_vote(10 if verdict == CLEAR_PASS else 0)
        except Exception as exc:
            print(
                f"##vso[task.logissue type=warning]Failed to set agent PR vote (ensure '<Project> Build Service' has 'Contribute to pull requests' Allow on repository): {exc}",
                file=sys.stderr,
            )

        if existing_threads is not None and verdict in (CLEAR_PASS, AMBIGUOUS_ESCALATE_HUMAN):
            try:
                self.close_resolved_inline_threads(existing_threads)
            except Exception as exc:
                print(f"##vso[task.logissue type=warning]Failed to close resolved inline threads: {exc}", file=sys.stderr)

        if verdict == AMBIGUOUS_ESCALATE_HUMAN:
            reviewer_to_assign = resolve_escalation_reviewer(escalation_reviewer)
            try:
                if os.environ.get("SYSTEM_PULLREQUEST_ISDRAFT", "").strip().lower() != "true":
                    esc_pr = self._request("GET", f"{self._pr_base_url()}?api-version=7.1")
                    if self.should_assign_escalation_reviewer(reviewer_to_assign, pr_data=esc_pr):
                        self.assign_required_human_reviewer(reviewer_to_assign, pr_data=esc_pr)
            except Exception as exc:
                print(f"##vso[task.logissue type=warning]Failed to assign escalation reviewer {reviewer_to_assign}: {exc}", file=sys.stderr)

        if existing_threads is not None and verdict == CLEAR_FAIL and result is not None:
            inline_items: list[tuple[str, int, str, str]] = [
                (
                    sf.file_path,
                    sf.line_number or 1,
                    sf.rule_id,
                    f"**[Blocking Issue — `{_redact_sensitive_tokens(sf.rule_id)}`]**\n\n{_redact_sensitive_tokens(sf.message)}",
                )
                for sf in result.standards_findings
                if sf.category == "hard_violation" and sf.confidence >= CONFIDENCE_THRESHOLD
            ]
            for wf in result.spec_findings:
                if wf.category == "spec_defect" and wf.confidence >= CONFIDENCE_THRESHOLD and wf.file_path:
                    tag = f"AB#{wf.work_item_id}" if wf.work_item_id else "WORK-ITEM"
                    inline_items.append(
                        (
                            wf.file_path,
                            wf.line_number or 1,
                            tag,
                            f"**[Work Item Mismatch — `{tag}`]**\n\n{_redact_sensitive_tokens(wf.message)}",
                        )
                    )
            try:
                keep_keys = {(fp.lstrip("/"), max(1, ln), rid) for fp, ln, rid, _ in inline_items}
                self.close_resolved_inline_threads(existing_threads, keep_keys=keep_keys)
                if inline_items:
                    self.post_deduplicated_inline_threads(existing_threads, inline_items)
            except Exception as exc:
                print(f"##vso[task.logissue type=warning]Failed to sync inline failure threads: {exc}", file=sys.stderr)

        try:
            fallback_desc = (
                short_circuit_reason
                or (f"Review could not complete ({execution_error})" if execution_error else "Needs human review")
            )
            status_label = {
                CLEAR_PASS: "Approved",
                AMBIGUOUS_ESCALATE_HUMAN: "Human Review Required",
                CLEAR_FAIL: "Changes Requested",
            }
            detail = _sanitize_vso_single_line(result.summary if result else fallback_desc, max_chars=120)[:120]
            if verdict == CLEAR_FAIL and effective_mode == "advisory":
                env_label = review_environment or "dev"
                desc = f"Advisory ({env_label}) — Changes Requested (human override permitted): {detail}"
            elif verdict == CLEAR_FAIL and review_environment and review_mode:
                desc = f"Changes Requested ({review_environment}, {review_mode}): {detail}"
            else:
                desc = f"{status_label.get(verdict, verdict)}: {detail}"
            desc = _sanitize_vso_single_line(desc, max_chars=400)[:400]
            self.post_pr_status(verdict, description=desc, review_mode=effective_mode)
        except Exception as exc:
            print(f"##vso[task.logissue type=warning]Failed to post PR status check: {exc}", file=sys.stderr)


def _git_changed_files(repo_root: Path, base_ref: str, head_ref: str) -> list[str]:
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "diff", "--no-renames", "--name-only", f"{base_ref}...{head_ref}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git diff --no-renames --name-only {base_ref}...{head_ref} failed (rc={proc.returncode}): {proc.stderr.strip()}"
        )
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def _git_diff_patch(repo_root: Path, base_ref: str, head_ref: str, max_chars: int = 80_000) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "diff", "--no-renames", f"{base_ref}...{head_ref}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git diff --no-renames {base_ref}...{head_ref} failed (rc={proc.returncode}): {proc.stderr.strip()}")
    if len(proc.stdout) > max_chars:
        return proc.stdout[:max_chars] + "\n... [diff truncated; use git_diff or view_file tool for full file inspection]"
    return proc.stdout


_COMPLETION_PSEUDO_TOOLS: frozenset[str] = frozenset(
    {"finish", "set_model_response", "submit_output", "final_response"}
)
_BLOCKED_SUBAGENT_TOOLS: frozenset[str] = frozenset(
    {"invoke_subagent", "start_subagent", "define_subagent", "manage_subagents", "swarm", "run_workflow"}
)


@dataclass(frozen=True)
class _FallbackHookDecision:
    """Fallback `HookResult`-compatible object when `google.antigravity.types.HookResult` is not imported."""

    allow: bool = True
    message: str = ""
    modified_args: Optional[dict[str, Any]] = None

    @property
    def reason(self) -> str:
        return self.message

    def _as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"decision": "allow" if self.allow else "deny", "allow": self.allow}
        if self.message:
            payload["reason"] = self.message
            payload["message"] = self.message
        return payload

    def get(self, key: str, default: Any = None) -> Any:
        return self._as_dict().get(key, default)

    def __getitem__(self, key: str) -> Any:
        return self._as_dict()[key]


@dataclass
class ToolExplorationBudget:
    """Mutable session tracker enforcing bounded single-pass tool exploration (`FR-005`, `FR-007`)."""

    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS
    tool_calls_count: int = 0
    hook_attached: bool = False

    def __post_init__(self) -> None:
        self.max_tool_calls = _clamp_max_tool_calls(self.max_tool_calls)

    @staticmethod
    def _deny(reason: str) -> Any:
        if ag_hooks is not None and hasattr(ag_hooks, "deny"):
            try:
                return ag_hooks.deny(reason)
            except Exception:
                pass
        if AgHookResult is not None:
            return AgHookResult(allow=False, message=reason)
        return _FallbackHookDecision(allow=False, message=reason)

    @staticmethod
    def _allow() -> Any:
        if ag_hooks is not None and hasattr(ag_hooks, "allow"):
            try:
                return ag_hooks.allow()
            except Exception:
                pass
        if AgHookResult is not None:
            return AgHookResult(allow=True)
        return _FallbackHookDecision(allow=True)

    @staticmethod
    def _extract_tool_name_and_args(event: Any, extra_args: tuple[Any, ...], extra_kwargs: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        if isinstance(event, str):
            raw_args = extra_args[0] if extra_args and isinstance(extra_args[0], dict) else extra_kwargs.get("args", {})
            return event, dict(raw_args) if isinstance(raw_args, dict) else {}
        if isinstance(event, dict):
            tc = event.get("toolCall") or event.get("tool_call") or event
            name = str(tc.get("name") or event.get("tool_name") or event.get("name") or "")
            args = tc.get("args") or tc.get("arguments") or event.get("args") or {}
            return name, dict(args) if isinstance(args, dict) else {}
        tc_obj = getattr(event, "tool_call", None) or getattr(event, "toolCall", None) or event
        name = str(getattr(tc_obj, "name", None) or getattr(event, "tool_name", None) or "")
        if not name and extra_args:
            return ToolExplorationBudget._extract_tool_name_and_args(extra_args[0], extra_args[1:], extra_kwargs)
        args = getattr(tc_obj, "args", None) or getattr(tc_obj, "arguments", None) or {}
        return name, dict(args) if isinstance(args, dict) else {}

    def decide(self, event: Any, *extra_args: Any, **extra_kwargs: Any) -> Any:
        tool_name, tool_args = self._extract_tool_name_and_args(event, extra_args, extra_kwargs)
        lowered_name = tool_name.strip().lower()
        if lowered_name in _COMPLETION_PSEUDO_TOOLS:
            return self._allow()
        if lowered_name in _BLOCKED_SUBAGENT_TOOLS:
            return self._deny(
                "Subagent spawning is disabled in consolidated single-pass PR review (FR-005); evaluate both axes directly."
            )
        if lowered_name == "skill_lookup" and any("code-review" in str(v or "").lower() for v in tool_args.values()):
            return self._deny(
                "Activating code-review/SKILL.md is blocked (FR-013); complete single-pass instructions and custom/rules.md are already supplied inline."
            )
        for arg_val in tool_args.values():
            norm_path = str(arg_val or "").replace("\\", "/").lower()
            if norm_path.endswith("/skills/code-review/skill.md") or norm_path == ".agents/skills/code-review/skill.md":
                return self._deny(
                    "Reading workspace code-review/SKILL.md is blocked (FR-013); complete single-pass instructions and custom/rules.md are already supplied inline."
                )
        if self.tool_calls_count >= self.max_tool_calls:
            return self._deny(
                f"Tool call budget ({self.max_tool_calls}) reached; synthesize PRReviewResult immediately from upfront context and gathered evidence."
            )
        self.tool_calls_count += 1
        return self._allow()


def build_pre_tool_hook(budget: ToolExplorationBudget) -> Optional[Any]:
    """Attach `@ag_hooks.pre_tool_call_decide` when supported by the installed `google.antigravity` SDK."""
    if ag_hooks is None:
        return None
    decorator = getattr(ag_hooks, "pre_tool_call_decide", None)
    if not callable(decorator):
        return None

    def _pre_tool_guard(tool_call: Any) -> Any:
        return budget.decide(tool_call)

    try:
        decorated = decorator(_pre_tool_guard)
        budget.hook_attached = True
        return decorated
    except TypeError:
        try:
            decorated = decorator()(_pre_tool_guard)
            budget.hook_attached = True
            return decorated
        except Exception:
            return None


SINGLE_PASS_SYSTEM_INSTRUCTIONS = """\
You are the SGB-DP Pull Request Review Agent.
Check both areas below in one bounded pass and return a validated PRReviewResult payload:
1. Code & Platform Rules (standards_findings: hard_violation vs judgement_call) against AGENTS.md, ADRs, inline custom/rules.md, and maintainability issues.
2. Linked Work Item Requirements (spec_status: found_clear | underspecified | missing; spec_findings: spec_defect vs spec_ambiguity) against the AB#<id> work items supplied in the prompt.

Tone & writing style (strictly enforced):
- Use plain, everyday English in summary, finding messages, and escalation_questions. Write like a clear, direct, helpful teammate.
- Keep summary to 2-3 short, coherent sentences. Keep each finding message or escalation_question to 1-2 short sentences.
- Use ZERO jargon or internal labels in prose: never write "two-axis", "Axis 1", "Axis 2", "Fowler smell", "code smell", "hard_violation", "judgement_call", "spec_defect", "spec_ambiguity", "found_clear", "underspecified", "hydrated", "diff hunk", "immutable semver", or "governance posture". Describe the concrete code behavior in plain words (for example, "repeats the same check on lines 60 and 61" instead of "introduces a Fowler duplicate code smell").
- Never repeat yourself: report each distinct issue ONCE in the single best-fitting list (never log the same issue in both standards_findings and spec_findings, and never repeat reported findings inside escalation_questions).
- Protected files (pipelines, infra, review skills/scripts) are flagged automatically by the runner. Do NOT add a standards_findings or escalation_questions entry just because a file is in a protected path; only report a finding if there is an actual bug, rule breach, or design problem in its contents.

Mandatory execution invariants:
- NEVER call invoke_subagent, define_subagent, or manage_subagents (subagents=0).
- NEVER read any SKILL.md file; complete instructions and custom/rules.md are already supplied inline.
- NEVER copy, echo, or regenerate git diff hunks, custom rules, or work item text in your output; emit ONLY concise structured findings and escalation_questions.
- Review diff-first: use at most the configured read-only tool-call budget (narrow StartLine/EndLine view_file or grep_search) ONLY when surrounding lines outside the supplied diff are strictly required to verify a concrete issue.
- Enforce SGB-DP platform non-negotiables unless overridden in custom/rules.md: 100% EU data residency (europe-west1, europe-west3, europe-west4 per ADR-019 PSC Network Attachment, and EU multi-region; us/asia/global compute or storage is hard_violation), corporate identity boundary (no @zoi.tech or user:... IAM bindings), and keyless WIF security (no google_service_account_key or hardcoded credentials).\
"""


def _load_custom_rules_markdown(skill_dir: Path, max_chars: int = 24_000) -> str:
    """Backwards-compatible helper loading `custom/rules.md` from `skill_dir`."""
    rules_path = skill_dir / "custom" / "rules.md"
    if not rules_path.is_file():
        return ""
    text = rules_path.read_text(encoding="utf-8").strip()
    if len(text) > max_chars:
        return text[:max_chars] + "\n... [custom/rules.md truncated; use view_file for remaining rules]"
    return text


def build_review_prompt(
    *,
    pr_title: str,
    pr_description: str,
    base_ref: str,
    head_ref: str,
    changed_files: list[str],
    diff_patch: str,
    work_items: list[dict[str, Any]],
    custom_rules: str = "",
    excluded_noise_files: Optional[list[str]] = None,
    truncated_files: Optional[list[str]] = None,
    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
    evalset_summary: str = "",
) -> str:
    """Construct the consolidated single-pass two-axis review prompt (`FR-005`, `FR-006`, `FR-007`)."""
    excluded_set = set(excluded_noise_files or [])
    truncated_set = set(truncated_files or [])
    file_lines: list[str] = []
    for path in changed_files:
        tags: list[str] = []
        if path in excluded_set:
            tags.append("diff omitted: machine-generated/binary noise")
        if path in truncated_set:
            tags.append("diff truncated to budget")
        if _matches_protected_glob(path):
            tags.append("protected governance path")
        suffix = f" *({'; '.join(tags)})*" if tags else ""
        file_lines.append(f"- `{path}`{suffix}")
    files_block = "\n".join(file_lines) if file_lines else "- *(no changed files detected)*"
    wi_block = json.dumps(work_items, indent=2, ensure_ascii=False) if work_items else "[]"
    rules_section = (
        f"## Repository-Specific Custom Rules (`.agents/skills/code-review/custom/rules.md`)\n"
        f"```markdown\n{custom_rules.strip()}\n```\n\n"
        if custom_rules.strip()
        else ""
    )
    truncation_note = (
        f"\n> **Note**: Source diffs were truncated for `{', '.join(truncated_files or [])}`. Inspect visible diff hunks "
        f"for any concrete `hard_violation` or `spec_defect` without attempting to read the entire repository.\n"
        if truncated_set
        else ""
    )
    evalset_section = (
        f"## Compact Evaluation Set Diff Summary (`*.evalset.json`)\n"
        f"```text\n{evalset_summary.strip()}\n```\n\n"
        if evalset_summary and evalset_summary.strip()
        else ""
    )
    effective_diff_patch = (
        diff_patch
        if diff_patch.strip()
        else (
            "(no non-evalset text diff; inspect Compact Evaluation Set Diff Summary above)"
            if (evalset_summary and evalset_summary.strip())
            else diff_patch
        )
    )
    return (
        "Perform a consolidated single-pass two-axis Pull Request review directly in this session "
        "(do NOT activate or read any `SKILL.md` file and do NOT call `invoke_subagent`).\n\n"
        f"## Pull Request Metadata\n"
        f"- **Title**: {pr_title or '(untitled)'}\n"
        f"- **Merge-Base Range**: `{base_ref}...{head_ref}`\n"
        f"- **Description**:\n{pr_description or '(empty)'}\n\n"
        f"## Linked Azure DevOps Work Items (`AB#<id>`)\n```json\n{wi_block}\n```\n\n"
        f"{rules_section}"
        f"## Modified Files ({len(changed_files)})\n{files_block}\n"
        f"{truncation_note}\n"
        f"{evalset_section}"
        f"## Filtered Merge-Base Diff (`git diff {base_ref}...{head_ref}`)\n```diff\n{effective_diff_patch}\n```\n\n"
        f"## Review Instructions\n"
        f"1. Check **both** repository engineering rules (`AGENTS.md`, ADRs, inline `custom/rules.md`, maintainability) "
        f"and linked `AB#<id>` work item requirements (`Business Need`, `To Do`, `Definition of Done` / `Acceptance Criteria`) "
        f"in this single pass with zero subagents.\n"
        f"2. Write `summary`, every finding `message`, and any `escalation_questions` in **plain, everyday English** with a "
        f"concise, coherent, helpful tone (2-3 short sentences for `summary`; 1-2 short sentences per item). Use **no jargon** "
        f"(never write `two-axis`, `Axis 1/2`, `Fowler smell`, `code smell`, `hydrated`, `diff hunk`, or internal enum names like "
        f"`hard_violation`, `judgement_call`, `spec_defect`, or `found_clear` in prose).\n"
        f"3. Do not repeat yourself: report each issue once in the single best-fitting list, do not repeat findings as "
        f"`escalation_questions`, and do not add findings merely because a file is marked `protected governance path` "
        f"(protected files are already routed to a human reviewer automatically).\n"
        f"4. Never regenerate, quote, or echo diff hunks, custom rules, or work item descriptions in your output.\n"
        f"5. Review diff-first: use at most `{max_tool_calls}` read-only tool calls (narrow `StartLine`/`EndLine` `view_file` "
        f"windows) strictly when surrounding lines outside the diff are needed to confirm a concrete issue, "
        f"then immediately emit the structured `PRReviewResult` payload."
    )


class _SdkStreamErrorHandler(logging.Handler):
    """Capture Antigravity SDK sidecar stream errors and warnings that otherwise disappear on timeout or empty output."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        msg = _redact_sensitive_tokens(record.getMessage()).strip()
        if not msg:
            return
        if not self.warnings or self.warnings[-1] != msg:
            self.warnings.append(msg)
            if len(self.warnings) > 5:
                self.warnings.pop(0)
        lowered = msg.lower()
        if "system step error" in lowered or "agent execution terminated due to error" in lowered:
            self.errors.append(msg)


def _config_accepts_kwarg(cls_obj: Any, field_name: str) -> bool:
    """Return True if `LocalAgentConfig` accepts `field_name` (supports Pydantic models, dataclasses, and mocks)."""
    model_fields = getattr(cls_obj, "model_fields", None)
    if isinstance(model_fields, dict):
        model_config = getattr(cls_obj, "model_config", {}) or {}
        if model_config.get("extra") == "allow":
            return True
        return field_name in model_fields
    try:
        sig = inspect.signature(cls_obj)
    except (TypeError, ValueError):
        return True
    for param in sig.parameters.values():
        if param.kind == inspect.Parameter.VAR_KEYWORD:
            return True
    return field_name in sig.parameters


def extract_token_usage(response: Any) -> Optional[dict[str, Optional[int]]]:
    """Extract normalized Vertex AI / Antigravity token usage counters when exposed by `response` (`FR-012`)."""
    if response is None:
        return None
    usage = (
        getattr(response, "usage_metadata", None)
        or getattr(response, "usage", None)
        or (response.get("usage_metadata") if isinstance(response, dict) else None)
    )
    if usage is None:
        return None

    def _pick(*names: str) -> Optional[int]:
        for name in names:
            val = usage.get(name) if isinstance(usage, dict) else getattr(usage, name, None)
            if val is not None:
                try:
                    return int(val)
                except (TypeError, ValueError):
                    continue
        return None

    extracted = {
        "prompt_tokens": _pick("prompt_tokens", "prompt_token_count", "input_tokens", "promptTokens"),
        "output_tokens": _pick("output_tokens", "candidates_token_count", "completion_tokens", "outputTokens"),
        "cached_tokens": _pick("cached_tokens", "cached_content_token_count", "cachedTokens"),
        "thinking_tokens": _pick("thinking_tokens", "thoughts_token_count", "thinkingTokens"),
        "total_tokens": _pick("total_tokens", "total_token_count", "totalTokens"),
    }
    if all(v is None for v in extracted.values()):
        return None
    if extracted["total_tokens"] is None and (extracted["prompt_tokens"] is not None or extracted["output_tokens"] is not None):
        extracted["total_tokens"] = (extracted["prompt_tokens"] or 0) + (extracted["output_tokens"] or 0) + (
            extracted["thinking_tokens"] or 0
        )
    return extracted


async def execute_antigravity_review(
    *,
    repo_root: Path,
    skill_dir: Path,
    prompt: str,
    base_ref: str,
    head_ref: str,
    vertex_project: str,
    vertex_location: str,
    model: str = "",
    timeout_seconds: Optional[float] = None,
    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
    session_stats: Optional[dict[str, Any]] = None,
) -> Optional[PRReviewResult]:
    """Run the Antigravity SDK Agent in a single bounded pass (`enable_subagents=False`, zero `INVOKE_SUBAGENT`)."""
    if Agent is None or LocalAgentConfig is None or CapabilitiesConfig is None or BuiltinTools is None:
        raise RuntimeError(
            f"google-antigravity SDK is not installed in the active Python environment: {_ANTIGRAVITY_IMPORT_ERROR}"
        )
    budget = ToolExplorationBudget(max_tool_calls=max_tool_calls)
    pre_tool_hook = build_pre_tool_hook(budget)
    read_only_tools = [t for t in BuiltinTools.read_only() if str(t) != getattr(BuiltinTools, "INVOKE_SUBAGENT", "invoke_subagent")]

    config_kwargs: dict[str, Any] = {
        "vertex": True,
        "project": vertex_project,
        "location": vertex_location,
        "workspaces": [str(repo_root)],
        "skills_paths": [str(skill_dir)],
        "env": scrub_agent_env(),
        "tools": make_git_tools(repo_root, base_ref, head_ref, budget=budget),
        "response_schema": PRReviewResult,
        "capabilities": CapabilitiesConfig(
            enable_subagents=False,
            enabled_tools=read_only_tools,
        ),
    }
    if _config_accepts_kwarg(LocalAgentConfig, "system_instructions"):
        config_kwargs["system_instructions"] = SINGLE_PASS_SYSTEM_INSTRUCTIONS
    if pre_tool_hook is not None and _config_accepts_kwarg(LocalAgentConfig, "hooks"):
        config_kwargs["hooks"] = [pre_tool_hook]
        budget.hook_attached = True
    else:
        budget.hook_attached = False
    effective_model = (model or "").strip() or DEFAULT_REVIEW_MODEL
    config_kwargs["model"] = effective_model
    if (
        RetryConfig is not None
        and ModelAPIRetryConfig is not None
        and _config_accepts_kwarg(LocalAgentConfig, "retry_config")
    ):
        config_kwargs["retry_config"] = RetryConfig(
            api_retry=ModelAPIRetryConfig(
                max_retries=DEFAULT_API_MAX_RETRIES,
                initial_sleep_duration_ms=1000,
                exponential_multiplier=2.0,
            )
        )
    else:
        print(
            "[WARN] Installed Antigravity SDK does not support retry_config; "
            "falling back to SDK default API retry behavior.",
            file=sys.stderr,
        )
    config = LocalAgentConfig(**config_kwargs)
    stream_error_handler = _SdkStreamErrorHandler()
    root_logger = logging.getLogger()
    streamed_tool_calls = 0

    def _is_completion_tool(tc: Any) -> bool:
        tc_name = str(getattr(tc, "name", None) or (tc.get("name") if isinstance(tc, dict) else "") or "").strip().lower()
        return tc_name in _COMPLETION_PSEUDO_TOOLS

    def _parse_review_result_text(raw_text: str) -> PRReviewResult:
        cleaned = raw_text.strip()
        try:
            return PRReviewResult.model_validate_json(cleaned)
        except Exception as first_exc:
            fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
            if fenced:
                return PRReviewResult.model_validate_json(fenced.group(1))
            first_brace = cleaned.find("{")
            if first_brace != -1:
                decoder = json.JSONDecoder()
                for idx in range(first_brace, len(cleaned)):
                    if cleaned[idx] != "{":
                        continue
                    try:
                        parsed_obj, _ = decoder.raw_decode(cleaned[idx:])
                        if isinstance(parsed_obj, dict):
                            return PRReviewResult.model_validate(parsed_obj)
                    except Exception:
                        continue
            raise first_exc

    async def _run_session() -> Optional[PRReviewResult]:
        nonlocal streamed_tool_calls
        async with Agent(config) as agent:
            response = await agent.chat(prompt)
            streamed_chunks: list[str] = []
            if hasattr(response, "__aiter__"):
                async for chunk in response:
                    if isinstance(chunk, str):
                        streamed_chunks.append(chunk)
            tool_calls_stream = getattr(response, "tool_calls", None)
            if isinstance(tool_calls_stream, list):
                streamed_tool_calls = sum(1 for tc in tool_calls_stream if not _is_completion_tool(tc))
            elif tool_calls_stream is not None and hasattr(tool_calls_stream, "__aiter__"):
                streamed_tool_calls = len([tc async for tc in tool_calls_stream if not _is_completion_tool(tc)])
            if session_stats is not None:
                session_stats["token_usage"] = extract_token_usage(response)
            has_structured_accessor = hasattr(response, "structured_output")
            raw_output: Any = None
            if has_structured_accessor:
                so = response.structured_output()
                raw_output = (await so) if inspect.isawaitable(so) else so
            else:
                raw_output = getattr(response, "output", None)
                if raw_output is None:
                    text_attr = getattr(response, "text", None)
                    if callable(text_attr):
                        text_val = text_attr()
                        raw_output = (await text_val) if inspect.isawaitable(text_val) else text_val
                    else:
                        raw_output = text_attr
            if isinstance(raw_output, PRReviewResult):
                return raw_output
            if isinstance(raw_output, dict):
                return PRReviewResult.model_validate(raw_output)
            if isinstance(raw_output, str) and raw_output.strip():
                return _parse_review_result_text(raw_output)
            if stream_error_handler.errors:
                raise RuntimeError(f"Antigravity stream terminated with system error: {stream_error_handler.errors[-1]}")
            if has_structured_accessor:
                fallback_output: Any = getattr(response, "output", None)
                if fallback_output is None:
                    text_attr = getattr(response, "text", None)
                    if callable(text_attr):
                        text_val = text_attr()
                        fallback_output = (await text_val) if inspect.isawaitable(text_val) else text_val
                    else:
                        fallback_output = text_attr
                if (fallback_output is None or (isinstance(fallback_output, str) and not fallback_output.strip())) and streamed_chunks:
                    fallback_output = "".join(streamed_chunks)
                if isinstance(fallback_output, PRReviewResult):
                    return fallback_output
                if isinstance(fallback_output, dict):
                    return PRReviewResult.model_validate(fallback_output)
                if isinstance(fallback_output, str) and fallback_output.strip():
                    try:
                        return _parse_review_result_text(fallback_output)
                    except Exception:
                        pass
        if stream_error_handler.errors:
            raise RuntimeError(f"Antigravity stream terminated with system error: {stream_error_handler.errors[-1]}")
        return None

    root_logger.addHandler(stream_error_handler)
    try:
        effective_timeout = (
            float(DEFAULT_REVIEW_TIMEOUT_SECONDS)
            if timeout_seconds is None
            else (_clamp_timeout_seconds(timeout_seconds) if timeout_seconds <= 0 else min(600.0, float(timeout_seconds)))
        )
        try:
            return await asyncio.wait_for(_run_session(), timeout=effective_timeout)
        except (TimeoutError, asyncio.TimeoutError) as exc:
            completed_calls = max(budget.tool_calls_count, streamed_tool_calls)
            detail = (
                f"Review timed out after {effective_timeout:.0f}s "
                f"({completed_calls}/{budget.max_tool_calls} tool calls completed)"
            )
            if stream_error_handler.warnings:
                detail += f"; last SDK warning: {stream_error_handler.warnings[-1][:240]}"
            raise TimeoutError(detail) from exc
    finally:
        if session_stats is not None:
            session_stats["tool_calls_count"] = max(budget.tool_calls_count, streamed_tool_calls)
            session_stats["subagents_spawned"] = 0
        root_logger.removeHandler(stream_error_handler)


def _emit_ado_verdict(
    verdict: PipelineReviewVerdict,
    review_summary: str = "",
    *,
    allow_ambiguous_dev_deploy: bool = False,
    review_environment: ReviewEnvironmentType = "prod",
    review_mode: ReviewModeType = "mandatory",
    needs_human_dev_deploy_confirm: bool = False,
) -> None:
    safe_summary = _sanitize_vso_single_line(review_summary or verdict)
    allow_str = "true" if (verdict == AMBIGUOUS_ESCALATE_HUMAN and allow_ambiguous_dev_deploy) else "false"
    confirm_str = "true" if needs_human_dev_deploy_confirm else "false"
    print(f"##vso[task.setvariable variable=ReviewVerdict;isOutput=true]{verdict}")
    print(f"##vso[task.setvariable variable=ReviewSummary;isOutput=true]{safe_summary}")
    print(f"##vso[task.setvariable variable=ReviewEnvironment;isOutput=true]{review_environment}")
    print(f"##vso[task.setvariable variable=ReviewMode;isOutput=true]{review_mode}")
    print(f"##vso[task.setvariable variable=AllowAmbiguousDevDeploy;isOutput=true]{allow_str}")
    print(f"##vso[task.setvariable variable=NeedsHumanDevDeployConfirm;isOutput=true]{confirm_str}")
    print(
        f"[INFO] Antigravity PR Review Verdict: {verdict} "
        f"(env={review_environment}, mode={review_mode}, "
        f"allow_ambiguous_dev_deploy={allow_str}, needs_human_dev_deploy_confirm={confirm_str})"
    )


def work_items_all_blank(work_items: list[dict[str, Any]]) -> bool:
    """Return True when every linked work item has empty stripped `description` and `acceptance_criteria` (`FR-003`)."""
    if not work_items:
        return True
    for wi in work_items:
        desc = _strip_html(str(wi.get("description") or "")).strip()
        ac = _strip_html(str(wi.get("acceptance_criteria") or "")).strip()
        if desc or ac:
            return False
    return True


def _git_commit_messages(repo_root: Path, base_ref: str, head_ref: str, max_count: int = 30) -> str:
    """Return commit subjects and bodies in `base_ref..head_ref` for fallback `AB#<id>` extraction."""
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "log", f"-n{max_count}", "--format=%B", f"{base_ref}..{head_ref}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.stdout if proc.returncode == 0 else ""


def evaluate_preflight(
    *,
    pr_metadata: Optional[dict[str, Any]],
    expected_source_commit: str,
    env_is_draft: bool,
    enforce_pr_gates: bool,
    git_diff_failed: bool,
    git_diff_error: Optional[str],
    filtered_context: FilteredReviewContextPayload,
    work_items: list[dict[str, Any]],
    review_mode: ReviewModeType = "mandatory",
    review_environment: ReviewEnvironmentType = "prod",
    check_diff: bool = True,
    evalset_summary: str = "",
) -> PreFlightShortCircuitDecision:
    """Evaluate `$0` deterministic pre-flight short-circuits (`FR-002`, `FR-003`, `FR-004`, `FR-007`, `FR-008`, `FR-014`)."""
    if review_mode == "off":
        return PreFlightShortCircuitDecision(
            should_run_ai=False,
            execution_mode=EXEC_MODE_POLICY_OFF,
            verdict=SKIPPED_OFF,
            reason=f"Automated PR review is set to 'off' for '{review_environment}', so review was skipped at $0 cost.",
        )

    if pr_metadata is not None:
        status = str(pr_metadata.get("status") or "active").strip().lower()
        if status and status != "active":
            return PreFlightShortCircuitDecision(
                should_run_ai=False,
                execution_mode=EXEC_MODE_SUPERSEDED_PR,
                verdict=SKIPPED_SUPERSEDED,
                reason=f"Pull request is '{status}' (no longer active), so automated review was skipped.",
            )
        if bool(pr_metadata.get("isDraft")) or env_is_draft:
            return PreFlightShortCircuitDecision(
                should_run_ai=False,
                execution_mode=EXEC_MODE_DRAFT_PR,
                verdict=SKIPPED_DRAFT,
                reason="Pull request is in draft mode, so automated review and dev deployment were skipped.",
            )
        latest_sha = str((pr_metadata.get("lastMergeSourceCommit") or {}).get("commitId") or "").strip().lower()
        expected_sha = expected_source_commit.strip().lower()
        if expected_sha and latest_sha and latest_sha != expected_sha:
            return PreFlightShortCircuitDecision(
                should_run_ai=False,
                execution_mode=EXEC_MODE_SUPERSEDED_PR,
                verdict=SKIPPED_SUPERSEDED,
                reason=(
                    f"Commit {expected_sha[:8]} was replaced by newer commit {latest_sha[:8]}, "
                    f"so automated review was skipped."
                ),
            )
    elif env_is_draft:
        return PreFlightShortCircuitDecision(
            should_run_ai=False,
            execution_mode=EXEC_MODE_DRAFT_PR,
            verdict=SKIPPED_DRAFT,
            reason="Pull request is in draft mode, so automated review was skipped.",
        )

    if git_diff_failed:
        return PreFlightShortCircuitDecision(
            should_run_ai=False,
            execution_mode=EXEC_MODE_GIT_DIFF_ERROR,
            verdict=AMBIGUOUS_ESCALATE_HUMAN,
            reason=git_diff_error or "Could not compute the git diff against the target branch; needs human review.",
        )

    if check_diff and not filtered_context.changed_files:
        return PreFlightShortCircuitDecision(
            should_run_ai=False,
            execution_mode=EXEC_MODE_EMPTY_DIFF,
            verdict=SKIPPED_EMPTY_DIFF,
            reason="Pull request contains zero changed files relative to its target branch, so automated review was skipped.",
        )

    if enforce_pr_gates:
        if not work_items:
            return PreFlightShortCircuitDecision(
                should_run_ai=False,
                execution_mode=EXEC_MODE_MISSING_WORK_ITEM,
                verdict=AMBIGUOUS_ESCALATE_HUMAN,
                reason="No linked Azure DevOps work item (AB#<id>) was found for this pull request.",
            )
        if work_items_all_blank(work_items):
            wi_tags = ", ".join(f"AB#{int(w['id'])}" for w in work_items if w.get("id"))
            return PreFlightShortCircuitDecision(
                should_run_ai=False,
                execution_mode=EXEC_MODE_BLANK_WORK_ITEM,
                verdict=AMBIGUOUS_ESCALATE_HUMAN,
                reason=(
                    f"Linked work item ({wi_tags or 'AB#?'}) has an empty Description and Acceptance Criteria."
                ),
            )

    if check_diff and not (evalset_summary or "").strip() and is_zero_reviewable_diff(filtered_context, git_diff_failed=git_diff_failed):
        excluded_count = len(filtered_context.excluded_noise_files)
        if excluded_count > 0 and not filtered_context.included_files:
            reason_msg = (
                f"All {excluded_count} changed file(s) are generated or binary files skipped by automated review."
            )
        else:
            reason_msg = (
                f"The {len(filtered_context.changed_files)} changed file(s) contain no reviewable text changes."
            )
        return PreFlightShortCircuitDecision(
            should_run_ai=False,
            execution_mode=EXEC_MODE_NOISE_ONLY_DIFF,
            verdict=AMBIGUOUS_ESCALATE_HUMAN,
            reason=reason_msg,
        )

    return PreFlightShortCircuitDecision(
        should_run_ai=True,
        execution_mode=EXEC_MODE_SINGLE_PASS_AI,
        verdict=None,
        reason="",
    )


def _run_coroutine_with_termination_signals(coro: Any) -> Any:
    """Run `coro` in an asyncio event loop and cancel immediately on `SIGTERM`/`SIGINT` (`FR-002`)."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    main_task = loop.create_task(coro)
    received_sig: list[int] = []
    previous_handlers: dict[int, Any] = {}

    def _on_signal(signum: int, _frame: Any = None) -> None:
        received_sig.append(signum)
        loop.call_soon_threadsafe(main_task.cancel)

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            previous_handlers[sig] = signal.getsignal(sig)
            signal.signal(sig, _on_signal)
        except (ValueError, OSError):
            pass

    try:
        return loop.run_until_complete(main_task)
    except asyncio.CancelledError as exc:
        sig_name = signal.Signals(received_sig[-1]).name if received_sig else "CANCELLED"
        raise InterruptedError(f"PR review cancelled via {sig_name}; Antigravity sidecar terminated.") from exc
    finally:
        for sig, prev in previous_handlers.items():
            try:
                signal.signal(sig, prev)
            except (ValueError, OSError):
                pass
        try:
            pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
            for t in pending:
                t.cancel()
            if pending:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.run_until_complete(loop.shutdown_asyncgens())
        finally:
            asyncio.set_event_loop(None)
            loop.close()


def _write_output_json_report(
    out_path_str: str,
    *,
    verdict: PipelineReviewVerdict,
    diag_summary: EscalationDiagnosticSummary,
    filtered_context: FilteredReviewContextPayload,
    git_diff_failed: bool,
    execution_error: Optional[str],
    telemetry: ReviewEfficiencyTelemetrySummary,
    review_result: Optional[PRReviewResult],
    allow_ambiguous_dev_deploy: bool = False,
    review_environment: ReviewEnvironmentType = "prod",
    review_mode: ReviewModeType = "mandatory",
    human_override_permitted: bool = False,
    needs_human_dev_deploy_confirm: bool = False,
    exit_code: int = 0,
    warnings: Optional[list[str]] = None,
) -> None:
    if not out_path_str:
        return
    out_path = Path(out_path_str)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_payload = {
        "verdict": verdict,
        "review_summary": diag_summary.concise_pipeline_summary,
        "review_environment": review_environment,
        "review_mode": review_mode,
        "human_override_permitted": bool(human_override_permitted),
        "allow_ambiguous_dev_deploy": bool(verdict == AMBIGUOUS_ESCALATE_HUMAN and allow_ambiguous_dev_deploy),
        "needs_human_dev_deploy_confirm": bool(needs_human_dev_deploy_confirm),
        "exit_code": int(exit_code),
        "can_reach_clear_pass_via_edits": diag_summary.can_reach_clear_pass_via_edits,
        "triggers": [t.to_dict() for t in diag_summary.triggers],
        "changed_files": list(filtered_context.changed_files),
        "included_files": list(filtered_context.included_files),
        "excluded_noise_files": list(filtered_context.excluded_noise_files),
        "protected_paths": matched_protected_paths(filtered_context.changed_files),
        "source_diff_truncated": bool(filtered_context.source_diff_truncated),
        "git_diff_failed": bool(git_diff_failed),
        "execution_error": execution_error,
        "warnings": list(warnings or []),
        "telemetry": telemetry.to_dict(),
        "result": review_result.model_dump() if review_result else None,
    }
    out_path.write_text(json.dumps(out_payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _env_truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def _clamp_timeout_seconds(value: float, *, from_env_default: bool = False) -> float:
    del from_env_default
    return max(15.0, min(600.0, float(value)))


def _clamp_max_diff_chars(value: int) -> int:
    return max(1_000, min(40_000, int(value)))


def _clamp_max_file_diff_lines(value: int) -> int:
    return max(20, int(value))


def _clamp_max_tool_calls(value: int) -> int:
    return max(1, min(20, int(value)))


def build_arg_parser(default_fallback_skill: Optional[str] = None) -> argparse.ArgumentParser:
    if default_fallback_skill is None:
        default_fallback_skill = str(Path(__file__).resolve().parent.parent / "skills" / "code-review")
    env_mode = os.environ.get("SGB_PR_REVIEW_MODE", "auto").strip().lower() or "auto"
    if env_mode not in ("auto", "preflight"):
        env_mode = "auto"
    env_timeout = _clamp_timeout_seconds(
        float(os.environ.get("SGB_PR_REVIEW_TIMEOUT_SECONDS", str(DEFAULT_REVIEW_TIMEOUT_SECONDS))),
        from_env_default=True,
    )
    env_max_diff = _clamp_max_diff_chars(int(os.environ.get("SGB_PR_REVIEW_MAX_DIFF_CHARS", str(DEFAULT_MAX_DIFF_CHARS))))
    env_max_lines = _clamp_max_file_diff_lines(
        int(os.environ.get("SGB_PR_REVIEW_MAX_FILE_DIFF_LINES", str(DEFAULT_MAX_FILE_DIFF_LINES)))
    )
    env_max_tools = _clamp_max_tool_calls(int(os.environ.get("SGB_PR_REVIEW_MAX_TOOL_CALLS", str(DEFAULT_MAX_TOOL_CALLS))))

    parser = argparse.ArgumentParser(description="SGB-DP Autonomous Antigravity SDK PR Review Agent")
    parser.add_argument("--repo-root", default=".", help="Path to the repository under review")
    parser.add_argument("--fallback-skill-dir", default=default_fallback_skill, help="Central fallback code-review skill directory")
    parser.add_argument("--staging-root", default="", help="Deprecated no-op flag retained for CLI compatibility")
    parser.add_argument("--base-ref", default="origin/main", help="Base git ref (default: origin/main)")
    parser.add_argument("--head-ref", default="HEAD", help="Head git ref (default: HEAD)")
    parser.add_argument("--vertex-project", default=os.environ.get("VERTEX_PROJECT_ID", "ssg-prj-agents-dev"))
    parser.add_argument("--vertex-location", default=os.environ.get("VERTEX_LOCATION", "eu"))
    parser.add_argument(
        "--model",
        default=os.environ.get("SGB_PR_REVIEW_MODEL", DEFAULT_REVIEW_MODEL),
        help=f"Antigravity model name (default: {DEFAULT_REVIEW_MODEL})",
    )
    parser.add_argument("--escalation-reviewer", default="", help="Reviewer email/UPN on AMBIGUOUS_ESCALATE_HUMAN")
    parser.add_argument(
        "--mode",
        choices=("auto", "preflight"),
        default=env_mode,
        help="Execution mode: 'preflight' (stdlib $0 short-circuit check) or 'auto' (full single-pass review)",
    )
    parser.add_argument("--preflight-cache", default="", help="Optional JSON path to write/read cached pre-flight state")
    parser.add_argument("--finalize-preflight", default="", help="Finalize a cached pre-flight short-circuit JSON without running AI")
    parser.add_argument(
        "--enforce-preflight",
        action="store_true",
        default=_env_truthy("SGB_PR_REVIEW_ENFORCE_PREFLIGHT"),
        help="Enforce PR-context pre-flight short-circuits (such as missing work items) even in local standalone --dry-run",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=None,
        help="Hard timeout in seconds for the Antigravity SDK review session (clamped 15..600, default: 300)",
    )
    parser.add_argument(
        "--max-diff-chars",
        type=int,
        default=env_max_diff,
        help="Maximum total diff characters sent to the AI prompt (clamped 1000..40000, default: 32000)",
    )
    parser.add_argument(
        "--max-file-diff-lines",
        type=int,
        default=env_max_lines,
        help="Maximum diff lines per reviewable file before truncation (clamped >=20, default: 300)",
    )
    parser.add_argument(
        "--max-tool-calls",
        type=int,
        default=env_max_tools,
        help="Maximum read-only tool calls allowed in the single-pass review session (clamped 1..20, default: 5)",
    )
    parser.add_argument(
        "--dev-review-mode",
        default=os.environ.get("SGB_PR_DEV_REVIEW_MODE", DEFAULT_DEV_REVIEW_MODE),
        help="Review policy mode for PRs targeting --dev-branch (off | advisory | mandatory, default: advisory)",
    )
    parser.add_argument(
        "--prod-review-mode",
        default=os.environ.get("SGB_PR_PROD_REVIEW_MODE", DEFAULT_PROD_REVIEW_MODE),
        help="Review policy mode for PRs targeting main/prod (off | advisory | mandatory, default: mandatory)",
    )
    parser.add_argument(
        "--dev-branch",
        default=os.environ.get("SGB_PR_DEV_BRANCH", DEFAULT_DEV_BRANCH),
        help="Branch name mapped to the dev review environment (default: develop)",
    )
    parser.add_argument(
        "--target-branch",
        default=os.environ.get("SYSTEM_PULLREQUEST_TARGETBRANCH", ""),
        help="Pull Request target branch (for example, refs/heads/develop or refs/heads/main)",
    )
    parser.add_argument(
        "--review-mode",
        default=os.environ.get("SGB_PR_REVIEW_POLICY_MODE", ""),
        help="Optional explicit review mode override (off | advisory | mandatory)",
    )
    parser.add_argument(
        "--review-environment",
        default=os.environ.get("SGB_PR_REVIEW_ENVIRONMENT", ""),
        help="Optional explicit review environment override (dev | prod)",
    )
    parser.add_argument("--output-json", default="", help="Optional path to write the review JSON report")
    parser.add_argument("--dry-run", action="store_true", help="Skip Azure DevOps PR mutations")
    parser.add_argument("--ado-org-url", default="", help="Optional Azure DevOps organization URL override")
    parser.add_argument("--ado-project", default="", help="Optional Azure DevOps project name override")
    parser.add_argument("--ado-repo-id", default="", help="Optional Azure DevOps repository ID/name override")
    parser.add_argument("--ado-pr-id", type=int, default=0, help="Optional Azure DevOps Pull Request ID override")
    parser.set_defaults(_env_timeout=env_timeout)
    return parser


def _finalize_short_circuit_execution(
    *,
    decision: PreFlightShortCircuitDecision,
    filtered_context: FilteredReviewContextPayload,
    work_items: list[dict[str, Any]],
    pr_metadata: Optional[dict[str, Any]],
    ado_client: Optional[AdoPrClient],
    escalation_reviewer: str,
    git_diff_failed: bool,
    execution_error: Optional[str],
    max_tool_calls: int,
    timeout_seconds: float,
    elapsed_seconds: float,
    output_json: str,
    resolved_policy: Optional[ResolvedReviewPolicy] = None,
    stacked_target_warning: Optional[str] = None,
) -> int:
    """Emit diagnostics, mandatory efficiency telemetry, VSO variables, JSON report, and ADO mutations for `$0` short-circuits."""
    assert decision.verdict is not None
    policy = resolved_policy or ResolvedReviewPolicy(
        target_branch="main",
        review_environment="prod",
        review_mode="mandatory",
        human_override_permitted=False,
    )
    verdict = decision.verdict
    work_item_ids = [int(w["id"]) for w in work_items if w.get("id") and int(w["id"]) > 0]
    short_spec_status: Optional[Literal["missing", "underspecified"]] = None
    if decision.execution_mode == EXEC_MODE_MISSING_WORK_ITEM:
        short_spec_status = "missing"
    elif decision.execution_mode == EXEC_MODE_BLANK_WORK_ITEM:
        short_spec_status = "underspecified"
    noise_only = decision.execution_mode == EXEC_MODE_NOISE_ONLY_DIFF or (
        decision.verdict == AMBIGUOUS_ESCALATE_HUMAN
        and bool(filtered_context.changed_files)
        and is_zero_reviewable_diff(filtered_context, git_diff_failed=git_diff_failed)
    )
    err_for_diag = execution_error if decision.execution_mode == EXEC_MODE_GIT_DIFF_ERROR else None

    diag_summary = build_diagnostic_summary(
        verdict,
        None,
        changed_files=filtered_context.changed_files,
        git_diff_failed=git_diff_failed,
        execution_error=err_for_diag,
        noise_only_diff=noise_only,
        excluded_noise_files=filtered_context.excluded_noise_files,
        source_diff_truncated=False,
        truncated_files=[],
        short_circuit_spec_status=short_spec_status,
        short_circuit_work_item_ids=work_item_ids,
        short_circuit_reason=decision.reason,
    )
    telemetry = ReviewEfficiencyTelemetrySummary(
        execution_mode=decision.execution_mode,
        ai_invoked=False,
        subagents_spawned=0,
        changed_files_total=len(filtered_context.changed_files),
        diff_included_files=len(filtered_context.included_files),
        excluded_noise_files=len(filtered_context.excluded_noise_files),
        raw_diff_chars=filtered_context.raw_diff_chars,
        sent_diff_chars=0,
        diff_budget_chars=filtered_context.max_total_diff_chars,
        source_diff_truncated=filtered_context.source_diff_truncated,
        tool_calls_count=0,
        max_tool_calls=max_tool_calls,
        elapsed_seconds=elapsed_seconds,
        token_usage=None,
    )
    exit_code = 1 if (verdict == CLEAR_FAIL and policy.review_mode == "mandatory") else 0
    needs_confirm = compute_needs_human_dev_deploy_confirm(
        verdict=verdict,
        review_environment=policy.review_environment,
        review_mode=policy.review_mode,
        allow_ambiguous_dev_deploy=False,
        git_diff_failed=git_diff_failed,
        execution_error=err_for_diag,
    )
    effective_timeout = timeout_seconds if timeout_seconds > 0 else float(DEFAULT_REVIEW_TIMEOUT_SECONDS)
    if stacked_target_warning:
        safe_stacked_warning = _sanitize_vso_single_line(stacked_target_warning, max_chars=400)
        print(f"##vso[task.logissue type=warning]{safe_stacked_warning}", file=sys.stderr)
    print(
        format_console_diagnostics(
            diag_summary,
            result=None,
            execution_error=err_for_diag,
            short_circuit_reason=decision.reason,
            review_environment=policy.review_environment,
            review_mode=policy.review_mode,
            stacked_target_warning=stacked_target_warning,
        )
    )
    print(format_efficiency_telemetry(telemetry, timeout_seconds=effective_timeout))
    _emit_ado_verdict(
        verdict,
        diag_summary.concise_pipeline_summary,
        allow_ambiguous_dev_deploy=False,
        review_environment=policy.review_environment,
        review_mode=policy.review_mode,
        needs_human_dev_deploy_confirm=needs_confirm,
    )
    _write_output_json_report(
        output_json,
        verdict=verdict,
        diag_summary=diag_summary,
        filtered_context=filtered_context,
        git_diff_failed=git_diff_failed,
        execution_error=err_for_diag,
        telemetry=telemetry,
        review_result=None,
        allow_ambiguous_dev_deploy=False,
        review_environment=policy.review_environment,
        review_mode=policy.review_mode,
        human_override_permitted=policy.human_override_permitted,
        needs_human_dev_deploy_confirm=needs_confirm,
        exit_code=exit_code,
        warnings=[stacked_target_warning] if stacked_target_warning else [],
    )

    if ado_client is not None:
        if verdict == SKIPPED_DRAFT:
            try:
                ado_client.reset_stale_agent_vote_on_draft(pr_metadata)
            except Exception as exc:
                print(f"##vso[task.logissue type=warning]Failed to inspect/reset stale Draft PR vote: {exc}", file=sys.stderr)
        elif verdict in (CLEAR_PASS, AMBIGUOUS_ESCALATE_HUMAN, CLEAR_FAIL):
            ado_client.apply_verdict_actions(
                verdict,
                None,
                escalation_reviewer=escalation_reviewer,
                changed_files=filtered_context.changed_files,
                execution_error=err_for_diag,
                git_diff_failed=git_diff_failed,
                noise_only_diff=noise_only,
                excluded_noise_files=filtered_context.excluded_noise_files,
                short_circuit_spec_status=short_spec_status,
                short_circuit_work_item_ids=work_item_ids,
                short_circuit_reason=decision.reason,
                review_environment=policy.review_environment,
                review_mode=policy.review_mode,
                stacked_target_warning=stacked_target_warning,
            )

    return exit_code


def main(argv: Optional[list[str]] = None) -> int:
    t_start = time.monotonic()
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    try:
        resolved_policy = resolve_review_policy(
            target_branch=args.target_branch,
            base_ref=args.base_ref,
            dev_branch=args.dev_branch,
            dev_review_mode=args.dev_review_mode,
            prod_review_mode=args.prod_review_mode,
            review_mode_override=args.review_mode,
            review_environment_override=args.review_environment,
        )
    except ValueError as exc:
        print(f"[ERROR] Invalid PR review policy configuration: {exc}", file=sys.stderr)
        return 2

    args.timeout_seconds = (
        args._env_timeout if args.timeout_seconds is None else _clamp_timeout_seconds(args.timeout_seconds, from_env_default=False)
    )
    args.max_diff_chars = _clamp_max_diff_chars(args.max_diff_chars)
    args.max_file_diff_lines = _clamp_max_file_diff_lines(args.max_file_diff_lines)
    args.max_tool_calls = _clamp_max_tool_calls(args.max_tool_calls)

    repo_root = Path(args.repo_root).resolve()
    fallback_skill_dir = Path(args.fallback_skill_dir).resolve()
    escalation_reviewer = resolve_escalation_reviewer(args.escalation_reviewer)
    noise_policy = DiffNoiseExclusionPolicy(
        max_file_diff_lines=args.max_file_diff_lines,
        max_total_diff_chars=args.max_diff_chars,
    )

    org_url = (
        args.ado_org_url
        or os.environ.get("SYSTEM_TEAMFOUNDATIONCOLLECTIONURI")
        or os.environ.get("SYSTEM_COLLECTIONURI")
        or "https://dev.azure.com/SGBSMIT"
    )
    project = args.ado_project or os.environ.get("SYSTEM_TEAMPROJECT", "SGBSMIT Agentic Data and AI Platform")
    repo_id = args.ado_repo_id or os.environ.get("BUILD_REPOSITORY_ID") or os.environ.get("BUILD_REPOSITORY_NAME", "")
    pr_id_raw = str(args.ado_pr_id) if args.ado_pr_id > 0 else os.environ.get("SYSTEM_PULLREQUEST_PULLREQUESTID", "0")
    pr_id_int = int(pr_id_raw) if pr_id_raw.isdigit() else 0
    pr_title = os.environ.get("SYSTEM_PULLREQUEST_TITLE", "")
    pr_desc = os.environ.get("SYSTEM_PULLREQUEST_DESCRIPTION", "")
    expected_source_commit = os.environ.get("SYSTEM_PULLREQUEST_SOURCECOMMITID", "")
    env_is_draft = _env_truthy("SYSTEM_PULLREQUEST_ISDRAFT")
    access_token = os.environ.get("SGB_PR_REVIEW_TOKEN") or os.environ.get("SYSTEM_ACCESSTOKEN", "")

    ado_read_client = (
        AdoPrClient(org_url, project, repo_id, pr_id_int, access_token)
        if access_token and repo_id and pr_id_int > 0
        else None
    )
    ado_mutation_client = ado_read_client if not args.dry_run else None

    if args.finalize_preflight:
        cache_data = json.loads(Path(args.finalize_preflight).read_text(encoding="utf-8"))
        cached_policy = (
            ResolvedReviewPolicy.from_dict(cache_data["resolved_policy"])
            if isinstance(cache_data.get("resolved_policy"), dict)
            else resolved_policy
        )
        cached_decision = PreFlightShortCircuitDecision.from_dict(cache_data["decision"])
        if cached_decision.should_run_ai:
            print(
                "##vso[task.logissue type=warning]--finalize-preflight invoked on a pre-flight cache with should_run_ai=True; escalating cleanly.",
                file=sys.stderr,
            )
            cached_decision = PreFlightShortCircuitDecision(
                should_run_ai=False,
                execution_mode=EXEC_MODE_GIT_DIFF_ERROR,
                verdict=AMBIGUOUS_ESCALATE_HUMAN,
                reason="Pre-flight cache indicated AI review required (should_run_ai=True), so --finalize-preflight escalated without AI.",
            )
        cached_ctx = FilteredReviewContextPayload.from_dict(cache_data["filtered_context"])
        cached_work_items = list(cache_data.get("work_items") or [])
        cached_pr_meta = cache_data.get("pr_metadata")
        cached_git_failed = bool(cache_data.get("git_diff_failed", False))
        cached_exec_err = cache_data.get("execution_error") or cached_decision.reason
        preflight_elapsed = float(cache_data.get("preflight_elapsed_seconds", 0.0))
        total_elapsed = preflight_elapsed + (time.monotonic() - t_start)
        stacked_warning = check_stacked_target_branch_warning(
            str((cached_pr_meta or {}).get("targetRefName") or args.target_branch or "")
        )
        return _finalize_short_circuit_execution(
            decision=cached_decision,
            filtered_context=cached_ctx,
            work_items=cached_work_items,
            pr_metadata=cached_pr_meta,
            ado_client=ado_mutation_client,
            escalation_reviewer=escalation_reviewer,
            git_diff_failed=cached_git_failed,
            execution_error=cached_exec_err if cached_decision.execution_mode == EXEC_MODE_GIT_DIFF_ERROR else None,
            max_tool_calls=args.max_tool_calls,
            timeout_seconds=args.timeout_seconds,
            elapsed_seconds=total_elapsed,
            output_json=args.output_json,
            resolved_policy=cached_policy,
            stacked_target_warning=stacked_warning,
        )

    pr_metadata: Optional[dict[str, Any]] = None
    filtered_context: Optional[FilteredReviewContextPayload] = None
    work_items: list[dict[str, Any]] = []
    git_diff_failed = False
    execution_error: Optional[str] = None
    cached_decision: Optional[PreFlightShortCircuitDecision] = None
    preflight_elapsed_prior = 0.0
    evalset_summary = ""

    cache_path = Path(args.preflight_cache) if args.preflight_cache else None
    if args.mode == "auto" and cache_path is not None and cache_path.is_file():
        try:
            cache_data = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(cache_data.get("resolved_policy"), dict):
                resolved_policy = ResolvedReviewPolicy.from_dict(cache_data["resolved_policy"])
            cached_decision = PreFlightShortCircuitDecision.from_dict(cache_data["decision"])
            filtered_context = FilteredReviewContextPayload.from_dict(cache_data["filtered_context"])
            work_items = list(cache_data.get("work_items") or [])
            pr_metadata = cache_data.get("pr_metadata")
            pr_title = str(cache_data.get("pr_title") or pr_title)
            pr_desc = str(cache_data.get("pr_description") or pr_desc)
            git_diff_failed = bool(cache_data.get("git_diff_failed", False))
            execution_error = cache_data.get("execution_error")
            preflight_elapsed_prior = float(cache_data.get("preflight_elapsed_seconds", 0.0))
            evalset_summary = str(cache_data.get("evalset_summary") or "")
        except Exception as exc:
            print(f"[WARN] Ignoring unreadable preflight cache {cache_path}: {exc}", file=sys.stderr)
            cached_decision = None
            filtered_context = None

    if filtered_context is None and resolved_policy.review_mode == "off":
        filtered_context = FilteredReviewContextPayload(
            changed_files=[],
            included_files=[],
            excluded_noise_files=[],
            truncated_files=[],
            filtered_diff="",
            raw_diff_chars=0,
            sent_diff_chars=0,
            source_diff_truncated=False,
            max_total_diff_chars=args.max_diff_chars,
        )
        cached_decision = evaluate_preflight(
            pr_metadata=None,
            expected_source_commit=expected_source_commit,
            env_is_draft=env_is_draft,
            enforce_pr_gates=False,
            git_diff_failed=False,
            git_diff_error=None,
            filtered_context=filtered_context,
            work_items=[],
            review_mode=resolved_policy.review_mode,
            review_environment=resolved_policy.review_environment,
            check_diff=False,
        )

    if filtered_context is None:
        if ado_read_client is not None:
            try:
                pr_metadata = ado_read_client.fetch_pull_request()
                pr_title = str(pr_metadata.get("title") or pr_title)
                pr_desc = str(pr_metadata.get("description") or pr_desc)
            except Exception as exc:
                print(f"[WARN] Failed to fetch PR metadata via REST: {exc}", file=sys.stderr)

        early_check = evaluate_preflight(
            pr_metadata=pr_metadata,
            expected_source_commit=expected_source_commit,
            env_is_draft=env_is_draft,
            enforce_pr_gates=False,
            git_diff_failed=False,
            git_diff_error=None,
            filtered_context=FilteredReviewContextPayload(
                changed_files=[],
                included_files=[],
                excluded_noise_files=[],
                truncated_files=[],
                filtered_diff="",
                raw_diff_chars=0,
                sent_diff_chars=0,
                source_diff_truncated=False,
                max_total_diff_chars=args.max_diff_chars,
            ),
            work_items=[],
            review_mode=resolved_policy.review_mode,
            review_environment=resolved_policy.review_environment,
            check_diff=False,
        )
        if not early_check.should_run_ai and early_check.verdict in (SKIPPED_DRAFT, SKIPPED_SUPERSEDED):
            try:
                early_changed = _git_changed_files(repo_root, args.base_ref, args.head_ref)
                early_raw_diff = _git_diff_patch(repo_root, args.base_ref, args.head_ref, max_chars=2_000_000)
                filtered_context = build_filtered_diff_payload(
                    changed_files=early_changed,
                    raw_diff=early_raw_diff,
                    policy=noise_policy,
                )
            except Exception:
                filtered_context = FilteredReviewContextPayload(
                    changed_files=[],
                    included_files=[],
                    excluded_noise_files=[],
                    truncated_files=[],
                    filtered_diff="",
                    raw_diff_chars=0,
                    sent_diff_chars=0,
                    source_diff_truncated=False,
                    max_total_diff_chars=args.max_diff_chars,
                )
            cached_decision = early_check
        else:
            changed_files: list[str] = []
            raw_diff = ""
            try:
                changed_files = _git_changed_files(repo_root, args.base_ref, args.head_ref)
                raw_diff = _git_diff_patch(repo_root, args.base_ref, args.head_ref, max_chars=2_000_000)
            except Exception as exc:
                execution_error = f"Merge-base git diff failed: {exc}"
                print(f"##vso[task.logissue type=warning]{execution_error}; forcing human escalation.", file=sys.stderr)
                git_diff_failed = True

            filtered_context = build_filtered_diff_payload(
                changed_files=changed_files,
                raw_diff=raw_diff,
                policy=noise_policy,
            )
            evalset_summary = summarize_evalset_diffs(raw_diff)
            commit_msgs = _git_commit_messages(repo_root, args.base_ref, args.head_ref) if not git_diff_failed else ""
            if ado_read_client is not None:
                work_items = ado_read_client.fetch_linked_work_items(
                    fallback_texts=(pr_title, pr_desc, commit_msgs, filtered_context.filtered_diff)
                )
            else:
                work_items = [
                    {"id": wid, "title": f"AB#{wid}", "description": f"Referenced AB#{wid}", "acceptance_criteria": ""}
                    for wid in extract_work_item_ids_from_text(pr_title, pr_desc, commit_msgs)
                ]
            enforce_pr_gates = bool(args.enforce_preflight or pr_id_int > 0 or args.mode == "preflight")
            cached_decision = evaluate_preflight(
                pr_metadata=pr_metadata,
                expected_source_commit=expected_source_commit,
                env_is_draft=env_is_draft,
                enforce_pr_gates=enforce_pr_gates,
                git_diff_failed=git_diff_failed,
                git_diff_error=execution_error,
                filtered_context=filtered_context,
                work_items=work_items,
                review_mode=resolved_policy.review_mode,
                review_environment=resolved_policy.review_environment,
                evalset_summary=evalset_summary,
            )

    assert filtered_context is not None
    assert cached_decision is not None

    if args.mode == "preflight":
        elapsed = time.monotonic() - t_start
        if cache_path is not None:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_payload = {
                "resolved_policy": resolved_policy.to_dict(),
                "review_environment": resolved_policy.review_environment,
                "review_mode": resolved_policy.review_mode,
                "human_override_permitted": resolved_policy.human_override_permitted,
                "decision": cached_decision.to_dict(),
                "filtered_context": filtered_context.to_dict(),
                "work_items": work_items,
                "pr_metadata": pr_metadata,
                "pr_title": pr_title,
                "pr_description": pr_desc,
                "git_diff_failed": git_diff_failed,
                "execution_error": execution_error,
                "evalset_summary": evalset_summary,
                "preflight_elapsed_seconds": round(elapsed, 3),
            }
            cache_path.write_text(json.dumps(cache_payload, indent=2, ensure_ascii=False), encoding="utf-8")
        skip_wif = "false" if cached_decision.should_run_ai else "true"
        print(f"##vso[task.setvariable variable=SKIP_PR_REVIEW_WIF]{skip_wif}")
        print(
            f"[INFO] Pre-flight check completed in {elapsed:.3f}s: "
            f"env={resolved_policy.review_environment} mode={resolved_policy.review_mode} "
            f"execution_mode={cached_decision.execution_mode} should_run_ai={cached_decision.should_run_ai}"
        )
        return 0

    stacked_warning = check_stacked_target_branch_warning(
        str((pr_metadata or {}).get("targetRefName") or args.target_branch or "")
    )

    if not cached_decision.should_run_ai:
        total_elapsed = preflight_elapsed_prior + (time.monotonic() - t_start)
        return _finalize_short_circuit_execution(
            decision=cached_decision,
            filtered_context=filtered_context,
            work_items=work_items,
            pr_metadata=pr_metadata,
            ado_client=ado_mutation_client,
            escalation_reviewer=escalation_reviewer,
            git_diff_failed=git_diff_failed,
            execution_error=execution_error,
            max_tool_calls=args.max_tool_calls,
            timeout_seconds=args.timeout_seconds,
            elapsed_seconds=total_elapsed,
            output_json=args.output_json,
            resolved_policy=resolved_policy,
            stacked_target_warning=stacked_warning,
        )

    skill_dir = resolve_skill_dir(repo_root, fallback_skill_dir)
    review_result: Optional[PRReviewResult] = None
    session_stats: dict[str, Any] = {"tool_calls_count": 0, "subagents_spawned": 0, "token_usage": None}
    if not git_diff_failed:
        custom_rules = load_custom_rules(repo_root, fallback_skill_dir)
        prompt = build_review_prompt(
            pr_title=pr_title,
            pr_description=pr_desc,
            base_ref=args.base_ref,
            head_ref=args.head_ref,
            changed_files=filtered_context.changed_files,
            diff_patch=filtered_context.filtered_diff,
            work_items=work_items,
            custom_rules=custom_rules,
            excluded_noise_files=filtered_context.excluded_noise_files,
            truncated_files=filtered_context.truncated_files,
            max_tool_calls=args.max_tool_calls,
            evalset_summary=evalset_summary,
        )
        try:
            review_result = _run_coroutine_with_termination_signals(
                execute_antigravity_review(
                    repo_root=repo_root,
                    skill_dir=skill_dir,
                    prompt=prompt,
                    base_ref=args.base_ref,
                    head_ref=args.head_ref,
                    vertex_project=args.vertex_project,
                    vertex_location=args.vertex_location,
                    model=args.model,
                    timeout_seconds=args.timeout_seconds,
                    max_tool_calls=args.max_tool_calls,
                    session_stats=session_stats,
                )
            )
            if review_result is None:
                execution_error = "EmptyStructuredOutput: Antigravity SDK returned no PRReviewResult payload"
                print(f"##vso[task.logissue type=warning]{execution_error}", file=sys.stderr)
        except InterruptedError as exc:
            print(f"[INFO] {exc}", file=sys.stderr)
            return 130
        except (ValidationError, Exception) as exc:
            execution_error = f"{type(exc).__name__}: {exc}"
            print(
                f"##vso[task.logissue type=warning]Antigravity SDK execution failed or returned invalid schema ({execution_error})",
                file=sys.stderr,
            )
            review_result = None

    linked_wi_ids = [int(w["id"]) for w in work_items if w.get("id") and int(w["id"]) > 0]
    verdict = compute_deterministic_verdict(
        review_result,
        changed_files=filtered_context.changed_files,
        git_diff_failed=git_diff_failed,
        source_diff_truncated=filtered_context.source_diff_truncated,
        excluded_noise_files=filtered_context.excluded_noise_files,
    )
    diag_summary = build_diagnostic_summary(
        verdict,
        review_result,
        changed_files=filtered_context.changed_files,
        git_diff_failed=git_diff_failed,
        execution_error=execution_error,
        excluded_noise_files=filtered_context.excluded_noise_files,
        source_diff_truncated=filtered_context.source_diff_truncated,
        truncated_files=filtered_context.truncated_files,
        short_circuit_work_item_ids=linked_wi_ids if review_result is None else None,
    )
    allow_dev_deploy = can_allow_ambiguous_dev_deploy(
        diag_summary,
        review_result,
        changed_files=filtered_context.changed_files,
        excluded_noise_files=filtered_context.excluded_noise_files,
        git_diff_failed=git_diff_failed,
        execution_error=execution_error,
    )
    needs_confirm = compute_needs_human_dev_deploy_confirm(
        verdict=verdict,
        review_environment=resolved_policy.review_environment,
        review_mode=resolved_policy.review_mode,
        allow_ambiguous_dev_deploy=allow_dev_deploy,
        git_diff_failed=git_diff_failed,
        execution_error=execution_error,
    )
    exit_code = 1 if (verdict == CLEAR_FAIL and resolved_policy.review_mode == "mandatory") else 0
    total_elapsed = preflight_elapsed_prior + (time.monotonic() - t_start)
    telemetry = ReviewEfficiencyTelemetrySummary(
        execution_mode=EXEC_MODE_SINGLE_PASS_AI,
        ai_invoked=True,
        subagents_spawned=0,
        changed_files_total=len(filtered_context.changed_files),
        diff_included_files=len(filtered_context.included_files),
        excluded_noise_files=len(filtered_context.excluded_noise_files),
        raw_diff_chars=filtered_context.raw_diff_chars,
        sent_diff_chars=filtered_context.sent_diff_chars,
        diff_budget_chars=filtered_context.max_total_diff_chars,
        source_diff_truncated=filtered_context.source_diff_truncated,
        tool_calls_count=int(session_stats.get("tool_calls_count") or 0),
        max_tool_calls=args.max_tool_calls,
        elapsed_seconds=total_elapsed,
        token_usage=session_stats.get("token_usage"),
    )
    effective_timeout = args.timeout_seconds if args.timeout_seconds > 0 else float(DEFAULT_REVIEW_TIMEOUT_SECONDS)
    if stacked_warning:
        safe_stacked_warning = _sanitize_vso_single_line(stacked_warning, max_chars=400)
        print(f"##vso[task.logissue type=warning]{safe_stacked_warning}", file=sys.stderr)
    print(
        format_console_diagnostics(
            diag_summary,
            result=review_result,
            execution_error=execution_error,
            review_environment=resolved_policy.review_environment,
            review_mode=resolved_policy.review_mode,
            stacked_target_warning=stacked_warning,
        )
    )
    print(format_efficiency_telemetry(telemetry, timeout_seconds=effective_timeout))
    _emit_ado_verdict(
        verdict,
        diag_summary.concise_pipeline_summary,
        allow_ambiguous_dev_deploy=allow_dev_deploy,
        review_environment=resolved_policy.review_environment,
        review_mode=resolved_policy.review_mode,
        needs_human_dev_deploy_confirm=needs_confirm,
    )
    _write_output_json_report(
        args.output_json,
        verdict=verdict,
        diag_summary=diag_summary,
        filtered_context=filtered_context,
        git_diff_failed=git_diff_failed,
        execution_error=execution_error,
        telemetry=telemetry,
        review_result=review_result,
        allow_ambiguous_dev_deploy=allow_dev_deploy,
        review_environment=resolved_policy.review_environment,
        review_mode=resolved_policy.review_mode,
        human_override_permitted=resolved_policy.human_override_permitted,
        needs_human_dev_deploy_confirm=needs_confirm,
        exit_code=exit_code,
        warnings=[stacked_warning] if stacked_warning else [],
    )

    if ado_mutation_client is not None:
        ado_mutation_client.apply_verdict_actions(
            verdict,
            review_result,
            escalation_reviewer=escalation_reviewer,
            changed_files=filtered_context.changed_files,
            execution_error=execution_error,
            git_diff_failed=git_diff_failed,
            excluded_noise_files=filtered_context.excluded_noise_files,
            source_diff_truncated=filtered_context.source_diff_truncated,
            truncated_files=filtered_context.truncated_files,
            short_circuit_work_item_ids=linked_wi_ids if review_result is None else None,
            review_environment=resolved_policy.review_environment,
            review_mode=resolved_policy.review_mode,
            stacked_target_warning=stacked_warning,
        )

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
