output "enabled_apis" {
  value       = [for s in google_project_service.api : s.service]
  description = "APIs this module instance enabled on var.project_id."
}
