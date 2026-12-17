variable "project_id" {
  type        = string
  description = "Target GCP Project ID"
}

variable "environment" {
  type        = string
  description = "Deployment environment name"
}

variable "region" {
  type        = string
  description = "Region"
  default     = "europe-west1"
}

variable "agent_output_buckets" {
  description = "Per agent: the bucket its reports are written to and the grp-sgb-* group of its users. The group gets objectCreator (write) and objectViewer (open the links) on that bucket; uploads run under the user's delegated token, so no service account holds a role here (ADR-010 §10)."
  type = map(object({
    bucket     = string
    user_group = string
  }))
  default = {}

  validation {
    condition = alltrue([
      for a in values(var.agent_output_buckets) : can(regex("^grp-sgb-[a-z0-9-]+@sgb-smit\\.group$", a.user_group))
    ])
    error_message = "user_group must be a grp-sgb-*@sgb-smit.group Google Group (ADR-010 §6)."
  }
}

variable "agent_registry_region" {
  type        = string
  description = "Region for Google Cloud Agent Registry catalog services."
  default     = "europe-west1"
}

variable "agent_services" {
  description = "Agent Registry catalog entries derived from agents/*/agent.yaml (AB#53557)."
  type = list(object({
    agent_name   = string
    service_name = string
    protocol     = string
    fqdn         = optional(string, "")
    env_var      = optional(string, "")
  }))
  default = []
}

variable "egress_hostnames" {
  description = "Baseline platform hostnames (e.g. *.googleapis.com) allowed through the Agent Gateway."
  type        = list(string)
  default     = []
}

variable "project_number" {
  type        = string
  description = "Numeric GCP project number, used in Vertex AI Reasoning Engine Agent Identity principal URIs."
}

variable "organization_id" {
  type        = string
  description = "GCP Organization numeric ID used in Vertex AI Agent Identity principal URIs."
  default     = "800773337081"
}

variable "live_engines" {
  type = list(object({
    agent_name = string
    engine_id  = string
    region     = optional(string, "europe-west1")
  }))
  description = "Override only. Empty (default) = every agent in agents/ with a non-empty environments.<environment>.live.engine in its agent.yaml."
  default     = []
}

variable "prod_engines" {
  type = list(object({
    engine_id        = string
    gateway_attached = bool
  }))
  description = "Production Reasoning Engines and their gateway attachment state, derived from each agent.yaml's environments.prod.*.gateway_attached field."
  default     = []
}

variable "data_location" {
  type        = string
  description = "BigQuery and Cloud Storage location for EU data residency."
  default     = "EU"
}

variable "completions_bucket_name" {
  type        = string
  description = "GCS bucket name for completions payload offload."
}

variable "dataset_id" {
  type        = string
  description = "BigQuery dataset ID for feedback and telemetry."
  default     = "agent_feedback"
}

variable "feedback_table_ready" {
  type        = bool
  description = "false = create only the dataset and the shared log sink. The sink creates the table when the first event arrives; set true once it exists to create the views, the per-agent row access policies and the reader grants."
  default     = false
}

variable "feedback_identity_salt" {
  type        = string
  description = "Optional feedback identity salt value validated in production to ensure it never matches the development default 'sgb-dev-default-salt-change-me' (#55648)."
  default     = ""
  sensitive   = true
}

# =============================================================================
# Cloud Monitoring & Platform Alert Notification Channels (AB#56677)
# =============================================================================

variable "platform_engineers_group_email" {
  type        = string
  description = "Corporate Google Workspace group email receiving Agent Runtime Cloud Monitoring email alerts"
  default     = "grp-sgb-platform-engineers@sgb-smit.group"

  validation {
    condition     = can(regex("^grp-sgb-[a-z0-9-]+@sgb-smit\\.group$", var.platform_engineers_group_email))
    error_message = "platform_engineers_group_email must be a corporate Google Group matching ^grp-sgb-[a-z0-9-]+@sgb-smit.group$."
  }
}

variable "platform_alerts_google_chat_space_id" {
  type        = string
  description = "Optional Google Chat Space ID (`spaces/<SPACE_ID>` or `<SPACE_ID>`) for the native Cloud Monitoring google_chat notification channel"
  default     = ""
}
