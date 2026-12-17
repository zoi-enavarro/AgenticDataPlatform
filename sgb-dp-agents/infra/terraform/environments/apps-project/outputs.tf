output "dev_gateway_resource_name" {
  description = "Full resource name of the development Agent Gateway in ssg-prj-agent-apps-prod"
  value       = "projects/${var.project_id}/locations/${var.gateway_region}/agentGateways/${google_network_services_agent_gateway.dev_gateway.name}"
}

output "prod_gateway_resource_name" {
  description = "Full resource name of the production Agent Gateway in ssg-prj-agent-apps-prod"
  value       = "projects/${var.project_id}/locations/${var.gateway_region}/agentGateways/${google_network_services_agent_gateway.prod_gateway.name}"
}
