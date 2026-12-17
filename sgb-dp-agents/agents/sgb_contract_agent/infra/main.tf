# Per-agent Terraform root for sgb_contract_agent.
# State is isolated at gs://ssg-tf-state-agents-<env>/agents/sgb_contract_agent so adding or changing
# this agent never touches shared root infra/ or another agent's branch (One-Agent-Per-Branch Rule).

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
  resolved_agent_services = [
    for s in var.agent_services : merge(s, {
      fqdn = s.fqdn != "" ? s.fqdn : lookup(var.mcp_service_fqdns, "sgb-docx-templater-mcp", "")
    })
  ]

  # Deterministic project-level service agents managed by Terraform.
  # Dynamic per-engine principal://agents.global.org-800773337081.system.id.goog/.../reasoningEngines/<id>
  # bindings are granted additively at deploy/rollback time by agent_deploy.py (#55648).
  mcp_invoker_members = toset([
    "serviceAccount:service-${var.host_project_number}@gcp-sa-discoveryengine.iam.gserviceaccount.com",
    "serviceAccount:service-${var.project_number}@gcp-sa-aiplatform-re.iam.gserviceaccount.com",
  ])

  # Dev only: these 15 egress destination services were created in ssg-prj-agents-dev under the former
  # module.egress_gateway root (commit ba17fa5) before being consolidated into module.agent_registry.
  # Importing them in dev prevents 409 Already Exists on apply; prod creates all 23 fresh.
  existing_dev_egress_services = {
    "aiplatform.mtls.googleapis.com"              = "aiplatform"
    "europe-west1-aiplatform.mtls.googleapis.com" = "aiplatform-eu"
    "aiplatform.googleapis.com"                   = "aiplatform-std"
    "europe-west1-aiplatform.googleapis.com"      = "aiplatform-eu-std"
    "aiplatform.eu.rep.mtls.googleapis.com"       = "aiplatform-eurep-mtls"
    "aiplatform.eu.rep.googleapis.com"            = "aiplatform-eurep-std"
    "cloudtrace.mtls.googleapis.com"              = "cloudtrace"
    "logging.googleapis.com"                      = "logging"
    "telemetry.googleapis.com"                    = "telemetry"
    "monitoring.googleapis.com"                   = "monitoring"
    "storage.googleapis.com"                      = "storage"
    "iamcredentials.googleapis.com"               = "iamcredentials"
    "oauth2.googleapis.com"                       = "oauth2"
    "sts.googleapis.com"                          = "sts"
    "www.googleapis.com"                          = "googleapis"
  }
}

module "agent_registry" {
  source = "../../../infra/terraform/modules/agent-registry"

  project_id         = var.project_id
  region             = var.region
  agent_display_name = replace(var.agent_name, "_", "-")
  agent_services     = local.resolved_agent_services
  egress_hostnames   = var.egress_hostnames
}

import {
  for_each = var.environment == "dev" ? local.existing_dev_egress_services : {}
  to       = module.agent_registry.google_agent_registry_service.egress_destination[each.key]
  id       = "projects/${var.project_id}/locations/${var.region}/services/sgb-contract-agent-${each.value}"
}

resource "google_cloud_run_v2_service_iam_member" "mcp_invokers" {
  for_each = local.mcp_invoker_members

  project  = var.project_id
  location = var.region
  name     = var.mcp_service_name
  role     = "roles/run.invoker"
  member   = each.value
}

