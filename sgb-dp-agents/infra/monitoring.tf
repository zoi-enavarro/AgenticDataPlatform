# =============================================================================
# Non-Blocking Vertex AI Agent Runtime Monitoring & Alert Policies (AB#56677)
# Evaluated strictly out-of-band via Cloud Logging / Cloud Monitoring so live
# user request latency is unaffected and zero prompt/answer payloads are read.
# =============================================================================

locals {
  agent_monitoring_user_labels = {
    environment = lower(var.environment)
    managed_by  = "terraform"
    cost_center = "sgb-dp"
    team        = "agent-engineering"
    workstream  = "ws3"
  }

  agent_monitoring_notification_channels = concat(
    [google_monitoring_notification_channel.platform_email.name],
    google_monitoring_notification_channel.platform_google_chat_space[*].name,
  )
}

resource "google_monitoring_notification_channel" "platform_email" {
  project      = var.project_id
  display_name = "[${upper(var.environment)}] SGB Agents - Platform Engineers (${var.platform_engineers_group_email})"
  type         = "email"

  labels = {
    email_address = var.platform_engineers_group_email
  }

  user_labels = local.agent_monitoring_user_labels
}

resource "google_monitoring_notification_channel" "platform_google_chat_space" {
  count        = var.platform_alerts_google_chat_space_id != "" ? 1 : 0
  project      = var.project_id
  display_name = "[${upper(var.environment)}] SGB Agents Platform Alerts Google Chat Space"
  type         = "google_chat"

  labels = {
    space = startswith(var.platform_alerts_google_chat_space_id, "spaces/") ? var.platform_alerts_google_chat_space_id : "spaces/${var.platform_alerts_google_chat_space_id}"
  }

  user_labels = local.agent_monitoring_user_labels
}

# -----------------------------------------------------------------------------
# Log-Based Metric: Reasoning Engine Errors (Zero Prompt/Answer Content)
# -----------------------------------------------------------------------------
resource "google_logging_metric" "agent_runtime_errors" {
  project     = var.project_id
  name        = "agent_reasoning_engine_errors"
  description = "Counts ERROR+ log entries emitted by Vertex AI Reasoning Engines without capturing prompt or response content (ADR-011)"
  filter      = "resource.type=\"aiplatform.googleapis.com/ReasoningEngine\" AND severity>=ERROR"

  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
    unit        = "1"

    labels {
      key         = "location"
      value_type  = "STRING"
      description = "GCP region of the Reasoning Engine"
    }

    labels {
      key         = "reasoning_engine_id"
      value_type  = "STRING"
      description = "Vertex AI Reasoning Engine ID"
    }
  }

  label_extractors = {
    "location"            = "EXTRACT(resource.labels.location)"
    "reasoning_engine_id" = "EXTRACT(resource.labels.reasoning_engine_id)"
  }
}

resource "google_monitoring_alert_policy" "agent_runtime_errors" {
  project      = var.project_id
  display_name = "[${upper(var.environment)}] [SGB-DP][Agents] Vertex AI Reasoning Engine Runtime Errors"
  combiner     = "OR"
  enabled      = true
  severity     = "ERROR"

  documentation {
    mime_type = "text/markdown"
    content   = <<-EOT
      ### [${upper(var.environment)}] Vertex AI Agent Runtime Error Alert
      One or more Vertex AI Reasoning Engines in `${var.project_id}` (`${var.environment}`) emitted `ERROR`+ runtime logs within a 5-minute window. Per `ADR-011`, alert metadata excludes raw prompts and answers.

      - **Logs Explorer Filter**: `resource.type="aiplatform.googleapis.com/ReasoningEngine" AND severity>=ERROR`
      - **Scheduled Probe Pipeline**: `sgb-dp-agents-probe` (`platform_probe.py`)
    EOT
  }

  conditions {
    display_name = "Reasoning Engine ERROR+ log count > 0 (5m window)"
    condition_threshold {
      filter          = "resource.type=\"aiplatform.googleapis.com/ReasoningEngine\" AND metric.type=\"logging.googleapis.com/user/${google_logging_metric.agent_runtime_errors.name}\""
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "0s"

      aggregations {
        alignment_period     = "300s"
        per_series_aligner   = "ALIGN_DELTA"
        cross_series_reducer = "REDUCE_SUM"
        group_by_fields      = ["metric.label.location", "metric.label.reasoning_engine_id"]
      }

      trigger {
        count = 1
      }
    }
  }

  alert_strategy {
    auto_close = "3600s"
  }

  notification_channels = local.agent_monitoring_notification_channels
  user_labels           = local.agent_monitoring_user_labels

  depends_on = [google_logging_metric.agent_runtime_errors]
}
