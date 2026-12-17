# =============================================================================
# Dataform, BigQuery & IAM Group Outputs
# =============================================================================

output "dataform_repository_id" {
  description = "The ID of the Dataform repository"
  value       = google_dataform_repository.sgb_data_model.id
}

output "dataform_repository_name" {
  description = "The name of the Dataform repository"
  value       = google_dataform_repository.sgb_data_model.name
}

output "dataform_service_account" {
  description = "The Google-managed service account used by Dataform"
  value       = local.dataform_service_account
}

output "dataform_runner_service_account" {
  description = "The service account used for Dataform workflow execution under strict act-as mode"
  value       = local.dataform_runner_service_account
}

output "ado_pat_secret_id" {
  description = "The Secret Manager secret ID for the Azure DevOps developer PAT"
  value       = google_secret_manager_secret.ado_pat.secret_id
}

output "datasets" {
  description = "Map of all provisioned BigQuery datasets"
  value = {
    for k, v in google_bigquery_dataset.datasets : k => v.dataset_id
  }
}

output "landing_sap_dataset_id" {
  description = "The dataset ID for raw SAP Cortex v7 landing data"
  value       = try(google_bigquery_dataset.datasets["landing_sap"].dataset_id, null)
}

output "staging_dataset_id" {
  description = "The dataset ID for the unified staging layer"
  value       = try(google_bigquery_dataset.datasets["staging"].dataset_id, null)
}

output "mart_dataset_id" {
  description = "The dataset ID for the analytical mart layer"
  value       = try(google_bigquery_dataset.datasets["mart"].dataset_id, null)
}

output "dataform_release_config_id" {
  description = "The ID of the Dataform release configuration"
  value       = try(google_dataform_repository_release_config.release_config.id, null)
}

output "dataform_workflow_config_id" {
  description = "The ID of the Dataform workflow configuration"
  value       = try(google_dataform_repository_workflow_config.workflow_config.id, null)
}

output "platform_engineers_group_email" {
  description = "Cloud Identity Group email for Platform Engineers"
  value       = module.platform_engineers_group.group_email
}

output "platform_engineers_group_id" {
  description = "Cloud Identity Group resource ID for Platform Engineers"
  value       = module.platform_engineers_group.group_id
}

output "data_engineers_group_email" {
  description = "Cloud Identity Group email for Data Engineers"
  value       = module.data_engineers_group.group_email
}

output "data_engineers_group_id" {
  description = "Cloud Identity Group resource ID for Data Engineers"
  value       = module.data_engineers_group.group_id
}
