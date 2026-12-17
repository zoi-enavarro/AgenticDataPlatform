output "test_bucket_name" {
  description = "Name of the test storage bucket"
  value       = google_storage_bucket.empty.name
}

output "sap_datasphere_secret_id" {
  description = "The Secret Manager secret ID for the SAP Datasphere database user password"
  value       = google_secret_manager_secret.sap_datasphere_password.secret_id
}

output "sap_datasphere_connection_name" {
  description = "Canonical BigQuery EXTERNAL_QUERY connection identifier (<project_id>.EU.<connection_id>) for the NAT-attached connection when enabled"
  value       = var.enable_sap_datasphere_connection ? "${var.project_id}.EU.${var.sap_datasphere_connection_id}" : null
}

output "sap_datasphere_direct_connection_name" {
  description = "Canonical BigQuery EXTERNAL_QUERY connection identifier (<project_id>.EU.<direct_connection_id>) for the direct (no network attachment) connection when enabled"
  value       = var.enable_sap_datasphere_connection && var.sap_datasphere_direct_connection_id != "" ? "${var.project_id}.EU.${var.sap_datasphere_direct_connection_id}" : null
}

output "sap_datasphere_dlt_job_name" {
  description = "Cloud Run v2 Job name for the SAP Datasphere dlt incremental ingestion pipeline"
  value       = google_cloud_run_v2_job.sap_datasphere_dlt_ingest.name
}

output "sap_datasphere_dlt_service_account_email" {
  description = "Service account email executing the SAP Datasphere dlt ingestion job"
  value       = google_service_account.sap_datasphere_dlt_ingest.email
}

output "sap_raw_ingestion_aspect_type_id" {
  description = "Google Knowledge Catalog (Dataplex) AspectType resource ID for raw SAP ingestion metadata"
  value       = google_dataplex_aspect_type.sap_raw_ingestion_metadata.id
}

output "sap_datasphere_entry_group_id" {
  description = "Google Knowledge Catalog (Dataplex) EntryGroup resource ID for SAP Datasphere LPT_DM views"
  value       = google_dataplex_entry_group.sap_datasphere_lpt_dm.id
}
