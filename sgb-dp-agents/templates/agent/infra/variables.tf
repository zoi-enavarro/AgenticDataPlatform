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
  default     = "{{name}}"
  description = "Snake-case folder name of the agent under agents/."
}

# tflint-ignore: terraform_unused_declarations
variable "output_bucket" {
  type        = string
  default     = ""
  description = "Optional GCS bucket name where the agent writes user-downloadable artefacts."
}

# tflint-ignore: terraform_unused_declarations
variable "data_location" {
  type        = string
  default     = "europe-west1"
  description = "Cloud Storage location for per-agent buckets (europe-west1 per Constitution Principle II)."
}

variable "agent_services" {
  type = list(object({
    agent_name   = string
    service_name = string
    protocol     = string
    env_var      = string
  }))
  default     = []
  description = "Agent Registry catalog entries owned by this agent."
}

variable "cost_center" {
  type        = string
  description = "SGB corporate cost center code (mandatory FinOps label)."
}
