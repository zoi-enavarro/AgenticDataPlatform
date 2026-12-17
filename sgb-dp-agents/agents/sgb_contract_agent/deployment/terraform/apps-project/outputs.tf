output "agent_registry_service_id" {
  value       = google_project_service.agent_registry.id
  description = "The ID of the enabled agentregistry.googleapis.com project service resource."
}
