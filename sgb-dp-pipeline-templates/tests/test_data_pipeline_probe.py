"""Unit tests for monitor/scripts/data_pipeline_probe.py and pipelines/data-probe.yml (AB#57302)."""

from __future__ import annotations

import base64
import datetime
import json
import sys
import unittest
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "monitor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import data_pipeline_probe as dpp  # noqa: E402

NOW = datetime.datetime(2026, 12, 11, 9, 0, 0, tzinfo=datetime.timezone.utc)


class SapCloudRunCheckTest(unittest.TestCase):
    def test_healthy_recent_execution_returns_ok(self):
        def fake_http(method, url, headers=None, body=None, timeout=30):
            return 200, json.dumps({
                "executions": [{
                    "name": "projects/ssg-prj-data-prod/locations/europe-west3/jobs/job-sap-datasphere-dlt-ingest/executions/exec-1",
                    "completionTime": "2026-12-11T01:45:00Z",
                    "succeededCount": 1,
                    "failedCount": 0,
                    "conditions": [{"type": "Completed", "state": "CONDITION_SUCCEEDED"}],
                }],
            })

        res = dpp.check_sap_cloud_run_job(
            "ssg-prj-data-prod", "europe-west3", "job-sap-datasphere-dlt-ingest", "tok",
            now=NOW, stale_hours=26, check_freshness=True, http=fake_http,
        )
        self.assertEqual(res.state, "OK")
        self.assertEqual(res.execution_name, "exec-1")
        self.assertAlmostEqual(res.age_hours or 0.0, 7.2, delta=0.2)

    def test_failed_execution_returns_failed(self):
        def fake_http(method, url, headers=None, body=None, timeout=30):
            return 200, json.dumps({
                "executions": [{
                    "name": "projects/ssg-prj-data-prod/locations/europe-west3/jobs/job-sap-datasphere-dlt-ingest/executions/exec-2",
                    "completionTime": "2026-12-11T01:45:00Z",
                    "succeededCount": 0,
                    "failedCount": 1,
                    "conditions": [{"type": "Completed", "state": "CONDITION_FAILED", "message": "Container exited 1"}],
                }],
            })

        res = dpp.check_sap_cloud_run_job(
            "ssg-prj-data-prod", "europe-west3", "job-sap-datasphere-dlt-ingest", "tok",
            now=NOW, stale_hours=26, check_freshness=True, http=fake_http,
        )
        self.assertEqual(res.state, "FAILED")
        self.assertIn("Container exited 1", res.detail)

    def test_stale_execution_flags_stale_in_prod_only(self):
        def fake_http(method, url, headers=None, body=None, timeout=30):
            return 200, json.dumps({
                "executions": [{
                    "name": ".../executions/exec-old",
                    "completionTime": "2026-12-09T01:00:00Z",
                    "succeededCount": 1,
                    "failedCount": 0,
                    "conditions": [{"type": "Completed", "state": "CONDITION_SUCCEEDED"}],
                }],
            })

        prod_res = dpp.check_sap_cloud_run_job(
            "ssg-prj-data-prod", "europe-west3", "job-sap-datasphere-dlt-ingest", "tok",
            now=NOW, stale_hours=26, check_freshness=True, http=fake_http,
        )
        dev_res = dpp.check_sap_cloud_run_job(
            "ssg-prj-data-dev", "europe-west3", "job-sap-datasphere-dlt-ingest", "tok",
            now=NOW, stale_hours=26, check_freshness=False, http=fake_http,
        )
        self.assertEqual(prod_res.state, "STALE")
        self.assertEqual(dev_res.state, "OK")


