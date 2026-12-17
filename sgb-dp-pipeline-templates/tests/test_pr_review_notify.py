"""Unit tests for monitor/scripts/pr_review_notify.py and pipelines/pr-review-notify.yml (AB#56076 US5)."""

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "monitor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import pr_review_notify as prn  # noqa: E402


class PrFilteringAndFormattingTest(unittest.TestCase):
    def setUp(self):
        self.collection = "https://dev.azure.com/SGBSMIT"
        self.project = "SGBSMIT Agentic Data and AI Platform"

    def test_skips_draft_completed_rejected_and_already_approved_prs(self):
        raw_prs = [
            {
                "pullRequestId": 101,
                "status": "active",
                "isDraft": True,
                "title": "Draft PR",
                "targetRefName": "refs/heads/main",
                "createdBy": {"displayName": "Alice"},
                "reviewers": [{"displayName": "Bob", "vote": 0}],
            },
            {
                "pullRequestId": 102,
                "status": "completed",
                "isDraft": False,
                "title": "Merged PR",
                "targetRefName": "refs/heads/main",
                "createdBy": {"displayName": "Alice"},
                "reviewers": [{"displayName": "Bob", "vote": 0}],
            },
            {
                "pullRequestId": 103,
                "status": "active",
                "isDraft": False,
                "title": "Waiting on author PR",
                "targetRefName": "refs/heads/main",
                "createdBy": {"displayName": "Alice"},
                "reviewers": [{"displayName": "Bob", "vote": -5}, {"displayName": "Carol", "vote": 0}],
            },
            {
                "pullRequestId": 104,
                "status": "active",
                "isDraft": False,
                "title": "Already approved PR",
                "targetRefName": "refs/heads/main",
                "createdBy": {"displayName": "Alice"},
                "reviewers": [{"displayName": "Bob", "vote": 10}, {"displayName": "Carol", "vote": 0}],
            },
            {
                "pullRequestId": 105,
                "status": "active",
                "isDraft": False,
                "title": "[SGB-DP][Agents] Ready for peer review",
                "targetRefName": "refs/heads/develop",
                "createdBy": {"displayName": "Emerson Navarro"},
                "reviewers": [
                    {"displayName": "SGBSMIT Build Service", "uniqueName": "Build\\123", "vote": 0},
                    {"displayName": "Omar Safi", "vote": 0},
                    {"displayName": "Daniel Rauser", "vote": 0},
                ],
            },
        ]
        items = prn.filter_pending_prs(raw_prs, "sgb-dp-agents", self.collection, self.project)
        self.assertEqual([i.pull_request_id for i in items], [105])
        self.assertEqual(items[0].target_branch, "develop")
        self.assertEqual(items[0].pending_reviewers, ["Omar Safi", "Daniel Rauser"])
        self.assertIn("/_git/sgb-dp-agents/pullrequest/105", items[0].url)

    def test_keeps_approved_pr_when_required_reviewer_still_has_zero_vote(self):
        raw_prs = [
            {
                "pullRequestId": 200,
                "status": "active",
                "isDraft": False,
                "title": "[SGB-DP][Platform] Protected infra change",
                "targetRefName": "refs/heads/main",
                "createdBy": {"displayName": "Emerson"},
                "reviewers": [
                    {"displayName": "Optional Peer", "vote": 10, "isRequired": False},
                    {"displayName": "Required Lead", "vote": 0, "isRequired": True},
                ],
            }
        ]
        items = prn.filter_pending_prs(raw_prs, "sgb-dp-platform", self.collection, self.project)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].pending_reviewers, ["Required Lead"])

    def test_format_message_renders_target_branch_and_reviewers(self):
        now = datetime.datetime(2026, 12, 10, 9, 0, tzinfo=datetime.timezone.utc)
        item = prn.PendingPrNotification(
            pull_request_id=19059,
            repository="sgb-dp-agents",
            title="[SGB-DP][Agents] Trunk delivery",
            author="Emerson Navarro",
            target_branch="main",
            pending_reviewers=["Omar Safi", "Daniel Rauser"],
            url="https://dev.azure.com/SGBSMIT/proj/_git/sgb-dp-agents/pullrequest/19059",
        )
        msg = prn.format_pr_review_message([item], now)
        self.assertIn("[SGB-DP][PR Reviews] 1 Pull Request(s)", msg)
        self.assertIn("`sgb-dp-agents` → `main`", msg)
        self.assertIn("Omar Safi, Daniel Rauser", msg)


