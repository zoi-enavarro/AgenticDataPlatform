output "dataset_id" {
  value       = google_bigquery_dataset.agent_feedback.dataset_id
  description = "The agent_feedback dataset ID, consumed by completions-storage's v_completions join."
}

output "table_name" {
  value       = local.table_name
  description = "The one table the shared log sink writes every agent's events to (agent_name is in jsonPayload)."
}

output "row_access_policy_agents" {
  value       = sort(keys(google_bigquery_row_access_policy.agent))
  description = "Agents that have a row access policy (those with feedback_readers, once feedback_table_ready = true)."
}
