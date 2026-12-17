mock_provider "google-beta" {}

variables {
  project_id           = "ssg-prj-agents-dev"
  bucket_name          = "ssg-prj-agents-dev-completions"
  dataset_id           = "agent_feedback"
  lifecycle_days       = 30
  feedback_table_ready = true
}

run "verify_bucket_and_table_guardrails" {
  command = plan

  assert {
    condition     = google_storage_bucket.completions.location == "EU"
    error_message = "Bucket location must be EU for data residency."
  }

  assert {
    condition     = google_storage_bucket.completions.uniform_bucket_level_access == true
    error_message = "Uniform bucket level access must be enabled."
  }

  assert {
    condition     = google_storage_bucket.completions.public_access_prevention == "enforced"
    error_message = "Public access prevention must be enforced."
  }

  assert {
    condition     = one(google_storage_bucket.completions.lifecycle_rule[0].condition).age == 30
    error_message = "Lifecycle expiration rule must be 30 days."
  }

  assert {
    condition     = google_bigquery_table.ext_completions.table_id == "ext_completions"
    error_message = "External table ID must be ext_completions."
  }

  assert {
    condition     = google_bigquery_table.v_completions[0].table_id == "v_completions"
    error_message = "Conformed view ID must be v_completions."
  }
}

run "view_is_skipped_until_the_events_table_exists" {
  command = plan

  variables {
    feedback_table_ready = false
  }

  assert {
    condition     = length(google_bigquery_table.v_completions) == 0
    error_message = "v_completions reads v_interactions and must not be created on the first apply."
  }
}
