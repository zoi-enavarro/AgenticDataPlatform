variable "project_id" {
  type        = string
  description = "GCP project to enable APIs on."
}

variable "apis" {
  type        = list(string)
  description = "Service names to enable, e.g. aiplatform.googleapis.com."
}
