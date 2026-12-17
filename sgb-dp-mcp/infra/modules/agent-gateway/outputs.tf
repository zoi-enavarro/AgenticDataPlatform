output "gateway_resource_name" {
  value       = google_network_services_agent_gateway.gateway.id
  description = "Full projects/.../agentGateways/... resource name, consumed by scripts/attach_gateway.sh."
}

output "gateway_name" {
  value       = google_network_services_agent_gateway.gateway.name
  description = "Short gateway name, used in Cloud Logging filters."
}
