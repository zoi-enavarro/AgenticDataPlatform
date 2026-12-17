#!/usr/bin/env python3
"""Daily SAP Datasphere & Dataform pipeline health probe posting to Google Chat webhooks (AB#57302).

Runs in `sgb-dp-data-probe` as the read-only `sa-ado-data-probe` service account (`roles/bigquery.jobUser`,
`roles/dataform.viewer`, `roles/run.viewer`, `roles/bigquery.dataViewer` on `prelanding_sap`, and
`roles/secretmanager.secretAccessor` on `google-chat-alerts-webhook-url`):
- Checks the latest Cloud Run v2 execution of `job-sap-datasphere-dlt-ingest` (`europe-west3`).
- Queries `<data_project>.prelanding_sap._table_refresh_status` (`EU`) for failed, stale, or anomalous tables.
- Queries Dataform `sgb-data-model` (`europe-west3`) latest workflow invocation and lists failed actions/assertions.
- Posts formatted `[DEV]` / `[PROD]` alerts to Google Chat incoming webhook (`https://chat.googleapis.com/`).
Zero row payloads or secret values are ever printed, stored, or sent.
"""

from __future__ import annotations

import argparse
import base64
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
PLACEHOLDER_MARKER = "PLACEHOLDER_UPDATE_IN_CONSOLE"
PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{4,29}$")
DATASET_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,1023}$")
RESOURCE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,128}$")
MAX_ITEMS_LISTED = 10


@dataclass(frozen=True)
class SapJobStatus:
    job_name: str
    execution_name: str
    state: str  # OK | FAILED | STALE | MISSING | RUNNING
    completion_time: str
    age_hours: float | None
    failed_count: int
    detail: str = ""


@dataclass(frozen=True)
class SapTableIssue:
    table_name: str
    last_run_status: str
    freshness_lag_hours: int | None
    is_volume_anomaly: bool
    anomaly_reason: str = ""
    error_summary: str = ""


@dataclass(frozen=True)
class DataformFailedAction:
    target: str
    is_assertion: bool
    failure_reason: str = ""


@dataclass(frozen=True)
class DataformStatus:
    repository: str
    invocation_id: str
    state: str  # SUCCEEDED | FAILED | STALE | MISSING | RUNNING | CANCELLED
    start_time: str
    age_hours: float | None
    failed_actions: list[DataformFailedAction] = field(default_factory=list)
    detail: str = ""


@dataclass
class ProbeReport:
    env: str
    data_project: str
    region: str
    checked_at: str
    status: str  # ok | warning | failed
    sap_job: SapJobStatus
    sap_tables_total: int = 0
    sap_failed_tables: list[SapTableIssue] = field(default_factory=list)
    sap_stale_tables: list[SapTableIssue] = field(default_factory=list)
    sap_anomaly_tables: list[SapTableIssue] = field(default_factory=list)
    dataform: DataformStatus | None = None
    probe_errors: list[str] = field(default_factory=list)


def _gcloud(*args: str) -> tuple[bool, str]:
    exe = shutil.which("gcloud")
    if not exe:
        return False, ""
    res = subprocess.run([exe, *args], capture_output=True, text=True)
    return res.returncode == 0, str(res.stdout or "").strip()


def _http(
    method: str,
    url: str,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 60,
) -> tuple[int, str]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")[:500]
    except urllib.error.URLError as exc:
        raise OSError(str(exc.reason)) from exc


def _parse_iso(ts: str) -> datetime.datetime | None:
    raw = (ts or "").strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.datetime.fromisoformat(raw)
        return dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def _age_hours(ts: str, now: datetime.datetime) -> float | None:
    dt = _parse_iso(ts)
    if dt is None:
        return None
    return round(max(0.0, (now - dt).total_seconds() / 3600.0), 1)


def _get_token(gcloud: Callable[..., tuple[bool, str]] | None = None) -> str:
    ok, token = (gcloud or _gcloud)("auth", "print-access-token")
    if not ok or not token:
        raise RuntimeError("Failed to obtain GCP access token via gcloud auth print-access-token")
    return token


