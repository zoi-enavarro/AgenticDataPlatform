variable "project_id" {
  type        = string
  description = "GCP project ID where the IAM roles will be bound to the group"
}

variable "customer_id" {
  type        = string
  description = "Google Cloud Identity / Google Workspace Directory Customer ID (e.g. C0xxxxxxx or customers/C0xxxxxxx)"
}

variable "group_email" {
  type        = string
  description = "Email address of the Cloud Identity Group (must follow grp-sgb-*@sgb-smit.group or gcp-sgb-*@sgb-smit.group)"

  validation {
    condition     = can(regex("^(grp|gcp)-sgb-[a-z0-9-]+@sgb-smit\\.group$", var.group_email))
    error_message = "group_email must match ^(grp|gcp)-sgb-<name>@sgb-smit.group."
  }
}

variable "display_name" {
  type        = string
  description = "Human-readable display name for the Cloud Identity Group"
}

variable "description" {
  type        = string
  default     = "Managed by Terraform in sgb-dp-platform"
  description = "Description of the Cloud Identity Group purpose and entitlements"
}

variable "project_roles" {
  type        = set(string)
  default     = []
  description = "Set of GCP IAM roles to bind to the group at the project level"
}

variable "external_project_roles" {
  type = map(object({
    project = string
    role    = string
  }))
  default     = {}
  description = "Cross-project IAM roles to bind to the group on external GCP projects (keyed by \"<project_id>:<role>\")"
}

variable "members" {
  type        = set(string)
  default     = []
  description = "Set of user email addresses (@sgb-smit.group) to add as MEMBER of the group"

  validation {
    condition = alltrue([
      for m in var.members : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", m))
    ])
    error_message = "All group members must use @sgb-smit.group email addresses. External (@zoi.tech) or non-SGB domains are prohibited."
  }
}

variable "owners" {
  type        = set(string)
  default     = []
  description = "Set of user email addresses (@sgb-smit.group) to add as OWNER (and MEMBER) of the group"

  validation {
    condition = alltrue([
      for o in var.owners : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", o))
    ])
    error_message = "All group owners must use @sgb-smit.group email addresses. External (@zoi.tech) or non-SGB domains are prohibited."
  }
}

variable "initial_group_config" {
  type        = string
  default     = "WITH_INITIAL_OWNER"
  description = "Initial group configuration when creating the Cloud Identity group (WITH_INITIAL_OWNER makes the calling service account the group OWNER so it can manage memberships without requiring Google Workspace Super Admin)"
}

variable "is_security_group" {
  type        = bool
  default     = false
  description = "When true, attaches the cloudidentity.googleapis.com/groups.security label recommended for Knowledge Catalog Data Product access groups"
}
