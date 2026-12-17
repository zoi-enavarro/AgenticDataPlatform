variable "project_id" {
  type        = string
  description = "Target project ID (ssg-prj-agent-apps-prod)"
  default     = "ssg-prj-agent-apps-prod"
}

variable "location" {
  type        = string
  description = "Discovery Engine location (must be 'eu')"
  default     = "eu"
}

variable "engine_id" {
  type        = string
  description = "Unique engine/app ID in Discovery Engine"
}

variable "display_name" {
  type        = string
  description = "Human-readable display name of the Gemini Enterprise app"
}

variable "company_name" {
  type        = string
  description = "Company branding name for common_config"
  default     = "SGB-SMIT"
}

variable "search_tier" {
  type        = string
  description = "Feature tier for search engine"
  default     = "SEARCH_TIER_ENTERPRISE"
}

variable "search_add_ons" {
  type        = list(string)
  description = "Add-ons enabled for the engine"
  default     = ["SEARCH_ADD_ON_LLM"]
}

variable "required_subscription_tier" {
  type        = string
  description = "Required subscription tier"
  default     = "SUBSCRIPTION_TIER_SEARCH_AND_ASSISTANT"
}

variable "features" {
  type        = map(string)
  description = "Map of Discovery Engine feature toggles matching dev baseline"
  default     = {}
}

variable "data_store_ids" {
  type        = list(string)
  description = "List of associated Data Store IDs"
  default     = []
}
