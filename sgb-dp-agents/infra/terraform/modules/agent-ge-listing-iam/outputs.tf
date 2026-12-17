output "viewer_bindings" {
  value       = { for k, v in google_project_iam_member.user_group_viewer : k => v.id }
  description = "Map of agent_name -> IAM member resource ID for the user_group viewer binding."
}

output "editor_bindings" {
  value       = { for k, v in google_project_iam_member.owner_group_editor : k => v.id }
  description = "Map of agent_name -> IAM member resource ID for the owner_group editor binding."
}
