terraform {
  required_version = ">= 1.9"
  required_providers {
    google-beta = {
      source  = "hashicorp/google-beta"
      version = ">= 6.0"
    }
  }
}

# Read-only identity for the SAP LeanIX Google Agent Registry connector
# (AB#54760 / AB#54761). LeanIX lists agents and MCP servers from the registry
# into its AI Agent Discovery Inbox.
resource "google_service_account" "leanix_discovery" {
  provider = google-beta

  project      = var.project_id
  account_id   = "sa-leanix-discovery"
  display_name = "Service Account for LeanIX AI Agent & MCP Discovery"
  description  = "Dedicated read-only service account for SAP LeanIX Agent Registry connector"
}

resource "google_project_iam_member" "leanix_discovery" {
  provider = google-beta
  for_each = toset(var.roles)

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.leanix_discovery.email}"
}
