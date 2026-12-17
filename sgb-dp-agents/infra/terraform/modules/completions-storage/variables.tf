variable "project_id" {
  type        = string
  description = "GCP project the completions bucket and BigQuery dataset live in."
}

variable "region" {
  type        = string
  default     = "EU"
  description = "BigQuery dataset location. Must be EU for data residency (architect-governance)."
}

variable "bucket_location" {
  type        = string
  default     = "EU"
  description = "GCS bucket location. Must be EU for data residency."
}

variable "bucket_name" {
  type        = string
  description = "Name of the completions GCS bucket, e.g. ssg-prj-agents-dev-completions."
}

variable "dataset_id" {
  type        = string
  default     = "agent_feedback"
  description = "BigQuery dataset holding the external table and view. Shared with the feedback-sink dataset per ADR-011."
}

variable "feedback_table_ready" {
  type        = bool
  default     = false
  description = "false = skip v_completions, because it reads v_interactions from the feedback-sink module and that view only exists once the sink has created the events table. Set from the same variable as feedback-sink."
}

variable "lifecycle_days" {
  type        = number
  default     = 30
  description = "Days before completion JSONL objects are auto-deleted from GCS."
}
