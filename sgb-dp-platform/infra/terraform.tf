terraform {
  required_version = ">= 1.5.0"

  # Enables GCS remote state injection via Azure DevOps pipeline init steps
  backend "gcs" {}

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 5.0"
    }
  }
}

provider "google" {
  project               = var.host_project_id
  billing_project       = var.host_project_id
  user_project_override = true
  region                = "europe-west1"

  default_labels = {
    environment = "prod"
    team        = "data-platform"
    service     = "iam"
    workstream  = "ws3"
  }
}

provider "google-beta" {
  project               = var.host_project_id
  billing_project       = var.host_project_id
  user_project_override = true
  region                = "europe-west1"

  default_labels = {
    environment = "prod"
    team        = "data-platform"
    service     = "iam"
    workstream  = "ws3"
  }
}
