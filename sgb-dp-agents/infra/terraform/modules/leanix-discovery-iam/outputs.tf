output "service_account_email" {
  value       = google_service_account.leanix_discovery.email
  description = "Email of the LeanIX discovery service account, needed for the LeanIX connector setup."
}

output "role_bindings" {
  value       = { for k, v in google_project_iam_member.leanix_discovery : k => v.id }
  description = "Map of role -> IAM member resource ID."
}