def _validate_inputs(data_project: str, region: str, sap_job_name: str, dataset: str, dataform_repo: str) -> None:
    if not PROJECT_ID_RE.match(data_project):
        raise ValueError(f"Invalid GCP project_id: {data_project!r}")
    if not RESOURCE_ID_RE.match(region):
        raise ValueError(f"Invalid GCP region: {region!r}")
    if not RESOURCE_ID_RE.match(sap_job_name):
        raise ValueError(f"Invalid Cloud Run job name: {sap_job_name!r}")
    if not DATASET_ID_RE.match(dataset):
        raise ValueError(f"Invalid BigQuery dataset: {dataset!r}")
    if not RESOURCE_ID_RE.match(dataform_repo):
        raise ValueError(f"Invalid Dataform repository ID: {dataform_repo!r}")


def check_sap_cloud_run_job(
    data_project: str,
    region: str,
    job_name: str,
    token: str,
    *,
    now: datetime.datetime,
    stale_hours: int = 26,
    check_freshness: bool = True,
    http: Callable[..., tuple[int, str]] | None = None,
) -> SapJobStatus:
    url = (
        f"https://run.googleapis.com/v2/projects/{data_project}/locations/{region}"
        f"/jobs/{job_name}/executions?pageSize=5"
    )
    status, raw = (http or _http)("GET", url, {"Authorization": f"Bearer {token}"}, None, 30)
    if status != 200:
        raise RuntimeError(f"Cloud Run executions API failed with HTTP {status}: {raw[:200]}")

    executions = (json.loads(raw or "{}") or {}).get("executions") or []
    if not executions:
        return SapJobStatus(
            job_name=job_name,
            execution_name="",
            state="MISSING" if check_freshness else "OK",
            completion_time="",
            age_hours=None,
            failed_count=0,
            detail="No Cloud Run executions found",
        )

    latest = executions[0]
    exec_name = str(latest.get("name") or "").rsplit("/", 1)[-1]
    failed_count = int(latest.get("failedCount") or 0)
    succeeded_count = int(latest.get("succeededCount") or 0)
    completion_time = str(latest.get("completionTime") or "")
    create_time = str(latest.get("createTime") or "")
    conditions = latest.get("conditions") or []
    completed_cond = next((c for c in conditions if c.get("type") == "Completed"), {})
    cond_state = str(completed_cond.get("state") or "")
    cond_msg = str(completed_cond.get("message") or "")[:180]

    if not completion_time and cond_state not in ("CONDITION_SUCCEEDED", "CONDITION_FAILED"):
        return SapJobStatus(
            job_name=job_name,
            execution_name=exec_name,
            state="RUNNING",
            completion_time="",
            age_hours=_age_hours(create_time, now),
            failed_count=failed_count,
            detail="Latest execution still in progress",
        )

    age = _age_hours(completion_time or create_time, now)
    if failed_count > 0 or cond_state == "CONDITION_FAILED" or (succeeded_count == 0 and cond_state != "CONDITION_SUCCEEDED"):
        return SapJobStatus(
            job_name=job_name,
            execution_name=exec_name,
            state="FAILED",
            completion_time=completion_time,
            age_hours=age,
            failed_count=max(failed_count, 1),
            detail=cond_msg or "Cloud Run job exited with failure",
        )

    if check_freshness and stale_hours > 0 and age is not None and age > float(stale_hours):
        return SapJobStatus(
            job_name=job_name,
            execution_name=exec_name,
            state="STALE",
            completion_time=completion_time,
            age_hours=age,
            failed_count=0,
            detail=f"Last successful run was {age:.1f}h ago (threshold {stale_hours}h)",
        )

    return SapJobStatus(
        job_name=job_name,
        execution_name=exec_name,
        state="OK",
        completion_time=completion_time,
        age_hours=age,
        failed_count=0,
    )


