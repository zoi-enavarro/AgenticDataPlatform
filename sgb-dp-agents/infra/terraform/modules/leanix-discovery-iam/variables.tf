variable "project_id" {
  type        = string
  description = "GCP project whose Agent Registry LeanIX discovers (ssg-prj-agents-prod)."
}

variable "roles" {
  type        = list(string)
  description = "Read-only project roles granted to the LeanIX discovery service account."
  default = [
    "roles/browser",
    "roles/agentregistry.viewer",
  ]

  validation {
    condition     = alltrue([for r in var.roles : can(regex("^roles/(browser|[a-z]+\\.viewer)$", r))])
    error_message = "Only roles/browser and *.viewer roles are accepted — the LeanIX connector must stay read-only (AB#54761)."
  }
}
