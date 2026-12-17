output "completions_bucket" {
  value       = module.completions_storage.bucket_name
  description = "Completions bucket name."
}

output "external_table_id" {
  value       = module.completions_storage.external_table_id
  description = "BigQuery ext_completions resource ID."
}

output "view_id" {
  value       = module.completions_storage.view_id
  description = "BigQuery v_completions view resource ID."
}

output "dataset_id" {
  value       = module.feedback_sink.dataset_id
  description = "BigQuery agent_feedback dataset ID."
}

output "leanix_discovery_service_account" {
  value       = module.leanix_discovery_iam.service_account_email
  description = "Service account to configure in the SAP LeanIX Google Agent Registry connector."
}

output "catalog_service_names" {
  value       = module.agent_registry.catalog_service_names
  description = "Map of service_id to full Agent Registry resource name."
}

output "agent_identity_principals" {
  value = {
    for e in local.live_engines :
    e.agent_name => "principal://agents.global.org-${var.organization_id}.system.id.goog/resources/aiplatform/projects/${var.project_number}/locations/${e.region}/reasoningEngines/${e.engine_id}"
  }
  description = "Map of agent name to its Vertex AI Reasoning Engine Agent Identity principal URI."
}