def query_sap_table_refresh_status(
    data_project: str,
    prelanding_dataset: str,
    token: str,
    *,
    stale_hours: int = 26,
    check_freshness: bool = True,
    http: Callable[..., tuple[int, str]] | None = None,
) -> tuple[int, list[SapTableIssue], list[SapTableIssue], list[SapTableIssue]]:
    sql = (
        "SELECT table_name, last_run_status, "
        "CAST(freshness_lag_hours AS INT64) AS freshness_lag_hours, "
        "COALESCE(is_volume_anomaly, FALSE) AS is_volume_anomaly, "
        "COALESCE(SUBSTR(anomaly_reason, 1, 180), '') AS anomaly_reason, "
        "COALESCE(SUBSTR(last_error_message, 1, 180), '') AS error_summary "
        f"FROM `{data_project}.{prelanding_dataset}._table_refresh_status` "
        "ORDER BY table_name"
    )
    payload = {"query": sql, "useLegacySql": False, "location": BQ_LOCATION, "timeoutMs": 60000}
    url = f"https://bigquery.googleapis.com/bigquery/v2/projects/{data_project}/queries"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}
    status, raw = (http or _http)("POST", url, headers, json.dumps(payload).encode("utf-8"), 65)
    if status != 200:
        raise RuntimeError(f"BigQuery _table_refresh_status query failed with HTTP {status}: {raw[:200]}")

    data = json.loads(raw or "{}")
    if not data.get("jobComplete", False):
        raise RuntimeError("BigQuery _table_refresh_status query did not complete within timeout")

    rows = data.get("rows") or []
    failed: list[SapTableIssue] = []
    stale: list[SapTableIssue] = []
    anomalies: list[SapTableIssue] = []
    for item in rows:
        cells = item.get("f") or []
        if len(cells) < 6:
            continue
        lag_raw = cells[2].get("v")
        lag = int(lag_raw) if lag_raw is not None and str(lag_raw) != "" else None
        is_anom = str(cells[3].get("v") or "").lower() == "true"
        issue = SapTableIssue(
            table_name=str(cells[0].get("v") or ""),
            last_run_status=str(cells[1].get("v") or ""),
            freshness_lag_hours=lag,
            is_volume_anomaly=is_anom,
            anomaly_reason=str(cells[4].get("v") or ""),
            error_summary=str(cells[5].get("v") or ""),
        )
        if issue.last_run_status == "FAILED":
            failed.append(issue)
        elif check_freshness and stale_hours > 0 and (lag is None or lag > stale_hours):
            stale.append(issue)
        if issue.is_volume_anomaly:
            anomalies.append(issue)

    return len(rows), failed, stale, anomalies


def check_dataform_workflows(
    data_project: str,
    region: str,
    repo_name: str,
    token: str,
    *,
    now: datetime.datetime,
    stale_hours: int = 26,
    check_freshness: bool = True,
    http: Callable[..., tuple[int, str]] | None = None,
) -> DataformStatus:
    base = f"https://dataform.googleapis.com/v1beta1/projects/{data_project}/locations/{region}/repositories/{repo_name}"
    url = f"{base}/workflowInvocations?pageSize=10&orderBy={urllib.parse.quote('invocationTiming.startTime desc')}"
    headers = {"Authorization": f"Bearer {token}"}
    status, raw = (http or _http)("GET", url, headers, None, 30)
    if status != 200:
        raise RuntimeError(f"Dataform workflowInvocations API failed with HTTP {status}: {raw[:200]}")

    invocations = (json.loads(raw or "{}") or {}).get("workflowInvocations") or []
    if not invocations:
        return DataformStatus(
            repository=repo_name,
            invocation_id="",
            state="MISSING" if check_freshness else "SUCCEEDED",
            start_time="",
            age_hours=None,
            detail="No Dataform workflow invocations found",
        )

    # Prefer the most recent terminal invocation so an in-flight manual run does not hide a prior failure
    terminal = next((inv for inv in invocations if inv.get("state") in ("SUCCEEDED", "FAILED", "CANCELLED")), None)
    chosen = terminal or invocations[0]
    inv_full_name = str(chosen.get("name") or "")
    inv_id = inv_full_name.rsplit("/", 1)[-1]
    inv_state = str(chosen.get("state") or "UNKNOWN")
    timing = chosen.get("invocationTiming") or {}
    start_time = str(timing.get("startTime") or "")
    end_time = str(timing.get("endTime") or start_time)
    age = _age_hours(end_time, now)

    failed_actions: list[DataformFailedAction] = []
    if inv_state == "FAILED" and inv_full_name:
        q_url = f"https://dataform.googleapis.com/v1beta1/{inv_full_name}:query?pageSize=100"
        q_status, q_raw = (http or _http)("GET", q_url, headers, None, 30)
        if q_status == 200:
            for action in (json.loads(q_raw or "{}") or {}).get("workflowInvocationActions") or []:
                if action.get("state") == "FAILED":
                    target_obj = action.get("target") or {}
                    schema = str(target_obj.get("schema") or "")
                    name = str(target_obj.get("name") or "")
                    target_str = f"{schema}.{name}" if schema else name
                    reason = str(action.get("failureReason") or "").splitlines()[0][:160] if action.get("failureReason") else ""
                    failed_actions.append(
                        DataformFailedAction(
                            target=target_str or "unknown_action",
                            is_assertion="assertion" in schema.lower(),
                            failure_reason=reason,
                        )
                    )

    if inv_state in ("FAILED", "CANCELLED"):
        return DataformStatus(
            repository=repo_name,
            invocation_id=inv_id,
            state=inv_state,
            start_time=start_time,
            age_hours=age,
            failed_actions=failed_actions,
            detail=f"{len(failed_actions)} failed action(s)" if failed_actions else f"Invocation ended in {inv_state}",
        )

    if check_freshness and stale_hours > 0 and age is not None and age > float(stale_hours):
        return DataformStatus(
            repository=repo_name,
            invocation_id=inv_id,
            state="STALE",
            start_time=start_time,
            age_hours=age,
            detail=f"Last successful Dataform run was {age:.1f}h ago (threshold {stale_hours}h)",
        )

    return DataformStatus(
        repository=repo_name,
        invocation_id=inv_id,
        state=inv_state,
        start_time=start_time,
        age_hours=age,
    )


