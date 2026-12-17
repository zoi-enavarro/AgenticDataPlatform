output "bucket_name" {
  value       = google_storage_bucket.completions.name
  description = "GCS bucket name, consumed by CompletionsOffloader's bucket_name argument."
}

output "external_table_id" {
  value       = google_bigquery_table.ext_completions.id
  description = "Full BigQuery external table resource ID."
}

output "view_id" {
  value       = one(google_bigquery_table.v_completions[*].id)
  description = "Full BigQuery view resource ID (v_completions); null until feedback_table_ready is true."
}
