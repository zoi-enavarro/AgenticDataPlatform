output "service_ids" {
  value       = { for name, svc in google_agent_registry_service.catalog : name => svc.id }
  description = "Map of service_name -> full Agent Registry resource ID, for IAM bindings in agent-ge-listing-iam."
}

output "catalog_service_names" {
  value       = { for name, svc in google_agent_registry_service.catalog : name => svc.id }
  description = "Map of service_id to full Agent Registry resource name."
}
