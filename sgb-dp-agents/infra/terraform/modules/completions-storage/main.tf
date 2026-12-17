terraform {
  required_version = ">= 1.9"
  required_providers {
    google-beta = {
      source  = "hashicorp/google-beta"
      version = ">= 6.0"
    }
  }
}

resource "google_storage_bucket" "completions" {
  # checkov:skip=CKV_GCP_62:Access logging is not achievable in this organization. GCS usage-log delivery requires granting roles/storage.objectCreator to group:cloud-storage-analytics@google.com, which the org policy constraints/iam.managed.allowedPolicyMembers forbids. Cloud Audit Logs is Google's recommended alternative.
  provider = google-beta
  project  = var.project_id
  name     = var.bucket_name
  location = var.bucket_location

  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition {
      age = var.lifecycle_days
    }
    action {
      type = "Delete"
    }
  }
}

resource "google_bigquery_table" "ext_completions" {
  # checkov:skip=CKV_GCP_80:BigQuery default Google-managed encryption is used.
  # checkov:skip=CKV_GCP_121:External tables contain no data and can be recreated from code.
  provider            = google-beta
  project             = var.project_id
  dataset_id          = var.dataset_id
  table_id            = "ext_completions"
  deletion_protection = false

  external_data_configuration {
    source_format = "NEWLINE_DELIMITED_JSON"
    source_uris   = ["gs://${google_storage_bucket.completions.name}/agent_completions/*"]
    autodetect    = true

    hive_partitioning_options {
      mode                     = "AUTO"
      source_uri_prefix        = "gs://${google_storage_bucket.completions.name}/agent_completions/"
      require_partition_filter = true
    }
  }
}

# The view joins v_interactions (module feedback-sink), which only exists once the sink has created the events table.
# BigQuery validates a view's query when it is created, so on the first apply (feedback_table_ready = false) the view
# is skipped and created by the second apply together with v_interactions.
resource "google_bigquery_table" "v_completions" {
  # checkov:skip=CKV_GCP_80:Views do not store data; BigQuery default Google-managed encryption is used.
  # checkov:skip=CKV_GCP_121:Views are code-defined and can be safely destroyed and recreated.
  provider            = google-beta
  count               = var.feedback_table_ready ? 1 : 0
  project             = var.project_id
  dataset_id          = var.dataset_id
  table_id            = "v_completions"
  deletion_protection = false

  view {
    query          = <<-SQL
      SELECT
        c.trace_id,
        c.dt,
        c.tool_calls,
        f.agent_name,
        f.agent_version,
        f.environment
      FROM `${var.project_id}.${var.dataset_id}.ext_completions` AS c
      LEFT JOIN `${var.project_id}.${var.dataset_id}.v_interactions` AS f
        ON c.trace_id = f.event_id
    SQL
    use_legacy_sql = false
  }
}
