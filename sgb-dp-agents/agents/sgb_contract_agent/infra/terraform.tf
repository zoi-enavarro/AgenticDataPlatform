terraform {
  required_version = ">= 1.9"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 8.0" # google_agent_registry_service is not in 6.x
    }
  }

  backend "gcs" {}
}
