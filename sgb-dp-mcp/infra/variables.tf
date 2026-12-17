# =============================================================================
# SGB MCP Platform - Root Terraform Variables
# Architecture Reference: ADR-010 §5, Design Spec Section 5
# =============================================================================

variable "project_id" {
  description = "The GCP project ID (ssg-prj-agents-dev or ssg-prj-agents-prod)"
  type        = string
}

variable "region" {
  description = "The default GCP region for resources"
  type        = string
  default     = "europe-west1"
}

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string
  default     = "dev"

  validation {
    condition     = contains(["dev", "prod", "staging"], var.environment)
    error_message = "The environment must be 'dev', 'prod', or 'staging'."
  }
}

variable "mcp_services" {
  description = "Map of MCP service definitions to deploy via module.mcp_service"
  type = map(object({
    service_name             = string
    image_uri                = string
    region                   = optional(string)
    cpu                      = optional(string, "1")
    memory                   = optional(string, "1Gi")
    min_instances            = optional(number, 0)
    max_instances            = optional(number, 5)
    container_port           = optional(number, 8080)
    env_vars                 = optional(map(string), {})
    create_vpc_connector     = optional(bool, false)
    vpc_connector_name       = optional(string, null)
    allowed_users            = optional(list(string), [])
    additional_runtime_roles = optional(list(string), [])
    grant_project_iam_roles  = optional(bool, false)
    ingress                  = optional(string, "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER")
  }))
  default = {}
}

variable "artifact_registry_repo_id" {
  description = "Artifact Registry Docker repository ID for MCP server images"
  type        = string
  default     = "mcp-servers"
}

variable "image_tag" {
  description = "Optional container image tag override supplied by CI/CD (mcp_deploy.py)"
  type        = string
  default     = null
}

variable "enable_agent_gateway" {
  description = "Whether to provision the central fleet Agent Gateway in this project"
  type        = bool
  default     = false
}

variable "agent_gateway_name" {
  description = "Name of the central gateway if enabled"
  type        = string
  default     = "ssg-agent-gateway"
}

variable "agent_registry_ids" {
  description = "Agent Registry resource names to link if gateway enabled"
  type        = list(string)
  default     = []
}

