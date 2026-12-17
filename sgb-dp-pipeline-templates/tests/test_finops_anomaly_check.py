"""Unit tests for monitor/scripts/finops_anomaly_check.py and pipelines/finops-anomaly.yml (AB#56678)."""

from __future__ import annotations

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

import finops_anomaly_check as fac  # noqa: E402


def _prior_rows(project_id: str, env: str, daily_cost: float, days: int = 7) -> list[fac.DailyCostRow]:
    return [
        fac.DailyCostRow(
            usage_date=f"2026-12-0{i}",
            project_id=project_id,
            project_name=project_id,
            environment=env,
            daily_cost_eur=daily_cost,
        )
        for i in range(1, days + 1)
    ]


class EvaluateAnomaliesTest(unittest.TestCase):
    def test_dual_guard_flags_when_both_pct_and_min_delta_breach(self):
        rows = _prior_rows("ssg-prj-agents-prod", "prod", 40.0) + [
            fac.DailyCostRow("2026-12-08", "ssg-prj-agents-prod", "Agents Prod", "prod", 65.0),
        ]
        report = fac.evaluate_anomalies(rows, "2026-12-08", "ssg-prj-data-prod")
        self.assertEqual(report.status, "anomaly")
        self.assertEqual(len(report.anomalies), 1)
        item = report.anomalies[0]
        self.assertEqual(item.project_id, "ssg-prj-agents-prod")
        self.assertEqual(item.rolling_avg_eur, 40.0)
        self.assertEqual(item.delta_eur, 25.0)
        self.assertTrue(item.is_anomaly)

    def test_low_spend_floor_suppresses_high_percentage_noise(self):
        # +300% increase (EUR 2 -> EUR 8), but delta is only +EUR 6 (< EUR 20 floor): MUST NOT alert.
        rows = _prior_rows("ssg-prj-agents-dev", "dev", 2.0) + [
            fac.DailyCostRow("2026-12-08", "ssg-prj-agents-dev", "Agents Dev", "dev", 8.0),
        ]
        report = fac.evaluate_anomalies(rows, "2026-12-08", "ssg-prj-data-dev")
        self.assertEqual(report.status, "ok")
        self.assertEqual(report.anomalies, [])
        self.assertEqual(report.projects[0].status, "ok")

    def test_high_baseline_suppresses_small_percentage_increase(self):
        # +EUR 25 delta (>= EUR 20 floor), but only +25% on EUR 100 baseline (< +50%): MUST NOT alert.
        rows = _prior_rows("ssg-prj-data-prod", "prod", 100.0) + [
            fac.DailyCostRow("2026-12-08", "ssg-prj-data-prod", "Data Prod", "prod", 125.0),
        ]
        report = fac.evaluate_anomalies(rows, "2026-12-08", "ssg-prj-data-prod")
        self.assertEqual(report.status, "ok")
        self.assertEqual(report.anomalies, [])

    def test_delayed_or_empty_billing_export_skips_cleanly(self):
        rows = _prior_rows("ssg-prj-agents-prod", "prod", 50.0)
        report = fac.evaluate_anomalies(rows, "2026-12-08", "ssg-prj-data-prod", skip_on_missing_export=True)
        self.assertEqual(report.status, "skipped_missing_export")
        self.assertEqual(report.anomalies, [])
        self.assertEqual(fac.decide_message(report, "auto"), "")
        self.assertEqual(fac.decide_message(report, "always"), "skipped")

    def test_per_project_missing_export_row_skips_only_that_project(self):
        rows = (
            _prior_rows("ssg-prj-agents-prod", "prod", 50.0)
            + _prior_rows("ssg-prj-data-prod", "prod", 30.0)
            + [fac.DailyCostRow("2026-12-08", "ssg-prj-data-prod", "Data Prod", "prod", 32.0)]
        )
        report = fac.evaluate_anomalies(rows, "2026-12-08", "ssg-prj-data-prod")
        self.assertEqual(report.status, "ok")
        by_id = {p.project_id: p for p in report.projects}
        self.assertEqual(by_id["ssg-prj-agents-prod"].status, "skipped_missing_export")
        self.assertEqual(by_id["ssg-prj-data-prod"].status, "ok")

    def test_per_project_threshold_override_is_respected(self):
        rows = _prior_rows("ssg-prj-agents-dev", "dev", 20.0) + [
            fac.DailyCostRow("2026-12-08", "ssg-prj-agents-dev", "Agents Dev", "dev", 32.0),
        ]
        overrides = {"ssg-prj-agents-dev": {"pct_threshold": 0.40, "min_delta_eur": 10.0}}
        report = fac.evaluate_anomalies(rows, "2026-12-08", "ssg-prj-data-dev", project_thresholds=overrides)
        self.assertEqual(report.status, "anomaly")
        self.assertEqual(len(report.anomalies), 1)


