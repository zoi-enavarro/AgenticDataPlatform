variable "project_id" {
  type        = string
  description = "GCP project ID for this agent's environment (ssg-prj-agents-dev or ssg-prj-agents-prod)."
}

variable "region" {
  type        = string
  default     = "europe-west1"
  description = "Region of the Reasoning Engine."
}

variable "environment" {
  type        = string
  description = "Environment label (dev or prod)."
}

variable "agent_name" {
  type        = string
  default     = "sgb_deal_desk_agent"
  description = "Snake-case folder name of the agent under agents/."
}

variable "cost_center" {
  type        = string
  description = "SGB corporate cost center code (mandatory FinOps label)."
}

variable "output_bucket" {
  type        = string
  description = "Name of the private GCS bucket with the RFQ workbook and the agent's store (managed here)."
}

variable "data_location" {
  type        = string
  default     = "EU"
  description = "Cloud Storage location (EU data residency). Must match the existing bucket when it is imported."
}

variable "import_existing_bucket" {
  type        = bool
  default     = false
  description = "True where the bucket already exists (dev, created by hand for the pilot): the first apply imports it instead of creating it."
}
