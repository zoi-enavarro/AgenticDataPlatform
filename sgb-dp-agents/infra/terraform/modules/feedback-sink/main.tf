terraform {
  required_version = ">= 1.9"
  required_providers {
    google-beta = {
      source  = "hashicorp/google-beta"
      version = ">= 6.0"
    }
  }
}

locals {
  # Every agent writes to the one log name `sgb-agent-feedback` (ADR-011; the emitter's _LOG_NAME). The sink creates
  # one table for it: Cloud Logging turns the log name into a table name by replacing "-" with "_".
  log_name   = "sgb-agent-feedback"
  table_name = replace(local.log_name, "-", "_")
  table_ref  = "${var.project_id}.${google_bigquery_dataset.agent_feedback.dataset_id}.${local.table_name}"

  # Who may read which agent's rows: the named feedback_readers of each agent.yaml. An agent without readers gets no
  # policy, and once any policy exists on a table, everybody outside every policy sees no rows at all.
  readers_by_agent = { for a in var.agents : a.agent_name => distinct(a.readers) if length(a.readers) > 0 }

  # Every reader of any agent; they need to query the two serving views.
  all_readers = toset(flatten(values(local.readers_by_agent)))
}

resource "google_bigquery_dataset" "agent_feedback" {
  # checkov:skip=CKV_GCP_81:Customer-managed encryption keys (CMEK/CSEK) are not required; BigQuery default Google-managed encryption is used.
  provider   = google-beta
  project    = var.project_id
  dataset_id = var.dataset_id
  location   = var.location

  default_partition_expiration_ms = var.partition_expiration_days * 24 * 60 * 60 * 1000
}

data "google_project" "this" {
  provider   = google-beta
  project_id = var.project_id
}

resource "google_logging_project_sink" "feedback_sink" {
  provider = google-beta

  project     = var.project_id
  name        = local.log_name
  destination = "bigquery.googleapis.com/projects/${var.project_id}/datasets/${google_bigquery_dataset.agent_feedback.dataset_id}"
  filter      = "logName=\"projects/${var.project_id}/logs/${local.log_name}\""

  bigquery_options {
    use_partitioned_tables = true
  }

  unique_writer_identity = true
}

# Sink writer from Terraform state (unique SA when unique_writer_identity = true).
resource "google_bigquery_dataset_iam_member" "sink_writer" {
  provider = google-beta

  project    = var.project_id
  dataset_id = google_bigquery_dataset.agent_feedback.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = google_logging_project_sink.feedback_sink.writer_identity
}

# Also grant the project Cloud Logging service agent. In dev the live sink currently
# exports as service-<projectNumber>@gcp-sa-logging.iam.gserviceaccount.com even though
# unique_writer_identity = true; without this grant, Logging accepts events but BigQuery
# stops receiving rows (observed 2026-10-29 after last successful export). Harmless once
# the sink uses its unique writer: both SAs may hold dataEditor.
resource "google_bigquery_dataset_iam_member" "sink_writer_project_logging_sa" {
  provider = google-beta

  project    = var.project_id
  dataset_id = google_bigquery_dataset.agent_feedback.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:service-${data.google_project.this.number}@gcp-sa-logging.iam.gserviceaccount.com"
}

# The sink creates the table when the first event arrives, and a view or row access policy on a table that does not
# exist yet fails. Apply once with feedback_table_ready = false (dataset and sink only), emit one event (/feedback in
# any agent), then set feedback_table_ready = true and apply again.
resource "google_bigquery_row_access_policy" "agent" {
  provider = google-beta
  for_each = var.feedback_table_ready ? local.readers_by_agent : {}

  project          = var.project_id
  dataset_id       = google_bigquery_dataset.agent_feedback.dataset_id
  table_id         = local.table_name
  policy_id        = "agent_${replace(each.key, "-", "_")}"
  filter_predicate = "jsonPayload.agent_name = '${each.key}'"
  grantees         = [for r in each.value : "user:${r}"]

  depends_on = [google_logging_project_sink.feedback_sink]
}