def fetch_webhook_from_secret_manager(
    data_project: str,
    secret_id: str,
    token: str,
    *,
    http: Callable[..., tuple[int, str]] | None = None,
) -> str:
    if not secret_id or not RESOURCE_ID_RE.match(secret_id):
        return ""
    url = f"https://secretmanager.googleapis.com/v1/projects/{data_project}/secrets/{secret_id}/versions/latest:access"
    status, raw = (http or _http)("GET", url, {"Authorization": f"Bearer {token}"}, None, 20)
    if status != 200:
        print(f"##vso[task.logissue type=warning]Secret Manager lookup for {secret_id} returned HTTP {status}")
        return ""
    b64_data = str(((json.loads(raw or "{}") or {}).get("payload") or {}).get("data") or "")
    if not b64_data:
        return ""
    return base64.b64decode(b64_data).decode("utf-8", errors="replace").strip()


def resolve_webhook(
    data_project: str,
    secret_id: str,
    token: str,
    *,
    env_webhook: str | None = None,
    http: Callable[..., tuple[int, str]] | None = None,
) -> str:
    candidate = (env_webhook if env_webhook is not None else os.environ.get("GCHAT_WEBHOOK_URL", "")).strip()
    if candidate.startswith("$("):
        candidate = ""
    if not candidate and secret_id:
        candidate = fetch_webhook_from_secret_manager(data_project, secret_id, token, http=http)
    if not candidate or PLACEHOLDER_MARKER in candidate:
        return ""
    return candidate


def evaluate_overall_status(report: ProbeReport) -> str:
    sap_failed = report.sap_job.state in ("FAILED", "STALE", "MISSING") or bool(report.sap_failed_tables) or bool(report.sap_stale_tables)
    df_failed = report.dataform is not None and report.dataform.state in ("FAILED", "CANCELLED", "STALE", "MISSING")
    if sap_failed or df_failed or report.probe_errors:
        return "failed"
    if report.sap_anomaly_tables:
        return "warning"
    return "ok"


def decide_message(report: ProbeReport, notify: str) -> str:
    if notify == "never":
        return ""
    if report.status in ("failed", "warning"):
        return report.status
    return "summary" if notify == "always" else ""


