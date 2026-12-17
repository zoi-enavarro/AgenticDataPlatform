terraform {
  required_version = ">= 1.9"
  required_providers {
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 6.0"
    }
  }
}

locals {
  bindings_by_agent = { for b in var.agent_iam_bindings : b.agent_name => b }
}

resource "google_project_iam_member" "user_group_viewer" {
  provider = google-beta
  for_each = local.bindings_by_agent

  project = var.project_id
  role    = "roles/discoveryengine.viewer"
  member  = "group:${each.value.user_group}"
}

resource "google_project_iam_member" "owner_group_editor" {
  provider = google-beta
  for_each = local.bindings_by_agent

  project = var.project_id
  role    = "roles/discoveryengine.editor"
  member  = "group:${each.value.owner_group}"
}
