mock_provider "google" {}
mock_provider "google-beta" {}

override_resource {
  target = module.feedback_sink.google_logging_project_sink.feedback_sink
  values = {
    writer_identity = "serviceAccount:service-203848094741@gcp-sa-logging.iam.gserviceaccount.com"
  }
}

# The import blocks in feedback.tf cannot run against a mock provider; override every resource they adopt.
override_resource {
  target = module.feedback_sink.google_bigquery_dataset.agent_feedback
}

override_resource {
  target = module.completions_storage.google_storage_bucket.completions
}

override_resource {
  target = module.completions_storage.google_bigquery_table.ext_completions
}

override_resource {
  target = module.feedback_sink.google_bigquery_table.v_interactions
}

override_resource {
  target = module.feedback_sink.google_bigquery_table.v_feedback
}

override_resource {
  target = module.completions_storage.google_bigquery_table.v_completions
}

override_resource {
  target = module.leanix_discovery_iam.google_service_account.leanix_discovery
}

override_resource {
  target = module.leanix_discovery_iam.google_project_iam_member.leanix_discovery
}

variables {
  project_id                           = "ssg-prj-agents-dev"
  environment                          = "dev"
  project_number                       = "203848094741"
  completions_bucket_name              = "ssg-prj-agents-dev-completions"
  platform_alerts_google_chat_space_id = ""
}

run "dev_derives_baseline_bindings_from_agent_manifests" {
  command = plan

  assert {
    condition     = length(google_project_iam_member.agent_identity_baseline) == 18
    error_message = "Expected 18 baseline IAM bindings (3 active dev agents x 6 baseline roles)."
  }

  assert {
    condition     = google_project_iam_member.agent_identity_baseline["sgb_contract_agent:roles/aiplatform.user"].member == "principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/203848094741/locations/europe-west1/reasoningEngines/6302809668737564672"
    error_message = "Expected sgb_contract_agent Agent Identity principal URI to match dev project number 203848094741 and engine 6302809668737564672."
  }

  assert {
    condition     = google_project_iam_member.agent_identity_baseline["sgb_deal_desk_agent:roles/logging.logWriter"].member == "principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/203848094741/locations/europe-west1/reasoningEngines/46313628785180672"
    error_message = "Expected sgb_deal_desk_agent Agent Identity principal URI to match dev project number 203848094741 and engine 46313628785180672."
  }
}

run "prod_creates_five_baseline_bindings_per_live_engine" {
  command = plan

  variables {
    project_id              = "ssg-prj-agents-prod"
    environment             = "prod"
    project_number          = "630363036273"
    completions_bucket_name = "ssg-prj-agents-prod-completions"
    live_engines = [
      {
        agent_name = "sgb_contract_agent"
        engine_id  = "1234567890123456789"
        region     = "europe-west1"
      }
    ]
  }

  assert {
    condition     = length(google_project_iam_member.agent_identity_baseline) == 6
    error_message = "Expected 6 baseline IAM bindings for one prod live engine."
  }

  assert {
    condition     = google_project_iam_member.agent_identity_baseline["sgb_contract_agent:roles/aiplatform.user"].member == "principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/630363036273/locations/europe-west1/reasoningEngines/1234567890123456789"
    error_message = "Expected sgb_contract_agent prod Agent Identity principal URI to match prod project number 630363036273."
  }
}

run "first_apply_creates_no_views_or_policies" {
  command = plan

  assert {
    condition     = module.completions_storage.view_id == null
    error_message = "With feedback_table_ready = false v_completions must not be created (the events table does not exist yet)."
  }
}

run "second_apply_creates_the_views" {
  command = plan

  variables {
    feedback_table_ready = true
  }

  assert {
    condition     = module.completions_storage.view_id != null
    error_message = "With feedback_table_ready = true v_completions must be managed."
  }
}

run "readers_get_row_policies_when_ready" {
  command = plan

  variables {
    feedback_table_ready = true
  }

  assert {
    condition     = length(module.feedback_sink.row_access_policy_agents) >= 3
    error_message = "Every agent with feedback_readers needs its own row access policy."
  }
}

