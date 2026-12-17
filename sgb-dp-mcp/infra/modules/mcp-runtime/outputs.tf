# =============================================================================
# SGB MCP Platform - Cloud Run Runtime Module Outputs
# Architecture Reference: ADR-010 §5, Design Spec Section 5
# =============================================================================

output "service_name" {
  description = "The name of the deployed Cloud Run v2 service"
  value       = google_cloud_run_v2_service.mcp_service.name
}

output "service_url" {
  description = "The internal URL (URI) of the deployed Cloud Run v2 service"
  value       = google_cloud_run_v2_service.mcp_service.uri
}

output "service_id" {
  description = "The fully qualified resource ID of the Cloud Run v2 service"
  value       = google_cloud_run_v2_service.mcp_service.id
}

output "service_account_email" {
  description = "The email address of the MCP runtime service account (holding zero data roles)"
  value       = google_service_account.mcp_runtime.email
}

output "service_account_id" {
  description = "The fully qualified ID of the MCP runtime service account"
  value       = google_service_account.mcp_runtime.id
}

output "vpc_connector_id" {
  description = "The resource ID of the attached Serverless VPC Access connector for PSC egress, if configured"
  value       = local.vpc_connector_id
}

output "location" {
  description = "The region where the Cloud Run service is deployed"
  value       = google_cloud_run_v2_service.mcp_service.location
}
