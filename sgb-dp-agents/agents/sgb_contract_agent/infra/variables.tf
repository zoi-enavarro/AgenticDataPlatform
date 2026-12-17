variable "project_id" {
  type        = string
  description = "GCP project ID for this agent's environment (ssg-prj-agents-dev or ssg-prj-agents-prod)."
}

variable "project_number" {
  type        = string
  description = "Numeric GCP project number for this agent's environment (203848094741 for dev, 630363036273 for prod)."
}

variable "host_project_number" {
  type        = string
  default     = "111908506219"
  description = "Numeric GCP project number for the central Gemini Enterprise & Agent Gateway host project (ssg-prj-agent-apps-prod)."
}

variable "organization_id" {
  type        = string
  default     = "800773337081"
  description = "GCP Organization numeric ID used in Vertex AI Reasoning Engine WIF principal URIs."
}

variable "mcp_service_name" {
  type        = string
  default     = "sgb-docx-templater-mcp"
  description = "Cloud Run v2 MCP service name invoked by Gemini Enterprise and sgb_contract_agent via the Agent Gateway."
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
  default     = "sgb_contract_agent"
  description = "Snake-case folder name of the agent under agents/."
}

variable "output_bucket" {
  type        = string
  default     = ""
  description = "Optional GCS bucket name where the agent writes user-downloadable artefacts."
}

variable "agent_services" {
  type = list(object({
    agent_name   = string
    service_name = string
    protocol     = string
    fqdn         = optional(string, "")
    env_var      = optional(string, "")
  }))
  default     = []
  description = "Agent Registry catalog entries owned by this agent."
}

variable "mcp_service_fqdns" {
  type        = map(string)
  default     = {}
  description = "Map of MCP service IDs (e.g. sgb-docx-templater-mcp) to their deployed Cloud Run bare FQDNs from sgb-dp-mcp outputs."

  validation {
    condition = alltrue([
      for fqdn in values(var.mcp_service_fqdns) :
      can(regex("^[a-z0-9-]+-[a-z0-9]+-ew\\.a\\.run\\.app$", fqdn))
    ])
    error_message = "Every mcp_service_fqdns value must match ^[a-z0-9-]+-[a-z0-9]+-ew\\.a\\.run\\.app$."
  }
}

variable "egress_hostnames" {
  type        = list(string)
  default     = []
  description = "Baseline platform egress hostnames (23 *.googleapis.com endpoints) registered in the environment-scoped Agent Registry."
}

variable "cost_center" {
  type        = string
  description = "SGB corporate cost center code (mandatory FinOps label)."
}
