terraform {
  required_version = ">= 1.5.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 6.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = ">= 6.0"
    }
  }

  backend "gcs" {}
}

provider "google" {
  project               = var.project_id
  region                = "europe-west3"
  user_project_override = true
}

provider "google-beta" {
  project               = var.project_id
  region                = "europe-west3"
  user_project_override = true
}
