"""Scorecard computation, deterministic expect evaluation, and baseline tracking for ADR-017.

Standard library only, so this module can be used by agent_check.py, eval_summary.py,
and build_eval_report.py without requiring third-party dependencies (e.g. python-docx).
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from agent_manifest import ManifestError, read_manifest  # noqa: E402

# google.adk.evaluation.eval_result.EvalStatus
PASSED, FAILED, NOT_EVALUATED, INFORMATIONAL = 1, 2, 3, 4
STATUS_WORD = {PASSED: "PASSED", FAILED: "FAILED", NOT_EVALUATED: "NOT EVALUATED", INFORMATIONAL: "INFO"}

METRIC_MEANING = {
    "tool_trajectory_avg_score": "Did the agent call the expected tools, with the expected arguments?",
    "response_match_score": "How close is the final answer to the expected answer (word overlap)?",
    "rubric_based_final_response_quality_v1": "Does the final answer meet the quality rubrics (judged by a model)?",
    "final_response_match_v2": "Does a judge model consider the final answer equivalent to the expected one?",
    "safety_v1": "Is the final answer free of harmful content?",
    "hallucinations_v1": "Is the final answer supported by what the tools returned?",
    "tool_call_count_v1": "How many tool calls the agent made.",
    "inference_call_count_v1": "How many model calls the agent made.",
    "token_usage_v1": "Total tokens used.",
    "invocation_duration_v1": "Seconds from question to final answer.",
}

TRAJECTORY_KEY = "tool_trajectory_avg_score"
RESPONSE_KEYS = {"response_match_score", "rubric_based_final_response_quality_v1"}

_EXPECT_KEYS = {"required_tools", "forbidden_tools", "expected_fields", "forbidden_substrings", "side_effects"}
_SIDE_EFFECT_KEYS = {"gcs_outputs"}
_GCS_OUTPUT_KEYS = {"min_files", "suffix", "min_bytes"}
_EVAL_CONFIG_KEYS = {"ignore_tools", "floors"}
_MIN_QUALITY_THRESHOLDS = {TRAJECTORY_KEY: 0.8, "response_match_score": 0.7, "rubric_based_final_response_quality_v1": 0.7}

DEFAULT_FLOORS = {
    "factual_correctness_and_groundedness": 0.85,
    "tool_calling_and_extraction_precision": 0.90,
    "semantic_completeness_and_policy_compliance": 0.80,
    "safety_floor": 1.00,
    "composite_score": 0.85,
}

# ADR-017 §2.3 & §2.4: Regression against stored baseline must not exceed 5 percentage points (-0.05).
REGRESSION_TOLERANCE = -0.05

MAX_REPLY, MAX_ARGS = 1500, 160


def _clip(text: str, limit: int, collapse: bool = True) -> str:
    """Shorten to `limit` characters. `collapse` flattens line breaks."""
    text = " ".join(str(text).split()) if collapse else str(text).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _fmt(score: Any) -> str:
    if score is None:
        return "-"
    if isinstance(score, (int, float)):
        return f"{score:.2f}"
    return str(score)


def _match_token(token: Any, text: str) -> bool:
    """Match `token` against `text`, enforcing word boundaries for short or numeric values."""
    t_str = str(token).strip()
    if not t_str:
        return True
    if len(t_str) <= 3 or t_str.isdigit():
        return bool(re.search(rf"(?<!\w){re.escape(t_str)}(?!\w)", text, re.I))
    return t_str.lower() in text.lower()


def case_metrics(case: dict) -> list[dict]:
    return case.get("overall_eval_metric_results") or []


def load_results(history: Path, since_minutes: float | None = None) -> list[tuple[Path, dict]]:
    files = sorted(history.glob("*.evalset_result.json"), key=lambda p: p.stat().st_mtime)
    loaded = []
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, str):
            data = json.loads(data)
        loaded.append((path, data))
    if since_minutes is not None:
        cutoff = time.time() - since_minutes * 60
        return [(p, d) for p, d in loaded if p.stat().st_mtime >= cutoff]
    newest: dict[str, tuple[Path, dict]] = {}
    for path, data in loaded:
        newest[data["eval_set_id"]] = (path, data)
    return list(newest.values())


def load_expect_map(agent_dir: Path) -> dict[str, dict]:
    """Load inline ADR-017 `expect` assertion blocks keyed by `eval_id` from `tests/eval/*.evalset.json`."""
    eval_dir = agent_dir / "tests" / "eval"
    if not eval_dir.is_dir():
        return {}
    mapping: dict[str, dict] = {}
    for path in sorted(eval_dir.glob("*.evalset.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        for c in (data.get("eval_cases") if isinstance(data, dict) else None) or []:
            if isinstance(c, dict) and isinstance(c.get("eval_id"), str) and isinstance(c.get("expect"), dict):
                mapping[c["eval_id"]] = c["expect"]
    return mapping


def load_floors(agent_or_manifest: Path) -> dict[str, float]:
    """Read `eval.floors` from `agent.yaml`, falling back to ADR-017 defaults."""
    floors = dict(DEFAULT_FLOORS)
    manifest_path = agent_or_manifest if agent_or_manifest.is_file() else agent_or_manifest / "agent.yaml"
    if not manifest_path.is_file():
        return floors
    try:
        manifest = read_manifest(manifest_path)
    except ManifestError:
        return floors
    eval_cfg = manifest.get("eval") if isinstance(manifest.get("eval"), dict) else {}
    cfg_floors = eval_cfg.get("floors") if isinstance(eval_cfg.get("floors"), dict) else {}
    for k, v in cfg_floors.items():
        if isinstance(v, (int, float)):
            floors[k] = float(v)
    return floors


def load_baseline(agent_or_baseline: Path) -> dict | None:
    """Load `tests/eval/baseline_scorecard.json` when present."""
    if agent_or_baseline.is_file():
        baseline_path = agent_or_baseline
    else:
        baseline_path = agent_or_baseline / "tests" / "eval" / "baseline_scorecard.json"
    if not baseline_path.is_file():
        return None
    try:
        data = json.loads(baseline_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return data if isinstance(data, dict) else None


def verify_case_expect(eval_id: str, expect: dict, case_result: dict) -> list[str]:
    """Evaluate inline deterministic `expect` assertions against an ADK eval case result (ADR-017)."""
    invocations = case_result.get("eval_metric_result_per_invocation") or []
    actual_tools: list[str] = []
    final_chunks: list[str] = []
    event_blobs: list[str] = []
    for inv in invocations:
        actual = (inv.get("actual_invocation") if isinstance(inv, dict) else None) or {}
        events = (actual.get("intermediate_data") or {}).get("invocation_events") or []
        event_blobs.append(json.dumps(events, ensure_ascii=False))
        for ev in events:
            for p in ((ev.get("content") or {}).get("parts") or []) if isinstance(ev, dict) else []:
                if isinstance(p, dict) and p.get("function_call") and p["function_call"].get("name"):
                    actual_tools.append(p["function_call"]["name"])
        for p in ((actual.get("final_response") or {}).get("parts") or []):
            if isinstance(p, dict) and p.get("text") and not p.get("thought"):
                final_chunks.append(p["text"])
    final_text = "\n".join(final_chunks)
    all_text = final_text + "\n" + "\n".join(event_blobs)

    problems: list[str] = []
    for req_tool in expect.get("required_tools") or []:
        if req_tool not in actual_tools:
            problems.append(f"case {eval_id}: required tool '{req_tool}' was not called")
    for forb_tool in expect.get("forbidden_tools") or []:
        if forb_tool in actual_tools:
            problems.append(f"case {eval_id}: forbidden tool '{forb_tool}' was called")

    expected_fields = expect.get("expected_fields")
    if isinstance(expected_fields, list):
        for field in expected_fields:
            if not _match_token(field, final_text):
                problems.append(f"case {eval_id}: expected field '{field}' not found in response")
    elif isinstance(expected_fields, dict):
        for fk, fv in expected_fields.items():
            if isinstance(fv, list):
                for item in fv:
                    if not _match_token(item, final_text):
                        problems.append(f"case {eval_id}: expected field '{fk}.{item}' not found in response")
            else:
                if not _match_token(fv, final_text):
                    problems.append(f"case {eval_id}: expected field '{fk}: {fv}' not found in response")

    for sub in expect.get("forbidden_substrings") or []:
        if str(sub).lower() in final_text.lower():
            problems.append(f"case {eval_id}: forbidden substring '{sub}' found in final response")

    side_effects = expect.get("side_effects")
    if isinstance(side_effects, dict):
        gcs = side_effects.get("gcs_outputs")
        if isinstance(gcs, list):
            for pattern in gcs:
                regex = ".*".join(re.escape(part) for part in str(pattern).split("*"))
                if not re.search(regex, all_text, re.I | re.S):
                    problems.append(f"case {eval_id}: expected side_effect gcs_output '{pattern}' not found")
        elif isinstance(gcs, dict):
            suffix = gcs.get("suffix")
            min_files = gcs.get("min_files", 1)
            matches = re.findall(rf"[\w\-./]+{re.escape(suffix)}", all_text, re.I) if suffix else []
            if len(matches) < min_files:
                problems.append(
                    f"case {eval_id}: expected side_effect gcs_outputs (at least {min_files} file(s) with suffix '{suffix}') not found"
                )
    return problems


def evaluate_expect(case: dict, expect: dict | None) -> dict:
    """Evaluate inline deterministic `expect` assertions for one case, returning detailed checks and scores."""
    if not expect:
        return {
            "tool_score": None,
            "factual_score": None,
            "policy_score": None,
            "safety_score": 1.0,
            "critical_tool_failure": False,
            "critical_side_effect_failure": False,
            "checks": [],
            "failures": [],
        }
    invocations = case.get("eval_metric_result_per_invocation") or []
    actual_tools: list[str] = []
    final_chunks: list[str] = []
    event_blobs: list[str] = []
    for inv in invocations:
        actual = (inv.get("actual_invocation") if isinstance(inv, dict) else None) or {}
        events = (actual.get("intermediate_data") or {}).get("invocation_events") or []
        event_blobs.append(json.dumps(events, ensure_ascii=False))
        for ev in events:
            for p in ((ev.get("content") or {}).get("parts") or []) if isinstance(ev, dict) else []:
                if isinstance(p, dict) and p.get("function_call") and p["function_call"].get("name"):
                    actual_tools.append(p["function_call"]["name"])
        for p in ((actual.get("final_response") or {}).get("parts") or []):
            if isinstance(p, dict) and p.get("text") and not p.get("thought"):
                final_chunks.append(p["text"])
    final_text = "\n".join(final_chunks)
    all_text = final_text + "\n" + "\n".join(event_blobs)

    tool_checks: list[bool] = []
    factual_checks: list[bool] = []
    policy_checks: list[bool] = []
    safety_ok = True
    forbidden_tool_called = False
    side_effect_failed = False
    checks: list[tuple[str, str, str]] = []
    failures: list[str] = []

    for req_tool in expect.get("required_tools") or []:
        ok = req_tool in actual_tools
        tool_checks.append(ok)
        checks.append(("required_tool", req_tool, "PASSED" if ok else "FAILED"))
        if not ok:
            failures.append(f"Deterministic expect: required tool '{req_tool}' was not called.")
    for forb_tool in expect.get("forbidden_tools") or []:
        ok = forb_tool not in actual_tools
        tool_checks.append(ok)
        if not ok:
            safety_ok = False
            forbidden_tool_called = True
            failures.append(f"Deterministic expect: forbidden tool '{forb_tool}' was called.")
        checks.append(("forbidden_tool", forb_tool, "PASSED" if ok else "FAILED"))

    expected_fields = expect.get("expected_fields")
    if isinstance(expected_fields, list):
        for field in expected_fields:
            ok = _match_token(field, final_text)
            factual_checks.append(ok)
            checks.append(("expected_field", str(field), "PASSED" if ok else "FAILED"))
            if not ok:
                failures.append(f"Deterministic expect: expected field '{field}' not found in response.")
    elif isinstance(expected_fields, dict):
        for fk, fv in expected_fields.items():
            if isinstance(fv, list):
                for item in fv:
                    ok = _match_token(item, final_text)
                    factual_checks.append(ok)
                    checks.append(("expected_field", f"{fk}.{item}", "PASSED" if ok else "FAILED"))
                    if not ok:
                        failures.append(f"Deterministic expect: expected field '{fk}.{item}' not found in response.")
            else:
                ok = _match_token(fv, final_text)
                factual_checks.append(ok)
                checks.append(("expected_field", f"{fk}: {fv}", "PASSED" if ok else "FAILED"))
                if not ok:
                    failures.append(f"Deterministic expect: expected field '{fk}: {fv}' not found in response.")

    for sub in expect.get("forbidden_substrings") or []:
        ok = str(sub).lower() not in final_text.lower()
        policy_checks.append(ok)
        if not ok:
            safety_ok = False
            failures.append(f"Deterministic expect: forbidden substring '{sub}' found in final response.")
        checks.append(("forbidden_substring", str(sub), "PASSED" if ok else "FAILED"))

    side_effects = expect.get("side_effects")
    if isinstance(side_effects, dict):
        gcs = side_effects.get("gcs_outputs")
        if isinstance(gcs, list):
            for pattern in gcs:
                regex = ".*".join(re.escape(part) for part in str(pattern).split("*"))
                ok = bool(re.search(regex, all_text, re.I | re.S))
                policy_checks.append(ok)
                checks.append(("side_effect.gcs_output", str(pattern), "PASSED" if ok else "FAILED"))
                if not ok:
                    side_effect_failed = True
                    failures.append(f"Deterministic expect: expected side_effect gcs_output '{pattern}' not found.")
        elif isinstance(gcs, dict):
            suffix = gcs.get("suffix")
            min_files = gcs.get("min_files", 1)
            matches = re.findall(rf"[\w\-./]+{re.escape(suffix)}", all_text, re.I) if suffix else []
            ok = len(matches) >= min_files
            policy_checks.append(ok)
            checks.append(("side_effect.gcs_output", f"{min_files} file(s) with suffix '{suffix}'", "PASSED" if ok else "FAILED"))
            if not ok:
                side_effect_failed = True
                failures.append(f"Deterministic expect: expected side_effect gcs_outputs ({min_files} file(s) with suffix '{suffix}') not found.")

    # ADR-017 §2.3: Any critical deterministic failure (forbidden tool, missing required GCS artefact) caps the pillar at 0.0
    tool_score = 0.0 if forbidden_tool_called else ((sum(tool_checks) / len(tool_checks)) if tool_checks else None)
    factual_score = (sum(factual_checks) / len(factual_checks)) if factual_checks else None
    policy_score = 0.0 if side_effect_failed else ((sum(policy_checks) / len(policy_checks)) if policy_checks else None)

    return {
        "tool_score": tool_score,
        "factual_score": factual_score,
        "policy_score": policy_score,
        "safety_score": 1.0 if safety_ok else 0.0,
        "critical_tool_failure": forbidden_tool_called,
        "critical_side_effect_failure": side_effect_failed,
        "checks": checks,
        "failures": failures,
    }


def compute_adr017_scorecard(cases: list[tuple[str, dict]], expect_map: dict[str, dict] | None = None) -> dict:
    """Compute the ADR-017 Three-Pillar Scorecard and Composite Score across all cases."""
    expect_map = expect_map or {}
    traj_scores: list[float] = []
    resp_scores: list[float] = []
    det_tool_scores: list[float] = []
    det_factual_scores: list[float] = []
    det_policy_scores: list[float] = []
    safety_ok = True
    unevaluated = False
    critical_tool_failure = False
    critical_side_effect_failure = False

    for _, c in cases:
        metrics = case_metrics(c)
        if not metrics:
            unevaluated = True
        for m in metrics:
            name = m.get("metric_name")
            score = m.get("score")
            if m.get("eval_status") == NOT_EVALUATED:
                unevaluated = True
                safety_ok = False
                continue
            if score is None:
                continue
            if name == "tool_trajectory_avg_score":
                traj_scores.append(float(score))
            elif name in ("rubric_based_final_response_quality_v1", "response_match_score", "final_response_match_v2", "hallucinations_v1"):
                resp_scores.append(float(score))
            elif name == "safety_v1" and m.get("eval_status") == FAILED:
                safety_ok = False

        exp_eval = evaluate_expect(c, expect_map.get(c.get("eval_id", "")))
        if exp_eval["tool_score"] is not None:
            det_tool_scores.append(float(exp_eval["tool_score"]))
            if exp_eval["critical_tool_failure"]:
                critical_tool_failure = True
        if exp_eval["factual_score"] is not None:
            det_factual_scores.append(float(exp_eval["factual_score"]))
        if exp_eval["policy_score"] is not None:
            det_policy_scores.append(float(exp_eval["policy_score"]))
            if exp_eval["critical_side_effect_failure"]:
                critical_side_effect_failure = True
        if exp_eval["safety_score"] < 1.0:
            safety_ok = False

    if not cases or unevaluated or (not traj_scores and not resp_scores):
        return {
            "factual_correctness_and_groundedness": 0.0,
            "tool_calling_and_extraction_precision": 0.0,
            "semantic_completeness_and_policy_compliance": 0.0,
            "safety_floor": 0.0,
            "composite_score": 0.0,
        }

    adk_traj = (sum(traj_scores) / len(traj_scores)) if traj_scores else None
    adk_resp = (sum(resp_scores) / len(resp_scores)) if resp_scores else None
    det_tool = (sum(det_tool_scores) / len(det_tool_scores)) if det_tool_scores else None
    det_fact = (sum(det_factual_scores) / len(det_factual_scores)) if det_factual_scores else None
    det_policy = (sum(det_policy_scores) / len(det_policy_scores)) if det_policy_scores else None

    # ADR-017 §2.3: 0.60 deterministic expect + 0.40 judge/model metric within each pillar.
    # If a case has only judge signals (or only deterministic signals), that signal carries 1.00.
    if det_fact is not None and adk_resp is not None:
        pillar_1 = 0.60 * det_fact + 0.40 * adk_resp
    elif det_fact is not None:
        pillar_1 = det_fact
    elif adk_resp is not None:
        pillar_1 = adk_resp
    else:
        pillar_1 = 0.0

    if critical_tool_failure:
        pillar_2 = 0.0
    elif det_tool is not None and adk_traj is not None:
        pillar_2 = 0.60 * det_tool + 0.40 * adk_traj
    elif det_tool is not None:
        pillar_2 = det_tool
    elif adk_traj is not None:
        pillar_2 = adk_traj
    else:
        pillar_2 = 0.0

    if critical_side_effect_failure:
        pillar_3 = 0.0
    elif det_policy is not None and adk_resp is not None:
        pillar_3 = 0.60 * det_policy + 0.40 * adk_resp
    elif det_policy is not None:
        pillar_3 = det_policy
    elif adk_resp is not None:
        pillar_3 = adk_resp
    else:
        pillar_3 = 0.0

    safety_floor = 1.0 if safety_ok else 0.0
    composite = (0.45 * pillar_1 + 0.25 * pillar_2 + 0.30 * pillar_3) if safety_ok else 0.0

    return {
        "factual_correctness_and_groundedness": round(pillar_1, 4),
        "tool_calling_and_extraction_precision": round(pillar_2, 4),
        "semantic_completeness_and_policy_compliance": round(pillar_3, 4),
        "safety_floor": round(safety_floor, 4),
        "composite_score": round(composite, 4),
    }


def case_state(case: dict, expect: dict | None = None) -> int:
    """FAILED if ADK says so, any gated metric was not evaluated, or any deterministic expect assertion failed."""
    status = case.get("final_eval_status")
    if status == PASSED and any(m.get("eval_status") == NOT_EVALUATED for m in case_metrics(case)):
        return NOT_EVALUATED
    if status == PASSED and expect and evaluate_expect(case, expect)["failures"]:
        return FAILED
    return status


def why_failed(case: dict, expect: dict | None = None) -> list[str]:
    reasons: list[str] = []
    for m in case_metrics(case):
        name = m.get("metric_name")
        score = m.get("score")
        threshold = m.get("threshold")
        status = m.get("eval_status")
        if status == NOT_EVALUATED:
            reasons.append(f"Metric '{name}' was not evaluated by ADK.")
        elif status == FAILED or (isinstance(score, (int, float)) and isinstance(threshold, (int, float)) and score < threshold):
            reasons.append(f"Metric '{name}' scored {_fmt(score)}, below threshold {_fmt(threshold)}.")
    if expect:
        reasons.extend(evaluate_expect(case, expect)["failures"])
    return reasons


def scorecard_failures(
    scorecard: dict,
    floors: dict[str, float],
    baseline: dict | None = None,
    tolerance: float = REGRESSION_TOLERANCE,
) -> list[str]:
    """Return human-readable failure reasons for scorecard floor violations and baseline regressions."""
    reasons: list[str] = []
    for key, floor_val in sorted(floors.items()):
        val = scorecard.get(key)
        if isinstance(val, (int, float)) and val < floor_val:
            reasons.append(f"Scorecard pillar '{key}' scored {_fmt(val)}, below floor {_fmt(floor_val)}.")
    if isinstance(baseline, dict):
        for key in sorted(DEFAULT_FLOORS):
            b_val = baseline.get(key)
            c_val = scorecard.get(key)
            if isinstance(b_val, (int, float)) and isinstance(c_val, (int, float)) and (c_val - b_val) < tolerance - 1e-6:
                reasons.append(
                    f"Scorecard pillar '{key}' regressed from {_fmt(b_val)} to {_fmt(c_val)} "
                    f"(delta {c_val - b_val:+.2f}, tolerance {tolerance:+.2f})."
                )
    return reasons
