variable "project_id" {
  type        = string
  description = "GCP project the Agent Registry services live in."
}

variable "region" {
  type        = string
  description = "Region of the Agent Registry (must match the central gateway's region)."
}

variable "agent_name" {
  type        = string
  description = "Short agent name used to namespace registry service IDs, e.g. sgb-contract-agent. Lowercase letters, numbers and hyphens only."

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{0,30}$", var.agent_name))
    error_message = "agent_name must be lowercase alphanumeric/hyphen, start with a letter, and be at most 31 characters."
  }
}

variable "hostnames" {
  type        = list(string)
  description = "Hostnames this agent is permitted to reach through the central gateway. Baseline platform hosts plus the agent's own MCP servers."
}
