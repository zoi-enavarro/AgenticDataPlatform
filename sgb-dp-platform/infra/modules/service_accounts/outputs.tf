output "email" {
  value       = google_service_account.this.email
  description = "Service account email address"
}

output "name" {
  value       = google_service_account.this.name
  description = "Fully qualified service account resource name"
}

output "project_roles" {
  value       = var.project_roles
  description = "IAM roles bound to the service account on its host project"
}

output "external_role_bindings" {
  value       = local.external_role_bindings
  description = "IAM role bindings configured on external projects"
}

output "external_conditional_role_bindings" {
  value       = local.external_conditional_role_bindings
  description = "Conditional IAM role bindings configured on external projects"
}

output "self_openid_token_role" {
  value       = try(google_service_account_iam_member.self_openid_token[0].role, null)
  description = "Self OpenID token creator role if enabled on the service account"
}

output "pipeline_names" {
  value       = var.pipeline_names
  description = "Azure DevOps pipeline names authorized via WIF to impersonate the service account"
}
