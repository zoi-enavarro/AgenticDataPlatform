terraform {
  required_version = ">= 1.9"
  required_providers {
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 6.0"
    }
  }
}

resource "google_discovery_engine_search_engine" "app" {
  provider      = google-beta
  project       = var.project_id
  location      = var.location
  collection_id = "default_collection"
  engine_id     = var.engine_id
  display_name  = var.display_name

  industry_vertical = "GENERIC"

  search_engine_config {
    search_tier    = var.search_tier
    search_add_ons = var.search_add_ons
  }

  common_config {
    company_name = var.company_name
  }

  data_store_ids = var.data_store_ids

  lifecycle {
    prevent_destroy = true
  }
}