class BigQueryAndDataformCheckTest(unittest.TestCase):
    def test_table_refresh_status_classifies_failed_stale_and_anomaly(self):
        def fake_http(method, url, headers=None, body=None, timeout=65):
            return 200, json.dumps({
                "jobComplete": True,
                "rows": [
                    {"f": [{"v": "vbak"}, {"v": "SUCCESS"}, {"v": "6"}, {"v": "false"}, {"v": ""}, {"v": ""}]},
                    {"f": [{"v": "vbap"}, {"v": "FAILED"}, {"v": "30"}, {"v": "false"}, {"v": ""}, {"v": "HANA timeout"}]},
                    {"f": [{"v": "kna1"}, {"v": "SUCCESS"}, {"v": "48"}, {"v": "false"}, {"v": ""}, {"v": ""}]},
                    {"f": [{"v": "ekpo"}, {"v": "ANOMALY_WARNING"}, {"v": "5"}, {"v": "true"}, {"v": "Row drop -8%"}, {"v": ""}]},
                ],
            })

        total, failed, stale, anomalies = dpp.query_sap_table_refresh_status(
            "ssg-prj-data-prod", "prelanding_sap", "tok", stale_hours=26, check_freshness=True, http=fake_http,
        )
        self.assertEqual(total, 4)
        self.assertEqual([t.table_name for t in failed], ["vbap"])
        self.assertEqual([t.table_name for t in stale], ["kna1"])
        self.assertEqual([t.table_name for t in anomalies], ["ekpo"])

    def test_dataform_failed_invocation_lists_assertions_and_models(self):
        def fake_http(method, url, headers=None, body=None, timeout=30):
            if ":query" in url:
                return 200, json.dumps({
                    "workflowInvocationActions": [
                        {
                            "state": "FAILED",
                            "target": {"schema": "staging_assertions", "name": "stg_vbak_pk_unique"},
                            "failureReason": "Assertion failed: duplicate keys\nline 2",
                        },
                        {
                            "state": "FAILED",
                            "target": {"schema": "mart", "name": "fct_order_intake"},
                            "failureReason": "Upstream dependency failed",
                        },
                        {
                            "state": "SUCCEEDED",
                            "target": {"schema": "staging", "name": "vbak"},
                        },
                    ],
                })
            return 200, json.dumps({
                "workflowInvocations": [{
                    "name": "projects/ssg-prj-data-prod/locations/europe-west3/repositories/sgb-data-model/workflowInvocations/inv-99",
                    "state": "FAILED",
                    "invocationTiming": {"startTime": "2026-12-11T08:15:00Z", "endTime": "2026-12-11T08:22:00Z"},
                }],
            })

        res = dpp.check_dataform_workflows(
            "ssg-prj-data-prod", "europe-west3", "sgb-data-model", "tok",
            now=NOW, stale_hours=26, check_freshness=True, http=fake_http,
        )
        self.assertEqual(res.state, "FAILED")
        self.assertEqual(res.invocation_id, "inv-99")
        self.assertEqual(len(res.failed_actions), 2)
        self.assertTrue(res.failed_actions[0].is_assertion)
        self.assertEqual(res.failed_actions[0].target, "staging_assertions.stg_vbak_pk_unique")
        self.assertFalse(res.failed_actions[1].is_assertion)


class WebhookAndFormattingTest(unittest.TestCase):
    def test_resolve_webhook_reads_secret_manager_and_skips_placeholder(self):
        real_url = "https://chat.googleapis.com/v1/spaces/AAQAcJVsT5g/messages?key=k&token=t"
        encoded = base64.b64encode(real_url.encode("utf-8")).decode("ascii")

        def fake_http(method, url, headers=None, body=None, timeout=20):
            return 200, json.dumps({"payload": {"data": encoded}})

        resolved = dpp.resolve_webhook(
            "ssg-prj-data-prod", "google-chat-alerts-webhook-url", "tok",
            env_webhook="", http=fake_http,
        )
        self.assertEqual(resolved, real_url)

        placeholder = "https://chat.googleapis.com/v1/spaces/PLACEHOLDER_UPDATE_IN_CONSOLE/messages"
        self.assertEqual(
            dpp.resolve_webhook("ssg-prj-data-prod", "google-chat-alerts-webhook-url", "tok", env_webhook=placeholder),
            "",
        )

    def test_format_message_and_decide_message_for_prod_failure(self):
        report = dpp.ProbeReport(
            env="prod",
            data_project="ssg-prj-data-prod",
            region="europe-west3",
            checked_at=NOW.isoformat(),
            status="failed",
            sap_job=dpp.SapJobStatus("job-sap-datasphere-dlt-ingest", "exec-1", "OK", "2026-12-11T01:45:00Z", 7.2, 0),
            sap_tables_total=12,
            sap_failed_tables=[dpp.SapTableIssue("vbap", "FAILED", 28, False, error_summary="HANA timeout")],
            dataform=dpp.DataformStatus(
                "sgb-data-model",
                "inv-99",
                "FAILED",
                "2026-12-11T08:15:00Z",
                0.7,
                [dpp.DataformFailedAction("staging_assertions.stg_vbak_pk_unique", True, "duplicate keys")],
                "1 failed action(s)",
            ),
        )
        self.assertEqual(dpp.decide_message(report, "auto"), "failed")
        self.assertEqual(dpp.decide_message(report, "never"), "")
        msg = dpp.format_message("failed", report, "https://dev.azure.com/SGBSMIT/build/1")
        self.assertIn("<users/all>", msg)
        self.assertIn("[PROD][SGB-DP][Data-Probe]", msg)
        self.assertIn("`vbap`", msg)
        self.assertIn("staging_assertions.stg_vbak_pk_unique", msg)
        self.assertIn("Dataform Workflows", msg)

    def test_pipeline_template_yaml_is_valid_and_uses_read_only_sa(self):
        tpl_path = REPO_ROOT / "pipelines" / "data-probe.yml"
        content = tpl_path.read_text(encoding="utf-8")
        self.assertIn("sa-ado-data-probe@ssg-prj-shared-services.iam.gserviceaccount.com", content)
        self.assertIn("data_pipeline_probe.py", content)
        self.assertIn("google-chat-alerts-webhook-url", content)
        parsed = yaml.safe_load(content)
        self.assertIsInstance(parsed, dict)
        self.assertIn("parameters", parsed)


if __name__ == "__main__":
    unittest.main()