run "no_row_policies_before_the_table_exists" {
  command = plan

  assert {
    condition     = length(module.feedback_sink.row_access_policy_agents) == 0
    error_message = "Without feedback_table_ready no row access policies are created."
  }
}

run "prod_all_engines_attached_passes" {
  command = plan

  variables {
    prod_engines = [
      { engine_id = "1601597015530143744", gateway_attached = true },
      { engine_id = "9999999999999999999", gateway_attached = true },
    ]
  }
}

run "prod_one_detached_engine_fails" {
  command = plan

  variables {
    prod_engines = [
      { engine_id = "1601597015530143744", gateway_attached = false },
    ]
  }

  expect_failures = [check.prod_engines_must_be_gateway_attached]
}

run "prod_dev_default_feedback_salt_fails" {
  command = plan

  variables {
    project_id              = "ssg-prj-agents-prod"
    environment             = "prod"
    project_number          = "630363036273"
    completions_bucket_name = "ssg-prj-agents-prod-completions"
    feedback_identity_salt  = "sgb-dev-default-salt-change-me"
  }

  expect_failures = [check.prod_feedback_salt_must_not_be_dev_default]
}

run "dev_agent_runtime_alert_email_fallback_zero_prompts" {
  command = plan

  assert {
    condition = (
      google_monitoring_notification_channel.platform_email.type == "email" &&
      google_monitoring_notification_channel.platform_email.labels["email_address"] == "grp-sgb-platform-engineers@sgb-smit.group" &&
      strcontains(google_monitoring_notification_channel.platform_email.display_name, "[DEV]") &&
      strcontains(google_logging_metric.agent_runtime_errors.filter, "aiplatform.googleapis.com/ReasoningEngine") &&
      toset(keys(google_logging_metric.agent_runtime_errors.label_extractors)) == toset(["location", "reasoning_engine_id"]) &&
      google_monitoring_alert_policy.agent_runtime_errors.enabled == true &&
      google_monitoring_alert_policy.agent_runtime_errors.conditions[0].condition_threshold[0].duration == "0s" &&
      strcontains(google_monitoring_alert_policy.agent_runtime_errors.display_name, "[DEV] [SGB-DP][Agents] Vertex AI Reasoning Engine Runtime Errors") &&
      length(google_monitoring_alert_policy.agent_runtime_errors.notification_channels) == 1 &&
      google_monitoring_alert_policy.agent_runtime_errors.user_labels["cost_center"] == "sgb-dp" &&
      google_monitoring_alert_policy.agent_runtime_errors.user_labels["team"] == "agent-engineering" &&
      google_monitoring_alert_policy.agent_runtime_errors.user_labels["workstream"] == "ws3"
    )
    error_message = "Expected [DEV] non-blocking agent runtime error alert policy with email fallback, FinOps labels, and zero prompt extractors (#56677)."
  }
}

run "prod_agent_runtime_alert_routes_chat_and_email" {
  command = plan

  variables {
    project_id                           = "ssg-prj-agents-prod"
    environment                          = "prod"
    project_number                       = "630363036273"
    completions_bucket_name              = "ssg-prj-agents-prod-completions"
    platform_alerts_google_chat_space_id = "AAAA1234567"
  }

  assert {
    condition = (
      strcontains(google_monitoring_notification_channel.platform_email.display_name, "[PROD]") &&
      strcontains(google_monitoring_notification_channel.platform_google_chat_space[0].display_name, "[PROD]") &&
      google_monitoring_notification_channel.platform_google_chat_space[0].labels["space"] == "spaces/AAAA1234567" &&
      strcontains(google_monitoring_alert_policy.agent_runtime_errors.display_name, "[PROD]") &&
      length(google_monitoring_alert_policy.agent_runtime_errors.notification_channels) == 2
    )
    error_message = "Expected [PROD] prefixes and both notification channels (email + native google_chat space) attached to agent_runtime_errors (#56677)."
  }
}

run "non_corporate_platform_engineers_email_fails" {
  command = plan

  variables {
    platform_engineers_group_email = "user@gmail.com"
  }

  expect_failures = [var.platform_engineers_group_email]
}
