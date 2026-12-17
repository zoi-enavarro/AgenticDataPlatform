#!/usr/bin/env python3
"""Scheduled Azure DevOps Pull Request review reminder notifier (AB#56076 US5).

Queries active, non-draft Pull Requests awaiting peer review across the 6 SGB platform repositories using
`SYSTEM_ACCESSTOKEN` and posts a concise review summary exclusively to `GCHAT_WEBHOOK_PR_REVIEWS` (the dedicated
**PR Review Tracking** Google Chat space), enforcing strict channel isolation from operational Platform Alerts.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

DEFAULT_REPOS = (
    "sgb-dp-platform",
    "sgb-dp-pipeline-templates",
    "sgb-dp-data-integrations",
    "sgb-dp-data-modelling",
    "sgb-dp-agents",
    "sgb-dp-mcp",
)
CHAT_WEBHOOK_PREFIX = "https://chat.googleapis.com/"
LOCAL_TZ = "Europe/Berlin"


@dataclass(frozen=True)
class PendingPrNotification:
    pull_request_id: int
    repository: str
    title: str
    author: str
    target_branch: str
    pending_reviewers: list[str]
    url: str


def _http(method: str, url: str, headers: dict[str, str] | None = None, body: bytes | None = None,
          timeout: float = 30) -> tuple[int, str]:
    request = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")[:500]
    except urllib.error.URLError as exc:
        raise OSError(str(exc.reason)) from exc


def _is_automated_reviewer(reviewer: dict) -> bool:
    display = str(reviewer.get("displayName") or "")
    unique = str(reviewer.get("uniqueName") or "")
    return "build service" in display.lower() or unique.startswith("Build\\")


def _short_branch(ref_name: str) -> str:
    prefix = "refs/heads/"
    return ref_name[len(prefix):] if ref_name.startswith(prefix) else ref_name


def filter_pending_prs(raw_prs: list[dict], repo: str, collection_uri: str, project: str) -> list[PendingPrNotification]:
    """Filter active ADO PR objects down to non-draft PRs awaiting human peer review."""
    base = f"{collection_uri.rstrip('/')}/{urllib.parse.quote(project)}/_git/{urllib.parse.quote(repo)}/pullrequest"
    pending: list[PendingPrNotification] = []

    for pr in raw_prs:
        status = str(pr.get("status") or "active").lower()
        if status not in ("active", "1") or bool(pr.get("isDraft", False)):
            continue

        human_reviewers = [
            r for r in (pr.get("reviewers") or [])
            if isinstance(r, dict) and not _is_automated_reviewer(r) and not bool(r.get("hasDeclined", False))
        ]
        # Skip PRs where a human reviewer already requested changes / waiting for author (vote < 0).
        if any(int(r.get("vote") or 0) < 0 for r in human_reviewers):
            continue

        approved = any(int(r.get("vote") or 0) >= 5 for r in human_reviewers)
        required_waiting = [
            str(r.get("displayName") or r.get("uniqueName") or "reviewer")
            for r in human_reviewers
            if int(r.get("vote") or 0) == 0 and bool(r.get("isRequired", False))
        ]
        if approved and not required_waiting:
            continue

        waiting_names = [
            str(r.get("displayName") or r.get("uniqueName") or "reviewer")
            for r in human_reviewers
            if int(r.get("vote") or 0) == 0
        ]
        if not waiting_names:
            waiting_names = ["(unassigned — needs reviewer)"]

        pr_id = int(pr["pullRequestId"])
        author = str((pr.get("createdBy") or {}).get("displayName") or "unknown")
        pending.append(
            PendingPrNotification(
                pull_request_id=pr_id,
                repository=repo,
                title=str(pr.get("title") or f"PR !{pr_id}"),
                author=author,
                target_branch=_short_branch(str(pr.get("targetRefName") or "refs/heads/main")),
                pending_reviewers=waiting_names,
                url=f"{base}/{pr_id}",
            )
        )
    return sorted(pending, key=lambda item: item.pull_request_id)


def fetch_pending_prs(
    collection_uri: str,
    project: str,
    token: str,
    repositories: list[str],
    http: Callable[..., tuple[int, str]] | None = None,
) -> list[PendingPrNotification]:
    results: list[PendingPrNotification] = []
    base = f"{collection_uri.rstrip('/')}/{urllib.parse.quote(project)}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    client = http or _http

    for repo in repositories:
        url = (
            f"{base}/_apis/git/repositories/{urllib.parse.quote(repo)}/pullrequests"
            "?searchCriteria.status=active&api-version=7.1"
        )
        status, body = client("GET", url, headers, None, 30)
        if status != 200:
            raise RuntimeError(f"ADO pullrequests API for {repo} failed with HTTP {status}")
        raw_prs = (json.loads(body or "{}")).get("value") or []
        results.extend(filter_pending_prs(raw_prs, repo, collection_uri, project))
    return results


def format_pr_review_message(items: list[PendingPrNotification], local_now: datetime.datetime) -> str:
    stamp = local_now.strftime("%d.%m. %H:%M")
    if not items:
        return f"*[SGB-DP][PR Reviews]* ({stamp}): No open Pull Requests awaiting review across platform repos."

    lines = [f"*[SGB-DP][PR Reviews] {len(items)} Pull Request(s) awaiting peer review* ({stamp}):"]
    for item in items:
        reviewers = ", ".join(item.pending_reviewers)
        lines.append(
            f"• <{item.url}|!{item.pull_request_id}> `{item.repository}` → `{item.target_branch}`: "
            f"{item.title} (by {item.author}; awaiting: {reviewers})"
        )
    return "\n".join(lines)


def post_pr_review_chat(
    pr_webhook: str,
    text: str,
    platform_alerts_webhook: str = "",
    http: Callable[..., tuple[int, str]] | None = None,
) -> bool:
    """Post exclusively to the PR Review Tracking space, enforcing distinctness from Platform Alerts."""
    if not pr_webhook.startswith(CHAT_WEBHOOK_PREFIX):
        print("FAIL GCHAT_WEBHOOK_PR_REVIEWS is not a chat.googleapis.com URL; nothing sent")
        return False
    if platform_alerts_webhook and pr_webhook == platform_alerts_webhook:
        print("FAIL GCHAT_WEBHOOK_PR_REVIEWS matches GCHAT_WEBHOOK_PLATFORM_ALERTS; refusing cross-channel post")
        return False
    try:
        status, _ = (http or _http)(
            "POST",
            pr_webhook,
            {"Content-Type": "application/json; charset=UTF-8"},
            json.dumps({"text": text}).encode("utf-8"),
            30,
        )
    except (TimeoutError, OSError) as exc:
        print(f"FAIL posting to PR Review Google Chat: {type(exc).__name__}")
        return False
    if status != 200:
        print(f"FAIL posting to PR Review Google Chat: HTTP {status}")
        return False
    return True


def _local_now() -> datetime.datetime:
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo(LOCAL_TZ))
    except Exception:
        return datetime.datetime.now(datetime.timezone.utc)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--repositories", default=",".join(DEFAULT_REPOS),
                        help="comma-separated SGB repository names")
    parser.add_argument("--notify", choices=["auto", "always", "never"], default="auto",
                        help="auto: post only when >=1 PR awaits review; always: post even when 0; never: dry run")
    parser.add_argument("--report", type=Path, help="write JSON list of pending PRs here")
    args = parser.parse_args(argv)

    collection = os.environ.get("SYSTEM_COLLECTIONURI", "").strip()
    project = os.environ.get("SYSTEM_TEAMPROJECT", "").strip()
    token = os.environ.get("SYSTEM_ACCESSTOKEN", "").strip()
    if not (collection and project and token):
        raise RuntimeError("SYSTEM_COLLECTIONURI, SYSTEM_TEAMPROJECT, and SYSTEM_ACCESSTOKEN are required")

    repos = [r.strip() for r in args.repositories.split(",") if r.strip()]
    items = fetch_pending_prs(collection, project, token, repos)
    print(f"Found {len(items)} active non-draft PR(s) awaiting peer review across {len(repos)} repositories")

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps([asdict(i) for i in items], indent=2), encoding="utf-8")

    should_send = args.notify == "always" or (args.notify == "auto" and bool(items))
    if should_send and args.notify != "never":
        pr_webhook = os.environ.get("GCHAT_WEBHOOK_PR_REVIEWS", "").strip()
        if pr_webhook.startswith("$("):
            pr_webhook = ""
        alerts_webhook = os.environ.get("GCHAT_WEBHOOK_PLATFORM_ALERTS", "").strip()
        if alerts_webhook.startswith("$("):
            alerts_webhook = ""
        if not pr_webhook:
            print("##vso[task.logissue type=warning]GCHAT_WEBHOOK_PR_REVIEWS is not set; no PR review message sent")
        elif post_pr_review_chat(pr_webhook, format_pr_review_message(items, _local_now()), alerts_webhook):
            print("PR review summary sent to dedicated PR Review Tracking space")
    else:
        print("No PR review Chat message sent this run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
