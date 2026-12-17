import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from sgb_agent_monitoring import (
    DEFAULT_COST_CENTER,
    DEFAULT_TEAM,
    attach_finops_labels,
    get_finops_labels,
    resolve_environment,
    resolve_workload,
    sanitize_gcp_label_value,
)


class TestFinOpsLabels(unittest.TestCase):

    def test_sanitize_gcp_label_value(self):
        self.assertEqual(sanitize_gcp_label_value("Simple_Value-1"), "simple_value-1")
        self.assertEqual(sanitize_gcp_label_value("  Upper and Spaces!! "), "upper_and_spaces")
        self.assertEqual(sanitize_gcp_label_value("---leading-and-trailing---"), "leading-and-trailing")
        self.assertEqual(sanitize_gcp_label_value(""), "")
        long_name = "a" * 100
        sanitized = sanitize_gcp_label_value(long_name)
        self.assertEqual(len(sanitized), 63)
        self.assertEqual(sanitized, "a" * 63)

        # Truncation with trailing hyphen/underscore at index 62
        trailing_dash_name = "a" * 62 + "-extra"
        sanitized_dash = sanitize_gcp_label_value(trailing_dash_name)
        self.assertEqual(sanitized_dash, "a" * 62)
        self.assertFalse(sanitized_dash.endswith("-"))

        trailing_under_name = "b" * 62 + "_extra"
        sanitized_under = sanitize_gcp_label_value(trailing_under_name)
        self.assertEqual(sanitized_under, "b" * 62)
        self.assertFalse(sanitized_under.endswith("_"))

    @patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "ssg-prj-agent-apps-prod"}, clear=False)
    def test_resolve_environment_prod(self):
        self.assertEqual(resolve_environment(), "prod")

    @patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "ssg-prj-agent-apps-dev"}, clear=False)
    def test_resolve_environment_dev(self):
        self.assertEqual(resolve_environment(), "dev")

    @patch.dict(os.environ, {}, clear=True)
    def test_resolve_environment_default(self):
        self.assertEqual(resolve_environment(), "dev")

    @patch.dict(os.environ, {"SGB_WORKLOAD": "evaluation"}, clear=True)
    def test_resolve_workload_evaluation_env(self):
        self.assertEqual(resolve_workload(), "evaluation")

    @patch.dict(os.environ, {"SGB_FEEDBACK_DISABLED": "true"}, clear=True)
    def test_resolve_workload_feedback_disabled(self):
        self.assertEqual(resolve_workload(), "evaluation")

    @patch.dict(os.environ, {"ADK_LOCAL_DEV": "1"}, clear=True)
    def test_resolve_workload_local_dev(self):
        self.assertEqual(resolve_workload(), "development")

    @patch.dict(os.environ, {"ADK_LOCAL_DEV": "1", "SGB_FEEDBACK_DISABLED": "true"}, clear=True)
    def test_resolve_workload_local_dev_takes_precedence_over_feedback_disabled(self):
        self.assertEqual(resolve_workload(), "development")

    @patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "ssg-prj-agent-apps-dev"}, clear=True)
    def test_resolve_workload_dev_project(self):
        self.assertEqual(resolve_workload(), "development")

    @patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "ssg-prj-agent-apps-prod"}, clear=True)
    def test_resolve_workload_prod(self):
        self.assertEqual(resolve_workload(), "production")

    @patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "ssg-prj-agent-apps-prod"}, clear=True)
    def test_get_finops_labels_prod(self):
        labels = get_finops_labels("agent_health_agent")
        self.assertEqual(
            labels,
            {
                "adk_agent_name": "agent_health_agent",
                "environment": "prod",
                "workload": "production",
                "team": DEFAULT_TEAM,
                "cost_center": DEFAULT_COST_CENTER,
            },
        )

    @patch.dict(
        os.environ,
        {
            "GOOGLE_CLOUD_PROJECT": "ssg-prj-agent-apps-dev",
            "SGB_WORKLOAD": "evaluation",
        },
        clear=True,
    )
    def test_get_finops_labels_evaluation_with_extra(self):
        labels = get_finops_labels(
            "sgb_deal_desk_agent",
            extra_labels={"subagent": "risk_news", "custom-label": "Val 123!"},
        )
        self.assertEqual(labels["adk_agent_name"], "sgb_deal_desk_agent")
        self.assertEqual(labels["environment"], "dev")
        self.assertEqual(labels["workload"], "evaluation")
        self.assertEqual(labels["subagent"], "risk_news")
        self.assertEqual(labels["custom-label"], "val_123")

    def test_attach_finops_labels_populates_missing_config(self):
        req = SimpleNamespace(config=None)
        with patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "ssg-prj-agent-apps-prod"}, clear=True):
            attach_finops_labels(req, "sgb_contract_agent")

        self.assertIsNotNone(req.config)
        self.assertEqual(req.config.labels["adk_agent_name"], "sgb_contract_agent")
        self.assertEqual(req.config.labels["environment"], "prod")
        self.assertEqual(req.config.labels["workload"], "production")

    def test_attach_finops_labels_preserves_user_labels_and_syncs_workload(self):
        req = SimpleNamespace(
            config=SimpleNamespace(
                labels={
                    "user_label": "keep_me",
                    "adk_agent_name": "original_agent",
                    "workload": "stale_workload",
                }
            )
        )
        with patch.dict(os.environ, {"SGB_WORKLOAD": "evaluation"}, clear=True):
            attach_finops_labels(req, "sgb_order_confirmation_agent")

        self.assertEqual(req.config.labels["user_label"], "keep_me")
        self.assertEqual(req.config.labels["adk_agent_name"], "original_agent")
        self.assertEqual(req.config.labels["workload"], "evaluation")

    def test_attach_finops_labels_handles_none_gracefully(self):
        # Should not raise exception
        attach_finops_labels(None, "agent_health_agent")

    def test_attach_finops_labels_with_dict_config(self):
        req1 = SimpleNamespace(config={"timeout": 30})
        with patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "ssg-prj-agent-apps-dev"}, clear=True):
            attach_finops_labels(req1, "sgb_deal_desk_agent")

        self.assertIn("labels", req1.config)
        self.assertEqual(req1.config["labels"]["adk_agent_name"], "sgb_deal_desk_agent")
        self.assertEqual(req1.config["labels"]["environment"], "dev")

        req2 = SimpleNamespace(
            config={
                "labels": {
                    "user_key": "val",
                    "adk_agent_name": "existing_agent",
                    "workload": "stale",
                }
            }
        )
        with patch.dict(os.environ, {"SGB_WORKLOAD": "evaluation"}, clear=True):
            attach_finops_labels(req2, "sgb_deal_desk_agent")

        self.assertEqual(req2.config["labels"]["user_key"], "val")
        self.assertEqual(req2.config["labels"]["adk_agent_name"], "existing_agent")
        self.assertEqual(req2.config["labels"]["workload"], "evaluation")

    def test_finops_labels_environment_variable_fallbacks(self):
        env_vars = {
            "SGB_AGENT_NAME": "custom_env_agent",
            "SGB_ENV": "production",
            "SGB_WORKLOAD": "evaluation",
            "SGB_TEAM": "custom-team",
            "SGB_COST_CENTER": "custom-cc",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            labels = get_finops_labels()
            self.assertEqual(labels["adk_agent_name"], "custom_env_agent")
            self.assertEqual(labels["environment"], "prod")
            self.assertEqual(labels["workload"], "evaluation")
            self.assertEqual(labels["team"], "custom-team")
            self.assertEqual(labels["cost_center"], "custom-cc")

            req = SimpleNamespace(config=SimpleNamespace(labels={}))
            attach_finops_labels(req)
            self.assertEqual(req.config.labels["adk_agent_name"], "custom_env_agent")
            self.assertEqual(req.config.labels["environment"], "prod")
            self.assertEqual(req.config.labels["workload"], "evaluation")
            self.assertEqual(req.config.labels["team"], "custom-team")
            self.assertEqual(req.config.labels["cost_center"], "custom-cc")

    def test_finops_labels_env_var_overrides_agent_name_for_eval(self):
        with patch.dict(os.environ, {"SGB_AGENT_NAME": "agent_health_agent_eval"}, clear=True):
            labels = get_finops_labels("agent_health_agent")
            self.assertEqual(labels["adk_agent_name"], "agent_health_agent_eval")

            req = SimpleNamespace(config=SimpleNamespace(labels={}))
            attach_finops_labels(req, "agent_health_agent")
            self.assertEqual(req.config.labels["adk_agent_name"], "agent_health_agent_eval")


if __name__ == "__main__":
    unittest.main()
