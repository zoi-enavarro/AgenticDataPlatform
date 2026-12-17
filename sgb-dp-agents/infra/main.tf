resource "google_storage_bucket" "empty" {
  # checkov:skip=CKV_GCP_62:Access logging is not achievable in this organization. GCS usage-log delivery requires granting roles/storage.objectCreator to group:cloud-storage-analytics@google.com, which the org policy constraints/iam.managed.allowedPolicyMembers forbids. Cloud Audit Logs is Google's recommended alternative.
  name                        = "${var.project_id}-test-bucket"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning {
    enabled = true
  }
}

locals {
  agent_output_bucket_grants = merge([
    for agent, cfg in var.agent_output_buckets : {
      for role in ["roles/storage.objectCreator", "roles/storage.objectViewer"] :
      "${agent}/${role}" => {
        bucket = cfg.bucket
        role   = role
        member = "group:${cfg.user_group}"
      }
    }
  ]...)
}

# Agent users write and open their reports with their own identity (ADR-010 §10).
# Non-authoritative members: other bindings on these buckets are left alone.
resource "google_storage_bucket_iam_member" "agent_output_users" {
  for_each = local.agent_output_bucket_grants

  bucket = each.value.bucket
  role   = each.value.role
  member = each.value.member
}

# Google Cloud Agent Registry catalog services for declared agent tools (AB#53557).
module "agent_registry" {
  source           = "./terraform/modules/agent-registry"
  project_id       = var.project_id
  region           = var.agent_registry_region
  agent_services   = var.agent_services
  egress_hostnames = var.egress_hostnames
}

# SAP LeanIX AI Agent & MCP discovery read-only identity (AB#54760 / AB#54761).
module "leanix_discovery_iam" {
  source     = "./terraform/modules/leanix-discovery-iam"
  project_id = var.project_id
}
