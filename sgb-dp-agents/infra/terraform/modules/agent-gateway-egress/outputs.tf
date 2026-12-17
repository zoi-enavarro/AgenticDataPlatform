output "gateway_resource_name" {
  value       = google_network_services_agent_gateway.gateway.id
  description = "Full projects/.../agentGateways/... resource name, consumed by scripts/bind_gateway_to_ge_engine.sh."
}

output "registry_service_names" {
  value       = { for host, svc in google_agent_registry_service.egress_destination : host => svc.id }
  description = "Map of hostname -> full registry service resource name, consumed by scripts/grant_egress_iam.sh."
}

output "iap_egressor_iam_members" {
  value       = { for member, iam in google_project_iam_member.iap_egressor : member => iam.id }
  description = "Map of IAM member -> google_project_iam_member ID."
}
