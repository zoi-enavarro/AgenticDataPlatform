variable "project_id" {
  type        = string
  description = "GCP project the Agent Gateway and Agent Registry egress destinations live in."
}

variable "region" {
  type        = string
  description = "Region for the Agent Gateway (e.g. europe-west1)."
}

variable "agent_display_name" {
  type        = string
  description = "Short name used to derive the gateway name and registry service ID prefix (e.g. sgb-contract-agent)."
}

variable "gateway_name" {
  type        = string
  default     = "ssg-agent-gateway"
  description = "Name for the central Agent Gateway. Defaults to ssg-agent-gateway."
}

variable "egress_hostnames" {
  type        = list(string)
  description = "Baseline platform hostnames the agent is allowed to reach once the gateway is attached. One Agent Registry service is created per entry."
}

variable "protocols" {
  type        = list(string)
  default     = ["MCP"]
  description = "Protocols the gateway proxies."
}

variable "registry_ids" {
  type        = list(string)
  default     = []
  description = "Full resource names of Google Cloud Agent Registries linked to this gateway (e.g. //agentregistry.googleapis.com/projects/<project>/locations/<region>)."
}

variable "iap_egressor_members" {
  type        = set(string)
  default     = []
  description = "Set of IAM members (e.g. principal://... or serviceAccount:...) to grant roles/iap.egressor at the project level for Agent Gateway egress."
}
