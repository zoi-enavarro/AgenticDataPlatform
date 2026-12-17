output "group_id" {
  value       = try(google_cloud_identity_group.this[0].id, null)
  description = "Resource name/ID of the Cloud Identity Group (groups/{group_id}) when created in this workspace"
}

output "group_email" {
  value       = local.resolved_group_email
  description = "Email address of the Cloud Identity Group"
}

output "iam_member" {
  value       = local.iam_member
  description = "IAM principal identifier for the group (group:<email>)"
}
