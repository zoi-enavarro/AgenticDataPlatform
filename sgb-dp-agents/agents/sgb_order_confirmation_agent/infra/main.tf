# Per-agent Terraform root for sgb_order_confirmation_agent.
# State is isolated at gs://ssg-tf-state-agents-<env>/agents/sgb_order_confirmation_agent so adding or changing
# this agent never touches shared root infra/ or another agent's branch (One-Agent-Per-Branch Rule).
# Per-engine output bucket IAM (roles/storage.objectCreator + roles/storage.objectViewer) and
# signer TokenCreator IAM (GCS_REPORT_SIGNER_SA) are granted automatically by agent_deploy.py at deploy/rollback time (AB#56075).

provider "google" {
  project = var.project_id
  region  = var.region

  default_labels = {
    environment = var.environment
    managed_by  = "terraform"
    cost_center = var.cost_center
    team        = "agent-engineering"
    service     = "agent-platform"
    workstream  = "ws4"
    agent       = var.agent_name
  }
}

provider "google-beta" {
  project = var.project_id
  region  = var.region

  default_labels = {
    environment = var.environment
    managed_by  = "terraform"
    cost_center = var.cost_center
    team        = "agent-engineering"
    service     = "agent-platform"
    workstream  = "ws4"
    agent       = var.agent_name
  }
}

locals {
  # Everyone who can use the agent (agent.yaml listing_users of every slot of this environment) can open its report links.
  report_viewers = distinct(flatten([
    for slot in values(yamldecode(file("${path.module}/../agent.yaml")).environments[var.environment]) : try(slot.listing_users, [])
  ]))
}
resource "google_storage_bucket" "output" {
  # checkov:skip=CKV_GCP_62:Access logging is not achievable in this organization. GCS usage-log delivery requires granting roles/storage.objectCreator to group:cloud-storage-analytics@google.com, which the org policy constraints/iam.managed.allowedPolicyMembers forbids. Cloud Audit Logs is Google's recommended alternative.
  name                        = var.output_bucket
  project                     = var.project_id
  location                    = var.data_location
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  versioning {
    enabled = true
  }

  labels = {
    environment = var.environment
    team        = "agent-engineering"
    service     = "agent-platform"
    workstream  = "ws4"
  }
}

# Detach legacy per-engine IAM bindings from state without revoking live permissions (AB#56075).
removed {
  from = google_storage_bucket_iam_member.engine_create
  lifecycle {
    destroy = false
  }
}

removed {
  from = google_storage_bucket_iam_member.engine_view
  lifecycle {
    destroy = false
  }
}

# Pre-existing output-bucket viewer fallback using named @sgb-smit.group principals from agent.yaml listing_users (ADR-014 §2.1-2.2).
# Org policy constraints/iam.managed.allowedPolicyMembers forbids group: principals on GCS IAM (same as CKV_GCP_62 above).
resource "google_storage_bucket_iam_member" "viewers" {
  for_each = toset(local.report_viewers)

  bucket = google_storage_bucket.output.name
  role   = "roles/storage.objectViewer"
  member = "user:${each.value}"
}

# Signs the report links (V4 signed URL via IAM signBlob, no key file). Anyone holding a link can read that one object
# until it expires, so the link also works without a Google sign-in matching a bucket grant.
resource "google_service_account" "report_signer" {
  project      = var.project_id
  account_id   = "oc-report-signer"
  display_name = "Order confirmation agent report link signer"
}

resource "google_storage_bucket_iam_member" "signer_view" {
  bucket = google_storage_bucket.output.name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.report_signer.email}"
}

# Detach legacy per-engine signer TokenCreator IAM from state without revoking live permissions (AB#56075);
# agent_deploy.py grants roles/iam.serviceAccountTokenCreator via GCS_REPORT_SIGNER_SA at deploy/rollback time.
removed {
  from = google_service_account_iam_member.engine_signs
  lifecycle {
    destroy = false
  }
}