resource "google_bigquery_table" "v_interactions" {
  # checkov:skip=CKV_GCP_80:Views do not store data; BigQuery default Google-managed encryption is used.
  # checkov:skip=CKV_GCP_121:Views are code-defined and can be safely destroyed and recreated.
  provider = google-beta
  count    = var.feedback_table_ready ? 1 : 0

  project             = var.project_id
  dataset_id          = google_bigquery_dataset.agent_feedback.dataset_id
  table_id            = "v_interactions"
  deletion_protection = false

  depends_on = [google_logging_project_sink.feedback_sink]

  # The payload is read as JSON text, so a field BigQuery typed differently over time cannot break the view. The view
  # is not an authorized view: it runs as the reader, so the row access policies on the table apply to the reader.
  view {
    query          = <<-SQL
      SELECT
        JSON_VALUE(j, '$.event_id') AS event_id,
        JSON_VALUE(j, '$.event_time') AS event_time,
        JSON_VALUE(j, '$.agent_name') AS agent_name,
        JSON_VALUE(j, '$.agent_version') AS agent_version,
        JSON_VALUE(j, '$.environment') AS environment,
        JSON_VALUE(j, '$.session_hash') AS session_hash,
        JSON_VALUE(j, '$.user_hash') AS user_hash,
        JSON_QUERY(j, '$.interaction') AS interaction
      FROM (
        SELECT TO_JSON_STRING(jsonPayload) AS j
        FROM `${local.table_ref}`
      )
      WHERE JSON_VALUE(j, '$.event_type') = 'agent_interaction'
    SQL
    use_legacy_sql = false
  }
}

resource "google_bigquery_table" "v_feedback" {
  # checkov:skip=CKV_GCP_80:Views do not store data; BigQuery default Google-managed encryption is used.
  # checkov:skip=CKV_GCP_121:Views are code-defined and can be safely destroyed and recreated.
  provider = google-beta
  count    = var.feedback_table_ready ? 1 : 0

  project             = var.project_id
  dataset_id          = google_bigquery_dataset.agent_feedback.dataset_id
  table_id            = "v_feedback"
  deletion_protection = false

  depends_on = [google_logging_project_sink.feedback_sink]

  view {
    query          = <<-SQL
      SELECT
        JSON_VALUE(j, '$.event_id') AS event_id,
        JSON_VALUE(j, '$.event_time') AS event_time,
        JSON_VALUE(j, '$.agent_name') AS agent_name,
        JSON_VALUE(j, '$.agent_version') AS agent_version,
        JSON_VALUE(j, '$.environment') AS environment,
        JSON_VALUE(j, '$.session_hash') AS session_hash,
        JSON_VALUE(j, '$.user_hash') AS user_hash,
        JSON_QUERY(j, '$.feedback') AS feedback
      FROM (
        SELECT TO_JSON_STRING(jsonPayload) AS j
        FROM `${local.table_ref}`
      )
      WHERE JSON_VALUE(j, '$.event_type') = 'agent_feedback'
    SQL
    use_legacy_sql = false
  }
}

# Named readers (no groups, ADR-011 section 5 / ADR-014) may query the two views. What they see in them is decided by
# the row access policies above, not by this grant.
#
# The views are not authorized views, so BigQuery checks the reader's own access to the events table as well. A row
# access policy filters rows but grants no read permission, so each reader also needs dataViewer on the table itself,
# or every query through a view fails with 403. Rows stay limited by the policies: a reader who is in no policy sees
# nothing.
# Readers are not granted bigquery.jobUser here: the pipeline's service account may not set that project role
# (403 "Policy update access denied", AB#55903). Readers already run query jobs in the project.

resource "google_bigquery_table_iam_member" "events_table_reader" {
  provider = google-beta
  for_each = var.feedback_table_ready ? local.all_readers : toset([])

  project    = var.project_id
  dataset_id = google_bigquery_dataset.agent_feedback.dataset_id
  table_id   = local.table_name
  role       = "roles/bigquery.dataViewer"
  member     = "user:${each.value}"

  depends_on = [google_logging_project_sink.feedback_sink]
}

resource "google_bigquery_table_iam_member" "v_feedback_reader" {
  provider = google-beta
  for_each = var.feedback_table_ready ? local.all_readers : toset([])

  project    = var.project_id
  dataset_id = google_bigquery_dataset.agent_feedback.dataset_id
  table_id   = google_bigquery_table.v_feedback[0].table_id
  role       = "roles/bigquery.dataViewer"
  member     = "user:${each.value}"
}

resource "google_bigquery_table_iam_member" "v_interactions_reader" {
  provider = google-beta
  for_each = var.feedback_table_ready ? local.all_readers : toset([])

  project    = var.project_id
  dataset_id = google_bigquery_dataset.agent_feedback.dataset_id
  table_id   = google_bigquery_table.v_interactions[0].table_id
  role       = "roles/bigquery.dataViewer"
  member     = "user:${each.value}"
}