class QueryAndChatFormattingTest(unittest.TestCase):
    def test_query_daily_costs_parses_bigquery_eu_response(self):
        captured: list[tuple[str, str, dict, bytes | None]] = []

        def fake_http(method, url, headers=None, body=None, timeout=60):
            captured.append((method, url, headers or {}, body))
            return 200, json.dumps({
                "jobComplete": True,
                "rows": [
                    {"f": [{"v": "2026-12-08"}, {"v": "ssg-prj-agents-prod"}, {"v": "Agents Prod"}, {"v": "prod"}, {"v": "72.5"}]},
                ],
            })

        rows = fac.query_daily_costs(
            "ssg-prj-data-prod", "serving", "2026-12-08", 7,
            gcloud=lambda *_: (True, "tok"), http=fake_http,
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].daily_cost_eur, 72.5)
        payload = json.loads(captured[0][3].decode("utf-8"))
        self.assertEqual(payload["location"], "EU")
        self.assertFalse(payload["useLegacySql"])

    def test_rejects_unsafe_project_or_webhook_prefix(self):
        with self.assertRaises(ValueError):
            fac.query_daily_costs("bad;drop", "serving", "2026-12-08", 7)
        self.assertFalse(fac.post_chat("https://evil.example.com/hook", "hi", http=lambda *a, **k: (200, "")))

    def test_format_message_prefixes_dev_and_prod_and_mentions_users_all_on_prod_only(self):
        rows = _prior_rows("ssg-prj-agents-prod", "prod", 40.0) + [
            fac.DailyCostRow("2026-12-08", "ssg-prj-agents-prod", "Agents Prod", "prod", 70.0),
        ]
        report = fac.evaluate_anomalies(rows, "2026-12-08", "ssg-prj-data-prod")
        prod_msg = fac.format_message("anomaly", report, "prod", "https://dev.azure.com/run/1")
        dev_msg = fac.format_message("anomaly", report, "dev", "https://dev.azure.com/run/2")
        self.assertTrue(prod_msg.startswith("<users/all> *[PROD][SGB-DP][FinOps]"))
        self.assertTrue(dev_msg.startswith("*[DEV][SGB-DP][FinOps]"))
        self.assertNotIn("<users/all>", dev_msg)
        self.assertIn("grp-sgb-platform-engineers@sgb-smit.group", prod_msg)

    def test_main_writes_report_and_posts_chat_on_anomaly(self):
        rows = _prior_rows("ssg-prj-agents-dev", "dev", 30.0) + [
            fac.DailyCostRow("2026-12-08", "ssg-prj-agents-dev", "Agents Dev", "dev", 60.0),
        ]
        sent: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "finops.json"
            with patch.object(fac, "query_daily_costs", return_value=rows), \
                 patch.object(fac, "post_chat", side_effect=lambda url, txt: sent.append(txt) or True), \
                 patch.dict(os.environ, {"GCHAT_WEBHOOK_URL": "https://chat.googleapis.com/v1/spaces/S/messages"}, clear=False):
                rc = fac.main(["--env", "dev", "--target-date", "2026-12-08", "--report", str(report_path)])
            self.assertEqual(rc, 0)
            self.assertEqual(len(sent), 1)
            self.assertIn("[DEV][SGB-DP][FinOps]", sent[0])
            saved = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "anomaly")


class FinopsPipelineTemplateTest(unittest.TestCase):
    def test_pipeline_template_uses_env_vars_and_finops_probe_sa(self):
        doc = yaml.safe_load((REPO_ROOT / "pipelines" / "finops-anomaly.yml").read_text(encoding="utf-8"))
        params = {p["name"]: p for p in doc["parameters"]}
        self.assertEqual(params["environmentName"]["values"], ["dev", "prod"])
        self.assertEqual(
            params["serviceAccount"]["default"],
            "sa-ado-finops-probe@ssg-prj-shared-services.iam.gserviceaccount.com",
        )
        steps = doc["stages"][0]["jobs"][0]["steps"]
        script_steps = [s for s in steps if "script" in s]
        self.assertEqual(len(script_steps), 1)
        self.assertNotIn("${{", script_steps[0]["script"])
        self.assertIn("GCHAT_WEBHOOK_URL", script_steps[0]["env"])


if __name__ == "__main__":
    unittest.main()
