variable "project_id" {
  type        = string
  description = "GCP project ID for this agent's environment (ssg-prj-agents-dev or ssg-prj-agents-prod)."
}

variable "region" {
  type        = string
  default     = "europe-west1"
  description = "Default GCP region for per-agent resources."
}

variable "environment" {
  type        = string
  description = "Environment label (dev or prod)."
}

variable "agent_name" {
  type        = string
  default     = "sgb_order_confirmation_agent"
  description = "Snake-case folder name of the agent under agents/."
}

variable "cost_center" {
  type        = string
  description = "SGB corporate cost center code (mandatory FinOps label)."
}

variable "output_bucket" {
  type        = string
  description = "GCS bucket the agent writes its PDF reports to."
}

variable "data_location" {
  type        = string
  default     = "EU"
  description = "Cloud Storage location (EU data residency)."
}