# Reporting views on top of v_interactions (token usage, tool calls, unique users per agent and environment). They store
# no data: every query re-reads the events table, so they are as fresh as the sink (about 2 minutes). They read
# v_interactions, so the reader's row access policies apply here too.
locals {
  reporting_views = {
    agent_token_usage  = <<-SQL
      SELECT
        DATE(ts) AS day,
        environment,
        agent_name,
        agent_version,
        model,
        COUNT(*) AS turns,
        COUNT(DISTINCT user_hash) AS users,
        COUNT(DISTINCT session_hash) AS sessions,
        SUM(input_tokens) AS input_tokens,
        SUM(output_tokens) AS output_tokens,
        SUM(tool_calls) AS tool_calls,
        SUM(tool_call_failures) AS tool_call_failures,
        ROUND(AVG(latency_ms)) AS avg_latency_ms,
        COUNTIF(has_error) AS errors
      FROM (
        SELECT
          SAFE.TIMESTAMP(event_time) AS ts,
          environment,
          agent_name,
          agent_version,
          user_hash,
          session_hash,
          NULLIF(JSON_VALUE(interaction, '$.model'), '') AS model,
          SAFE_CAST(JSON_VALUE(interaction, '$.input_tokens') AS INT64) AS input_tokens,
          SAFE_CAST(JSON_VALUE(interaction, '$.output_tokens') AS INT64) AS output_tokens,
          SAFE_CAST(JSON_VALUE(interaction, '$.latency_ms') AS INT64) AS latency_ms,
          IFNULL(JSON_VALUE(interaction, '$.error') = 'true', FALSE) AS has_error,
          IFNULL(ARRAY_LENGTH(JSON_QUERY_ARRAY(interaction, '$.tool_calls')), 0) AS tool_calls,
          (SELECT COUNTIF(JSON_VALUE(t, '$.success') = 'false')
           FROM UNNEST(JSON_QUERY_ARRAY(interaction, '$.tool_calls')) AS t) AS tool_call_failures
        FROM `${var.project_id}.${google_bigquery_dataset.agent_feedback.dataset_id}.v_interactions`
      )
      GROUP BY day, environment, agent_name, agent_version, model
    SQL
    agent_active_users = <<-SQL
      SELECT
        environment,
        agent_name,
        COUNT(DISTINCT IF(SAFE.TIMESTAMP(event_time) >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY), user_hash, NULL)) AS users_1d,
        COUNT(DISTINCT IF(SAFE.TIMESTAMP(event_time) >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY), user_hash, NULL)) AS users_7d,
        COUNT(DISTINCT IF(SAFE.TIMESTAMP(event_time) >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY), user_hash, NULL)) AS users_30d,
        COUNT(DISTINCT user_hash) AS users_all_time,
        MAX(SAFE.TIMESTAMP(event_time)) AS last_event,
        TIMESTAMP_DIFF(CURRENT_TIMESTAMP(), MAX(SAFE.TIMESTAMP(event_time)), HOUR) AS hours_since_last_event
      FROM `${var.project_id}.${google_bigquery_dataset.agent_feedback.dataset_id}.v_interactions`
      GROUP BY environment, agent_name
    SQL
  }
}

resource "google_bigquery_table" "reporting_view" {
  # checkov:skip=CKV_GCP_80:Views do not store data; BigQuery default Google-managed encryption is used.
  # checkov:skip=CKV_GCP_121:Views are code-defined and can be safely destroyed and recreated.
  provider = google-beta
  for_each = var.feedback_table_ready ? local.reporting_views : {}

  project             = var.project_id
  dataset_id          = google_bigquery_dataset.agent_feedback.dataset_id
  table_id            = each.key
  deletion_protection = false

  depends_on = [google_bigquery_table.v_interactions]

  view {
    query          = each.value
    use_legacy_sql = false
  }
}

resource "google_bigquery_table_iam_member" "reporting_view_reader" {
  provider = google-beta
  for_each = var.feedback_table_ready ? {
    for pair in setproduct(keys(local.reporting_views), tolist(local.all_readers)) :
    "${pair[0]}/${pair[1]}" => { view = pair[0], reader = pair[1] }
  } : {}

  project    = var.project_id
  dataset_id = google_bigquery_dataset.agent_feedback.dataset_id
  table_id   = google_bigquery_table.reporting_view[each.value.view].table_id
  role       = "roles/bigquery.dataViewer"
  member     = "user:${each.value.reader}"
}
