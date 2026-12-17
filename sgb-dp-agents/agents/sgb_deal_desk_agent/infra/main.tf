# Per-agent Terraform root for sgb_deal_desk_agent.
# State is isolated at gs://ssg-tf-state-agents-<env>/agents/sgb_deal_desk_agent so changing this agent never touches
# shared root infra/ or another agent's branch (One-Agent-Per-Branch Rule).
#
# This root owns the agent's private bucket (RFQ workbook and the agent's store). Dev's bucket was created by hand for
# the pilot and is imported on the first apply (import_existing_bucket = true); prod's bucket is created here.
# Per-engine bucket IAM (storage.roles in agent.yaml) is granted dynamically by agent_deploy.py on deploy/rollback (AB#56075).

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
}

import {
  for_each = var.import_existing_bucket ? toset([var.output_bucket]) : toset([])

  to = google_storage_bucket.output[each.key]
  id = "${var.project_id}/${each.key}"
}

resource "google_storage_bucket" "output" {
  # checkov:skip=CKV_GCP_62:Access logging is not achievable in this organization. GCS usage-log delivery requires granting roles/storage.objectCreator to group:cloud-storage-analytics@google.com, which the org policy constraints/iam.managed.allowedPolicyMembers forbids. Cloud Audit Logs is Google's recommended alternative.
  for_each = toset([var.output_bucket])

  name                        = each.key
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

  # The bucket holds the confidential RFQ workbook: a plan that would replace it must fail, not delete the data.
  lifecycle {
    prevent_destroy = true
  }
}

# Drop pre-existing per-engine bucket IAM from Terraform state without revoking live GCS access (AB#56075);
# agent_deploy.py now manages per-engine roles/storage.objectUser bindings dynamically during deploy/rollback/retire.
removed {
  from = google_storage_bucket_iam_member.engine_objects

  lifecycle {
    destroy = false
  }
}
