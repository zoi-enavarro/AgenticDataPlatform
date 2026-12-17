variable "project_id" {
  type        = string
  description = "GCP project the central Agent Gateway lives in."
}

variable "region" {
  type        = string
  description = "Region for the Agent Gateway (e.g. europe-west1). Must match the Agent Registry's region."
}

variable "gateway_name" {
  type        = string
  description = "Name of the central gateway, e.g. ssg-agent-gateway."
}

variable "registry_ids" {
  type        = list(string)
  default     = []
  description = "Agent Registry resource names to link. A gateway must link to EXACTLY ONE registry. Only used if the provider exposes a registries argument; otherwise set imperatively."
}