def format_message(kind: str, report: ProbeReport, run_link: str) -> str:
    tag = f"[{report.env.upper()}][SGB-DP][Data-Probe]"
    lines: list[str] = []
    if kind == "failed":
        mention = "<users/all> " if report.env == "prod" else ""
        lines.append(f"{mention}*{tag} Data pipeline failure detected* (`{report.data_project}`)")
    elif kind == "warning":
        lines.append(f"*{tag} Data pipeline volume anomaly warning* (`{report.data_project}`)")
    else:
        lines.append(
            f"*{tag} Daily data pipelines OK* (`{report.data_project}`): "
            f"SAP job {report.sap_job.state} ({report.sap_tables_total} tables), "
            f"Dataform {report.dataform.state if report.dataform else 'N/A'}"
        )

    if report.sap_job.state in ("FAILED", "STALE", "MISSING"):
        lines.append(
            f"• *SAP Cloud Run Job* `{report.sap_job.job_name}`: *{report.sap_job.state}*"
            + (f" ({report.sap_job.detail})" if report.sap_job.detail else "")
        )
    for tbl in report.sap_failed_tables[:MAX_ITEMS_LISTED]:
        err = f" - {tbl.error_summary}" if tbl.error_summary else ""
        lines.append(f"• *SAP Table FAILED*: `{tbl.table_name}`{err}")
    if len(report.sap_failed_tables) > MAX_ITEMS_LISTED:
        lines.append(f"• +{len(report.sap_failed_tables) - MAX_ITEMS_LISTED} more failed SAP tables")

    for tbl in report.sap_stale_tables[:MAX_ITEMS_LISTED]:
        lag = f"{tbl.freshness_lag_hours}h lag" if tbl.freshness_lag_hours is not None else "never refreshed"
        lines.append(f"• *SAP Table STALE*: `{tbl.table_name}` ({lag})")
    if len(report.sap_stale_tables) > MAX_ITEMS_LISTED:
        lines.append(f"• +{len(report.sap_stale_tables) - MAX_ITEMS_LISTED} more stale SAP tables")

    for tbl in report.sap_anomaly_tables[:MAX_ITEMS_LISTED]:
        reason = f" - {tbl.anomaly_reason}" if tbl.anomaly_reason else ""
        lines.append(f"• *SAP Volume Anomaly*: `{tbl.table_name}`{reason}")

    if report.dataform and report.dataform.state in ("FAILED", "CANCELLED", "STALE", "MISSING"):
        lines.append(
            f"• *Dataform* `{report.dataform.repository}`: *{report.dataform.state}*"
            + (f" ({report.dataform.detail})" if report.dataform.detail else "")
        )
        for act in report.dataform.failed_actions[:MAX_ITEMS_LISTED]:
            kind_lbl = "Assertion" if act.is_assertion else "Model"
            reason = f" - {act.failure_reason}" if act.failure_reason else ""
            lines.append(f"  - {kind_lbl} `{act.target}`{reason}")
        if len(report.dataform.failed_actions) > MAX_ITEMS_LISTED:
            lines.append(f"  - +{len(report.dataform.failed_actions) - MAX_ITEMS_LISTED} more failed Dataform actions")

    for err in report.probe_errors:
        lines.append(f"• *Probe Error*: {err}")

    df_url = (
        f"https://console.cloud.google.com/bigquery/dataform/locations/{report.region}"
        f"/repositories/{report.dataform.repository if report.dataform else 'sgb-data-model'}"
        f"/workflows?project={report.data_project}"
    )
    run_job_url = (
        f"https://console.cloud.google.com/run/jobs/details/{report.region}"
        f"/{report.sap_job.job_name}/executions?project={report.data_project}"
    )
    links = [f"<{run_job_url}|SAP Cloud Run Job>", f"<{df_url}|Dataform Workflows>"]
    if run_link:
        links.append(f"<{run_link}|Pipeline run>")
    lines.append(" | ".join(links))
    return "\n".join(lines)


def post_chat(webhook: str, text: str, http: Callable[..., tuple[int, str]] | None = None) -> bool:
    if not webhook.startswith(CHAT_WEBHOOK_PREFIX):
        print("FAIL the Chat webhook is not a chat.googleapis.com URL; nothing sent")
        return False
    try:
        status, _ = (http or _http)(
            "POST",
            webhook,
            {"Content-Type": "application/json; charset=UTF-8"},
            json.dumps({"text": text}).encode("utf-8"),
            30,
        )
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


