variable "project_id" {
  type        = string
  description = "Target project ID for Gemini Enterprise apps"
  default     = "ssg-prj-agent-apps-prod"
}

variable "project_number" {
  type        = string
  description = "Target project number"
  default     = "111908506219"
}

variable "location" {
  type        = string
  description = "Discovery Engine location"
  default     = "eu"
}

variable "dev_engine_id" {
  type        = string
  description = "Existing Dev Gemini Enterprise App ID"
  default     = "gemini-enterprise-app-dev_1789459096736"
}

variable "prod_engine_id" {
  type        = string
  description = "Production Gemini Enterprise App ID"
  default     = "gemini-enterprise-app-prod"
}

variable "app_features" {
  type        = map(string)
  description = "Feature flags applied to both Dev and Prod engines"
  default     = {}
}

variable "gateway_region" {
  type        = string
  description = "Region for Agent Gateway (must be europe-west1 for eu GE apps)"
  default     = "europe-west1"
}

variable "dev_gateway_name" {
  type        = string
  description = "Name of the development Agent Gateway for Gemini Enterprise"
  default     = "ssg-agent-gateway-dev"
}

variable "prod_gateway_name" {
  type        = string
  description = "Name of the production Agent Gateway for Gemini Enterprise"
  default     = "ssg-agent-gateway-prod"
}

variable "dev_agents_project_id" {
  type        = string
  description = "Development agents workload project ID hosting the linked dev Agent Registry"
  default     = "ssg-prj-agents-dev"
}

variable "prod_agents_project_id" {
  type        = string
  description = "Production agents workload project ID hosting the linked prod Agent Registry"
  default     = "ssg-prj-agents-prod"
}


