variable "project_id" {
  type        = string
  description = "GCP project ID where the IAM roles and dataset bindings will be granted to the group"
}

variable "customer_id" {
  type        = string
  description = "Google Cloud Identity / Google Workspace Directory Customer ID (e.g. C0xxxxxxx or customers/C0xxxxxxx)"
}

variable "create_group" {
  type        = bool
  default     = true
  description = "Whether to create the Cloud Identity group and manage its memberships in this workspace (set true in the primary environment and false in secondary environments to avoid duplicate org-level group creation)"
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
  default     = "Managed by Terraform in sgb-dp-data-modelling"
  description = "Description of the Cloud Identity Group purpose and entitlements"
}

variable "project_roles" {
  type        = set(string)
  default     = []
  description = "Set of GCP IAM roles to bind to the group at the project level"
}

variable "dataset_roles" {
  type        = map(set(string))
  default     = {}
  description = "Map of BigQuery dataset_id to set of IAM roles to bind to the group at the dataset level"
}

variable "service_account_roles" {
  type        = map(set(string))
  default     = {}
  description = "Map of Service Account resource ID (projects/<project>/serviceAccounts/<email>) to set of IAM roles to bind to the group"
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
