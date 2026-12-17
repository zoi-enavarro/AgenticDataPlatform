output "group_id" {
  value       = google_cloud_identity_group.this.id
  description = "Resource name/ID of the Cloud Identity Group (groups/{group_id})"
}

output "group_email" {
  value       = google_cloud_identity_group.this.group_key[0].id
  description = "Email address of the Cloud Identity Group"
}

output "iam_member" {
  value       = "group:${google_cloud_identity_group.this.group_key[0].id}"
  description = "IAM principal identifier for the group (group:<email>)"
}

output "project_roles" {
  value       = var.project_roles
  description = "Set of GCP IAM roles bound to the group on its primary project"
}

output "external_project_roles" {
  value       = var.external_project_roles
  description = "Cross-project IAM roles bound to the group on external GCP projects"
}
