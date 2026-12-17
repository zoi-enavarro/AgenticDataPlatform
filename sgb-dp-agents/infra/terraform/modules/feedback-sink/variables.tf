variable "project_id" {
  type        = string
  description = "GCP project the feedback-sink dataset and the log sink live in (ssg-prj-agents-<env>)."
}

variable "dataset_id" {
  type        = string
  default     = "agent_feedback"
  description = "BigQuery dataset holding the one events table and both serving views."
}

variable "location" {
  type        = string
  default     = "EU"
  description = "BigQuery dataset location. Must be EU for data residency (architect-governance)."
}

variable "partition_expiration_days" {
  type        = number
  default     = 90
  description = "Default partition expiration on the dataset, per ADR-011 section 7 GDPR alignment."
}

variable "agents" {
  type = list(object({
    agent_name = string
    readers    = list(string)
  }))
  default     = []
  description = "One entry per agent: its name and its feedback_readers (named @sgb-smit.group emails) from agents/*/agent.yaml; the environments derive it from the manifests. All agents share one log sink and one table; each agent with readers gets a row access policy (agent_name = <agent>) granted to exactly those users."

  validation {
    condition     = alltrue([for a in var.agents : alltrue([for r in a.readers : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", r))])])
    error_message = "feedback_readers must be named @sgb-smit.group emails. Groups are never accepted (ADR-011 section 5)."
  }

  validation {
    condition     = alltrue([for a in var.agents : can(regex("^[a-z][a-z0-9_-]*$", a.agent_name))])
    error_message = "agent_name must be lower-case letters, digits, - or _ (it is placed in a row access policy filter)."
  }
}

variable "feedback_table_ready" {
  type        = bool
  default     = false
  description = "false = create only the dataset and the log sink. The sink creates the table when the first event arrives; set true once it exists to create the views, the row access policies and the reader grants."
}