def run_probe(
    *,
    env: str,
    data_project: str,
    region: str,
    sap_job_name: str,
    prelanding_dataset: str,
    dataform_repo: str,
    stale_hours: int,
    check_freshness: bool,
    now: datetime.datetime | None = None,
    gcloud: Callable[..., tuple[bool, str]] | None = None,
    http: Callable[..., tuple[int, str]] | None = None,
) -> tuple[ProbeReport, str]:
    _validate_inputs(data_project, region, sap_job_name, prelanding_dataset, dataform_repo)
    checked_now = now or datetime.datetime.now(datetime.timezone.utc)
    token = _get_token(gcloud=gcloud)
    probe_errors: list[str] = []

    try:
        sap_job = check_sap_cloud_run_job(
            data_project,
            region,
            sap_job_name,
            token,
            now=checked_now,
            stale_hours=stale_hours,
            check_freshness=check_freshness,
            http=http,
        )
    except Exception as exc:  # noqa: BLE001
        probe_errors.append(f"SAP Cloud Run check failed: {exc}")
        sap_job = SapJobStatus(sap_job_name, "", "FAILED", "", None, 0, str(exc)[:180])

    total_tables = 0
    failed_tables: list[SapTableIssue] = []
    stale_tables: list[SapTableIssue] = []
    anomaly_tables: list[SapTableIssue] = []
    try:
        total_tables, failed_tables, stale_tables, anomaly_tables = query_sap_table_refresh_status(
            data_project,
            prelanding_dataset,
            token,
            stale_hours=stale_hours,
            check_freshness=check_freshness,
            http=http,
        )
    except Exception as exc:  # noqa: BLE001
        probe_errors.append(f"SAP _table_refresh_status query failed: {exc}")

    dataform: DataformStatus | None = None
    try:
        dataform = check_dataform_workflows(
            data_project,
            region,
            dataform_repo,
            token,
            now=checked_now,
            stale_hours=stale_hours,
            check_freshness=check_freshness,
            http=http,
        )
    except Exception as exc:  # noqa: BLE001
        probe_errors.append(f"Dataform workflow check failed: {exc}")
        dataform = DataformStatus(dataform_repo, "", "FAILED", "", None, [], str(exc)[:180])

    report = ProbeReport(
        env=env,
        data_project=data_project,
        region=region,
        checked_at=checked_now.isoformat(),
        status="ok",
        sap_job=sap_job,
        sap_tables_total=total_tables,
        sap_failed_tables=failed_tables,
        sap_stale_tables=stale_tables,
        sap_anomaly_tables=anomaly_tables,
        dataform=dataform,
        probe_errors=probe_errors,
    )
    report.status = evaluate_overall_status(report)
    return report, token


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--env", choices=sorted(DATA_PROJECTS), default="prod")
    parser.add_argument("--data-project", default="", help="defaults to ssg-prj-data-<env>")
    parser.add_argument("--region", default="europe-west3")
    parser.add_argument("--sap-job-name", default="job-sap-datasphere-dlt-ingest")
    parser.add_argument("--prelanding-dataset", default="prelanding_sap")
    parser.add_argument("--dataform-repo", default="sgb-data-model")
    parser.add_argument("--stale-hours", type=int, default=26)
    parser.add_argument("--webhook-secret-id", default="google-chat-alerts-webhook-url")
    parser.add_argument("--notify", choices=["auto", "always", "never"], default="auto")
    parser.add_argument("--report", type=Path, help="write JSON probe report here")
    args = parser.parse_args(argv)

    data_project = args.data_project or DATA_PROJECTS[args.env]
    check_freshness = args.env == "prod" and args.stale_hours > 0

    report, token = run_probe(
        env=args.env,
        data_project=data_project,
        region=args.region,
        sap_job_name=args.sap_job_name,
        prelanding_dataset=args.prelanding_dataset,
        dataform_repo=args.dataform_repo,
        stale_hours=args.stale_hours,
        check_freshness=check_freshness,
    )
    print(
        f"Data pipeline probe ({data_project}): status={report.status}, "
        f"sap_job={report.sap_job.state}, sap_tables_failed={len(report.sap_failed_tables)}, "
        f"sap_tables_stale={len(report.sap_stale_tables)}, sap_anomalies={len(report.sap_anomaly_tables)}, "
        f"dataform={report.dataform.state if report.dataform else 'N/A'}"
    )
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(asdict(report), indent=2), encoding="utf-8")

    kind = decide_message(report, args.notify)
    if kind:
        webhook = resolve_webhook(data_project, args.webhook_secret_id, token)
        if not webhook:
            print("##vso[task.logissue type=warning]Google Chat webhook not configured; no Chat message sent")
        elif post_chat(webhook, format_message(kind, report, _run_url())):
            print(f"Chat message sent ({kind})")

    if report.status == "failed":
        print("##vso[task.logissue type=error]Data pipeline probe detected failure(s)")
        return 1
    if report.status == "warning":
        print("##vso[task.complete result=SucceededWithIssues;]Data pipeline volume anomaly detected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
