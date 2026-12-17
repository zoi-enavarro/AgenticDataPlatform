# =============================================================================
# SGB MCP Platform - Root Terraform Outputs
# Architecture Reference: ADR-010 §5, Design Spec Section 5
# =============================================================================

output "test_bucket_name" {
  description = "Name of the test storage bucket for pipeline validation"
  value       = google_storage_bucket.empty.name
}

output "mcp_services" {
  description = "Map of deployed MCP service runtime attributes keyed by service id"
  value = {
    for k, s in module.mcp_service : k => {
      service_name          = s.service_name
      service_url           = s.service_url
      service_id            = s.service_id
      service_account_email = s.service_account_email
      vpc_connector_id      = s.vpc_connector_id
      location              = s.location
    }
  }
}

output "artifact_registry_repository" {
  description = "Artifact Registry Docker repository URL for MCP server images"
  value       = "${google_artifact_registry_repository.mcp_servers.location}-docker.pkg.dev/${google_artifact_registry_repository.mcp_servers.project}/${google_artifact_registry_repository.mcp_servers.repository_id}"
}

output "gateway_resource_name" {
  description = "Resource name of central Agent Gateway if provisioned"
  value       = var.enable_agent_gateway ? module.agent_gateway[0].gateway_resource_name : null
}

output "mcp_service_urls" {
  description = "Map of deployed Cloud Run MCP service HTTPS base URLs keyed by service id"
  value = {
    for k, s in module.mcp_service : k => s.service_url
  }
}

output "mcp_service_fqdns" {
  description = "Map of deployed Cloud Run MCP service bare FQDNs (without https:// scheme or trailing paths) for Agent Registry and Agent Gateway egress allowlists"
  value = {
    for k, s in module.mcp_service : k => regex("^https://([^/]+)", s.service_url)[0]
  }
}


