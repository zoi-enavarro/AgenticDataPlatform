# =============================================================================
# SGB MCP Platform - Cloud Run Runtime Module Variables
# Architecture Reference: ADR-010 §5, ADR-011, Design Spec Section 5
# =============================================================================

variable "project_id" {
  description = "The GCP project ID where the Cloud Run service is deployed"
  type        = string
}

variable "region" {
  description = "The GCP region for the Cloud Run service and VPC connector"
  type        = string
  default     = "europe-west1"
}

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string

  validation {
    condition     = contains(["dev", "prod", "staging"], var.environment)
    error_message = "The environment must be 'dev', 'prod', or 'staging'."
  }
}

variable "team" {
  description = "Mandatory FinOps label: Owning team identifier"
  type        = string
  default     = "sgb-bi-team"
}

variable "workstream" {
  description = "Mandatory FinOps label: Platform workstream identifier"
  type        = string
  default     = "ws3"

  validation {
    condition     = lower(var.workstream) == "ws3"
    error_message = "Mandatory FinOps label 'workstream' must be 'ws3'."
  }
}


variable "service_name" {
  description = "The name of the Cloud Run v2 service (e.g. legal-agent-docx-templater-mcp)"
  type        = string
}

variable "image_uri" {
  description = "The container image URI from Artifact Registry (built non-root UID 65532)"
  type        = string
}

variable "cpu" {
  description = "Number of vCPUs allocated to the Cloud Run container"
  type        = string
  default     = "1"
}

variable "memory" {
  description = "Memory allocated to the Cloud Run container (e.g. 1Gi)"
  type        = string
  default     = "1Gi"
}

variable "min_instances" {
  description = "Minimum number of container instances (0 for scale-to-zero in dev)"
  type        = number
  default     = 0
}

variable "max_instances" {
  description = "Maximum number of container instances"
  type        = number
  default     = 5
}

variable "container_port" {
  description = "Port exposed by the container"
  type        = number
  default     = 8080
}

variable "env_vars" {
  description = "Map of environment variables to inject into the runtime container"
  type        = map(string)
  default     = {}
}

variable "ingress" {
  description = "Ingress traffic setting for the Cloud Run service"
  type        = string
  default     = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"

  # Interim exception (AB#54694, AB#54712, AB#55370): INGRESS_TRAFFIC_ALL is allowed in dev and prod
  # while the Agent Engine PSC network attachment and self-hosted VPC runner are pending (see
  # check "internal_ingress_enforced"); access stays IAM-only (no allUsers, no unauthenticated calls).
  validation {
    condition     = contains(["INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER", "INGRESS_TRAFFIC_INTERNAL_ONLY", "INGRESS_TRAFFIC_ALL"], var.ingress)
    error_message = "Security guardrail violation: MCP ingress must be INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER, INGRESS_TRAFFIC_INTERNAL_ONLY, or INGRESS_TRAFFIC_ALL in dev/prod (AB#54694, AB#55370)."
  }
}

# -----------------------------------------------------------------------------
# Networking & Private Service Connect (Serverless VPC Access)
# -----------------------------------------------------------------------------

variable "vpc_connector_name" {
  description = "Existing Serverless VPC Access connector name or ID for PSC egress. If null and create_vpc_connector is false, VPC access is disabled."
  type        = string
  default     = null
}

variable "create_vpc_connector" {
  description = "Whether to provision a dedicated Serverless VPC Access connector"
  type        = bool
  default     = false
}

variable "vpc_network" {
  description = "VPC network name to attach the VPC Access connector to"
  type        = string
  default     = "default"
}

variable "vpc_connector_cidr" {
  description = "CIDR block for the Serverless VPC Access connector (/28 unreserved range)"
  type        = string
  default     = "10.8.0.0/28"
}

variable "vpc_connector_min_instances" {
  description = "Minimum throughput instances for the VPC connector"
  type        = number
  default     = 2
}

variable "vpc_connector_max_instances" {
  description = "Maximum throughput instances for the VPC connector"
  type        = number
  default     = 3
}

variable "vpc_egress" {
  description = "VPC egress traffic setting (ALL_TRAFFIC or PRIVATE_RANGES_ONLY)"
  type        = string
  default     = "ALL_TRAFFIC"

  validation {
    condition     = contains(["ALL_TRAFFIC", "PRIVATE_RANGES_ONLY"], var.vpc_egress)
    error_message = "vpc_egress must be 'ALL_TRAFFIC' or 'PRIVATE_RANGES_ONLY'."
  }
}

# -----------------------------------------------------------------------------
# Access Control & Security Invariants (ADR-010 §6, §10)
# -----------------------------------------------------------------------------

variable "allowed_users" {
  description = "Named users (<name>@sgb-smit.group) granted viewer access (ADR-014). Google groups are not used."
  type        = list(string)
  default     = []

  validation {
    condition = alltrue([
      for member in var.allowed_users : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", member))
    ])
    error_message = "All human IAM members must be named users matching '<name>@sgb-smit.group' (no groups, no 'user:' prefix)."
  }
}

variable "additional_runtime_roles" {
  description = "Optional additional execution roles for runtime SA. Zero data roles (storage/bigquery) and run.invoker prohibited."
  type        = list(string)
  default     = []

  validation {
    condition = !anytrue([
      for role in var.additional_runtime_roles :
      can(regex("^(roles/storage\\.|roles/bigquery\\.)", role))
    ])
    error_message = "CRITICAL SECURITY VIOLATION: Zero data roles invariant violated (ADR-010 §10). Storage and BigQuery data roles are strictly prohibited."
  }

  validation {
    condition     = !contains(var.additional_runtime_roles, "roles/run.invoker")
    error_message = "CRITICAL IAM OWNERSHIP VIOLATION (ADR-010 §5): roles/run.invoker must NOT be granted by sgb-dp-mcp. Invoker permissions are managed exclusively by caller agents in sgb-dp-agents."
  }
}

variable "grant_project_iam_roles" {
  description = "Whether to grant project-level IAM roles to runtime SA. Set to false if CI/CD SA lacks project IAM admin permissions."
  type        = bool
  default     = false
}

