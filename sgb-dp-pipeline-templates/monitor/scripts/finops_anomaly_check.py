#!/usr/bin/env python3
"""Daily FinOps cost anomaly evaluator over certified BigQuery serving views (AB#56678).

Runs in `sgb-dp-finops-anomaly` as the read-only `sa-ado-finops-probe` service account (`roles/bigquery.jobUser` on
`ssg-prj-data-{dev,prod}` + `roles/bigquery.dataViewer` on `serving`, zero billing-account IAM dependency):
queries `<billing_project>.<dataset>.finops_daily_costs` in BigQuery `EU`, skips cleanly when daily billing export rows
for `target_date` are delayed, flags anomalies when BOTH `daily_cost_eur >= rolling_7d_avg * (1 + pct_threshold)` and
`delta_eur >= min_delta_eur`, and posts `[DEV]` / `[PROD]` alerts to `https://chat.googleapis.com/`.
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
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

DATA_PROJECTS = {"dev": "ssg-prj-data-dev", "prod": "ssg-prj-data-prod"}
BQ_LOCATION = "EU"
CHAT_WEBHOOK_PREFIX = "https://chat.googleapis.com/"
PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{4,29}$")
DATASET_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,1023}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class DailyCostRow:
    usage_date: str; project_id: str; project_name: str; environment: str; daily_cost_eur: float


@dataclass
class ProjectEvaluation:
    project_id: str; project_name: str; environment: str
    daily_cost_eur: float; rolling_avg_eur: float; delta_eur: float; pct_increase: float
    prior_days_count: int; status: str; is_anomaly: bool


@dataclass
class EvaluationReport:
    target_date: str; billing_project: str; dataset: str; window_days: int
    pct_threshold: float; min_delta_eur: float; status: str; total_daily_cost_eur: float
    projects: list[ProjectEvaluation] = field(default_factory=list)
    anomalies: list[ProjectEvaluation] = field(default_factory=list)


def _gcloud(*args: str) -> tuple[bool, str]:
    exe = shutil.which("gcloud")
    if not exe:
        return False, ""
    res = subprocess.run([exe, *args], capture_output=True, text=True)
    return res.returncode == 0, str(res.stdout or "").strip()


def _http(method: str, url: str, headers: dict[str, str] | None = None, body: bytes | None = None,
          timeout: float = 60) -> tuple[int, str]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")[:500]
    except urllib.error.URLError as exc:
        raise OSError(str(exc.reason)) from exc


def query_daily_costs(
    billing_project: str, dataset: str, target_date: str, window_days: int,
    gcloud: Callable[..., tuple[bool, str]] | None = None,
    http: Callable[..., tuple[int, str]] | None = None,
) -> list[DailyCostRow]:
    if not PROJECT_ID_RE.match(billing_project):
        raise ValueError(f"Invalid GCP project_id: {billing_project!r}")
    if not DATASET_ID_RE.match(dataset):
        raise ValueError(f"Invalid BigQuery dataset: {dataset!r}")
    if not DATE_RE.match(target_date):
        raise ValueError(f"Invalid target_date (expected YYYY-MM-DD): {target_date!r}")

    ok, token = (gcloud or _gcloud)("auth", "print-access-token")
    if not ok or not token:
        raise RuntimeError("Failed to obtain GCP access token via gcloud auth print-access-token")

    sql = (
        "SELECT CAST(usage_date AS STRING) AS usage_date, project_id, "
        "COALESCE(ANY_VALUE(project_name), project_id) AS project_name, "
        "COALESCE(ANY_VALUE(environment), 'unknown') AS environment, "
        "ROUND(SUM(net_cost_eur), 4) AS daily_cost_eur "
        f"FROM `{billing_project}.{dataset}.finops_daily_costs` "
        "WHERE usage_date BETWEEN DATE_SUB(@target_date, INTERVAL @window_days DAY) AND @target_date "
        "GROUP BY usage_date, project_id ORDER BY project_id, usage_date"
    )
    payload = {
        "query": sql, "useLegacySql": False, "location": BQ_LOCATION, "timeoutMs": 60000, "parameterMode": "NAMED",
        "queryParameters": [
            {"name": "target_date", "parameterType": {"type": "DATE"}, "parameterValue": {"value": target_date}},
            {"name": "window_days", "parameterType": {"type": "INT64"}, "parameterValue": {"value": str(window_days)}},
        ],
    }
    url = f"https://bigquery.googleapis.com/bigquery/v2/projects/{billing_project}/queries"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}
    status, raw = (http or _http)("POST", url, headers, json.dumps(payload).encode("utf-8"), 65)
    if status != 200:
        raise RuntimeError(f"BigQuery queries API failed with HTTP {status}: {raw[:250]}")
    data = json.loads(raw or "{}")
    if not data.get("jobComplete", False):
        raise RuntimeError("BigQuery query did not complete within timeout")

    rows: list[DailyCostRow] = []
    for item in data.get("rows") or []:
        cells = item.get("f") or []
        if len(cells) >= 5:
            rows.append(DailyCostRow(
                usage_date=str(cells[0].get("v") or ""), project_id=str(cells[1].get("v") or ""),
                project_name=str(cells[2].get("v") or ""), environment=str(cells[3].get("v") or "unknown"),
                daily_cost_eur=float(cells[4].get("v") or 0.0),
            ))
    return rows


def evaluate_anomalies(
    rows: list[DailyCostRow], target_date: str, billing_project: str, dataset: str = "serving",
    window_days: int = 7, pct_threshold: float = 0.50, min_delta_eur: float = 20.0,
    skip_on_missing_export: bool = True, project_thresholds: dict[str, dict[str, float]] | None = None,
) -> EvaluationReport:
    overrides = project_thresholds or {}
    if not any(r.usage_date == target_date for r in rows) and skip_on_missing_export:
        return EvaluationReport(
            target_date=target_date, billing_project=billing_project, dataset=dataset, window_days=window_days,
            pct_threshold=pct_threshold, min_delta_eur=min_delta_eur, status="skipped_missing_export",
            total_daily_cost_eur=0.0,
        )

    by_project: dict[str, list[DailyCostRow]] = {}
    for row in rows:
        if row.project_id:
            by_project.setdefault(row.project_id, []).append(row)

    evaluations: list[ProjectEvaluation] = []
    anomalies: list[ProjectEvaluation] = []
    total_daily = 0.0
    for project_id in sorted(by_project):
        proj_rows = by_project[project_id]
        latest = proj_rows[-1]
        on_target = next((r for r in proj_rows if r.usage_date == target_date), None)
        prior_costs = [r.daily_cost_eur for r in proj_rows if r.usage_date < target_date]
        rolling_avg = round(sum(prior_costs) / len(prior_costs), 4) if prior_costs else 0.0

        if on_target is None and skip_on_missing_export:
            evaluations.append(ProjectEvaluation(
                project_id=project_id, project_name=latest.project_name, environment=latest.environment,
                daily_cost_eur=0.0, rolling_avg_eur=rolling_avg, delta_eur=0.0, pct_increase=0.0,
                prior_days_count=len(prior_costs), status="skipped_missing_export", is_anomaly=False,
            ))
            continue

        daily_cost = round(on_target.daily_cost_eur if on_target else 0.0, 4)
        total_daily = round(total_daily + daily_cost, 4)
        delta = round(daily_cost - rolling_avg, 4)
        pct_inc = round((delta / rolling_avg) * 100.0, 1) if rolling_avg > 0 else (100.0 if daily_cost > 0 else 0.0)
        cfg = overrides.get(project_id) or {}
        ceiling = round(rolling_avg * (1.0 + float(cfg.get("pct_threshold", pct_threshold))), 4)
        is_anom = (daily_cost >= ceiling) and (delta >= float(cfg.get("min_delta_eur", min_delta_eur)))
        ref = on_target or latest
        item = ProjectEvaluation(
            project_id=project_id, project_name=ref.project_name, environment=ref.environment,
            daily_cost_eur=daily_cost, rolling_avg_eur=rolling_avg, delta_eur=delta, pct_increase=pct_inc,
            prior_days_count=len(prior_costs), status="anomaly" if is_anom else "ok", is_anomaly=is_anom,
        )
        evaluations.append(item)
        if is_anom:
            anomalies.append(item)

    return EvaluationReport(
        target_date=target_date, billing_project=billing_project, dataset=dataset, window_days=window_days,
        pct_threshold=pct_threshold, min_delta_eur=min_delta_eur, status="anomaly" if anomalies else "ok",
        total_daily_cost_eur=total_daily, projects=evaluations, anomalies=anomalies,
    )


def decide_message(report: EvaluationReport, notify: str) -> str:
    if notify == "never":
        return ""
    if report.status == "skipped_missing_export":
        return "skipped" if notify == "always" else ""
    return "anomaly" if report.anomalies else ("summary" if notify == "always" else "")


def format_message(kind: str, report: EvaluationReport, env: str, run_link: str) -> str:
    tag = f"[{env.upper()}][SGB-DP][FinOps]"
    lines: list[str] = []
    if kind == "anomaly":
        mention = "<users/all> " if env == "prod" else ""
        lines.append(f"{mention}*{tag} Cost anomaly detected* ({report.target_date}): "
                     f"{len(report.anomalies)} project(s) breached threshold (total EUR {report.total_daily_cost_eur:.2f})")
        for item in report.anomalies:
            lines.append(f"• `{item.project_id}` ({item.environment}): EUR {item.daily_cost_eur:.2f} vs "
                         f"{report.window_days}d avg EUR {item.rolling_avg_eur:.2f} "
                         f"(+EUR {item.delta_eur:.2f} / +{item.pct_increase:.1f}%)")
        lines.append("Owner group: `grp-sgb-platform-engineers@sgb-smit.group`")
    elif kind == "skipped":
        lines.append(f"*{tag} Billing export delayed* ({report.target_date}): 0 rows in `{report.dataset}.finops_daily_costs`; skipped cleanly")
    else:
        lines.append(f"*{tag} Daily spend OK* ({report.target_date}): EUR {report.total_daily_cost_eur:.2f} across {len(report.projects)} project(s), 0 anomalies")
    if run_link:
        lines.append(f"<{run_link}|Pipeline run>")
    return "\n".join(lines)


def post_chat(webhook: str, text: str, http: Callable[..., tuple[int, str]] | None = None) -> bool:
    if not webhook.startswith(CHAT_WEBHOOK_PREFIX):
        print("FAIL the Chat webhook is not a chat.googleapis.com URL; nothing sent")
        return False
    try:
        status, _ = (http or _http)("POST", webhook, {"Content-Type": "application/json; charset=UTF-8"},
                                    json.dumps({"text": text}).encode("utf-8"), 30)
    except (TimeoutError, OSError) as exc:
        print(f"FAIL posting to Google Chat: {type(exc).__name__}")
        return False
    if status != 200:
        print(f"FAIL posting to Google Chat: HTTP {status}")
        return False
    return True


def _run_url() -> str:
    col = os.environ.get("SYSTEM_COLLECTIONURI", "").rstrip("/")
    proj = os.environ.get("SYSTEM_TEAMPROJECT", "")
    bld = os.environ.get("BUILD_BUILDID", "")
    return f"{col}/{urllib.parse.quote(proj)}/_build/results?buildId={bld}" if (col and proj and bld) else ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--env", choices=sorted(DATA_PROJECTS), default="prod")
    parser.add_argument("--billing-project", default="", help="defaults to ssg-prj-data-<env>")
    parser.add_argument("--dataset", default="serving")
    parser.add_argument("--target-date", default="", help="YYYY-MM-DD (defaults to UTC yesterday)")
    parser.add_argument("--window-days", type=int, default=7)
    parser.add_argument("--pct-threshold", type=float, default=0.50)
    parser.add_argument("--min-delta-eur", type=float, default=20.0)
    parser.add_argument("--thresholds-json", default="", help="optional per-project threshold overrides JSON")
    parser.add_argument("--notify", choices=["auto", "always", "never"], default="auto")
    parser.add_argument("--report", type=Path, help="write evaluation JSON report here")
    args = parser.parse_args(argv)

    billing_project = args.billing_project or DATA_PROJECTS[args.env]
    target_date = args.target_date or (datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=1)).isoformat()
    overrides = json.loads(args.thresholds_json) if args.thresholds_json.strip() else {}

    rows = query_daily_costs(billing_project, args.dataset, target_date, args.window_days)
    report = evaluate_anomalies(
        rows, target_date=target_date, billing_project=billing_project, dataset=args.dataset,
        window_days=args.window_days, pct_threshold=args.pct_threshold, min_delta_eur=args.min_delta_eur,
        project_thresholds=overrides,
    )
    print(f"FinOps evaluation for {target_date} ({billing_project}.{args.dataset}): status={report.status}, "
          f"projects={len(report.projects)}, anomalies={len(report.anomalies)}, total_eur={report.total_daily_cost_eur:.2f}")
    for item in report.anomalies:
        print(f"##vso[task.logissue type=warning]FinOps anomaly on {item.project_id}: "
              f"EUR {item.daily_cost_eur:.2f} vs {report.window_days}d avg EUR {item.rolling_avg_eur:.2f}")
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(asdict(report), indent=2), encoding="utf-8")

    kind = decide_message(report, args.notify)
    if kind:
        webhook = os.environ.get("GCHAT_WEBHOOK_URL", "").strip()
        webhook = "" if webhook.startswith("$(") else webhook
        if not webhook:
            print("##vso[task.logissue type=warning]GCHAT_WEBHOOK_URL is not set; no Chat message sent")
        elif post_chat(webhook, format_message(kind, report, args.env, _run_url())):
            print(f"Chat message sent ({kind})")
    if report.anomalies:
        print("##vso[task.complete result=SucceededWithIssues;]FinOps cost anomaly detected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