class WebhookIsolationTest(unittest.TestCase):
    def test_refuses_non_google_chat_url_and_same_platform_alerts_webhook(self):
        calls: list[str] = []
        fake_http = lambda method, url, headers=None, body=None, timeout=30: (calls.append(url) or (200, "{}"))
        self.assertFalse(prn.post_pr_review_chat("https://example.com/hook", "msg", http=fake_http))
        shared = "https://chat.googleapis.com/v1/spaces/SHARED/messages?key=1"
        self.assertFalse(prn.post_pr_review_chat(shared, "msg", platform_alerts_webhook=shared, http=fake_http))
        self.assertEqual(calls, [])

        pr_only = "https://chat.googleapis.com/v1/spaces/PR_SPACE/messages?key=2"
        self.assertTrue(prn.post_pr_review_chat(pr_only, "msg", platform_alerts_webhook=shared, http=fake_http))
        self.assertEqual(calls, [pr_only])

    def test_main_writes_report_and_posts_only_to_pr_reviews_webhook(self):
        sent_urls: list[str] = []
        fake_item = prn.PendingPrNotification(
            pull_request_id=19141, repository="sgb-dp-agents", title="[SGB-DP][Agents] Probe",
            author="Emerson", target_branch="main", pending_reviewers=["Omar"], url="https://ado/19141",
        )
        env = {
            "SYSTEM_COLLECTIONURI": "https://dev.azure.com/SGBSMIT",
            "SYSTEM_TEAMPROJECT": "SGBSMIT Agentic Data and AI Platform",
            "SYSTEM_ACCESSTOKEN": "tok",
            "GCHAT_WEBHOOK_PR_REVIEWS": "https://chat.googleapis.com/v1/spaces/PR/messages",
            "GCHAT_WEBHOOK_PLATFORM_ALERTS": "https://chat.googleapis.com/v1/spaces/ALERTS/messages",
        }
        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "prs.json"
            with patch.object(prn, "fetch_pending_prs", return_value=[fake_item]), \
                 patch.object(prn, "_http", side_effect=lambda m, u, *a, **k: (sent_urls.append(u) or (200, "{}"))), \
                 patch.dict(os.environ, env, clear=False):
                rc = prn.main(["--repositories", "sgb-dp-agents", "--report", str(report_path)])
            self.assertEqual(rc, 0)
            self.assertEqual(sent_urls, ["https://chat.googleapis.com/v1/spaces/PR/messages"])
            self.assertEqual(len(json.loads(report_path.read_text(encoding="utf-8"))), 1)


class PrReviewPipelineTemplateTest(unittest.TestCase):
    def test_pipeline_template_passes_parameters_via_env_and_wires_pr_reviews_webhook(self):
        raw = (REPO_ROOT / "pipelines" / "pr-review-notify.yml").read_text(encoding="utf-8")
        doc = yaml.safe_load(raw)
        params = {p["name"]: p for p in doc["parameters"]}
        self.assertEqual(params["chatWebhookVariable"]["default"], "GCHAT_WEBHOOK_PR_REVIEWS")
        self.assertEqual(params["repositoryResources"]["type"], "object")
        self.assertEqual(params["repositoryResources"]["default"], [])
        self.assertIn("uses:", raw)
        self.assertIn("repositories: ${{ parameters.repositoryResources }}", raw)
        steps = doc["stages"][0]["jobs"][0]["steps"]
        script_steps = [s for s in steps if "script" in s]
        self.assertEqual(len(script_steps), 1)
        self.assertNotIn("${{", script_steps[0]["script"])
        self.assertIn("GCHAT_WEBHOOK_PR_REVIEWS", script_steps[0]["env"])


if __name__ == "__main__":
    unittest.main()
