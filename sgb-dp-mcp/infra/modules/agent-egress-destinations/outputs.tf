output "registry_service_names" {
  value       = { for host, svc in google_agent_registry_service.egress_destination : host => svc.id }
  description = "Map of hostname -> full registry service resource name."
}
