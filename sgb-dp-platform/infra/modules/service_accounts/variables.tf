variable "project_id" {
  type        = string
  description = "Project in which to create the service account"
}

variable "account_id" {
  type        = string
  description = "Service account ID"
}

variable "display_name" {
  type        = string
  description = "Human-readable service account name"
}

variable "description" {
  type        = string
  default     = "Azure DevOps runner service account"
  description = "Service account description"
}

variable "workload_identity_pool_name" {
  type        = string
  description = "Fully qualified workload identity pool name"
}

variable "pipeline_names" {
  type        = set(string)
  description = "Azure DevOps pipeline names allowed to impersonate the service account. Must match the pipeline name in Azure DevOps exactly, as it appears in the OIDC subject claim."

  validation {
    condition     = length(var.pipeline_names) > 0
    error_message = "At least one Azure DevOps pipeline must be allowed to impersonate the service account."
  }
}

variable "allow_self_openid_token" {
  type        = bool
  default     = false
  description = "Whether the service account may mint Google-signed OIDC ID tokens for itself (roles/iam.serviceAccountOpenIdTokenCreator) during CI/CD evaluation."
}

variable "project_roles" {
  type        = set(string)
  default     = []
  description = "Host project IAM roles granted to this service account"
}

variable "external_project_roles" {
  type        = map(set(string))
  default     = {}
  description = "Map of external GCP project IDs to sets of IAM roles granted to this service account"
}

variable "external_project_conditional_roles" {
  type = map(list(object({
    role = string
    condition = object({
      title       = string
      description = optional(string, "")
      expression  = string
    })
  })))
  default     = {}
  description = "Map of external GCP project IDs to lists of conditional IAM roles granted to this service account"
}
